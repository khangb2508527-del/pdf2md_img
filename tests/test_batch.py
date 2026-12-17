"""Test batch discover/report, không chạy toàn pipeline."""
from __future__ import annotations

from pathlib import Path

from kb.batch import _report_md, discover


def test_discover_supported_and_skip_dirs(tmp_path):
    (tmp_path / "a.pdf").write_bytes(b"x")
    (tmp_path / "b.DOCX").write_bytes(b"x")
    (tmp_path / "notes.txt").write_text("x", encoding="utf-8")
    (tmp_path / "skip.csv").write_text("x", encoding="utf-8")
    sub = tmp_path / "data"
    sub.mkdir()
    (sub / "hidden.pdf").write_bytes(b"x")
    names = [p.name for p in discover(tmp_path)]
    assert names == ["a.pdf", "b.DOCX", "notes.txt"]


def test_report_md_lists_errors():
    report = {
        "batch_id": "b",
        "root": "r",
        "files": 1,
        "ok": 0,
        "review": 0,
        "errors": 1,
        "reused": 0,
        "chunks": 0,
        "books": [{"name": "a.pdf", "book_id": "a", "kind": "pdf", "status": "error", "error": "boom"}],
    }
    md = _report_md(report)
    assert "Batch b" in md
    assert "boom" in md
    assert "a.pdf" in md
