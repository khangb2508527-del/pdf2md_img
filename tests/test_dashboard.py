"""Dashboard: HTML tự chứa, không tham chiếu mạng, số liệu khớp artifact."""

import importlib.util
import json
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("dashboard", ROOT / "tools" / "dashboard.py")
dashboard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dashboard)


@pytest.fixture
def fixture_books(tmp_path, monkeypatch):
    """Drive dashboard from synthetic artifacts, independent of any user's library."""
    for name in ("src", "schemas", "tests"):
        shutil.copytree(ROOT / name, tmp_path / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.egg-info", "*.pdf"))
    (tmp_path / "library").mkdir()
    books = [{"book_id": "demo-a", "subject": "physics", "pages": 2},
             {"book_id": "demo-b", "subject": "math", "pages": 1}]
    (tmp_path / "library" / "catalog.json").write_text(
        json.dumps({"books": books}), encoding="utf-8")
    for book, n in zip(books, (3, 2)):
        work = tmp_path / "data" / "work" / book["book_id"]
        work.mkdir(parents=True)
        (work / "chunks.v2.jsonl").write_text(
            "".join(json.dumps({"text": "synthetic", "confidence": 0.95}) + "\n"
                    for _ in range(n)), encoding="utf-8")
        (work / "release.v2.json").write_text(
            json.dumps({"chapters": [{"reasons": ["example:1"]}]}), encoding="utf-8")
        (work / "chunk_id_migration.json").write_text(
            json.dumps({"pairs": {"abc": "abc"}}), encoding="utf-8")
    bench = tmp_path / "data" / "bench"
    bench.mkdir()
    (bench / "doctor_after.json").write_text(
        json.dumps({"tests": {"test_functions": 123}}), encoding="utf-8")
    monkeypatch.setattr(dashboard, "ROOT", tmp_path)


def test_dashboard_builds_self_contained_html(tmp_path, monkeypatch, fixture_books):
    html_path = tmp_path / "dashboard.html"
    data_path = tmp_path / "dashboard_data.json"
    monkeypatch.setattr(dashboard, "OUT_HTML", html_path)
    monkeypatch.setattr(dashboard, "OUT_DATA", data_path)

    assert dashboard.main() == 0
    html = html_path.read_text(encoding="utf-8")
    data = json.loads(data_path.read_text(encoding="utf-8"))

    assert "<!doctype html>" in html.lower()
    assert "KB Pipeline Monitor" in html
    assert "http://" not in html and "https://" not in html
    assert "src=\"//" not in html and "@import" not in html
    assert "sk-or-" not in html

    for label in ("Tổng quan", "Pipeline", "Sách", "Chất lượng", "Hoạt động", "Kiến trúc", "Vận hành", "Bản đồ dự án"):
        assert label in html

    assert len(data["books"]) == 2
    assert {b["id"] for b in data["books"]} == {"demo-a", "demo-b"}
    assert data["kpi"]["chunks"] == 5
    assert data["kpi"]["tests"] == 123
    assert len(data["modules"]) == len(list((ROOT / "src" / "kb").glob("**/*.py")))
    assert len(data["tests"]) >= 30
    assert len(data["commands"]) >= 30
    assert len(data["schemas"]) == len(list((ROOT / "schemas").glob("*.json")))
    assert all(b["artifacts"] for b in data["books"])


def test_every_book_has_migration_and_release_reason(tmp_path, monkeypatch, fixture_books):
    monkeypatch.setattr(dashboard, "OUT_HTML", tmp_path / "d.html")
    monkeypatch.setattr(dashboard, "OUT_DATA", tmp_path / "d.json")
    dashboard.main()
    data = json.loads((tmp_path / "d.json").read_text(encoding="utf-8"))
    for book in data["books"]:
        assert book["migration"]["unmatched_old"] == 0
        assert book["migration"]["unmatched_new"] == 0
        assert book["release"]["reasons"], book["id"]
