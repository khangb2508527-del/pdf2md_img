"""Đặc trưng trang và phân loại (port logic từ scripts/kb_triage.py)."""
from __future__ import annotations

import collections
import re
from dataclasses import dataclass, field
from typing import Any, Iterable, Iterator

import pymupdf

pymupdf.TOOLS.mupdf_display_errors(False)

BODY_FONTS = (
    r"(NewBaskerville|Rotis|Kievit|MinionPro|UniversLT|GillSans|TimesLT|"
    r"Helvetica|Times|Arial|Calibri|Cambria|Garamond|Palatino|VNI|VnTime|\.Vn)"
)
LEGACY_VN = re.compile(r"^(VNI|VnTime|\.Vn)")
CAPTION = re.compile(r"^(Figure|Active Figure|Hình)\s+\d+[.\-]\d+", re.M)


def strip_subset(name: str) -> str:
    return re.sub(r"^[A-Z]{6}\+", "", name or "")


def spans_of(page: pymupdf.Page) -> Iterator[list[dict[str, Any]]]:
    data = page.get_text("dict", flags=pymupdf.TEXTFLAGS_TEXT)
    for block in data.get("blocks", []):
        for line in block.get("lines", []):
            yield line.get("spans", [])


@dataclass
class FontRoles:
    """Phân loại font thân bài theo tên hoặc theo tỷ trọng ký tự."""

    mode: str
    name_share: float
    char_counts: dict[str, int] = field(default_factory=dict)
    roles: dict[str, bool] | None = None

    def is_body(self, font_name: str) -> bool:
        name = strip_subset(font_name)
        if self.roles is not None:
            return bool(self.roles.get(name, False))
        return re.match(r"^" + BODY_FONTS, name) is not None

    @property
    def body_fonts(self) -> list[str]:
        if self.roles is not None:
            return [f for f, body in self.roles.items() if body]
        return [f for f in self.char_counts if re.match(r"^" + BODY_FONTS, f)]

    @property
    def symbol_fonts(self) -> list[str]:
        return [f for f in self.char_counts if not self.is_body(f)]

    @classmethod
    def from_doc(cls, doc: pymupdf.Document) -> "FontRoles":
        counts: collections.Counter[str] = collections.Counter()
        for page in doc:
            for spans in spans_of(page):
                for span in spans:
                    counts[strip_subset(span.get("font", ""))] += len(span.get("text", ""))
        total = sum(counts.values()) or 1
        name_share = sum(n for f, n in counts.items() if re.match(r"^" + BODY_FONTS, f)) / total
        if name_share >= 0.8:
            return cls(mode="name", name_share=name_share, char_counts=dict(counts), roles=None)
        roles = {f: (n / total >= 0.01) for f, n in counts.items()}
        return cls(mode="share", name_share=name_share, char_counts=dict(counts), roles=roles)


def classify(features: dict[str, Any], cfg: dict[str, Any] | None = None) -> str:
    cfg = cfg or {}
    chars = int(features.get("chars", 0))
    big = int(features.get("big", 0))
    draw = int(features.get("draw", 0))
    sym = int(features.get("sym", 0))
    legacy = int(features.get("legacy", 0))
    caps = int(features.get("caps", 0))

    blank_chars = int(cfg.get("blank_chars", 50))
    blank_draw = int(cfg.get("blank_draw", 20))
    image_only_chars = int(cfg.get("image_only_chars", 50))
    math_sym = int(cfg.get("math_sym_chars", 20))
    figure_draw = int(cfg.get("figure_draw", 50))
    legacy_chars = int(cfg.get("legacy_chars", 5))
    bg_full = int(features.get("bg_full", 0))

    if chars < blank_chars and big == 0 and draw < blank_draw:
        return "BLANK"
    if chars < image_only_chars and big > 0:
        return "IMAGE_ONLY"
    # C4/P2: trang có ảnh nền phủ gần kín trang (scan) + text layer thật + 0 nét vẽ + 0 caption
    # là trang văn bản, không phải FIGURE (KTCT 282 trang bị FIGURE giả; Hóa bg_full=0).
    if bg_full and chars >= 200 and draw == 0 and caps == 0:
        labels: list[str] = []
        if sym >= math_sym:
            labels.append("MATH")
        if legacy >= legacy_chars:
            labels.insert(0, "LEGACY_VN")
        return "+".join(labels) or "TEXT"
    labels = []
    if sym >= math_sym:
        labels.append("MATH")
    if caps or big or draw > figure_draw:
        labels.append("FIGURE")
    if legacy >= legacy_chars:
        labels.insert(0, "LEGACY_VN")
    return "+".join(labels) or "TEXT"


def is_cloud_page(page_class: str) -> bool:
    cls = page_class or ""
    return "IMAGE_ONLY" in cls or "SCAN" in cls


def is_math_page(page_class: str) -> bool:
    return "MATH" in (page_class or "")


def is_figure_page(page_class: str) -> bool:
    return "FIGURE" in (page_class or "")


