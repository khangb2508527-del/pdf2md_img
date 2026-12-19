"""P2/C4: DOI identity, chart_text sidecar, figure-without-caption, cặp (đối tượng, giá trị),
tham chiếu hình, và schema figure/qa/vision_page."""
from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pymupdf

from kb.core.errors import SchemaError
from kb.core.schema import validate
from kb.md2chunk.chunker import captionless_images, chunk_book
from kb.md2chunk.qa import check_figure_references, check_object_value_pairs
from kb.pdf2md.classify import classify
from kb.pdf2md.figures import chart_text_in_box
from kb.pdf2md.merge import chapter_markdown
from kb.pdf2md.probe import detect_doi, probe_pdf
from kb.core.schema import write_json

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "schemas"


def _book():
    return {
        "book_id": "demo",
        "subject": "physics",
        "lang": "vi",
        "source_path": "demo.pdf",
        "source_sha256": "abc",
        "doi": "10.51316/jca.2023.001",
        "page_count": 1,
        "page_map": [{"page": 1, "chapter_id": "ch01", "section_id": "1.1"}],
        "chapters": [
            {
                "chapter_id": "ch01",
                "number": 1,
                "title": "Mở đầu",
                "page_start": 1,
                "page_end": 1,
                "sections": [{"section_id": "1.1", "title": "Khái niệm", "page_start": 1, "page_end": 1}],
            }
        ],
    }


def _pdf(tmp_path: Path, pages: list[str]) -> Path:
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        page.insert_text((72, 72), text)
    target = tmp_path / "sample.pdf"
    doc.save(str(target))
    doc.close()
    return target


def test_detect_doi_and_probe_identity(tmp_path):
    pdf = _pdf(tmp_path, ["Journal article DOI: 10.51316/jca.2023.001."])
    doc = pymupdf.open(str(pdf))
    assert detect_doi(doc) == "10.51316/jca.2023.001"
    doc.close()
    profile = probe_pdf(str(pdf), source_id="D1_Test", book_id="d1-test", progress=False)
    assert profile["identity"]["doi"] == "10.51316/jca.2023.001"
    assert profile["identity"]["content_sha256"] == profile["source_sha256"]


def test_chunker_carries_doi_and_flags_captionless_images():
    chunks = chunk_book(_book(), [{"page": 1, "block": 0, "kind": "text", "markdown": "Đoạn văn.", "confidence": 0.95, "flags": []}])
    assert chunks[0]["doi"] == "10.51316/jca.2023.001"
    validate(chunks[0], "chunk.v2.json")
    assert captionless_images("![Hình](figures/fig-1.png)") == 1
    assert captionless_images("![Figure 2.1](x.png)") == 1
    assert captionless_images("![Hình 1.2: Đồ thị vận tốc](x.png)") == 0
    blocks = [{"page": 1, "block": 0, "kind": "text", "markdown": "![Hình](figures/fig-1.png) Biểu đồ.", "confidence": 0.95, "flags": []}]
    flagged = chunk_book(_book(), blocks)
    assert "figure_without_caption" in flagged[0]["qa_flags"]
    assert flagged[0]["needs_review"] is True
    ok_blocks = [{**blocks[0], "markdown": "![Hình 1.2: Đồ thị vận tốc](figures/fig-1.png) Biểu đồ."}]
    assert chunk_book(_book(), ok_blocks)[0]["needs_review"] is False


def test_chart_text_in_box_only_inside_figure(tmp_path):
    pdf = _pdf(tmp_path, ["Nhan truc 42"])
    doc = pymupdf.open(str(pdf))
    page = doc[0]
    rect = page.get_text("dict")["blocks"][0]["lines"][0]["bbox"]
    box = pymupdf.Rect(rect[0] - 5, rect[1] - 5, rect[2] + 5, rect[3] + 5)
    assert "42" in chart_text_in_box(page, box)
    far = pymupdf.Rect(300, 300, 400, 400)
    assert chart_text_in_box(page, far) == ""
    doc.close()


