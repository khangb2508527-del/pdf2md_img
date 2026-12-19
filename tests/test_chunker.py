from __future__ import annotations

import json
import sqlite3

from kb.core.schema import validate
from kb.md2chunk.chunker import chunk_book, classify_type
from kb.md2chunk.index import build_index, get_chunk, search_index
from kb.md2chunk.qa import qa_chunks, verify_book


def _book():
    return {
        "book_id": "demo",
        "subject": "physics",
        "lang": "en",
        "source_path": "demo.pdf",
        "source_sha256": "abc",
        "page_count": 2,
        "page_map": [
            {"page": 1, "chapter_id": "ch01", "section_id": "1.1"},
            {"page": 2, "chapter_id": "ch01", "section_id": "1.2"},
        ],
        "chapters": [
            {
                "chapter_id": "ch01",
                "number": 1,
                "title": "Start",
                "page_start": 1,
                "page_end": 2,
                "sections": [
                    {"section_id": "1.1", "title": "Velocity", "page_start": 1, "page_end": 1},
                    {"section_id": "1.2", "title": "Example 1.2", "page_start": 2, "page_end": 2},
                ],
            }
        ],
    }


BLOCKS = [
    {"page": 1, "block": 0, "kind": "text", "markdown": "Velocity is a vector quantity.", "confidence": 0.95, "flags": []},
    {"page": 1, "block": 1, "kind": "figure_label", "markdown": "A", "confidence": 0.4, "flags": []},
    {"page": 2, "block": 0, "kind": "text", "markdown": "Example 1.2 uses $v = d/t$ for speed.", "confidence": 0.9, "flags": []},
]


def test_classify_type():
    assert classify_type("Example 1.2", "") == "example"
    assert classify_type("Quick Quiz", "") == "quiz"
    assert classify_type("Problems", "") == "problem"
    assert classify_type("Velocity", "some text") == "concept"
    assert classify_type("Velocity", "$$v = d/t$$") == "equations"


def test_chunk_book_skips_figure_label_and_sets_links():
    chunks = chunk_book(_book(), BLOCKS)
    assert chunks
    assert all("figure_label" not in c["text"] for c in chunks)
    for chunk in chunks:
        validate(chunk, "chunk.v2.json")
    assert chunks[0]["prev_id"] is None
    assert chunks[-1]["next_id"] is None
    if len(chunks) > 1:
        assert chunks[0]["next_id"] == chunks[1]["chunk_id"]
        assert chunks[1]["prev_id"] == chunks[0]["chunk_id"]


def test_benign_flags_do_not_force_review():
    blocks = [
        {"page": 1, "block": 0, "kind": "text_math", "markdown": "$$v = d/t$$", "confidence": 0.9, "flags": ["has_math", "fraction_candidates"]},
    ]
    chunks = chunk_book(_book(), blocks)
    assert chunks[0]["needs_review"] is False
    flagged = [{**blocks[0], "flags": ["has_math", "unmapped_glyph"], "confidence": 0.55}]
    chunks = chunk_book(_book(), flagged)
    assert chunks[0]["needs_review"] is True


def test_index_roundtrip_and_search(tmp_path):
    chunks = chunk_book(_book(), BLOCKS)
    db = tmp_path / "index.sqlite"
    meta = build_index(chunks, db)
    assert meta["chunks"] == len(chunks)
    assert meta["fts5"] is True
    hits = search_index("velocity vector", db, k=3)
    assert hits
    assert any("Velocity" in h["text"] for h in hits)
    first = get_chunk(db, chunks[0]["chunk_id"])
    assert first and first["chunk_id"] == chunks[0]["chunk_id"]


def test_index_filters(tmp_path):
    chunks = chunk_book(_book(), BLOCKS)
    db = tmp_path / "index.sqlite"
    build_index(chunks, db)
    assert search_index("velocity", db, k=5, type_="example") == [] or all(
        h["type"] == "example" for h in search_index("velocity", db, k=5, type_="example")
    )


def test_qa_flags_unresolved_glyph():
    chunks = [
        {
            "chunk_id": "c1",
            "text": "symbol ⟦Foo:A⟧ here",
            "confidence": 0.5,
            "needs_review": True,
            "citation": "x",
            "qa_flags": [],
        }
    ]
    report = qa_chunks(chunks)
    assert report["unresolved_glyph"] == 1
    assert report["low_confidence"] == 1
    assert report["issues"]["c1"]


def test_verify_detects_content_hash_mismatch():
    chunks = chunk_book(_book(), BLOCKS)
    broken = dict(chunks[0])
    broken["text"] = broken["text"] + " tampered"
    report = verify_book(_book(), [broken], check_source=False)
    assert not report["ok"]
    assert any(p["kind"] == "content_hash_mismatch" for p in report["problems"])


