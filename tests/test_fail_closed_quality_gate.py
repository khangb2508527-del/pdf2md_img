from __future__ import annotations

import pymupdf

from kb.md2chunk.qa import qa_chunks, verify_book
from kb.pdf2md.classify import FontRoles, classify, page_features
from kb.pdf2md.release import release_book


def test_nonempty_short_text_is_not_classified_as_blank():
    assert classify(
        {"chars": 36, "nonspace_chars": 30, "big": 0, "draw": 0}
    ) == "TEXT"
    assert classify(
        {"chars": 0, "nonspace_chars": 0, "big": 0, "draw": 0}
    ) == "BLANK"


def test_real_pdf_page_with_short_text_is_not_blank():
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "F = ma", fontsize=12)
    roles = FontRoles.from_doc(doc)

    features = page_features(page, roles)

    assert features["nonspace_chars"] > 0
    assert features["class"] != "BLANK"
    doc.close()


def test_qa_is_not_ok_when_any_blocking_finding_exists():
    report = qa_chunks(
        [{
            "chunk_id": "c1",
            "text": "⟦font:F012⟧ and \uf03d [không đọc được]",
            "confidence": 0.4,
            "needs_review": True,
            "citation": "",
        }]
    )

    assert report["ok"] is False
    assert {
        "needs_review",
        "low_confidence",
        "unresolved_glyph",
        "pua_char",
        "unreadable_placeholder",
        "missing_citation",
    }.issubset(set(report["issues"]["c1"]))


def test_verify_fails_when_requested_source_is_missing(tmp_path):
    report = verify_book(
        {"book_id": "b", "page_count": 1, "source_sha256": "expected"},
        [],
        source_path=str(tmp_path / "missing.pdf"),
    )

    assert report["ok"] is False
    assert any(problem["kind"] == "source_file_missing" for problem in report["problems"])
    assert report["source"]["ok"] is False


def test_release_flags_book_structure_and_blank_page_with_text():
    book = {
        "book_id": "b",
        "status": "flagged",
        "flags": ["no_outline", "synthetic_chapter", "no_chapters"],
        "chapters": [{
            "chapter_id": "ch00",
            "number": 0,
            "title": "Unstructured",
            "page_start": 1,
            "page_end": 2,
            "sections": [],
        }],
    }
    blocks = [
        {"page": 1, "block": 0, "markdown": "short text"},
        {"page": 2, "block": 0, "markdown": "more text"},
    ]
    chunks = [{
        "chunk_id": "c1",
        "chapter": 0,
        "text": "short text more text",
        "confidence": 0.9,
        "needs_review": False,
        "citation": "B, Ch 0, pp. 1-2",
    }]
    pages = [
        {"page": 1, "class": "BLANK", "text_chars": 36},
        {"page": 2, "class": "TEXT", "text_chars": 40},
    ]

    report = release_book(book, blocks, chunks, pages=pages)

    assert report["status"] == "flagged"
    reasons = report["chapters"][0]["reasons"]
    assert any(reason.startswith("blank_with_text_pages:") for reason in reasons)
    assert any(reason.startswith("book_structure_flagged:") for reason in reasons)


def test_qa_fails_when_no_chunks_were_extracted():
    report = qa_chunks([])

    assert report["ok"] is False
    assert report["no_chunks"] is True