def test_merge_moves_chart_text_to_sidecar_and_drops_duplicate_body():
    figures = {
        1: [
            {
                "number": "1.2",
                "caption": "Hình 1.2. Đồ thị",
                "library_file": "figures/fig-1-2.png",
                "chart_text": "Nhiệt độ 100 °C",
            }
        ]
    }
    blocks = {
        1: [
            {"page": 1, "block": 0, "kind": "text", "markdown": "Nhiệt độ 100 °C", "confidence": 0.95, "flags": []},
            {"page": 1, "block": 1, "kind": "text", "markdown": "Đoạn văn chính.", "confidence": 0.95, "flags": []},
        ]
    }
    text = chapter_markdown(_book(), _book()["chapters"][0], blocks, figures)
    assert "> chart_text Figure 1.2:" in text
    assert "> Nhiệt độ 100 °C" in text
    assert "Đoạn văn chính." in text
    assert text.count("Nhiệt độ 100 °C") == 1  # chỉ còn trong sidecar


def test_object_value_pairs_summary_vs_body():
    summary = "Sầu riêng chiếm 85% và mít chiếm 39% diện tích."
    body = "Sầu riêng chiếm 81,7% và mít chiếm 39,7% diện tích."
    report = check_object_value_pairs(summary, body, objects=["Sầu riêng", "mít"], rel_tol=0.02)
    assert report["ok"] is False
    assert [m["object"] for m in report["mismatches"]] == ["Sầu riêng"]
    assert report["mismatches"][0]["summary_value"] == 85.0
    good = check_object_value_pairs(summary, "Sầu riêng chiếm 85,2%; mít chiếm 39%.", objects=["Sầu riêng", "mít"], rel_tol=0.02)
    assert good["ok"] is True
    assert good["checked"] == 2


def test_figure_reference_check():
    text = "Hình 2. Đồ thị nhiệt độ.\nNhư thấy ở Hình 2, nhiệt độ tăng.\nSo sánh thêm Hình 3."
    report = check_figure_references(text)
    assert report["dangling"] == ["3"]
    assert report["ok"] is False
    fixed = check_figure_references(text, defined=["2", "3"])
    assert fixed["ok"] is True
    clean = check_figure_references("Figure 4.1. A plot.\nSee Figure 4.1 for details.")
    assert clean["ok"] is True and clean["defined"] == ["4.1"]


def test_bg_full_scan_pages_classified_text_not_figure():
    features = {"chars": 900, "big": 1, "bg_full": 1, "draw": 0, "caps": 0, "sym": 0, "legacy": 0}
    assert classify(features) == "TEXT"
    assert classify({**features, "draw": 80}) == "FIGURE"
    assert classify({**features, "caps": 1}) == "FIGURE"
    assert classify({**features, "bg_full": 0}) == "FIGURE"
    assert classify({**features, "chars": 40, "bg_full": 1}) == "IMAGE_ONLY"


def test_new_schemas_valid_and_validate_samples():
    for name in ("figure.v1.json", "qa.v1.json", "vision_page.v1.json", "review.v1.json"):
        schema = json.loads((SCHEMAS / name).read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(schema)
    figure = {
        "fig_id": "demo:fig-1.2",
        "book_id": "demo",
        "page": 1,
        "number": "1.2",
        "caption": "Hình 1.2. Đồ thị",
        "bbox": [1, 2, 3, 4],
        "file": "figures/fig-1-2.png",
        "sha256": "abc",
        "chart_text": "Nhiệt độ 100 °C",
        "chart_text_source": "text_layer",
        "has_text": True,
    }
    validate(figure, "figure.v1.json")
    qa_summary = {"chunks": 1, "flagged_chunks": 0, "issues": {}, "ok": True}
    validate(qa_summary, "qa.v1.json")
    page_ok = {"page": 50, "status": "ok", "markdown": "Nội dung", "confidence": 0.9, "flags": [], "generated_at": "2026-12-19T00:00:00Z"}
    page_err = {"page": 50, "status": "error", "attempts": 2, "error": "HTTP 503", "generated_at": "2026-12-19T00:00:00Z", "source_kind": "book"}
    validate(page_ok, "vision_page.v1.json")
    validate(page_err, "vision_page.v1.json")
    for bad in (
        {"page": 1, "status": "ok", "generated_at": "x"},
        {"page": 1, "status": "error", "generated_at": "x"},
    ):
        try:
            validate(bad, "vision_page.v1.json")
            raise AssertionError("schema phải từ chối bản ghi thiếu trường")
        except SchemaError:
            pass
