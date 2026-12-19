"""S3: trích văn bản + toán local, 0 request.

- Gỡ header/footer theo vị trí và tần suất.
- Giữ thứ tự khối theo bbox của PDF.
- Sửa ký hiệu bằng font map; ký tự chưa xác nhận để ``⟦font:char⟧``.
- Chỉ số trên/dưới từ cỡ chữ + độ lệch baseline.
- Nối dòng bị gạch nối; giữ đoạn.
- Inline math ``$...$``, display math ``$$...$$``; cờ phân số khi hình học chưa rõ.

Không gọi API. Ký tự lạ không bị đoán.
"""
from __future__ import annotations

import collections
import re
from dataclasses import dataclass, field
from typing import Any, Iterable

import pymupdf

from .classify import FontRoles, strip_subset
from .fontmap import FontMapper, is_control_char
from .legacy_vn import decode_legacy
from .symbol_tables import fold_math_alnum, has_pua

DEFAULT_GAP_RATIO = 0.18

NUMBER_ONLY = re.compile(r"^[\s\d\u2003\u2002\u2009.\-–]+$")
HEADER_TEXT = re.compile(r"^(Chapter|Chương|Part|Phần)\s+[\dIVXLC]+", re.IGNORECASE)
PAGE_NUMBER = re.compile(r"^(\d{1,4})\s*$")
EQ_NUMBER = re.compile(r"^\((\d+\.\d+)\)$")
TRAILING_TOKEN = re.compile(r"([^\W_]+)$")  # chữ/số Unicode (λ, ρ, Δ...), không chỉ ASCII


@dataclass
class Span:
    text: str
    font: str
    size: float
    origin: tuple[float, float]
    bbox: tuple[float, float, float, float]
    chars: list[dict[str, Any]] = field(default_factory=list)
    reordered: bool = False


@dataclass
class Line:
    spans: list[Span]
    bbox: tuple[float, float, float, float]
    block: int
    index: int

    @property
    def text(self) -> str:
        return "".join(s.text for s in self.spans)

    @property
    def y0(self) -> float:
        return self.bbox[1]

    @property
    def x0(self) -> float:
        return self.bbox[0]


@dataclass
class Block:
    page: int
    index: int
    bbox: tuple[float, float, float, float]
    kind: str
    markdown: str
    plain: str
    flags: list[str] = field(default_factory=list)
    confidence: float = 0.9
    math_lines: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "page": self.page,
            "block": self.index,
            "bbox": [round(v, 2) for v in self.bbox],
            "kind": self.kind,
            "markdown": self.markdown,
            "plain": self.plain,
            "flags": self.flags,
            "confidence": round(self.confidence, 3),
            "math_lines": self.math_lines,
        }


