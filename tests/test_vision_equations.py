"""S6: giữ kết quả cloud khi local chỉ là chuỗi giữ chỗ; không retry vô hạn; cờ toán học mới."""
from __future__ import annotations

import json

import pymupdf

from kb.core.schema import sha256_file, write_json
from kb.pdf2md import vision
from kb.pdf2md.vision import SENTINEL, latex_syntax_issues, verify_latex


def test_sentinel_never_causes_mismatch():
    assert verify_latex(SENTINEL, r"\frac{F}{m}") == []


def test_local_latex_commands_do_not_cause_false_mismatch():
    assert "variable_mismatch" not in verify_latex(r"$\frac{a}{b}$", r"\frac{a}{b}")


def test_greek_mismatch_is_flagged():
    assert "greek_mismatch" in verify_latex("α = β", r"\alpha = \gamma")
    assert "greek_mismatch" not in verify_latex("α = β", r"\alpha = \beta")


def test_operator_mismatch_is_flagged():
    assert "operator_mismatch" in verify_latex("x = a + b", r"x = a - b")


def test_syntax_checks():
    assert latex_syntax_issues(r"\frac{a}{b") == ["unbalanced_braces"]
    assert "left_right" in latex_syntax_issues(r"\left( a")
    assert "environment" in latex_syntax_issues(r"\begin{cases} a \end{aligned}")
    assert latex_syntax_issues(r"\begin{cases} a \\ b \end{cases}") == []
    assert "latex_syntax" in verify_latex("x", r"\frac{x")


def _setup(tmp_path, monkeypatch, local):
    monkeypatch.setattr(vision, "book_work_dir", lambda _b: tmp_path)
    from kb.core import provenance
    monkeypatch.setattr(provenance, "book_work_dir", lambda _b: tmp_path)
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((100, 100), "hello", fontsize=12)
    payload = doc.tobytes()
    doc.close()
    pdf = tmp_path / "x.pdf"
    pdf.write_bytes(payload)
    source_sha = sha256_file(pdf)
    write_json(
        tmp_path / "profile.v1.json",
        {"book_id": "b", "source_path": str(pdf), "source_sha256": source_sha},
    )
    eq = {
        "eq_id": "b:p1:e001",
        "page": 1,
        "bbox": [90, 80, 150, 110],
        "priority": 4,
        "local_latex": local,
        "source_sha256": source_sha,
        "stage_fingerprint": "equation-extractor-v2-test",
    }
    (tmp_path / "equations.v1.jsonl").write_text(json.dumps(eq), encoding="utf-8")
    return str(pdf)


class _Client:
    def __init__(self, latex):
        self.latex = latex
        self.calls = 0

    def vision_json(self, images, prompt, **_kw):
        self.calls += 1
        return {"items": [{"index": 1, "latex": self.latex, "confidence": 0.9}]}


def test_cloud_latex_kept_when_local_is_sentinel(tmp_path, monkeypatch):
    pdf = _setup(tmp_path, monkeypatch, SENTINEL)
    vision.run_equations(pdf, book_id="b", client=_Client(r"\frac{F}{m}"))
    row = json.loads((tmp_path / "vision.v1.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert row["latex"] == r"\frac{F}{m}" and SENTINEL not in row["latex"]


def test_empty_result_is_retried_only_once(tmp_path, monkeypatch):
    pdf = _setup(tmp_path, monkeypatch, "x")
    client = _Client("")
    for _ in range(5):
        vision.run_equations(pdf, book_id="b", client=client)
    assert client.calls == 2  # lần đầu + 1 lần thử lại, rồi dừng


def test_equation_crops_are_png(tmp_path, monkeypatch):
    pdf = _setup(tmp_path, monkeypatch, "x")
    vision.run_equations(pdf, book_id="b", client=_Client("x"))
    crops = list((tmp_path / "crops").glob("*"))
    assert crops and all(c.suffix == ".png" for c in crops)


def test_rotated_page_crop_in_vision(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), "MARKER", fontsize=24)
    page.set_rotation(90)
    bbox = page.get_text("words")[0][:4]
    pdf = tmp_path / "r.pdf"
    doc.save(str(pdf))
    out = vision.crop_pdf(str(pdf), 1, bbox, tmp_path / "c.png", fmt="png")
    from PIL import Image

    assert sum(1 for v in Image.open(out).convert("L").tobytes() if v < 128) > 50
