"""S4: phát hiện công thức khó cần vision, 0 request.

Không giải công thức. Chỉ khoanh vùng + gắn cờ để S6 gửi crop đúng chỗ.
"""
from __future__ import annotations

import collections
import re
from typing import Any, Iterable

import pymupdf

from ..core.provenance import active_source_sha256, artifact_fingerprint
from ..core.schema import read_json, sha256_file
from .classify import FontRoles
from .fontmap import FontMapper
from .textmath import Line, _page_lines, render_line

EQ_NUMBER = re.compile(r"^\(((?:[A-Z][.\-])?\d+(?:[.\-]\d+)*[a-z]?)\)$")
# Thêm: mảnh ngoặc lớn (ma trận, hệ phương trình \u239b-\u23b3), mũi tên vectơ/dấu chấm trên đầu,
# ký hiệu tập hợp/quan hệ/ħ mà bước local không dựng lại được đáng tin.
HARD_GLYPHS = re.compile(r"[∫∑∏√∮∂∇≈≠≤≥∞±×÷\u239b-\u23b3\u20d7\u0307\u0308∝∈∉⊂⊃∪∩∀∃∴∵⟨⟩ℏ]")
EXAMPLE = re.compile(r"(Example|Ví dụ)\s+\d+\.\d+", re.IGNORECASE)
EXERCISE = re.compile(r"(What If|Quick Quiz|Bài tập|Câu hỏi)", re.IGNORECASE)
CONTEXT_CHARS = 90
MATH_OPERATORS = re.compile(r"[=+\-−×÷≈≠≤≥<>^_∑∏∫√∞±∂∇]")
WORD = re.compile(r"[^\W\d_]{4,}", re.UNICODE)


def _text_rects(page: pymupdf.Page) -> list[tuple[pymupdf.Rect, Line]]:
    out = []
    for line in _page_lines(page):
        out.append((pymupdf.Rect(line.bbox), line))
    return out


def _fraction_bars(page: pymupdf.Page) -> list[tuple[float, float, float]]:
    """Thanh phân số: nét thẳng ngang hoặc hình chữ nhật tô rất mỏng (Word).

    Loại thanh KHÔNG phải phân số: (1) chồng >= 3 đường kẻ cùng độ dài (bảng/biểu mẫu);
    (2) đường kẻ chạm một nét dọc dài (trục tọa độ, lưới, viền bảng).
    """
    bars: list[tuple[float, float, float]] = []
    verticals: list[tuple[float, float, float]] = []  # x, y0, y1
    seen: set[tuple[float, float, float]] = set()
    try:
        drawings = page.get_drawings()
    except Exception:
        return bars
    for path in drawings:
        for item in path.get("items", []):
            kind = item[0]
            if kind == "l":
                p1, p2 = item[1], item[2]
                if abs(p1.x - p2.x) <= 1.0 and abs(p1.y - p2.y) >= 25:
                    verticals.append((p1.x, min(p1.y, p2.y), max(p1.y, p2.y)))
                    continue
                if abs(p1.y - p2.y) > 1.0:
                    continue
                x0, x1, y = min(p1.x, p2.x), max(p1.x, p2.x), p1.y
            elif kind == "re":
                rect = pymupdf.Rect(item[1])
                if rect.width <= 1.6 and rect.height >= 25:
                    verticals.append(((rect.x0 + rect.x1) / 2, rect.y0, rect.y1))
                    continue
                # Word vẽ thanh phân số bằng hình chữ nhật cao ~0,7 pt.
                if rect.height > 1.6 or rect.width < 5 or rect.width > 300:
                    continue
                x0, x1, y = rect.x0, rect.x1, (rect.y0 + rect.y1) / 2
            else:
                continue
            width = x1 - x0
            if width < 5 or width > 300:
                continue
            key = (round(x0, 1), round(x1, 1), round(y, 1))
            if key in seen:
                continue
            seen.add(key)
            bars.append((x0, x1, y))
    same_width: dict[tuple[int, int], int] = collections.Counter((round(b[0] / 3), round(b[1] / 3)) for b in bars)
    kept = []
    for x0, x1, y in bars:
        if same_width[(round(x0 / 3), round(x1 / 3))] >= 3:
            continue
        if any(x0 - 2 <= vx <= x1 + 2 and vy0 - 2 <= y <= vy1 + 2 for vx, vy0, vy1 in verticals):
            continue
        kept.append((x0, x1, y))
    return kept


