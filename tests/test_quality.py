"""Test fontcensus, release, recall/formula eval và tóm tắt offline."""
from __future__ import annotations

import json
from pathlib import Path

import pymupdf

from kb.md2chunk.evaluate import check_formula, evaluate_formulas, evaluate_recall
from kb.md2chunk.summarize import extractive_summary
from kb.pdf2md.fontcensus import census_pdf, unmapped_pairs
from kb.pdf2md.release import release_book


def _pdf(path: Path) -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Hello Physics 12 m/s", fontsize=12)
    doc.save(str(path))
    doc.close()


def test_fontcensus_counts_pairs(tmp_path):
    path = tmp_path / "a.pdf"
    _pdf(path)
    result = census_pdf(path)
    assert result["pages_scanned"] == 1
    assert result["pairs"]
    assert result["contexts"]


def test_fontcensus_unmapped_filters_confirmed():
    result = {"pairs": [{"font": "WWDOC01", "char": "5", "count": 2}, {"font": "WWDOC01", "char": "b", "count": 1}]}
    mapping = {"WWDOC01": {"5": "="}}
    rows = unmapped_pairs(result, mapping)
    assert [r["char"] for r in rows] == ["b"]


def test_release_status_verified_and_errata():
    book = {
        "book_id": "b",
        "title": "B",
        "chapters": [
            {"chapter_id": "ch01", "number": 1, "title": "A", "page_start": 1, "page_end": 2, "sections": []},
        ],
    }
    blocks = [
        {"page": 1, "block": 0, "markdown": "x"},
        {"page": 2, "block": 0, "markdown": "y"},
    ]
    chunks = [{"chunk_id": "c1", "chapter": 1, "text": "x y", "confidence": 0.9, "needs_review": False, "citation": "B, Ch 1, pp. 1-2"}]
    ok = release_book(book, blocks, chunks, pages=[{"page": 1, "class": "TEXT"}, {"page": 2, "class": "TEXT"}])
    assert ok["status"] == "auto_clean"
    assert ok["totals"]["auto_clean"] == 1
    bad = release_book(
        book,
        [blocks[0]],
        chunks,
        pages=[{"page": 1, "class": "TEXT"}, {"page": 2, "class": "TEXT"}],
    )
    assert bad["status"] == "errata"
    assert bad["totals"]["missing_pages"] == 1


def test_check_formula_flags_broken_latex():
    assert check_formula("$$v = \\frac{d}{t}$$") == []
    assert "unbalanced_braces" in check_formula("$$\\frac{d}{t$$")
    assert "unbalanced_dollar" in check_formula("$$x")
    assert "unresolved_glyph" in check_formula("$$\\rho ⟦WWDOC01:b⟧$$")


def test_evaluate_formulas_pass_rate():
    chunks = [
        {"chunk_id": "a", "text": "$$x = 1$$"},
        {"chunk_id": "b", "text": "$$\\frac{1}{2}$$"},
        {"chunk_id": "c", "text": "$$\\frac{1}{2$$"},
    ]
    report = evaluate_formulas(chunks, sample=10)
    assert report["sample"] == 3
    assert report["passed"] == 2


def test_recall_self_supervised(tmp_path, monkeypatch):
    import kb.md2chunk.evaluate as ev
    from kb.md2chunk.index import build_index

    chunks = [
        {
            "chunk_id": "b:1:1:0001",
            "book_id": "b",
            "subject": "physics",
            "chapter": 1,
            "section": "1.1",
            "type": "concept",
            "lang": "en",
            "pages": [1],
            "text": "Momentum conservation in isolated systems " * 20 + "zygomorphic",
            "citation": "B, Ch 1, tr. 1",
            "confidence": 0.9,
            "needs_review": False,
            "content_hash": "h1",
        },
        {
            "chunk_id": "b:1:1:0002",
            "book_id": "b",
            "subject": "physics",
            "chapter": 1,
            "section": "1.2",
            "type": "concept",
            "lang": "en",
            "pages": [2],
            "text": "Energy conservation in isolated systems " * 20 + "quixotic",
            "citation": "B, Ch 1, tr. 2",
            "confidence": 0.9,
            "needs_review": False,
            "content_hash": "h2",
        },
    ]
    work = tmp_path / "work"
    work.mkdir()
    (work / "chunks.v2.jsonl").write_text(
        "".join(json.dumps(c) + "\n" for c in chunks), encoding="utf-8"
    )
    monkeypatch.setattr(ev, "book_work_dir", lambda _book: work)
    monkeypatch.setattr(ev, "BENCH_DIR", tmp_path / "bench")
    db = tmp_path / "index.sqlite"
    build_index(chunks, db)
    report = evaluate_recall("b", k=2, max_queries=2, index_path=db)
    assert report["queries"] >= 1
    assert report["recall_at_k"] > 0.5


def test_extractive_summary_has_citations():
    chunks = [
        {"chunk_id": "c1", "text": "Định luật có dạng $F = ma$. " * 5},
        {"chunk_id": "c2", "text": "Gia tốc tỉ lệ nghịch với khối lượng. " * 5},
    ]
    result = extractive_summary(chunks)
    assert result["flags"] == ["extractive"]
    assert result["citations"] == ["c1", "c2"] or result["citations"]
    assert result["key_points"]
