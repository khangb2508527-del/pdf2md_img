"""Vision resume is scoped to the exact source PDF and extraction inputs."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pymupdf
import pytest

from kb.core.errors import QuotaExhausted
from kb.core.provenance import active_source_sha256
from kb.core.schema import sha256_file, write_json
from kb.pdf2md import vision


class FakeClient:
    def __init__(self, fail=None, latex="x"):
        self.calls = []
        self.fail = fail or {}
        self.latex = latex

    def vision_json(self, images, prompt, **kwargs):
        index = len(self.calls)
        self.calls.append(images)
        exc = self.fail.get(index)
        if exc is not None:
            raise exc
        return {"items": [{"index": 1, "latex": self.latex, "confidence": 1.0}]}


def _make_pdf(path, text):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), text, fontsize=12)
    payload = doc.tobytes()
    doc.close()
    path.write_bytes(payload)
    return sha256_file(path)


def _setup(tmp_path, monkeypatch, n=5):
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.setattr(vision, "book_work_dir", lambda book_id: work)
    from kb.core import provenance
    monkeypatch.setattr(provenance, "book_work_dir", lambda book_id: work)
    monkeypatch.setattr(vision, "crop_pdf", lambda *a, **k: work / "crop.png")

    pdf = tmp_path / "lesson.pdf"
    source_sha = _make_pdf(pdf, "Source A")
    write_json(
        work / "profile.v1.json",
        {"book_id": "b", "source_path": str(pdf), "source_sha256": source_sha},
    )
    rows = [
        {
            "eq_id": f"b:p1:e{i:03d}",
            "page": 1,
            "bbox": [0, 0, 10, 10],
            "priority": 1,
            "local_latex": "x",
            "source_sha256": source_sha,
            "stage_fingerprint": "equation-extractor-v2-test",
        }
        for i in range(1, n + 1)
    ]
    (work / "equations.v1.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8"
    )
    return work, pdf, source_sha


def _replace_profile_and_equations(work, pdf, source_sha, *, n=1, local_latex="x"):
    write_json(
        work / "profile.v1.json",
        {"book_id": "b", "source_path": str(pdf), "source_sha256": source_sha},
    )
    rows = [
        {
            "eq_id": f"b:p1:e{i:03d}",
            "page": 1,
            "bbox": [0, 0, 10, 10],
            "priority": 1,
            "local_latex": local_latex,
            "source_sha256": source_sha,
            "stage_fingerprint": "equation-extractor-v2-test",
        }
        for i in range(1, n + 1)
    ]
    (work / "equations.v1.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8"
    )


def test_quota_stops_immediately_without_error_rows(tmp_path, monkeypatch):
    work, pdf, _ = _setup(tmp_path, monkeypatch)
    client = FakeClient({1: QuotaExhausted("hết ngày")})
    summary = vision.run_equations(
        str(pdf), book_id="b", client=client, crops_per_request=1
    )
    assert summary["stopped"] == "quota"
    assert summary["requests"] == 1
    rows = [
        json.loads(line)
        for line in (work / "vision.v1.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert [r["status"] for r in rows] == ["ok"]
    assert not any(r["status"] == "error" for r in rows)

    # Chạy lại: chỉ 4 eq còn lại, không làm lại eq đã ok.
    client2 = FakeClient()
    summary2 = vision.run_equations(
        str(pdf), book_id="b", client=client2, crops_per_request=1
    )
    assert len(client2.calls) == 4
    assert summary2["stopped"] is None


def test_error_attempts_capped(tmp_path, monkeypatch):
    work, pdf, _ = _setup(tmp_path, monkeypatch, n=1)
    client = FakeClient({0: ValueError("schema sai")})
    vision.run_equations(str(pdf), book_id="b", client=client, crops_per_request=1)
    rows = [
        json.loads(line)
        for line in (work / "vision.v1.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert rows[-1]["status"] == "error"
    assert rows[-1]["attempts"] == 1

    client2 = FakeClient({0: ValueError("schema sai")})
    vision.run_equations(str(pdf), book_id="b", client=client2, crops_per_request=1)
    rows = [
        json.loads(line)
        for line in (work / "vision.v1.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert rows[-1]["attempts"] == 2

    client3 = FakeClient()
    summary = vision.run_equations(str(pdf), book_id="b", client=client3, crops_per_request=1)
    assert client3.calls == []
    assert summary["todo_before"] == 0


def test_equation_resume_rejects_results_from_replaced_pdf_with_same_book_and_eq_id(tmp_path, monkeypatch):
    work, pdf, sha_a = _setup(tmp_path, monkeypatch, n=1)
    client_a = FakeClient(latex="A_result")
    vision.run_equations(str(pdf), book_id="b", client=client_a, crops_per_request=1)
    assert client_a.calls

    sha_b = _make_pdf(pdf, "Source B is a different document")
    _replace_profile_and_equations(work, pdf, sha_b, n=1, local_latex="y")
    client_b = FakeClient(latex="y")
    summary_b = vision.run_equations(str(pdf), book_id="b", client=client_b, crops_per_request=1)

    assert summary_b["todo_before"] == 1
    assert len(client_b.calls) == 1
    rows = [
        json.loads(line)
        for line in (work / "vision.v1.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert rows[-1]["source_sha256"] == sha_b
    assert rows[-1]["latex"] == "y"
    assert sha_a != sha_b
    assert active_source_sha256("b") == sha_b


def test_vision_refuses_candidates_bound_to_another_pdf(tmp_path, monkeypatch):
    work, pdf, _ = _setup(tmp_path, monkeypatch, n=1)
    sha_b = _make_pdf(pdf, "Replaced PDF")
    _replace_profile_and_equations(work, pdf, sha_b, n=1)
    candidates = [
        json.loads(line)
        for line in (work / "equations.v1.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    candidates[0]["source_sha256"] = "not-the-current-sha"
    (work / "equations.v1.jsonl").write_text(
        json.dumps(candidates[0]) + "\n", encoding="utf-8"
    )

    with pytest.raises(ValueError, match="not bound to the current PDF"):
        vision.run_equations(str(pdf), book_id="b", client=FakeClient())




class FakePageClient:
    def __init__(self, markdown):
        self.markdown = markdown
        self.calls = 0

    def vision_json(self, images, prompt, **kwargs):
        self.calls += 1
        return {"markdown": self.markdown, "confidence": 0.95, "flags": []}


def test_page_vision_resume_and_blocks_are_invalidated_for_replaced_pdf(tmp_path, monkeypatch):
    work, pdf, sha_a = _setup(tmp_path, monkeypatch, n=1)
    client_a = FakePageClient("Vision text from A")
    first = vision.run_pages(str(pdf), book_id="b", client=client_a, page_numbers=[1])
    assert first["done_after"] == 1
    assert client_a.calls == 1

    sha_b = _make_pdf(pdf, "Page content from B")
    write_json(
        work / "profile.v1.json",
        {"book_id": "b", "source_path": str(pdf), "source_sha256": sha_b},
    )
    client_b = FakePageClient("Vision text from B")
    second = vision.run_pages(str(pdf), book_id="b", client=client_b, page_numbers=[1])

    assert second["done_before"] == 0
    assert second["done_after"] == 1
    assert client_b.calls == 1
    blocks_summary = vision.write_page_blocks("b")
    assert blocks_summary["source_sha256"] == sha_b
    blocks = [
        json.loads(line)
        for line in (work / "vision_blocks.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert [row["markdown"] for row in blocks] == ["Vision text from B"]
    assert blocks[0]["source_sha256"] == sha_b
    assert sha_a != sha_b



def test_vision_fingerprint_preserves_model_fallback_priority():
    class Models:
        def __init__(self, ids):
            self.ids = ids

        def models_for(self, task):
            assert task == "vision"
            return [SimpleNamespace(id=value) for value in self.ids]

    first = vision._equation_stage_fingerprint(Models(["model-a", "model-b"]), crops_per_request=4)
    reversed_order = vision._equation_stage_fingerprint(Models(["model-b", "model-a"]), crops_per_request=4)
    assert first != reversed_order