def _fractions(
    page: pymupdf.Page,
    rects: list[tuple[pymupdf.Rect, Line]],
    exclude_boxes: list[pymupdf.Rect] | None = None,
) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    exclude = [pymupdf.Rect(b) for b in (exclude_boxes or [])]
    for x0, x1, y in _fraction_bars(page):
        width = x1 - x0
        mid = pymupdf.Point((x0 + x1) / 2, y)
        # Thanh kẻ nằm trong vùng hình vẽ không phải phân số công thức.
        if any(box.contains(mid) for box in exclude):
            continue

        def overlaps(rect: pymupdf.Rect) -> bool:
            common = min(x1, rect.x1) - max(x0, rect.x0)
            return common >= 0.45 * min(width, max(1.0, rect.width))

        above_lines = [(r, line) for r, line in rects if r.y1 <= y + 1 and r.y1 >= y - 22 and overlaps(r)]
        below_lines = [(r, line) for r, line in rects if r.y0 >= y - 1 and r.y0 <= y + 22 and overlaps(r)]
        if not above_lines or not below_lines:
            continue
        above = [r for r, _ in above_lines]
        below = [r for r, _ in below_lines]
        boxes = above + below + [pymupdf.Rect(x0, y - 1, x1, y + 1)]
        union = boxes[0]
        for box in boxes[1:]:
            union |= box
        # Giữ crop sát thanh phân số, không kéo theo cả dòng văn bản hai bên.
        union = pymupdf.Rect(max(x0 - 12, union.x0), union.y0, min(x1 + 12, union.x1), union.y1)
        # Cổng chất lượng: tử/mẫu có từ >= 4 chữ cái là văn xuôi gom nhầm; U+2044 là phân số lồng.
        content = " ".join(line.text for _, line in above_lines + below_lines)
        reasons = ["fraction_bar"]
        if WORD.search(content) or "\u2044" in content:
            reasons.append("needs_vision_text")
        found.append(
            {
                "kind": "fraction",
                "bbox": [union.x0 - 3, union.y0 - 3, union.x1 + 3, union.y1 + 3],
                "reasons": reasons,
                "width": width,
                "local_latex": "⟦NEEDS_VISION⟧" if "needs_vision_text" in reasons else "",
            }
        )
    return found


def _stacked_scripts(line: Line, roles: FontRoles) -> list[str]:
    sizes: collections.Counter[float] = collections.Counter()
    for span in line.spans:
        sizes[round(span.size, 1)] += len(span.text)
    if not sizes:
        return []
    base = max(sizes)
    small = [s for s in line.spans if s.size < 0.8 * base and s.text.strip()]
    if len(small) < 2:
        return []
    ys = {round(s.origin[1], 1) for s in small}
    if len(ys) >= 2 and (max(ys) - min(ys)) >= 0.6 * base:
        return ["stacked_scripts"]
    return []


def _base_size(line: Line) -> float:
    sizes = collections.Counter(round(s.size, 1) for s in line.spans for _ in s.text)
    return sizes.most_common(1)[0][0] if sizes else 0.0


def _has_math_evidence(line: Line, roles: FontRoles) -> bool:
    """Bằng chứng toán: font toán/Symbol, toán tử, hoặc chỉ số trên/dưới."""
    text = line.text
    if HARD_GLYPHS.search(text) or MATH_OPERATORS.search(text):
        return True
    for span in line.spans:
        if not roles.is_body(span.font) and span.text.strip():
            if re.search(r"[A-Za-z0-9\u0370-\u03ff]", span.text):
                return True
    return bool(_stacked_scripts(line, roles))


