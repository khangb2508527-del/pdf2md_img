from __future__ import annotations

import json

from kb.pdf2md import merge
from kb.pdf2md.merge import apply_vision_equations, load_vision_equations


def test_vision_latex_replaces_display_math_block():
    blocks = [{"page": 1, "block": 0, "kind": "math", "bbox": [90, 80, 200, 110], "markdown": "F = m a", "flags": []}]
    rows = [{"eq_id": "e1", "page": 1, "bbox": [90, 80, 200, 110], "latex": r"\vec{F}=m\vec{a}", "flags": []}]
    out = apply_vision_equations(blocks, rows)
    assert out[0]["markdown"] == "$$\n\\vec{F}=m\\vec{a}\n$$"
    assert blocks[0]["markdown"] == "F = m a"  # không sửa đầu vào


def test_vision_latex_in_prose_is_comment_and_keeps_text():
    blocks = [{"page": 1, "block": 0, "kind": "text", "bbox": [50, 50, 500, 300], "markdown": "Đoạn văn dài.", "flags": []}]
    rows = [{"eq_id": "e1", "page": 1, "bbox": [90, 80, 160, 110], "latex": r"\frac{F}{m}", "needs_review": True, "flags": ["unverified"]}]
    out = apply_vision_equations(blocks, rows)
    assert out[0]["markdown"].startswith("Đoạn văn dài.")
    assert r"\frac{F}{m}" in out[0]["markdown"] and "cần duyệt" in out[0]["markdown"]


def test_latest_row_wins_and_empty_latex_ignored(tmp_path, monkeypatch):
    monkeypatch.setattr(merge, "book_work_dir", lambda _b: tmp_path)
    rows = [
        {"eq_id": "e1", "page": 1, "bbox": [0, 0, 1, 1], "latex": "a"},
        {"eq_id": "e1", "page": 1, "bbox": [0, 0, 1, 1], "latex": "b"},
        {"eq_id": "e2", "page": 1, "bbox": [0, 0, 1, 1], "latex": ""},
    ]
    (tmp_path / "vision.v1.jsonl").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    got = load_vision_equations("x")
    assert [r["latex"] for r in got[1]] == ["b"]


def test_figure_placed_before_caption_block_and_natural_order():
    book = {
        "book_id": "d", "title": "T", "subject": "s", "lang": "vi", "source_sha256": "x",
        "page_map": [{"page": 1}], "chapters": [{"chapter_id": "ch01", "number": 1, "title": "A", "page_start": 1, "page_end": 1, "sections": []}],
    }
    blocks = [
        {"page": 1, "block": 0, "kind": "text", "bbox": [50, 50, 500, 80], "markdown": "Trước hình.", "confidence": 0.9},
        {"page": 1, "block": 1, "kind": "text", "bbox": [50, 300, 500, 320], "markdown": "Figure 2.10 caption", "confidence": 0.9},
    ]
    figures = {1: [
        {"number": "2.10", "caption": "Figure 2.10 x [y]", "file": "figures/a.png", "bbox": [50, 100, 300, 280]},
        {"number": "2.2", "caption": "Figure 2.2 z", "file": "figures/b.png", "bbox": [50, 100, 300, 280]},
    ]}
    text = merge.chapter_markdown(book, book["chapters"][0], {1: blocks}, figures)
    assert text.index("Trước hình.") < text.index("![Figure 2.2") < text.index("![Figure 2.10") < text.index("Figure 2.10 caption")
    assert "[y]" not in text.split("![Figure 2.10")[1].split("](")[0]
