"""Test OCR: parser TSV và (nếu có) chạy Tesseract cục bộ."""
from __future__ import annotations

import pymupdf
import pytest

from kb.pdf2md import ocr


def test_parse_tsv_groups_lines_and_confidence():
    tsv = (
        "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
        "5\t1\t1\t1\t1\t1\t0\t0\t10\t10\t90\tXin\n"
        "5\t1\t1\t1\t1\t2\t10\t0\t10\t10\t80\tchào\n"
        "5\t1\t1\t1\t2\t1\t0\t20\t10\t10\t100\tViệt\n"
        "5\t1\t1\t1\t2\t2\t10\t20\t10\t10\t-1\t\n"
    )
    text, confidence, words = ocr._parse_tsv(tsv)
    assert text == "Xin chào\nViệt"
    assert confidence == pytest.approx(0.9)
    assert len(words) == 3


def test_tesseract_exe_prefers_env(tmp_path, monkeypatch):
    fake = tmp_path / "tesseract.exe"
    fake.write_bytes(b"x")
    monkeypatch.setenv("KB_TESSERACT", str(fake))
    assert ocr.tesseract_exe() == str(fake)


@pytest.mark.skipif(not ocr.available(), reason="Tesseract chưa cài trong tools/tesseract")
def test_ocr_real_page_has_text(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 120), "Physics momentum conservation law", fontsize=24)
    image = tmp_path / "page.png"
    page.get_pixmap(dpi=200, alpha=False).save(str(image))
    doc.close()
    result = ocr.ocr_image(image, langs="eng", psm=6)
    assert result["confidence"] > 0.5
    assert "physics" in result["text"].lower()
