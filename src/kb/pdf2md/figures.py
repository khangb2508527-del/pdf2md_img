"""S5: cắt hình + neo caption, 0 request.

Ảnh thật và cụm vector được gom thành hình; chỉ lưu hình có caption để tránh rác.
Hình không caption vẫn được thống kê để duyệt, nhưng không ghi file.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Iterable

import pymupdf

from ..core.paths import book_work_dir
from ..core.provenance import artifact_fingerprint, verify_source_for_book
from ..core.schema import utc_iso, write_json, write_jsonl

# Hỗ trợ "Figure 2.7", "Fig. 3", "Hình 3", "Figure A.1", "Hình 2-3", "Sơ đồ 1", "Đồ thị 2".
CAPTION_NUMBER = re.compile(
    r"^(?:Active\s+Figure|Figure|Fig\.?|Hình(?:\s+vẽ)?|Sơ\s+đồ|Đồ\s+thị)\s+"
    r"((?:[A-Z][.\-])?\d+(?:[.\-]\d+)*)",
    re.IGNORECASE,
)
# Dòng "Figure 2.7 shows ..." là câu nhắc tới hình trong thân bài, không phải caption.
REFERENCE_VERB = re.compile(
    r"^(?:shows?|illustrates?|depicts?|gives?|presents?|is|are|was|were|can|has|have|represents?|"
    r"indicates?|displays?|lists?|summari[sz]es?|cho thấy|minh họa|mô tả|biểu diễn|là)\b",
    re.IGNORECASE,
)
MIN_SIDE = 80
MIN_SIDE_CAPTIONED = 40  # hình nhỏ có caption vẫn được giữ
MAX_ASPECT = 12.0
PROXIMITY = 8.0
CAPTION_MAX_DIST = 80.0
LABEL_MAX_CHARS = 24
LABEL_REACH = 20.0
CROP_PAD = 6.0
GRID = 64.0


def caption_number(text: str) -> str | None:
    match = CAPTION_NUMBER.search((text or "").strip())
    return match.group(1).replace("-", ".") if match else None


def unrotated_page_rect(page: pymupdf.Page) -> pymupdf.Rect:
    """Khung trang trong hệ tọa độ của get_text/get_drawings/get_image_info (chưa xoay)."""
    return (pymupdf.Rect(page.rect) * page.derotation_matrix).normalize()


def to_view_rect(page: pymupdf.Rect | pymupdf.Page, rect: pymupdf.Rect) -> pymupdf.Rect:
    """Đổi bbox chưa xoay sang hệ tọa độ của get_pixmap(clip=...) (đã áp dụng /Rotate)."""
    return (pymupdf.Rect(rect) * page.rotation_matrix).normalize()  # type: ignore[union-attr]


def _solid(rect: pymupdf.Rect, min_thickness: float = 1.0) -> pymupdf.Rect:
    """Nét thẳng/ngang có rect suy biến (rộng hoặc cao = 0) bị PyMuPDF coi là rỗng và bị
    bỏ qua khi hợp bbox; phồng lên độ dày tối thiểu để trục tọa độ, vạch chia, đường kẻ
    được tính vào hình."""
    r = pymupdf.Rect(rect)
    half = min_thickness / 2
    if r.width < min_thickness:
        r.x0 -= half
        r.x1 += half
    if r.height < min_thickness:
        r.y0 -= half
        r.y1 += half
    return r


def cluster_rects(rects: Iterable[pymupdf.Rect], proximity: float = PROXIMITY, min_side: float = MIN_SIDE) -> list[pymupdf.Rect]:
    """Gom các hình chữ nhật gần nhau thành cụm bằng union-find + lưới băm (gần tuyến tính).

    Bản cũ so sánh mọi cặp (O(n^2)): 9000 nét vẽ mất ~60 s/trang.
    """
    boxes = [_solid(pymupdf.Rect(r)) for r in rects]
    boxes = [b for b in boxes if (b.width > 1 or b.height > 1) and not b.is_infinite]
    parent = list(range(len(boxes)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i: int, j: int) -> None:
        a, b = find(i), find(j)
        if a != b:
            parent[b] = a

    expanded = [pymupdf.Rect(b.x0 - proximity, b.y0 - proximity, b.x1 + proximity, b.y1 + proximity) for b in boxes]
    grid: dict[tuple[int, int], list[int]] = {}
    for i, a in enumerate(expanded):
        seen: set[int] = set()
        for cx in range(int(a.x0 // GRID), int(a.x1 // GRID) + 1):
            for cy in range(int(a.y0 // GRID), int(a.y1 // GRID) + 1):
                bucket = grid.setdefault((cx, cy), [])
                for j in bucket:
                    if j not in seen:
                        seen.add(j)
                        if a.intersects(expanded[j]):
                            union(i, j)
                bucket.append(i)
    groups: dict[int, pymupdf.Rect] = {}
    for i, box in enumerate(boxes):
        root = find(i)
        groups[root] = pymupdf.Rect(box) if root not in groups else (groups[root] | box)
    return [b for b in groups.values() if b.width >= min_side and b.height >= min_side]


def _acceptable(rect: pymupdf.Rect, page_rect: pymupdf.Rect, min_side: float = MIN_SIDE) -> bool:
    if rect.width < min_side or rect.height < min_side:
        return False
    if rect.width * rect.height > 0.92 * page_rect.width * page_rect.height:
        return False
    aspect = max(rect.width / max(1.0, rect.height), rect.height / max(1.0, rect.width))
    return aspect <= MAX_ASPECT


def _image_boxes(page: pymupdf.Page) -> list[pymupdf.Rect]:
    try:
        infos = page.get_image_info()
    except Exception:
        return []
    out = []
    for info in infos:
        bbox = info.get("bbox")
        if not bbox:
            continue
        rect = pymupdf.Rect(bbox)
        if rect.width >= 60 and rect.height >= 60:
            out.append(rect)
    return out


def _vector_primitives(page: pymupdf.Page) -> list[pymupdf.Rect]:
    """Rect của từng nét vẽ, đã bỏ khung nền/đường kẻ ngang suốt trang (header, footer, viền bảng)."""
    try:
        drawings = page.get_drawings()
    except Exception:
        return []
    area = unrotated_page_rect(page)
    rects = []
    for path in drawings:
        rect = path.get("rect")
        if rect is None:
            continue
        r = pymupdf.Rect(rect)
        if r.width < 2 and r.height < 2:
            continue
        if r.width * r.height > 0.85 * area.width * area.height:
            continue  # nền trang / khung bao toàn trang
        if r.width > 0.8 * area.width and r.height < 3:
            continue  # đường kẻ ngang suốt bề rộng trang
        rects.append(r)
    return rects


def _vector_boxes(page: pymupdf.Page) -> list[pymupdf.Rect]:
    return cluster_rects(_vector_primitives(page))


def _text_lines(page: pymupdf.Page) -> list[dict[str, Any]]:
    data = page.get_text("dict", flags=pymupdf.TEXTFLAGS_TEXT)
    out = []
    for bi, block in enumerate(data.get("blocks", [])):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            spans = line.get("spans", [])
            text = "".join(sp.get("text", "") for sp in spans).strip()
            if not text:
                continue
            out.append(
                {
                    "block": bi,
                    "text": text,
                    "rect": pymupdf.Rect(line["bbox"]),
                    "size": max((float(sp.get("size", 0)) for sp in spans), default=0.0),
                }
            )
    return out


def figure_boxes_for_page(page: pymupdf.Page, lines: list[dict[str, Any]] | None = None) -> list[pymupdf.Rect]:
    """Hộp hình = ảnh raster + nét vector gần nhau (hợp nhất cả ảnh có nét phủ lên) + nhãn chữ
    ngắn nằm sát hình (tên trục, số vạch, (a)/(b), ký hiệu vectơ)."""
    prims = _image_boxes(page) + _vector_primitives(page)
    # min_side thấp để giữ hình nhỏ có caption; lọc lại theo caption ở extract_figures.
    clusters = cluster_rects(prims, min_side=MIN_SIDE_CAPTIONED)
    if not clusters:
        return []
    lines = lines if lines is not None else _text_lines(page)
    labels = [
        ln["rect"]
        for ln in lines
        if len(ln["text"]) <= LABEL_MAX_CHARS and caption_number(ln["text"]) is None
    ]
    out = []
    for box in clusters:
        box = pymupdf.Rect(box)
        for _ in range(3):  # nhãn có thể nối chuỗi: số vạch -> tên trục
            reach = pymupdf.Rect(box.x0 - LABEL_REACH, box.y0 - LABEL_REACH, box.x1 + LABEL_REACH, box.y1 + LABEL_REACH)
            grew = False
            for rect in labels:
                if rect.intersects(reach) and not box.contains(rect):
                    box |= rect
                    grew = True
            if not grew:
                break
        out.append(box)
    return out


def _captions(page: pymupdf.Page) -> list[dict[str, Any]]:
    lines = _text_lines(page)
    out = []
    for index, line in enumerate(lines):
        number = caption_number(line["text"])
        if not number:
            continue
        text = line["text"]
        after = text[text.lower().find(number) + len(number) :].lstrip(" \t\u200b\u2002\u2003")
        # Caption thật thường mở đầu bằng "(a)", ": ...", "— ..."; câu nhắc hình ("Figure 2.7 shows")
        # và dòng nằm giữa đoạn văn bị xếp hạng thấp.
        real = after.startswith(("(", ":", "—", "–", ".")) or not REFERENCE_VERB.match(after)
        rect = pymupdf.Rect(line["rect"])
        # Caption nhiều dòng: nối các dòng kế tiếp cùng khối, thẳng lề, sát nhau.
        prev = line
        for nxt in lines[index + 1 :]:
            gap = nxt["rect"].y0 - prev["rect"].y1
            if (
                nxt["block"] != line["block"]
                or gap > 0.9 * max(prev["size"], 1.0)
                or abs(nxt["rect"].x0 - line["rect"].x0) > 40
                or caption_number(nxt["text"])
            ):
                break
            text += " " + nxt["text"]
            rect |= nxt["rect"]
            prev = nxt
        out.append({"number": number, "text": text, "rect": rect, "rank": 0 if real else 1000})
    return out


def match_captions(
    boxes: list[pymupdf.Rect],
    captions: list[dict[str, Any]],
    *,
    max_dist: float = CAPTION_MAX_DIST,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Mỗi caption thật gắn với một hộp. Câu nhắc hình (rank >= 1000) không bao giờ thành caption."""
    used: set[int] = set()
    matches = []
    for box in boxes:
        best = None
        best_dist = 1e9
        for index, cap in enumerate(captions):
            if index in used or int(cap.get("rank", 0)) >= 1000:
                continue
            rect = cap["rect"]
            if rect.x1 < box.x0 - 5 or rect.x0 > box.x1 + 5:
                continue
            if rect.y0 >= box.y1 - 5:
                dist = rect.y0 - box.y1
            elif rect.y1 <= box.y0 + 5:
                dist = box.y0 - rect.y1
            else:
                dist = 0
            if dist <= max_dist and dist < best_dist:
                best, best_dist = index, dist
        if best is not None:
            used.add(best)
            matches.append({"box": pymupdf.Rect(box), "caption": captions[best], "distance": round(best_dist, 1)})
    orphans = [cap for index, cap in enumerate(captions) if index not in used]
    return matches, orphans