def _line_equation_number(
    line: Line, rects: list[tuple[pymupdf.Rect, Line]], roles: FontRoles
) -> str | None:
    """Số hiệu (n) phải đứng một mình ở cuối dòng và cách phần còn lại > 3 x cỡ chữ."""
    if not _has_math_evidence(line, roles):
        return None
    base = _base_size(line)
    for rect, other in rects:
        if other is line:
            continue
        match = EQ_NUMBER.match(other.text.strip())
        if not match:
            continue
        if abs(other.bbox[1] - line.bbox[1]) >= max(30, 2 * base):
            continue
        gap = rect.x0 - line.bbox[2]
        if gap > 3 * max(1.0, base) and other.bbox[0] > line.bbox[2]:
            return match.group(1)
    return None


def _priority(block_text: str, has_number: bool, kind: str) -> int:
    if has_number and kind != "stacked_scripts":
        return 1
    if EXAMPLE.search(block_text):
        return 2
    if EXERCISE.search(block_text):
        return 3
    return 4


def detect_page_equations(
    page: pymupdf.Page,
    blocks: list[dict[str, Any]],
    roles: FontRoles,
    mapper: FontMapper,
    *,
    figure_boxes: list[Iterable[float]] | None = None,
) -> list[dict[str, Any]]:
    rects = _text_rects(page)
    candidates: list[dict[str, Any]] = []
    blocks_by_number = {int(b["block"]): b for b in blocks}
    exclude_boxes = [pymupdf.Rect(b) for b in (figure_boxes or [])]

    for item in _fractions(page, rects, exclude_boxes):
        candidates.append(
            {
                **item,
                "block": None,
                "local_latex": item.get("local_latex") or "",
                "needs_vision": True,
                "priority": 4,
                "equation_number": None,
            }
        )

    for line in _page_lines(page):
        block = blocks_by_number.get(line.block)
        if block is None:
            continue
        text = line.text.strip()
        if not text:
            continue
        center = pymupdf.Point((line.bbox[0] + line.bbox[2]) / 2, (line.bbox[1] + line.bbox[3]) / 2)
        if any(box.contains(center) for box in exclude_boxes):
            continue
        evidence = _has_math_evidence(line, roles)
        number = _line_equation_number(line, rects, roles) if evidence else None
        reasons: list[str] = []
        if HARD_GLYPHS.search(text):
            reasons.append("hard_glyph")
        reasons.extend(_stacked_scripts(line, roles))
        if number and block.get("kind") in ("math", "text_math"):
            reasons.append("numbered_display")
        # Ứng viên không có bằng chứng toán không được vào hàng đợi vision.
        if not reasons or not evidence:
            continue
        candidates.append(
            {
                "kind": reasons[0],
                "bbox": [line.bbox[0] - 3, line.bbox[1] - 3, line.bbox[2] + 3, line.bbox[3] + 3],
                "reasons": reasons,
                "block": line.block,
                "local_latex": render_line(line, roles, mapper)["markdown"],
                "needs_vision": True,
                "priority": _priority(block.get("markdown") or "", bool(number), reasons[0]),
                "equation_number": number,
            }
        )

    # Gộp candidate chồng lấn mạnh hoặc xếp chồng sát nhau (công thức nhiều dòng: aligned, ma trận, cases).
    def should_merge(a: pymupdf.Rect, b: pymupdf.Rect) -> bool:
        if a.intersects(b):
            inter = a & b
            if inter.get_area() >= 0.5 * min(a.get_area(), b.get_area()):
                return True
        x_overlap = min(a.x1, b.x1) - max(a.x0, b.x0)
        gap = max(b.y0 - a.y1, a.y0 - b.y1)
        height = max(a.y1, b.y1) - min(a.y0, b.y0)
        return x_overlap >= 0.4 * min(a.width, b.width) and gap <= 6 and height <= 160

    def absorb(target: dict[str, Any], cand: dict[str, Any]) -> None:
        target["reasons"] = sorted(set(target["reasons"]) | set(cand["reasons"]))
        target["priority"] = min(target["priority"], cand["priority"])
        if not target.get("equation_number") and cand.get("equation_number"):
            target["equation_number"] = cand["equation_number"]
        if cand.get("local_latex") and cand["local_latex"] not in str(target.get("local_latex") or ""):
            sep = " \\\\ " if target.get("local_latex") else ""
            target["local_latex"] = f"{target.get('local_latex') or ''}{sep}{cand['local_latex']}"
        target["bbox"] = [
            min(target["bbox"][0], cand["bbox"][0]),
            min(target["bbox"][1], cand["bbox"][1]),
            max(target["bbox"][2], cand["bbox"][2]),
            max(target["bbox"][3], cand["bbox"][3]),
        ]

    merged = sorted(candidates, key=lambda c: (c["bbox"][1], c["bbox"][0]))
    changed = True
    while changed:
        changed = False
        for i in range(len(merged)):
            for j in range(i + 1, len(merged)):
                if should_merge(pymupdf.Rect(merged[i]["bbox"]), pymupdf.Rect(merged[j]["bbox"])):
                    absorb(merged[i], merged.pop(j))
                    changed = True
                    break
            if changed:
                break
    return sorted(merged, key=lambda c: (c["bbox"][1], c["bbox"][0]))


