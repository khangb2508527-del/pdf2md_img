"""Test OCR: parser TSV và (nếu có) chạy Tesseract cục bộ."""
from __future__ import annotations

import json

import pymupdf
import pytest

from kb.core.schema import sha256_file, write_json
from kb.pdf2md import ocr


def test_parse_tsv_groups_lines_and_confidence():
    tsv = (
        "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
        "5\t1\t1\t1\t1\t1\t0\t0\t10\t10\t90\tXin\n"
        "5\t1\t1\t1\t1\t2\t10\t0\t10\t10\t80\tchào\n"
        "5\t1\t1\t1\t2\t1\t0\t20\t10\t10\t100\tViệt\n"
        "5\t1\t1\t1\t2\t2\t10\t20\t10\t10\t-1\t\n"
    )
    text, confidence, words = ocr._parse_tsv(tsv)
    assert text == "Xin chào\nViệt"
    assert confidence == pytest.approx(0.9)
    assert len(words) == 3


def test_tesseract_exe_prefers_env(tmp_path, monkeypatch):
    fake = tmp_path / "tesseract.exe"
    fake.write_bytes(b"x")
    monkeypatch.setenv("KB_TESSERACT", str(fake))
    assert ocr.tesseract_exe() == str(fake)


@pytest.mark.skipif(not ocr.available(), reason="Tesseract chưa cài trong tools/tesseract")
def test_ocr_real_page_has_text(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 120), "Physics momentum conservation law", fontsize=24)
    image = tmp_path / "page.png"
    page.get_pixmap(dpi=200, alpha=False).save(str(image))
    doc.close()
    result = ocr.ocr_image(image, langs="eng", psm=6)
    assert result["confidence"] > 0.5
    assert "physics" in result["text"].lower()



def _make_pdf(path, text):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), text, fontsize=12)
    payload = doc.tobytes()
    doc.close()
    path.write_bytes(payload)
    return sha256_file(path)


def _seed_profile(work, pdf, source_sha):
    write_json(
        work / "profile.v1.json",
        {
            "book_id": "book",
            "source_path": str(pdf),
            "source_sha256": source_sha,
        },
    )


def _mock_ocr_engine(monkeypatch, tmp_path, output):
    calls = []
    monkeypatch.setattr(ocr, "tesseract_exe", lambda: "tesseract-test")
    monkeypatch.setattr(ocr, "resolve_langs", lambda requested, exe=None: requested)
    monkeypatch.setattr(
        ocr,
        "_tesseract_identity",
        lambda exe, langs: {"version": "tesseract-test-1", "traineddata_sha256": {}},
    )

    def fake_render(pdf, page, target, dpi=300):
        target = __import__("pathlib").Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"rendered-page")
        return target

    def fake_ocr_image(image, *, langs, psm, exe):
        calls.append((str(image), langs, psm))
        return {"text": output[0], "confidence": 0.95, "words": 1, "langs": langs}

    monkeypatch.setattr(ocr, "render_page", fake_render)
    monkeypatch.setattr(ocr, "ocr_image", fake_ocr_image)
    return calls


def test_ocr_cache_does_not_reuse_same_page_from_replaced_pdf(tmp_path, monkeypatch):
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.setattr(ocr, "book_work_dir", lambda _book_id: work)
    from kb.core import provenance
    monkeypatch.setattr(provenance, "book_work_dir", lambda _book_id: work)
    pdf = tmp_path / "same-name.pdf"
    sha_a = _make_pdf(pdf, "Document A")
    _seed_profile(work, pdf, sha_a)
    output = ["OCR from document A"]
    calls = _mock_ocr_engine(monkeypatch, tmp_path, output)

    first = ocr.run_ocr(pdf, book_id="book", pages=[1], langs="eng")
    assert first["todo_before"] == 1
    assert len(calls) == 1
    assert ocr.ocr_blocks("book")[0]["markdown"] == "OCR from document A"

    sha_b = _make_pdf(pdf, "Document B is a different source")
    _seed_profile(work, pdf, sha_b)
    output[0] = "OCR from document B"
    second = ocr.run_ocr(pdf, book_id="book", pages=[1], langs="eng")

    assert second["todo_before"] == 1
    assert len(calls) == 2
    rows = [json.loads(line) for line in (work / "ocr.v1.jsonl").read_text(encoding="utf-8").splitlines()]
    assert rows[-1]["source_sha256"] == sha_b
    assert ocr.ocr_blocks("book")[0]["markdown"] == "OCR from document B"