def test_chunks_json_serializable():
    chunks = chunk_book(_book(), BLOCKS)
    json.dumps(chunks)

def test_failed_index_rebuild_preserves_previous_database(tmp_path):
    chunks = chunk_book(_book(), BLOCKS)
    db = tmp_path / "index.sqlite"
    build_index(chunks, db)
    original_ids = {item["chunk_id"] for item in search_index("velocity", db, k=20)}

    duplicate_id_rows = [dict(chunks[0]), dict(chunks[0])]
    import pytest
    with pytest.raises(sqlite3.IntegrityError):
        build_index(duplicate_id_rows, db)

    # Failed staging build must not destroy or replace the last known-good index.
    assert db.exists()
    assert {item["chunk_id"] for item in search_index("velocity", db, k=20)} == original_ids
    assert get_chunk(db, chunks[0]["chunk_id"]) is not None


def test_same_page_ambiguous_sections_are_only_assigned_after_text_anchor_match():
    book = {
        **_book(),
        "page_map": [
            {
                "page": 1,
                "chapter_id": "ch01",
                "section_id": None,
                "section_ids": ["ch01-sec01", "ch01-sec02"],
                "section_start_ids": ["ch01-sec01", "ch01-sec02"],
                "section_anchor_required": True,
                "section_ambiguous": True,
            }
        ],
        "chapters": [
            {
                "chapter_id": "ch01",
                "number": 1,
                "title": "Motion",
                "page_start": 1,
                "page_end": 1,
                "sections": [
                    {"section_id": "ch01-sec01", "number": "1.1", "title": "Position", "page_start": 1, "page_end": 1},
                    {"section_id": "ch01-sec02", "number": "1.2", "title": "Velocity", "page_start": 1, "page_end": 1},
                ],
            }
        ],
    }
    blocks = [
        {"page": 1, "block": 0, "kind": "text", "plain": "Text before a matched section", "markdown": "Unmapped text.", "confidence": 0.9, "flags": []},
        {"page": 1, "block": 1, "kind": "text", "plain": "1.1 Position", "markdown": "1.1 Position", "confidence": 0.9, "flags": []},
        {"page": 1, "block": 2, "kind": "text", "plain": "Text after position", "markdown": "Position details.", "confidence": 0.9, "flags": []},
        {"page": 1, "block": 3, "kind": "text", "plain": "1.2 Velocity", "markdown": "1.2 Velocity", "confidence": 0.9, "flags": []},
        {"page": 1, "block": 4, "kind": "text", "plain": "Text after velocity", "markdown": "Velocity details.", "confidence": 0.9, "flags": []},
    ]

    chunks = chunk_book(book, blocks, target_tokens=1000)

    assert chunks[0]["section"] is None
    assert "section_mapping_ambiguous" in chunks[0]["qa_flags"]
    assert chunks[0]["needs_review"] is True
    assert all(chunk["needs_review"] is False for chunk in chunks[1:])
    assert chunks[1]["section"] == "ch01-sec01"
    assert chunks[-1]["section"] == "ch01-sec02"
    assert "§1.1" in chunks[1]["citation"]
    assert "§1.2" in chunks[-1]["citation"]



def test_single_section_start_without_text_anchor_is_not_assigned_to_whole_page():
    book = {
        **_book(),
        "page_map": [
            {
                "page": 1,
                "chapter_id": "ch01",
                "section_id": "ch01-sec01",
                "section_start_ids": ["ch01-sec01"],
                "section_anchor_required": True,
            }
        ],
        "chapters": [
            {
                "chapter_id": "ch01",
                "number": 1,
                "title": "Motion",
                "page_start": 1,
                "page_end": 1,
                "sections": [
                    {"section_id": "ch01-sec01", "number": "1.1", "title": "Position", "page_start": 1, "page_end": 1}
                ],
            }
        ],
    }
    blocks = [
        {"page": 1, "block": 0, "kind": "text", "plain": "No outline text here", "markdown": "This is before the heading.", "confidence": 0.9, "flags": []},
        {"page": 1, "block": 1, "kind": "text", "plain": "Still no heading", "markdown": "This content cannot be safely assigned.", "confidence": 0.9, "flags": []},
    ]

    chunks = chunk_book(book, blocks)

    assert len(chunks) == 1
    assert chunks[0]["section"] is None
    assert chunks[0]["needs_review"] is True
    assert "section_mapping_ambiguous" in chunks[0]["qa_flags"]
