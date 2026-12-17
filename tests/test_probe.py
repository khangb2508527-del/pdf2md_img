from __future__ import annotations

import pymupdf
import pytest

import kb.core.paths as paths
from kb.core.schema import validate
from kb.pdf2md.probe import load_profile, probe_pdf, summarize, write_profile


@pytest.fixture()
def sample_pdf(tmp_path):
    pdf = tmp_path / "sample.pdf"
    doc = pymupdf.open()
    for i in range(3):
        page = doc.new_page(width=400, height=500)
        if i < 2:
            page.insert_text((50, 80), f"Hello page {i + 1} " + "word " * 40, fontsize=11)
        if i == 1:
            pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 120, 120), False)
            pix.set_rect(pix.irect, (200, 30, 30))
            page.insert_image(pymupdf.Rect(50, 200, 170, 320), pixmap=pix)
            page.draw_rect(pymupdf.Rect(200, 200, 300, 300))
    doc.set_toc([[1, "Chapter 1", 1], [2, "Section 1.1", 2]])
    doc.save(pdf)
    doc.close()
    return pdf


def test_probe_fields_and_schema(sample_pdf):
    profile = probe_pdf(sample_pdf, cfg={}, source_id="sample", book_id="sample-book")
    assert profile["page_count"] == 3
    assert profile["sampled_pages"] == 3
    assert profile["outline"]["count"] == 2
    assert profile["classes"]["TEXT"] == 1
    assert profile["classes"]["FIGURE"] == 1
    assert profile["classes"]["BLANK"] == 1
    assert profile["totals"]["imgs"] == 1
    assert profile["totals"]["big"] == 1
    validate(profile, "profile.v1.json")
    assert "sample-book" in summarize(profile)


def test_write_and_load_profile(sample_pdf, tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "WORK_DIR", tmp_path / "work")
    profile = probe_pdf(sample_pdf, cfg={}, source_id="sample", book_id="sample-book")
    path = write_profile(profile, "sample-book")
    assert path.exists()
    loaded = load_profile("sample-book")
    assert loaded["page_count"] == 3


def test_missing_pdf_raises(tmp_path):
    from kb.core.errors import ProbeError

    with pytest.raises(ProbeError):
        probe_pdf(tmp_path / "nope.pdf", cfg={})
