"""PDF tổng hợp cho bộ golden: sinh bằng code, không cần file bản quyền, kết quả lặp lại được.

Mỗi generator nhận đường dẫn đích và ghi một PDF nhỏ. Tên generator được tham chiếu từ
``tests/golden/cases/*.json`` (``source.generator``).
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

import pymupdf

PAGE = pymupdf.paper_rect("a4")
BODY = 11


def _doc() -> pymupdf.Document:
    return pymupdf.open()


def _text(page: pymupdf.Page, x: float, y: float, text: str, size: float = BODY) -> None:
    page.insert_text((x, y), text, fontsize=size, fontname="helv")


def _paragraph(page: pymupdf.Page, x: float, y: float, lines: list[str], size: float = BODY) -> float:
    for line in lines:
        _text(page, x, y, line, size)
        y += size * 1.5
    return y


def plain_text(path: Path) -> None:
    """Hai trang chữ thường: tiêu đề + đoạn văn; kiểm đọc đúng chữ và đúng thứ tự."""
    doc = _doc()
    page = doc.new_page(width=PAGE.width, height=PAGE.height)
    _text(page, 72, 90, "Chapter 1 Motion in One Dimension", 18)
    y = _paragraph(page, 72, 130, [
        "The position of a particle is described relative to a chosen origin.",
        "Average velocity equals displacement divided by the elapsed time.",
        "Instantaneous velocity is the limit of this ratio as the interval shrinks.",
    ])
    _paragraph(page, 72, y + 20, [
        "A second paragraph begins here and discusses acceleration in detail.",
        "Acceleration is the rate of change of velocity with respect to time.",
    ])
    page2 = doc.new_page(width=PAGE.width, height=PAGE.height)
    _text(page2, 72, 90, "Summary", 14)
    _paragraph(page2, 72, 125, [
        "Kinematics connects position, velocity and acceleration through time.",
        "Constant acceleration gives the familiar equations of uniform motion.",
    ])
    doc.save(str(path))
    doc.close()


def two_columns(path: Path) -> None:
    """Hai cột: toàn bộ cột trái phải đứng trước cột phải trong thứ tự đọc."""
    doc = _doc()
    page = doc.new_page(width=PAGE.width, height=PAGE.height)
    _text(page, 72, 80, "Two Column Layout Test", 16)
    left = [f"Left column line {i} alpha text" for i in range(1, 9)]
    right = [f"Right column line {i} beta text" for i in range(1, 9)]
    _paragraph(page, 60, 130, left)
    _paragraph(page, 320, 130, right)
    doc.save(str(path))
    doc.close()


def short_text_page(path: Path) -> None:
    """Trang chỉ có một dòng ngắn: không được bị coi là trang trống (hồi quy issue #12)."""
    doc = _doc()
    page = doc.new_page(width=PAGE.width, height=PAGE.height)
    _text(page, 72, 100, "Sample physics note: v = s / t.", 12)
    doc.save(str(path))
    doc.close()


def blank_page(path: Path) -> None:
    doc = _doc()
    doc.new_page(width=PAGE.width, height=PAGE.height)
    doc.save(str(path))
    doc.close()


def scanned_page(path: Path) -> None:
    """Trang chỉ có ảnh (không có text layer): phải bị đánh dấu cần xem, không được xuất 'sạch'."""
    src = _doc()
    page = src.new_page(width=PAGE.width, height=PAGE.height)
    _paragraph(page, 72, 100, ["SCANNED LINE ONE", "SCANNED LINE TWO"], 24)
    pix = page.get_pixmap(dpi=100)
    src.close()
    doc = _doc()
    out = doc.new_page(width=PAGE.width, height=PAGE.height)
    out.insert_image(out.rect, pixmap=pix)
    doc.save(str(path))
    doc.close()


def figure_with_caption(path: Path) -> None:
    """Một hình vẽ (ảnh raster) kèm caption "Figure 1.1 ..." bên dưới."""
    doc = _doc()
    page = doc.new_page(width=PAGE.width, height=PAGE.height)
    _text(page, 72, 80, "Figure Extraction Test", 16)
    img = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 300, 180), False)
    img.clear_with(200)
    for x in range(0, 300, 20):
        img.set_rect(pymupdf.IRect(x, 0, x + 2, 180), (30, 30, 30))
    for y in range(0, 180, 20):
        img.set_rect(pymupdf.IRect(0, y, 300, y + 2), (30, 30, 30))
    rect = pymupdf.Rect(150, 120, 450, 300)
    page.insert_image(rect, pixmap=img)
    _text(page, 150, 320, "Figure 1.1 A grid used as a test figure.", 10)
    _paragraph(page, 72, 380, [
        "The grid above is inserted as a raster image so the extractor must crop it.",
    ])
    doc.save(str(path))
    doc.close()


class GeneratorUnavailable(RuntimeError):
    """Môi trường thiếu thứ generator cần (ví dụ phông Unicode): case được ghi là skipped."""


_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
    "/Library/Fonts/Arial Unicode.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
)


def _unicode_font() -> str:
    for candidate in _FONT_CANDIDATES:
        if Path(candidate).is_file():
            return candidate
    raise GeneratorUnavailable("Không tìm thấy phông TrueType có chữ Hy Lạp (DejaVu/Arial)")


def script_runs(path: Path) -> None:
    """Chỉ số dưới sau chữ Hy Lạp: ký tự cơ sở không được bị nhân đôi (hồi quy issue #35)."""
    fontfile = _unicode_font()
    doc = _doc()
    page = doc.new_page(width=PAGE.width, height=PAGE.height)
    page.insert_font(fontname="uni", fontfile=fontfile)
    page.insert_text((72, 100), "The Compton wavelength is", fontsize=12, fontname="uni")
    page.insert_text((72, 130), "\u03bb", fontsize=14, fontname="uni")
    page.insert_text((82, 134), "C", fontsize=8, fontname="uni")
    page.insert_text((100, 130), "= h / (m c)", fontsize=12, fontname="uni")
    doc.save(str(path))
    doc.close()


GENERATORS: dict[str, Callable[[Path], None]] = {
    "plain_text": plain_text,
    "two_columns": two_columns,
    "short_text_page": short_text_page,
    "blank_page": blank_page,
    "scanned_page": scanned_page,
    "figure_with_caption": figure_with_caption,
    "script_runs": script_runs,
}


def build(name: str, dest: Path) -> Path:
    if name not in GENERATORS:
        raise KeyError(f"Không có generator golden '{name}'")
    dest.parent.mkdir(parents=True, exist_ok=True)
    GENERATORS[name](dest)
    return dest
