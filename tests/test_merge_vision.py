from __future__ import annotations

import json

from kb.core.provenance import vision_equation_input_fingerprint
from kb.core.schema import sha256_file, write_json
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


def _seed_active_source(tmp_path, monkeypatch, pdf_bytes=b"active-pdf"):
    monkeypatch.setattr(merge, "book_work_dir", lambda _b: tmp_path)
    from kb.core import provenance
    monkeypatch.setattr(provenance, "book_work_dir", lambda _b: tmp_path)
    source = tmp_path / "source.pdf"
    source.write_bytes(pdf_bytes)
    sha = sha256_file(source)
    write_json(
        tmp_path / "profile.v1.json",
        {"book_id": "x", "source_path": str(source), "source_sha256": sha},
    )
    return sha


def test_latest_row_wins_and_empty_latex_ignored(tmp_path, monkeypatch):
    sha = _seed_active_source(tmp_path, monkeypatch)
    stage_fp = "vision-stage-current"
    equation = {
        "eq_id": "e1",
        "page": 1,
        "bbox": [0, 0, 1, 1],
        "priority": 1,
        "local_latex": "x",
        "source_sha256": sha,
        "stage_fingerprint": "equation-stage",
    }
    input_fp = vision_equation_input_fingerprint(
        equation, source_sha256=sha, stage_fingerprint=stage_fp
    )
    write_json(tmp_path / "s6.summary.json", {"source_sha256": sha, "stage_fingerprint": stage_fp})
    (tmp_path / "equations.v1.jsonl").write_text(json.dumps(equation) + "\n", encoding="utf-8")
    rows = [
        {"eq_id": "e1", "input_fingerprint": input_fp, "source_sha256": sha, "stage_fingerprint": stage_fp, "page": 1, "bbox": [0, 0, 1, 1], "latex": "a"},
        {"eq_id": "e1", "input_fingerprint": input_fp, "source_sha256": sha, "stage_fingerprint": stage_fp, "page": 1, "bbox": [0, 0, 1, 1], "latex": "b"},
        {"eq_id": "e2", "input_fingerprint": "other", "source_sha256": sha, "stage_fingerprint": stage_fp, "page": 1, "bbox": [0, 0, 1, 1], "latex": ""},
    ]
    (tmp_path / "vision.v1.jsonl").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    got = load_vision_equations("x")
    assert [r["latex"] for r in got[1]] == ["b"]


def test_vision_merge_rejects_latex_from_another_pdf_same_book_and_eq_id(tmp_path, monkeypatch):
    sha_b = _seed_active_source(tmp_path, monkeypatch, pdf_bytes=b"current-source-B")
    stage_fp = "vision-stage"
    candidate = {
        "eq_id": "b:p1:e001",
        "page": 1,
        "bbox": [10, 10, 50, 50],
        "priority": 1,
        "local_latex": "x",
        "source_sha256": sha_b,
        "stage_fingerprint": "equation-stage",
    }
    write_json(tmp_path / "s6.summary.json", {"source_sha256": sha_b, "stage_fingerprint": stage_fp})
    (tmp_path / "equations.v1.jsonl").write_text(json.dumps(candidate) + "\n", encoding="utf-8")

    input_a = vision_equation_input_fingerprint(
        {**candidate, "source_sha256": "source-A"},
        source_sha256="source-A",
        stage_fingerprint=stage_fp,
    )
    stale = {
        "eq_id": candidate["eq_id"],
        "input_fingerprint": input_a,
        "source_sha256": "source-A",
        "stage_fingerprint": stage_fp,
        "page": 1,
        "bbox": candidate["bbox"],
        "latex": "from-source-A",
    }
    (tmp_path / "vision.v1.jsonl").write_text(json.dumps(stale) + "\n", encoding="utf-8")

    assert load_vision_equations("x") == {}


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



def test_vision_merge_rejects_result_when_candidate_geometry_changes_on_same_pdf(tmp_path, monkeypatch):
    sha = _seed_active_source(tmp_path, monkeypatch, pdf_bytes=b"same-pdf-source")
    stage_fp = "vision-stage"
    original = {
        "eq_id": "b:p1:e001",
        "page": 1,
        "bbox": [10, 10, 50, 50],
        "priority": 1,
        "local_latex": "x",
        "source_sha256": sha,
        "stage_fingerprint": "equation-stage",
    }
    input_fp = vision_equation_input_fingerprint(
        original, source_sha256=sha, stage_fingerprint=stage_fp
    )
    # The extractor is rerun on the same PDF but changes the candidate geometry.
    changed = {**original, "bbox": [12, 10, 52, 50]}
    write_json(tmp_path / "s6.summary.json", {"source_sha256": sha, "stage_fingerprint": stage_fp})
    (tmp_path / "equations.v1.jsonl").write_text(json.dumps(changed) + "\\n", encoding="utf-8")
    stale = {
        "eq_id": original["eq_id"],
        "input_fingerprint": input_fp,
        "source_sha256": sha,
        "stage_fingerprint": stage_fp,
        "page": 1,
        "bbox": original["bbox"],
        "latex": "latex-for-old-bbox",
    }
    (tmp_path / "vision.v1.jsonl").write_text(json.dumps(stale) + "\\n", encoding="utf-8")

    assert load_vision_equations("x") == {}