def test_ocr_cache_invalidates_when_dpi_or_language_settings_change(tmp_path, monkeypatch):
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.setattr(ocr, "book_work_dir", lambda _book_id: work)
    from kb.core import provenance
    monkeypatch.setattr(provenance, "book_work_dir", lambda _book_id: work)
    pdf = tmp_path / "settings.pdf"
    sha = _make_pdf(pdf, "Same PDF, changed OCR configuration")
    _seed_profile(work, pdf, sha)
    calls = _mock_ocr_engine(monkeypatch, tmp_path, ["OCR result"])
    
    first = ocr.run_ocr(pdf, book_id="book", pages=[1], langs="eng", dpi=300)
    second = ocr.run_ocr(pdf, book_id="book", pages=[1], langs="eng", dpi=600)
    third = ocr.run_ocr(pdf, book_id="book", pages=[1], langs="vie")
    fourth = ocr.run_ocr(pdf, book_id="book", pages=[1], langs="vie", psm=11)

    assert first["todo_before"] == second["todo_before"] == third["todo_before"] == fourth["todo_before"] == 1
    assert len(calls) == 4
    fps = [
        first["stage_fingerprint"],
        second["stage_fingerprint"],
        third["stage_fingerprint"],
        fourth["stage_fingerprint"],
    ]
    assert len(set(fps)) == 4
    cached = [
        json.loads(line)
        for line in (work / "ocr.v1.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert len(cached) == 1
    assert cached[0]["stage_fingerprint"] == fourth["stage_fingerprint"]


def test_ocr_blocks_reject_sidecars_from_another_source_and_respect_off_mode(tmp_path, monkeypatch):
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.setattr(ocr, "book_work_dir", lambda _book_id: work)
    from kb.core import provenance
    monkeypatch.setattr(provenance, "book_work_dir", lambda _book_id: work)
    pdf = tmp_path / "active.pdf"
    sha = _make_pdf(pdf, "Active source")
    _seed_profile(work, pdf, sha)

    write_json(work / "ocr.summary.json", {"source_sha256": sha, "stage_fingerprint": "ocr-fp"})
    write_json(work / "vision_blocks.summary.json", {"source_sha256": sha, "stage_fingerprint": "vision-fp"})
    write_json(
        work / "unused.json",
        {"note": "fixture"},
    )
    (work / "ocr_blocks.jsonl").write_text(
        json.dumps({"page": 1, "markdown": "stale OCR", "source_sha256": "old", "stage_fingerprint": "ocr-fp"}) + "\n"
        + json.dumps({"page": 1, "markdown": "current OCR", "source_sha256": sha, "stage_fingerprint": "ocr-fp"}) + "\n",
        encoding="utf-8",
    )
    (work / "vision_blocks.jsonl").write_text(
        json.dumps({"page": 1, "markdown": "current Vision", "source_sha256": sha, "stage_fingerprint": "vision-fp"}) + "\n",
        encoding="utf-8",
    )

    combined = ocr.ocr_blocks("book", source_sha256=sha, include_ocr=True)
    assert [row["markdown"] for row in combined] == ["current OCR", "current Vision"]
    vision_only = ocr.ocr_blocks("book", source_sha256=sha, include_ocr=False)
    assert [row["markdown"] for row in vision_only] == ["current Vision"]


def test_ocr_blocks_reject_sidecars_when_source_file_changes_without_new_profile(tmp_path, monkeypatch):
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.setattr(ocr, "book_work_dir", lambda _book_id: work)
    from kb.core import provenance
    monkeypatch.setattr(provenance, "book_work_dir", lambda _book_id: work)
    pdf = tmp_path / "active.pdf"
    sha = _make_pdf(pdf, "Source before replacement")
    _seed_profile(work, pdf, sha)
    write_json(work / "ocr.summary.json", {"source_sha256": sha, "stage_fingerprint": "ocr-fp"})
    (work / "ocr_blocks.jsonl").write_text(
        json.dumps({"page": 1, "markdown": "OCR from old source", "source_sha256": sha, "stage_fingerprint": "ocr-fp"}) + "\n",
        encoding="utf-8",
    )

    assert len(ocr.ocr_blocks("book")) == 1

    _make_pdf(pdf, "Source after replacement")
    assert ocr.ocr_blocks("book") == []



def test_ocr_same_source_and_same_settings_resume_without_reprocessing(tmp_path, monkeypatch):
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.setattr(ocr, "book_work_dir", lambda _book_id: work)
    from kb.core import provenance
    monkeypatch.setattr(provenance, "book_work_dir", lambda _book_id: work)
    pdf = tmp_path / "same-source.pdf"
    sha = _make_pdf(pdf, "Same source incremental resume")
    _seed_profile(work, pdf, sha)
    calls = _mock_ocr_engine(monkeypatch, tmp_path, ["Stable OCR"])

    first = ocr.run_ocr(pdf, book_id="book", pages=[1], langs="eng")
    second = ocr.run_ocr(pdf, book_id="book", pages=[1], langs="eng")

    assert first["todo_before"] == 1
    assert second["todo_before"] == 0
    assert len(calls) == 1
    assert second["done_after"] == 1


def test_ocr_empty_page_is_cached_for_same_source_and_settings(tmp_path, monkeypatch):
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.setattr(ocr, "book_work_dir", lambda _book_id: work)
    from kb.core import provenance
    monkeypatch.setattr(provenance, "book_work_dir", lambda _book_id: work)
    pdf = tmp_path / "empty.pdf"
    sha = _make_pdf(pdf, "A PDF page that the OCR engine returns empty")
    _seed_profile(work, pdf, sha)
    calls = _mock_ocr_engine(monkeypatch, tmp_path, [""])

    first = ocr.run_ocr(pdf, book_id="book", pages=[1], langs="eng")
    second = ocr.run_ocr(pdf, book_id="book", pages=[1], langs="eng")

    assert first["todo_before"] == 1
    assert second["todo_before"] == 0
    assert len(calls) == 1
    rows = [json.loads(line) for line in (work / "ocr.v1.jsonl").read_text(encoding="utf-8").splitlines()]
    assert rows[0]["status"] == "empty"



def test_ocr_blocks_reject_caller_hash_that_disagrees_with_active_profile(tmp_path, monkeypatch):
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.setattr(ocr, "book_work_dir", lambda _book_id: work)
    from kb.core import provenance
    monkeypatch.setattr(provenance, "book_work_dir", lambda _book_id: work)
    pdf = tmp_path / "source.pdf"
    sha_a = _make_pdf(pdf, "PDF A")
    _seed_profile(work, pdf, sha_a)
    write_json(work / "ocr.summary.json", {"source_sha256": sha_a, "stage_fingerprint": "fp"})
    (work / "ocr_blocks.jsonl").write_text(
        json.dumps({"page": 1, "markdown": "OCR A", "source_sha256": sha_a, "stage_fingerprint": "fp"}) + "\n",
        encoding="utf-8",
    )

    sha_b = _make_pdf(pdf, "PDF B")
    _seed_profile(work, pdf, sha_b)

    # Even if a caller passes the old SHA, it cannot override the active source.
    assert ocr.ocr_blocks("book", source_sha256=sha_a) == []
    assert ocr.ocr_blocks("book", source_sha256=sha_b) == []
