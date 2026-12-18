"""Đặc trưng trang và phân loại (port logic từ scripts/kb_triage.py)."""
from __future__ import annotations

import collections
import re
from dataclasses import dataclass, field
from typing import Any, Iterable, Iterator

import pymupdf

from .legacy_vn import legacy_evidence_count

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
    nonspace_chars = int(features.get("nonspace_chars", chars))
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

    # A page with any non-whitespace text must never be silently discarded as blank.
    # This intentionally prefers a conservative TEXT classification over false BLANK.
    if nonspace_chars == 0 and chars < blank_chars and big == 0 and draw < blank_draw:
        return "BLANK"
    if chars < image_only_chars and big > 0:
        return "IMAGE_ONLY"
    labels: list[str] = []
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
    nonspace_chars = 0
    for spans in spans_of(page):
        for span in spans:
            n = len(span.get("text", ""))
            chars += n
            font = span.get("font", "")
            if LEGACY_VN.match(strip_subset(font)):
                legacy += legacy_evidence_count(span.get("text", ""))
            elif not roles.is_body(font):
                sym += n
    try:
        text = page.get_text("text")
        nonspace_chars = len(re.sub(r"\s+", "", text))
        captions = len(CAPTION.findall(text))
    except Exception:
        # If text extraction itself fails, do not classify based on missing evidence.
        nonspace_chars = chars
        captions = 0
    try:
        imgs = page.get_image_info()
    except Exception:
        imgs = []
    big = sum(1 for im in imgs if int(im.get("width", 0)) >= 100 and int(im.get("height", 0)) >= 100)
    draw = 0
    if not skip_drawings:
        try:
            draw = len(page.get_drawings())
        except Exception:
            draw = 0
    row = {
        "page": page.number + 1,
        "chars": chars,
        "nonspace_chars": nonspace_chars,
        "sym": sym,
        "legacy": legacy,
        "imgs": len(imgs),
        "big": big,
        "tiny": len(imgs) - big,
        "draw": draw,
        "caps": captions,
    }
    row["class"] = classify(row, cfg)
    return row


def summarize_classes(rows: Iterable[dict[str, Any]]) -> dict[str, int]:
    return dict(collections.Counter(r.get("class", "UNKNOWN") for r in rows))
