"""Suy luận mục lục chương khi PDF không có bookmark (vd. PDF ghép/cắt bằng pypdf).

Chỉ dùng tín hiệu có thể kiểm chứng từ text layer, không đoán:
- header chạy: ``[số trang] Chapter N Tiêu đề`` (hoặc ``Chương N``) ở vùng đầu trang;
- trang mở chương: khối ``c h a p t e r`` (chữ giãn) kèm số N.
Chỉ trả kết quả khi các chương tăng dần theo trang và có tối thiểu 2 chương; nếu
không, trả ``[]`` để S1 giữ cờ ``no_outline`` như cũ.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any

HEADER_ZONE = 0.15
HEADER_RE = re.compile(
    r"^(?:\d{1,4}\s+)?(?:Chapter|Chương)\s+(\d{1,3})\s+(\S.{2,100})$",
    re.IGNORECASE,
)
OPENER_RE = re.compile(r"^c\s*h\s*a\s*p\s*t\s*e\s*r$|^c\s*h\s*ư\s*ơ\s*n\s*g$", re.IGNORECASE)
NUMBER_RE = re.compile(r"^(\d{1,3})(?:\s+\S.*)?$")  # "1" hoặc "1 Physics and Measurement"
MIN_HEADER_PAGES = 2


def _top_blocks(page: Any) -> list[tuple[float, float, str]]:
    import pymupdf

    rect = page.rect
    clip = pymupdf.Rect(rect.x0, rect.y0, rect.x1, rect.y0 + rect.height * HEADER_ZONE)
    out = []
    for block in page.get_text("blocks", clip=clip):
        text = " ".join(str(block[4]).split())
        if text:
            out.append((float(block[1]), float(block[0]), text))
    out.sort()
    return out


TRAILING_PAGE_RE = re.compile(r"\s+\d{1,4}$")


def _pick_title(variants: Counter[str]) -> str:
    """Tiêu đề phổ biến nhất; số trang cuối dòng chỉ bị bỏ khi nó đổi giữa các trang."""
    if len(variants) > 1:
        stripped = {TRAILING_PAGE_RE.sub("", t) for t in variants}
        if len(stripped) == 1:
            return stripped.pop()
    return variants.most_common(1)[0][0]


def infer_chapter_outline(doc: Any, *, page_limit: int | None = None) -> list[dict[str, Any]]:
    total = len(doc) if page_limit is None else min(len(doc), page_limit)
    header_pages: dict[int, list[int]] = defaultdict(list)
    titles: dict[int, Counter[str]] = defaultdict(Counter)
    openers: dict[int, list[int]] = defaultdict(list)
    for index in range(total):
        blocks = _top_blocks(doc[index])
        texts = [t for _, _, t in blocks]
        for text in texts:
            match = HEADER_RE.match(text)
            if match:
                number = int(match.group(1))
                header_pages[number].append(index + 1)
                titles[number][match.group(2).strip()] += 1
        for pos, text in enumerate(texts[:-1]):
            number_match = NUMBER_RE.match(texts[pos + 1]) if OPENER_RE.match(text) else None
            if number_match:
                openers[int(number_match.group(1))].append(index + 1)

    numbers = sorted(n for n, pages in header_pages.items() if len(pages) >= MIN_HEADER_PAGES)
    if len(numbers) < 2:
        return []

    starts: dict[int, int] = {}
    for number in numbers:
        first_header = min(header_pages[number])
        candidates = [p for p in openers.get(number, []) if p <= first_header]
        starts[number] = max(candidates) if candidates else first_header
    # Các chương phải tăng dần theo trang; mâu thuẫn => không suy luận.
    pages = [starts[n] for n in numbers]
    if pages != sorted(pages) or len(set(pages)) != len(pages):
        return []

    items = []
    for number in numbers:
        title = _pick_title(titles[number])
        items.append({"level": 2, "title": f"Chapter {number}: {title}", "page": starts[number], "synthetic": True})
    return items
