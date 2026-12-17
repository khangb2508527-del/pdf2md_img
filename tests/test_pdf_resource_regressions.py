"""Hồi quy B4: không dùng tài liệu pymupdf sau khi đã đóng."""

import pymupdf

from kb.pdf2md.equations import extract_equations
from kb.pdf2md.textmath import extract_document


def _pdf(path):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), "Gia toc a = dv/dt = 2 m/s2", fontsize=12)
    page2 = doc.new_page()
    page2.insert_text((72, 100), "Trang hai co cong thuc x = 1,5 t", fontsize=12)
    doc.save(path)
    doc.close()
    return path


def test_extract_document_reads_page_count_after_close(tmp_path):
    pdf = _pdf(tmp_path / "tiny.pdf")
    result = extract_document(str(pdf), cfg={})
    assert result["page_count"] == 2
    assert result["selected_pages"] == [1, 2]
    assert result["blocks"]


def test_extract_equations_reads_page_count_after_close(tmp_path):
    pdf = _pdf(tmp_path / "tiny.pdf")
    result = extract_equations(str(pdf), book_id="synthetic-b4", page_numbers=[1, 2])
    assert result["page_count"] == 2
    assert result["selected_pages"] == [1, 2]