def absorb_panels(matches: list[dict[str, Any]], leftovers: list[pymupdf.Rect]) -> list[pymupdf.Rect]:
    """Hình nhiều ô (a)(b)(c): gộp hộp chưa có caption nằm cùng hàng/cột với hộp đã khớp caption
    vào hộp đó. Trả về các hộp còn lại (không gộp được)."""
    pool = list(leftovers)
    changed = True
    while changed and pool:
        changed = False
        for match in matches:
            box = match["box"]
            for other in list(pool):
                v_overlap = min(box.y1, other.y1) - max(box.y0, other.y0)
                h_overlap = min(box.x1, other.x1) - max(box.x0, other.x0)
                same_row = v_overlap >= 0.5 * min(box.height, other.height) and (
                    max(other.x0 - box.x1, box.x0 - other.x1) <= 150
                )
                same_col = h_overlap >= 0.5 * min(box.width, other.width) and (
                    max(other.y0 - box.y1, box.y0 - other.y1) <= 40
                )
                if same_row or same_col:
                    match["box"] = box | other
                    box = match["box"]
                    pool.remove(other)
                    changed = True
    return pool


def _render(page: pymupdf.Page, box: pymupdf.Rect, target: Path, dpi: int = 200) -> str:
    target.parent.mkdir(parents=True, exist_ok=True)
    bounds = unrotated_page_rect(page)
    clip = pymupdf.Rect(
        max(bounds.x0, box.x0 - CROP_PAD),
        max(bounds.y0, box.y0 - CROP_PAD),
        min(bounds.x1, box.x1 + CROP_PAD),
        min(bounds.y1, box.y1 + CROP_PAD),
    )
    # Tọa độ get_text/get_drawings là chưa xoay; get_pixmap cần tọa độ đã xoay.
    pix = page.get_pixmap(clip=to_view_rect(page, clip), dpi=dpi, alpha=False)
    pix.save(str(target))
    return hashlib.sha256(target.read_bytes()).hexdigest()


