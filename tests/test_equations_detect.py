"""A6: phân số Word (hình chữ nhật mỏng) và không nhận văn xuôi có (n)."""
import pymupdf

from kb.pdf2md.classify import FontRoles
from kb.pdf2md.equations import _fractions, detect_page_equations
from kb.pdf2md.fontmap import FontMapper
from kb.pdf2md.textmath import _page_lines, extract_page


def test_word_fraction_rect_is_detected():
    doc = pymupdf.open()
    page = doc.new_page(width=300, height=200)
    page.insert_text((80, 80), "1", fontsize=12)
    page.insert_text((80, 110), "2", fontsize=12)
    page.draw_rect(pymupdf.Rect(70, 90, 110, 90.7), color=None, fill=(0, 0, 0))
    rects = [(pymupdf.Rect(line.bbox), line) for line in _page_lines(page)]
    assert len(_fractions(page, rects)) == 1
    doc.close()


def test_prose_with_number_in_middle_not_candidate():
    doc = pymupdf.open()
    page = doc.new_page(width=500, height=200)
    page.insert_text((50, 80), "theo cong thuc (1) va ket qua", fontsize=12)
    roles = FontRoles(mode="name", name_share=1.0, roles=None)
    mapper = FontMapper({})
    blocks = [b.as_dict() for b in extract_page(page, roles, mapper)]
    assert detect_page_equations(page, blocks, roles, mapper) == []
    doc.close()