def _figure_boxes(book_id: str) -> dict[int, list[list[float]]]:
    from ..core.paths import book_work_dir

    work = book_work_dir(book_id)
    path = work / "figures.v1.jsonl"
    summary_path = work / "s5.summary.json"
    out: dict[int, list[list[float]]] = {}
    source_sha256 = active_source_sha256(book_id)
    if not source_sha256 or not path.is_file() or not summary_path.is_file():
        return out

    summary = read_json(summary_path)
    stage_fingerprint = str(summary.get("stage_fingerprint") or "")
    if summary.get("source_sha256") != source_sha256 or not stage_fingerprint:
        return out

    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        import json

        row = json.loads(line)
        if (
            row.get("source_sha256") != source_sha256
            or row.get("stage_fingerprint") != stage_fingerprint
        ):
            continue
        bbox = row.get("bbox")
        if bbox:
            out.setdefault(int(row.get("page") or 0), []).append([float(v) for v in bbox])
    return out


def extract_equations(
    pdf: str,
    *,
    book_id: str,
    page_numbers: list[int] | None = None,
    fontmap: dict[str, dict[str, str]] | None = None,
) -> dict[str, Any]:
    from .textmath import extract_page, detect_repeated_lines

    source_sha256 = sha256_file(pdf)
    stage_fingerprint = artifact_fingerprint(
        "equation-extraction",
        {"fontmap": fontmap or {}, "pymupdf_version": pymupdf.VersionBind},
        version="equation-extractor-v2",
    )
    doc = pymupdf.open(pdf)
    roles = FontRoles.from_doc(doc)
    mapper = FontMapper(fontmap or {}, body_is=roles.is_body)
    repeated = set(detect_repeated_lines(doc)["repeated"])
    page_count = doc.page_count
    selected = sorted(set(page_numbers)) if page_numbers else list(range(1, page_count + 1))
    figures_by_page = _figure_boxes(book_id)
    equations: list[dict[str, Any]] = []
    for pn in selected:
        if pn < 1 or pn > page_count:
            continue
        page = doc[pn - 1]
        blocks = extract_page(page, roles, mapper, repeated=repeated)
        page_eq = detect_page_equations(
            page,
            [b.as_dict() for b in blocks],
            roles,
            mapper,
            figure_boxes=figures_by_page.get(pn, []),
        )
        for index, eq in enumerate(page_eq, start=1):
            eq["eq_id"] = f"{book_id}:p{pn}:e{index:03d}"
            eq["page"] = pn
            eq["source_sha256"] = source_sha256
            eq["stage_fingerprint"] = stage_fingerprint
            equations.append(eq)
    equations.sort(key=lambda e: (e["page"], e["priority"], e["bbox"][1]))
    doc.close()
    return {
        "schema_version": "equations.v1",
        "book_id": book_id,
        "pdf": pdf,
        "source_sha256": source_sha256,
        "stage_fingerprint": stage_fingerprint,
        "page_count": page_count,
        "selected_pages": selected,
        "total": len(equations),
        "by_kind": dict(collections.Counter(e["kind"] for e in equations)),
        "by_priority": dict(collections.Counter(str(e["priority"]) for e in equations)),
        "unmapped_font_pairs": mapper.summary()["unmapped_pairs"],
        "equations": equations,
    }