def extract_figures(
    pdf: str,
    *,
    book_id: str,
    page_numbers: list[int] | None = None,
    dpi: int = 200,
    write_files: bool = True,
) -> dict[str, Any]:
    source_sha256 = verify_source_for_book(book_id, pdf)
    stage_fingerprint = artifact_fingerprint(
        "figures",
        {"dpi": int(dpi), "pymupdf_version": pymupdf.VersionBind},
        version="figure-extractor-v2",
    )
    doc = pymupdf.open(pdf)
    selected = sorted(set(page_numbers)) if page_numbers else list(range(1, doc.page_count + 1))
    work = book_work_dir(book_id)
    fig_dir = work / "figures"
    if write_files:
        fig_dir.mkdir(parents=True, exist_ok=True)
        if page_numbers is None:
            # Lần chạy toàn sách: bỏ ảnh cũ để không còn file mồ côi từ cách đặt tên trước.
            for stale in fig_dir.glob("fig-*.png"):
                stale.unlink()
    figures: list[dict[str, Any]] = []
    used_names: dict[str, int] = {}
    orphan_count = 0
    without_caption = 0
    for pn in selected:
        if pn < 1 or pn > doc.page_count:
            continue
        page = doc[pn - 1]
        lines = _text_lines(page)
        bounds = unrotated_page_rect(page)
        boxes = [b for b in figure_boxes_for_page(page, lines) if _acceptable(b, bounds, MIN_SIDE_CAPTIONED)]
        captions = _captions(page)
        matches, orphans = match_captions(boxes, captions)
        matched_boxes = {tuple(m["box"]) for m in matches}
        leftovers = [b for b in boxes if tuple(b) not in matched_boxes]
        leftovers = absorb_panels(matches, leftovers)
        # Hộp không caption chỉ giữ nếu đủ lớn (tránh nhận nhầm vạch/ký hiệu nhỏ).
        without_caption += len([b for b in leftovers if _acceptable(b, bounds, MIN_SIDE)])
        orphan_count += len(orphans)
        for match in matches:
            number = match["caption"]["number"]
            base = f"fig-{number.replace('.', '-')}"
            if base in used_names:
                name = f"{base}-p{pn}.png"
            else:
                name = f"{base}.png"
            used_names[base] = used_names.get(base, 0) + 1
            path = fig_dir / name
            sha = _render(page, match["box"], path, dpi=dpi) if write_files else ""
            figures.append(
                {
                    "fig_id": f"{book_id}:fig-{number}-p{pn}" if base in used_names and used_names[base] > 1 else f"{book_id}:fig-{number}",
                    "book_id": book_id,
                    "page": pn,
                    "number": number,
                    "caption": match["caption"]["text"],
                    "bbox": [round(v, 2) for v in match["box"]],
                    "file": str(path.relative_to(work)) if write_files else None,
                    "sha256": sha,
                    "source_sha256": source_sha256,
                    "stage_fingerprint": stage_fingerprint,
                    "distance_pt": match["distance"],
                    "dpi": dpi,
                    "generated_at": utc_iso(),
                }
            )
    if write_files:
        write_jsonl(work / "figures.v1.jsonl", figures)
        write_json(
            work / "s5.summary.json",
            {
                "book_id": book_id,
                "source_sha256": source_sha256,
                "stage_fingerprint": stage_fingerprint,
                "pages": len(selected),
                "figures": len(figures),
                "captions_orphan": orphan_count,
                "figures_without_caption": without_caption,
                "dpi": dpi,
            },
        )
    doc.close()
    return {
        "book_id": book_id,
        "pages": len(selected),
        "figures": len(figures),
        "captions_orphan": orphan_count,
        "figures_without_caption": without_caption,
        "files": [f["file"] for f in figures],
    }