def page_features(page: pymupdf.Page, roles: FontRoles, cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = cfg or {}
    skip_drawings = bool(cfg.get("skip_drawings", False))
    chars = sym = legacy = 0
    captions = 0
    text = ""
    for spans in spans_of(page):
        for span in spans:
            n = len(span.get("text", ""))
            chars += n
            font = span.get("font", "")
            if not roles.is_body(font):
                sym += n
            elif LEGACY_VN.match(strip_subset(font)):
                legacy += n
    try:
        text = page.get_text("text")
        captions = len(CAPTION.findall(text))
    except Exception:
        captions = 0
    try:
        imgs = page.get_image_info()
    except Exception:
        imgs = []
    big = 0
    bg_full = 0
    for im in imgs:
        if int(im.get("width", 0)) >= 100 and int(im.get("height", 0)) >= 100:
            big += 1
            bbox = im.get("bbox")
            try:
                area = float(bbox[2] - bbox[0]) * float(bbox[3] - bbox[1])
                page_area = float(page.rect.width) * float(page.rect.height) or 1.0
                if area / page_area >= 0.85:
                    bg_full += 1
            except Exception:
                pass
    draw = 0
    if not skip_drawings:
        try:
            draw = len(page.get_drawings())
        except Exception:
            draw = 0
    # C4(a): ứng viên số trang in ở đầu/chân trang (header/footer) trong 12% mép.
    printed_candidate = None
    try:
        height = float(page.rect.height) or 1.0
        for block in page.get_text("blocks"):
            if len(block) < 7 or block[6] != 0:
                continue
            lines_in = [x.strip() for x in str(block[4]).splitlines() if x.strip()]
            if not lines_in:
                continue
            near_edge = block[1] < 0.12 * height or block[3] > 0.88 * height
            if not near_edge:
                continue
            for token in (lines_in[0], lines_in[-1]):
                match_label = re.fullmatch(r"(?:tr\.?|page|p\.?)?\s*[-–—]?\s*(\d{1,4})\s*[-–—]?", token, re.I)
                if match_label:
                    printed_candidate = int(match_label.group(1))
                    break
            if printed_candidate is not None:
                break
    except Exception:
        printed_candidate = None
    # C4(b): trang viết tay = nét vector (nhiều lệnh vẽ, ít chữ, KHÔNG có ảnh raster).
    # Đo trên F: 18/18 trang viết tay draw 72–297, chars 36–304, imgs=0, draw/chars >= 0.5;
    # trang in scan imgs=1, draw=0; trang trống/bìa draw<=55, chars<=7;
    # trang công thức vector Hóa tr.61: draw=1257 nhưng chars=2352 (draw/chars=0.53, chars>600) → loại.
    source_kind = (
        "handwritten_note"
        if (not imgs and 60 <= draw <= 800 and 20 <= chars <= 600 and draw >= 0.5 * chars)
        else None
    )
    row = {
        "page": page.number + 1,
        "chars": chars,
        "sym": sym,
        "legacy": legacy,
        "imgs": len(imgs),
        "big": big,
        "bg_full": bg_full,
        "tiny": len(imgs) - big,
        "draw": draw,
        "caps": captions,
        "printed_candidate": printed_candidate,
        "source_kind": source_kind,
    }
    row["class"] = classify(row, cfg)
    return row


def resolve_printed_pages(rows: list[dict[str, Any]], total_pages: int | None = None) -> dict[str, Any]:
    """C4(a): gán ``printed_page`` theo nhãn trang PDF hoặc bầu đa số offset header/footer.

    Trả metadata + ghi ``printed_page`` vào từng row. Không đoán bừa: nếu không đủ
    căn cứ (nhãn số hợp lệ hoặc offset đa số >= 3 trang / >= 30% trang có ứng viên)
    thì ``printed_page`` = None và method = "none".
    """
    from collections import Counter

    numeric_labels: list[tuple[dict[str, Any], int]] = []
    for row in rows:
        label = str(row.get("page_label") or "").strip()
        if re.fullmatch(r"\d{1,5}", label):
            numeric_labels.append((row, int(label)))
    if rows and len(numeric_labels) >= max(3, int(0.5 * len(rows))):
        for row in rows:
            row["printed_page"] = None
        for row, value in numeric_labels:
            row["printed_page"] = value
        return {
            "method": "pdf_labels",
            "offset": None,
            "coverage": len(numeric_labels),
            "page_count": total_pages or len(rows),
        }
    votes: Counter[int] = Counter()
    candidates = 0
    for row in rows:
        value = row.get("printed_candidate")
        if value is None:
            continue
        candidates += 1
        votes[int(value) - int(row["page"])] += 1
    offset = None
    method = "none"
    if votes:
        best, count = votes.most_common(1)[0]
        if count >= 3 and count >= 0.3 * max(1, candidates):
            offset = int(best)
            method = "offset_vote"
    for row in rows:
        row["printed_page"] = (int(row["page"]) + offset) if offset is not None else None
    return {
        "method": method,
        "offset": offset,
        "coverage": candidates,
        "page_count": total_pages or len(rows),
    }


def summarize_classes(rows: Iterable[dict[str, Any]]) -> dict[str, int]:
    return dict(collections.Counter(r.get("class", "UNKNOWN") for r in rows))
