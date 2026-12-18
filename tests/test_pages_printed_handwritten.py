"""C4(a)/(b): printed_page tách khỏi pdf_page; phát hiện trang viết tay bằng nét vector."""
from __future__ import annotations

import pymupdf

from kb.pdf2md.classify import resolve_printed_pages
from kb.pdf2md.pages import build_pages
from kb.pdf2md.probe import probe_pdf
from kb.pdf2md.release import release_book


def test_resolve_printed_pages_offset_vote():
    rows = [
        {"page": 5, "printed_candidate": 3},
        {"page": 6, "printed_candidate": 4},
        {"page": 7, "printed_candidate": 5},
        {"page": 8, "printed_candidate": None},
    ]
    meta = resolve_printed_pages(rows, 8)
    assert meta["method"] == "offset_vote"
    assert meta["offset"] == -2
    assert rows[0]["printed_page"] == 3
    assert rows[3]["printed_page"] == 6


def test_resolve_printed_pages_needs_enough_votes():
    rows = [
        {"page": 1, "printed_candidate": 9},
        {"page": 2, "printed_candidate": None},
        {"page": 3, "printed_candidate": None},
    ]
    meta = resolve_printed_pages(rows, 3)
    assert meta["method"] == "none"
    assert all(r["printed_page"] is None for r in rows)


def test_resolve_printed_pages_pdf_labels():
    rows = [{"page": i, "page_label": str(i + 10)} for i in range(1, 5)]
    meta = resolve_printed_pages(rows, 4)
    assert meta["method"] == "pdf_labels"
    assert [r["printed_page"] for r in rows] == [11, 12, 13, 14]


def test_probe_handwritten_vector_and_printed_offset(tmp_path):
    pdf = tmp_path / "mixed.pdf"
    doc = pymupdf.open()
    for i in range(3):
        page = doc.new_page(width=400, height=500)
        page.insert_text((50, 30), str(i + 2), fontsize=9)  # đầu trang: số in = pdf + 1
        page.insert_text((50, 100), "Body text " + "word " * 40, fontsize=11)
    page = doc.new_page(width=400, height=500)
    page.insert_text((50, 200), "Ghi chú viết tay bằng nét vector", fontsize=11)
    for k in range(70):
        y = 60 + k * 4
        page.draw_line(pymupdf.Point(60, y), pymupdf.Point(240 + k, y + 7))
    doc.save(pdf)
    doc.close()

    profile = probe_pdf(pdf, cfg={"skip_drawings": False}, source_id="mixed", book_id="mixed-book")
    assert profile["printed_pages"]["method"] == "offset_vote"
    assert profile["printed_pages"]["offset"] == 1
    assert profile["pages"][0]["printed_page"] == 2
    assert profile["pages"][1]["printed_page"] == 3
    assert profile["pages"][3]["source_kind"] == "handwritten_note"
    assert profile["pages"][0]["source_kind"] is None

    pages = build_pages(profile)
    assert pages[0]["printed_page"] == 2
    assert pages[3]["class"] == "HANDWRITTEN"
    assert pages[3]["source_kind"] == "handwritten_note"
    assert "handwritten_note" in pages[3]["flags"]

    book = {
        "book_id": "mixed-book",
        "chapters": [
            {"chapter_id": "ch01", "number": 1, "title": "A", "page_start": 1, "page_end": 4, "sections": []}
        ],
    }
    blocks = [
        {"page": p, "markdown": "word " * 40}
        for p in (1, 2, 3, 4)
    ]
    chunks = [{"chunk_id": "c1", "chapter": 1, "text": "x", "confidence": 0.9, "needs_review": False}]
    report = release_book(book, blocks, chunks, pages=pages)
    row = report["chapters"][0]
    assert row["status"] == "flagged"
    assert any(r.startswith("handwritten_pages:") for r in row["reasons"])
