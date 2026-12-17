"""A5: resume vision theo status/attempts, dừng ngay khi hết quota."""
import json
from pathlib import Path

import pytest

from kb.core.errors import QuotaExhausted
from kb.pdf2md import vision


class FakeClient:
    def __init__(self, fail=None):
        self.calls = []
        self.fail = fail or {}

    def vision_json(self, images, prompt, **kwargs):
        index = len(self.calls)
        self.calls.append(images)
        exc = self.fail.get(index)
        if exc is not None:
            raise exc
        return {"items": [{"index": 1, "latex": "x", "confidence": 1.0}]}


def _setup(tmp_path, monkeypatch, n=5):
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.setattr(vision, "book_work_dir", lambda book_id: work)
    monkeypatch.setattr(vision, "crop_pdf", lambda *a, **k: work / "crop.jpg")
    rows = [
        {
            "eq_id": f"b:p1:e{i:03d}",
            "page": 1,
            "bbox": [0, 0, 10, 10],
            "priority": 1,
            "local_latex": "x",
        }
        for i in range(1, n + 1)
    ]
    (work / "equations.v1.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8"
    )
    return work


def test_quota_stops_immediately_without_error_rows(tmp_path, monkeypatch):
    work = _setup(tmp_path, monkeypatch)
    client = FakeClient({1: QuotaExhausted("hết ngày")})
    summary = vision.run_equations(
        "book.pdf", book_id="b", client=client, crops_per_request=1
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
        "book.pdf", book_id="b", client=client2, crops_per_request=1
    )
    assert len(client2.calls) == 4
    assert summary2["stopped"] is None


def test_error_attempts_capped(tmp_path, monkeypatch):
    work = _setup(tmp_path, monkeypatch, n=1)
    client = FakeClient({0: ValueError("schema sai")})
    vision.run_equations("book.pdf", book_id="b", client=client, crops_per_request=1)
    rows = [
        json.loads(line)
        for line in (work / "vision.v1.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert rows[-1]["status"] == "error"
    assert rows[-1]["attempts"] == 1

    client2 = FakeClient({0: ValueError("schema sai")})
    vision.run_equations("book.pdf", book_id="b", client=client2, crops_per_request=1)
    rows = [
        json.loads(line)
        for line in (work / "vision.v1.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert rows[-1]["attempts"] == 2

    client3 = FakeClient()
    summary = vision.run_equations("book.pdf", book_id="b", client=client3, crops_per_request=1)
    assert client3.calls == []
    assert summary["todo_before"] == 0