def _norm_line(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\d+", "#", text)
    return text.lower()


def chars_to_text(
    chars: list[dict[str, Any]], size: float, *, gap_ratio: float = DEFAULT_GAP_RATIO
) -> tuple[str, bool]:
    """Dựng text từ char rawdict: sắp theo x nếu thứ tự lưu sai, chèn khoảng trắng theo hình học.

    Trả (text, reordered). Không chèn khoảng trắng cạnh ký tự trắng hoặc khi
    khoảng cách chưa vượt ``gap_ratio`` lần cỡ chữ.
    """
    if not chars:
        return "", False
    xs = [float((c.get("origin") or (0.0, 0.0))[0]) for c in chars]
    reordered = any(xs[i] > xs[i + 1] + 0.01 for i in range(len(xs) - 1))
    if reordered:
        chars = sorted(chars, key=lambda c: float((c.get("origin") or (0.0, 0.0))[0]))
    out: list[str] = []
    prev: dict[str, Any] | None = None
    for char in chars:
        value = str(char.get("c", ""))
        if prev is not None:
            prev_ch = str(prev.get("c", ""))
            gap = float(char["bbox"][0]) - float(prev["bbox"][2])
            if (
                value
                and prev_ch
                and not value.isspace()
                and not prev_ch.isspace()
                and gap > gap_ratio * max(1.0, size)
            ):
                out.append(" ")
        out.append(value)
        prev = char
    return "".join(out), reordered


def _page_lines(page: pymupdf.Page, *, gap_ratio: float = DEFAULT_GAP_RATIO) -> list[Line]:
    # rawdict giữ tọa độ từng ký tự; dict chỉ giữ thứ tự lưu (có thể sai).
    data = page.get_text("rawdict", flags=pymupdf.TEXTFLAGS_TEXT)
    lines: list[Line] = []
    for bi, block in enumerate(data.get("blocks", [])):
        if block.get("type") != 0:
            continue
        for li, raw in enumerate(block.get("lines", [])):
            spans: list[Span] = []
            for s in raw.get("spans", []):
                chars = list(s.get("chars") or [])
                text, reordered = chars_to_text(chars, float(s.get("size", 0.0)), gap_ratio=gap_ratio)
                if not chars:
                    text = str(s.get("text", ""))
                spans.append(
                    Span(
                        text=text,
                        font=str(s.get("font", "")),
                        size=float(s.get("size", 0.0)),
                        origin=tuple(s.get("origin", (0.0, 0.0))),  # type: ignore[arg-type]
                        bbox=tuple(s.get("bbox", (0.0, 0.0, 0.0, 0.0))),  # type: ignore[arg-type]
                        chars=chars,
                        reordered=reordered,
                    )
                )
            if not any(s.text for s in spans):
                continue
            lines.append(Line(spans=spans, bbox=tuple(raw.get("bbox", (0, 0, 0, 0))), block=bi, index=li))  # type: ignore[arg-type]
    return lines


def detect_repeated_lines(doc: pymupdf.Document, cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Tìm dòng lặp ở lề trên/dưới trên một mẫu trang."""
    cfg = cfg or {}
    sample = int(cfg.get("repeat_sample", 40))
    total = doc.page_count
    if total <= sample:
        indices = list(range(total))
    else:
        step = max(1, total // sample)
        indices = list(range(0, total, step))[:sample]
    margin_top = float(cfg.get("header_margin_pt", 60))
    margin_bottom = float(cfg.get("footer_margin_pt", 50))
    seen: dict[str, set[int]] = collections.defaultdict(set)
    for idx in indices:
        page = doc[idx]
        height = float(page.rect.height)
        for line in _page_lines(page):
            if line.y0 <= margin_top or line.bbox[3] >= height - margin_bottom:
                seen[_norm_line(line.text)].add(idx)
    threshold = int(cfg.get("repeat_min_pages", 3))
    threshold = max(threshold, int(len(indices) * float(cfg.get("repeat_min_share", 0.25))))
    repeated = {text for text, pages in seen.items() if len(pages) >= threshold and text}
    return {
        "sampled_pages": len(indices),
        "threshold": threshold,
        "repeated": sorted(repeated),
        "count": len(repeated),
    }


def _in_margin(line: Line, page_height: float, cfg: dict[str, Any]) -> bool:
    return (
        line.y0 <= float(cfg.get("header_margin_pt", 60))
        or line.bbox[3] >= page_height - float(cfg.get("footer_margin_pt", 50))
    )


def _is_removable_header(line: Line, page_height: float, repeated: set[str], cfg: dict[str, Any]) -> bool:
    if not _in_margin(line, page_height, cfg):
        return False
    text = line.text.strip()
    if not text:
        return True
    if PAGE_NUMBER.match(text) or NUMBER_ONLY.match(text):
        return True
    if HEADER_TEXT.match(text):
        return True
    return _norm_line(text) in repeated


def _roles_share(spans: list[Span], roles: FontRoles) -> tuple[int, int]:
    body = symbol = 0
    for span in spans:
        n = len(span.text)
        if roles.is_body(span.font):
            body += n
        else:
            symbol += n
    return body, symbol


def _level(span: Span, base_size: float, base_y: float) -> str:
    if base_size <= 0:
        return "base"
    if span.size < 0.8 * base_size:
        dy = span.origin[1] - base_y
        if dy < -0.20 * base_size:
            return "sup"
        if dy > 0.15 * base_size:
            return "sub"
        # Chữ nhỏ cùng baseline (chỉ số dưới dính baseline) vẫn là sub nếu thấp hơn nhẹ.
        if dy > 0.05 * base_size:
            return "sub"
    return "base"


def _render_token(text: str, level: str) -> str:
    if level == "base":
        return text
    wrapped = text.strip()
    if not wrapped:
        return text
    return f"^{{{wrapped}}}" if level == "sup" else f"_{{{wrapped}}}"


def _looks_plain_text(text: str) -> bool:
    """Font bị đổi tên nhưng text layer đã là Unicode: giữ nguyên, không đoán glyph."""
    stripped = (text or "").strip()
    if not stripped:
        return False
    letters = [c for c in stripped if c.isalpha()]
    # Số + đơn vị (12.4 s, 25 °C, 3 mol) là văn bản, không phải ký hiệu font.
    if re.fullmatch(r"\d+(?:[.,]\d+)?\s*[A-Za-z%°µμ]{1,8}", stripped):
        return True
    if len(letters) < 3:
        return False
    if any(ord(c) > 127 for c in letters) or any(c.islower() for c in letters):
        return True
    return " " in stripped and len(letters) >= 4


def _looks_math(text: str, body: int, symbol: int, math_chars: int) -> bool:
    if symbol and symbol / max(1, body + symbol) >= 0.15:
        return True
    if math_chars >= 2:
        return True
    return bool(re.search(r"[=<>±×÷≈∑∫√∞^_]", text))


def _segments(
    line: Line, roles: FontRoles, mapper: FontMapper, *, gap_ratio: float = DEFAULT_GAP_RATIO
) -> list[dict[str, Any]]:
    sizes: collections.Counter[float] = collections.Counter()
    for span in line.spans:
        sizes[round(span.size, 1)] += len(span.text)
    base_size = sizes.most_common(1)[0][0] if sizes else 0.0
    base_y = next((s.origin[1] for s in line.spans if abs(s.size - base_size) < 0.3), line.spans[0].origin[1] if line.spans else 0.0)
    out: list[dict[str, Any]] = []
    prev_span: Span | None = None
    prev_level = "base"
    for span in line.spans:
        level = _level(span, base_size, base_y)
        # Gap hình học giữa hai span liền nhau trên cùng dòng (không chèn cho chỉ số trên/dưới).
        prepend = ""
        if (
            prev_span is not None
            and prev_level == level
            and span.text
            and prev_span.text
            and not span.text[0].isspace()
            and not prev_span.text[-1].isspace()
            and span.bbox[0] - prev_span.bbox[2] > gap_ratio * max(1.0, base_size)
            and abs(span.size - prev_span.size) <= 0.2 * max(span.size, prev_span.size, 1.0)
        ):
            prepend = " "
        # Đưa chữ toán Unicode về chữ thường ở mức span, trước khi qua FontMapper.
        span_text = fold_math_alnum(span.text)
        legacy = decode_legacy(span.font, span_text)
        if legacy is not None:
            text, _kind = legacy
            out.append({"text": prepend + text, "level": "base", "math": False, "math_chars": 0, "size": span.size})
            prev_span, prev_level = span, "base"
            continue
        # Word in ra PDF hay đổi tên font; nếu text layer đã là chữ Unicode bình thường
        # thì không được bọc ⟦font:char⟧ (chỉ bọc glyph ký hiệu thật sự chưa rõ).
        if level == "base" and not roles.is_body(span.font) and _looks_plain_text(span_text):
            out.append({"text": prepend + span_text, "level": "base", "math": False, "math_chars": 0, "size": span.size})
            prev_span, prev_level = span, "base"
            continue
        mapped_parts: list[str] = []
        math_chars = 0
        in_math = (not roles.is_body(span.font)) or level != "base"
        for ch in span_text:
            rep = mapper.map_char(span.font, ch, math=in_math)
            mapped_parts.append(rep)
            if rep != ch or level != "base" or not roles.is_body(span.font):
                math_chars += 1 if not ch.isspace() else 0
        text = prepend + "".join(mapped_parts)
        is_math = bool(text.strip()) and (
            (not roles.is_body(span.font))
            or level != "base"
            or any(rep != ch for rep, ch in zip(mapped_parts, span_text))
        )
        out.append({"text": text, "level": level, "math": is_math, "math_chars": math_chars, "size": span.size})
        prev_span, prev_level = span, level
    return out


def _merge_segments(segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    for seg in segments:
        if not seg["text"]:
            continue
        if merged and merged[-1]["math"] == seg["math"] and merged[-1]["level"] == seg["level"]:
            merged[-1]["text"] += seg["text"]
            merged[-1]["math_chars"] += seg["math_chars"]
        else:
            merged.append(dict(seg))
    return merged


def _runs(segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Gom token thành run; chỉ số trên/dưới dính vào token đứng ngay trước.

    ``P`` + ``bot`` (sub) → run ``P_{bot}``; ``cm`` + ``2`` (sup) → ``cm^{2}``.
    Không đẩy token cơ sở vào trong chỉ số.
    """
    runs: list[dict[str, Any]] = []
    for seg in segments:
        text = seg["text"]
        if not text:
            continue
        if seg["level"] != "base":
            script = _render_token(text, seg["level"])
            if runs and runs[-1]["math"]:
                runs[-1]["text"] += script
                continue
            if runs and not runs[-1]["math"]:
                match = TRAILING_TOKEN.search(runs[-1]["text"])
                if match:
                    base = match.group(1)
                    runs[-1]["text"] = runs[-1]["text"][: match.start()]
                    runs.append({"text": base + script, "math": True})
                    continue
            # script đã chứa sẵn text (vd. "_{C}"); không nối text lần nữa.
            runs.append({"text": script, "math": True})
            continue
        runs.append({"text": text, "math": seg["math"]})
    return runs


PROSE_WORDS_NOT_DISPLAY = 3
_WORD_RE = re.compile(r"[^\W\d_]{3,}")
# Từ thật có nguyên âm; tích biến như "mgd", "kx" không phải từ.
_VOWEL_RE = re.compile(r"[aeiouyàáâãèéêìíòóôõùúýăđĩũơưạ-ỹ]", re.IGNORECASE)
# Tên hàm/đơn vị ba chữ cái hay gặp trong công thức, không tính là "từ" văn xuôi.
_MATH_WORDS = frozenset(
    "sin cos tan cot sec csc sinh cosh tanh log ln exp lim max min det arg mod rad mol "
    "cos sin lux atm cal".split()
)


def _prose_word_count(runs: list[dict[str, Any]]) -> int:
    """Số từ chữ (>=3 ký tự Unicode) nằm ngoài các run công thức."""
    words = 0
    for run in runs:
        if run["math"]:
            continue
        words += sum(1 for w in _WORD_RE.findall(run["text"]) if w.lower() not in _MATH_WORDS and _VOWEL_RE.search(w))
    return words


def render_line(
    line: Line, roles: FontRoles, mapper: FontMapper, *, gap_ratio: float = DEFAULT_GAP_RATIO
) -> dict[str, Any]:
    segments = _merge_segments(_segments(line, roles, mapper, gap_ratio=gap_ratio))
    runs = _runs(segments)
    legacy_spans = [s for s in line.spans if decode_legacy(s.font, s.text) is not None]
    body = symbol = 0
    for span in line.spans:
        n = len(span.text)
        # VNI/TCVN3 sau giải mã và font đổi tên nhưng text Unicode đều là chữ thường.
        if span in legacy_spans or _looks_plain_text(span.text):
            body += n
        elif roles.is_body(span.font):
            body += n
        else:
            symbol += n
    math_chars = sum(s["math_chars"] for s in segments)
    text_all = "".join(s["text"] for s in segments)
    is_math = bool(text_all.strip()) and _looks_math(text_all, body, symbol, math_chars)
    display = is_math and len(text_all.strip()) > 0 and (
        math_chars >= max(4, (len(text_all) - text_all.count(" ")) * 0.3)
        or (line.bbox[2] - line.bbox[0]) < 320 and not re.search(r"[a-z]{4,}\s+[a-z]{4,}\s+[a-z]{4,}", text_all)
    )
    # Câu văn có vài ký hiệu nội tuyến (đơn vị, mũ, chỉ số) vẫn là văn xuôi, kể cả khi dòng
    # hẹp (cột báo, slide) hoặc là tiếng Việt có dấu (regex ASCII ở trên không bắt được).
    if display and _prose_word_count(runs) >= PROSE_WORDS_NOT_DISPLAY:
        display = False
    if display:
        markdown = "$$" + "".join(r["text"] for r in runs).strip() + "$$"
    else:
        parts: list[str] = []
        for run in runs:
            if run["math"]:
                core = run["text"].strip()
                if core:
                    parts.append(f"${core}$")
                else:
                    parts.append(run["text"])
            else:
                parts.append(run["text"])
        markdown = "".join(parts)
    return {
        "plain": text_all.strip(),
        "markdown": re.sub(r"[ \t]+", " ", markdown).strip(),
        "is_math": is_math,
        "display": display,
        "math_chars": math_chars,
        "legacy": any(decode_legacy(s.font, s.text) is not None for s in line.spans),
    }


BULLET_RE = re.compile(r"^\s*[•▪◦‣●\uf0b7]\s*")


def _join_prose_lines(lines: list[Line], rendered: list[dict[str, Any]], roles: FontRoles) -> str:
    """Nối dòng thành đoạn; mỗi dòng mở bằng bullet thành một mục danh sách Markdown."""
    starts = [i for i, line in enumerate(lines) if BULLET_RE.match(line.text)]
    if not starts:
        return _join_run(lines, rendered)
    cuts = sorted({0, *starts, len(lines)})
    head, items = "", []
    for a, b in zip(cuts, cuts[1:]):
        text = _join_run(lines[a:b], rendered[a:b])
        if a in starts:
            items.append("- " + BULLET_RE.sub("", text))
        else:
            head = text
    return "\n\n".join(p for p in (head, "\n".join(items)) if p)


def _join_run(lines: list[Line], rendered: list[dict[str, Any]]) -> str:
    out = ""
    for idx, (line, data) in enumerate(zip(lines, rendered)):
        text = data["markdown"]
        if idx == 0:
            out = text
            continue
        prev_raw = lines[idx - 1].text.rstrip()
        if prev_raw.endswith("-") and re.match(r"^[a-zà-ỹ]", line.text.lstrip()):
            out = out.rstrip()[:-1] + text.lstrip()
        elif out.endswith("-") and re.match(r"^[a-zà-ỹ]", text.lstrip()):
            out = out[:-1] + text.lstrip()
        else:
            out += " " + text
    return re.sub(r"\s+", " ", out).strip()


def fraction_candidates(page: pymupdf.Page) -> int:
    """Đếm đường kẻ ngang ngắn có chữ ở cả hai phía, dấu hiệu phân số cần duyệt."""
    bars = 0
    try:
        drawings = page.get_drawings()
    except Exception:
        return 0
    text_rects = [pymupdf.Rect(l.bbox) for l in _page_lines(page)]
    for path in drawings:
        for item in path.get("items", []):
            if item[0] != "l":
                continue
            p1, p2 = item[1], item[2]
            if abs(p1.y - p2.y) > 1.0:
                continue
            width = abs(p2.x - p1.x)
            if width < 4 or width > 260:
                continue
            y = p1.y
            x0, x1 = min(p1.x, p2.x), max(p1.x, p2.x)
            above = any(r.y1 <= y + 1 and r.y1 >= y - 18 and r.x1 > x0 and r.x0 < x1 for r in text_rects)
            below = any(r.y0 >= y - 1 and r.y0 <= y + 18 and r.x1 > x0 and r.x0 < x1 for r in text_rects)
            if above and below:
                bars += 1
    return bars


def _tables(page: pymupdf.Page, lines: list[Line], mapper: FontMapper) -> list[tuple[Any, str, list[Line]]]:
    """Bảng có đường kẻ → Markdown. Bỏ qua bảng cần giải mã font để không mất bước map."""
    try:
        if not page.get_drawings():
            return []
        found = page.find_tables().tables
    except Exception:
        return []
    out = []
    for table in found:
        if table.row_count < 2 or table.col_count < 2:
            continue
        rect = pymupdf.Rect(table.bbox)
        inside = [
            ln for ln in lines
            if rect.contains(pymupdf.Point((ln.bbox[0] + ln.bbox[2]) / 2, (ln.bbox[1] + ln.bbox[3]) / 2))
        ]
        if not inside or any(
            decode_legacy(s.font, s.text) is not None or has_pua(s.text) or any(map(is_control_char, s.text))
            for ln in inside for s in ln.spans
        ):
            continue
        rows = [
            [re.sub(r"\s+", " ", cell or "").strip().replace("|", "\\|") for cell in row]
            for row in table.extract()
        ]
        keep = [c for c in range(len(rows[0])) if any(row[c] for row in rows)]
        if len(keep) < 2:
            continue
        rows = [[row[c] for c in keep] for row in rows]
        md = ["| " + " | ".join(rows[0]) + " |", "|" + " --- |" * len(rows[0])]
        md += ["| " + " | ".join(row) + " |" for row in rows[1:]]
        out.append((table.bbox, "\n".join(md), inside))
    return out


ROW_TOLERANCE_PT = 2.0


def _baseline(line: Line) -> float:
    """Đường cơ sở của span dài nhất; bbox bị kéo cao bởi dấu căn/tích phân không dùng được."""
    spans = [s for s in line.spans if s.text.strip()] or list(line.spans)
    main = max(spans, key=lambda s: len(s.text.strip()))
    return float(main.origin[1])


def _reading_order(lines: list[Line]) -> list[Line]:
    """Sắp dòng theo hàng (baseline) từ trên xuống, trong cùng hàng từ trái sang phải.

    Dòng có ký hiệu cao (căn, tích phân) có ``y0`` rất nhỏ nên sort theo ``y0`` làm nó
    nhảy lên trước các dòng đứng trên nó; baseline không bị ảnh hưởng.
    """
    ordered = sorted(lines, key=lambda l: (_baseline(l), l.x0))
    rows: list[list[Line]] = []
    for line in ordered:
        base = _baseline(line)
        if rows and abs(base - _baseline(rows[-1][0])) <= ROW_TOLERANCE_PT:
            rows[-1].append(line)
        else:
            rows.append([line])
    return [l for row in rows for l in sorted(row, key=lambda l: l.x0)]


def extract_page(
    page: pymupdf.Page,
    roles: FontRoles,
    mapper: FontMapper,
    *,
    repeated: set[str] | None = None,
    cfg: dict[str, Any] | None = None,
) -> list[Block]:
    cfg = cfg or {}
    repeated = repeated or set()
    height = float(page.rect.height)
    gap_ratio = float(cfg.get("gap_ratio", DEFAULT_GAP_RATIO))
    lines = _page_lines(page, gap_ratio=gap_ratio)
    kept = [ln for ln in lines if not _is_removable_header(ln, height, repeated, cfg)]

    blocks: list[Block] = []
    grouped: dict[int, list[Line]] = collections.OrderedDict()
    tables = _tables(page, kept, mapper)
    in_table = {id(ln): n for n, (_, _, inside) in enumerate(tables) for ln in inside}
    for line in kept:
        # Mỗi bảng chiếm một nhóm, giữ đúng vị trí của dòng đầu tiên trong bảng.
        key = ("table", in_table[id(line)]) if id(line) in in_table else line.block
        grouped.setdefault(key, []).append(line)

    for index, (key, group) in enumerate(grouped.items()):
        if isinstance(key, tuple):
            bbox, markdown, _ = tables[key[1]]
            blocks.append(
                Block(
                    page=page.number + 1, index=index, bbox=tuple(bbox), kind="table", markdown=markdown,
                    plain=" ".join(ln.text.strip() for ln in group), flags=["table"], confidence=0.85, math_lines=0,
                )
            )
            continue
        group = _reading_order(group)
        rendered = [render_line(line, roles, mapper, gap_ratio=gap_ratio) for line in group]
        flags: list[str] = []
        bbox = (
            min(l.bbox[0] for l in group),
            min(l.bbox[1] for l in group),
            max(l.bbox[2] for l in group),
            max(l.bbox[3] for l in group),
        )
        math_lines = sum(1 for r in rendered if r["is_math"])
        if math_lines and math_lines < len(group):
            kind = "text_math"
        elif math_lines:
            kind = "math"
        else:
            kind = "text"

        # Giữ đúng thứ tự dòng trong block: các dòng văn xuôi liên tiếp được nối thành một
        # đoạn, mỗi dòng công thức hiển thị là một đoạn riêng, đúng vị trí ban đầu.
        pieces: list[str] = []
        run_lines: list[Line] = []
        run_rendered: list[dict[str, Any]] = []

        def _flush_prose() -> None:
            if run_lines:
                text = _join_prose_lines(run_lines, run_rendered, roles)
                if text:
                    pieces.append(text)
                run_lines.clear()
                run_rendered.clear()

        for line, data in zip(group, rendered):
            if data["display"]:
                _flush_prose()
                if data["markdown"]:
                    pieces.append(data["markdown"])
            else:
                run_lines.append(line)
                run_rendered.append(data)
        _flush_prose()
        markdown = "\n\n".join(p for p in pieces if p)
        if not markdown:
            continue
        if math_lines:
            flags.append("has_math")
        if any(r.get("legacy") for r in rendered):
            flags.append("legacy_vn_decoded")
        if any("⟦" in r["markdown"] for r in rendered):
            flags.append("unmapped_glyph")
        if any(span.reordered for line in group for span in line.spans):
            flags.append("reordered_chars")
        if any(has_pua(r["markdown"]) for r in rendered):
            flags.append("pua_char")
        if any(re.search(r"⟦[^⟧]+:F[0-9A-F]{3}⟧", r["markdown"]) for r in rendered):
            flags.append("pua_unmapped")
        confidence = 0.9
        if "unmapped_glyph" in flags:
            confidence = 0.55
        elif kind == "text_math":
            confidence = 0.75
        blocks.append(
            Block(
                page=page.number + 1,
                index=index,
                bbox=bbox,
                kind=kind,
                markdown=markdown,
                plain=" ".join(r["plain"] for r in rendered).strip(),
                flags=flags,
                confidence=confidence,
                math_lines=math_lines,
            )
        )
    return blocks


def extract_document(
    pdf: str,
    *,
    page_numbers: Iterable[int] | None = None,
    fontmap: dict[str, dict[str, str]] | None = None,
    cfg: dict[str, Any] | None = None,
    progress: bool = False,
) -> dict[str, Any]:
    cfg = cfg or {}
    doc = pymupdf.open(pdf)
    roles = FontRoles.from_doc(doc)
    mapper = FontMapper(fontmap or {}, body_is=roles.is_body)
    repeated_info = detect_repeated_lines(doc, cfg)
    repeated = set(repeated_info["repeated"])
    page_count = doc.page_count
    selected = sorted(set(page_numbers)) if page_numbers else list(range(1, page_count + 1))
    all_blocks: list[Block] = []
    page_flags: dict[int, list[str]] = {}
    for pn in selected:
        if pn < 1 or pn > page_count:
            continue
        page = doc[pn - 1]
        blocks = extract_page(page, roles, mapper, repeated=repeated, cfg=cfg)
        all_blocks.extend(blocks)
        flags = []
        frac = fraction_candidates(page)
        if frac:
            flags.append(f"fraction_candidates:{frac}")
        unmapped = sum(1 for b in blocks if "unmapped_glyph" in b.flags)
        if unmapped:
            flags.append(f"unmapped_blocks:{unmapped}")
        if flags:
            page_flags[pn] = flags
        if progress:
            print(f"  trang {pn}: {len(blocks)} khối")
    doc.close()
    return {
        "schema_version": "blocks.v1",
        "book_id": "",
        "pdf": str(pdf),
        "page_count": page_count,
        "selected_pages": selected,
        "roles": {
            "mode": roles.mode,
            "name_share": round(roles.name_share, 4),
            "body_fonts": sorted(roles.body_fonts),
            "symbol_fonts": sorted(roles.symbol_fonts),
        },
        "headers_footers": repeated_info,
        "blocks": [b.as_dict() for b in all_blocks],
        "page_flags": {str(k): v for k, v in page_flags.items()},
        "fontmap": mapper.summary(),
    }
