"""Test bộ sinh source_review.html: tự chứa, phủ mã nguồn, không lộ file bí mật."""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("source_review", ROOT / "tools" / "source_review.py")
source_review = importlib.util.module_from_spec(spec)
spec.loader.exec_module(source_review)


def test_build_phu_ma_nguon_va_khong_co_secret():
    data = source_review.build()
    paths = {f["path"] for f in data["files"]}

    src_files = sorted((ROOT / "src" / "kb").rglob("*.py"))
    for path in src_files:
        rel = path.relative_to(ROOT).as_posix()
        assert rel in paths, rel

    for name in ("API.txt", ".env", ".openrouter_key"):
        assert name not in {Path(p).name for p in paths}

    assert data["metrics"]["modules"] == len(src_files)
    assert data["metrics"]["commands"] >= 30
    assert data["metrics"]["tests"] >= 38
    assert data["metrics"]["test_functions"] >= 179
    assert data["warnings"] == []

    names = {c["name"] for c in data["commands"]}
    assert {"probe", "structure", "text", "chunk", "index", "release", "qa"} <= names

    cli = next(f for f in data["files"] if f["path"] == "src/kb/cli.py")
    assert cli["module"] == "kb.cli"
    assert cli["lines"] == len((ROOT / "src/kb/cli.py").read_text(encoding="utf-8-sig").splitlines())
    assert any(d["name"] == "main" for d in cli["defs"])

    assert data["graph"]["nodes"] and data["graph"]["edges"]
    assert data["test_files"]
    assert all(t["functions"] for t in data["test_files"])


def test_risk_scan_khong_tu_bat_rule():
    data = source_review.build()
    flagged = {(r["rule"], r["path"], r["line"]) for r in data["risks"]}
    assert not any(path == "tools/source_review.py" and rule in {"shell_true", "verify_false", "input", "todo"}
                   for rule, path, _line in flagged)
    assert any(r["rule"] == "except_exception" for r in data["risks"])
    assert data["metrics"]["high"] <= 5


def test_main_sinh_html_tu_chua(tmp_path, monkeypatch):
    out = tmp_path / "source_review.html"
    data_out = tmp_path / "source_review.json"
    monkeypatch.setattr(source_review, "OUT_HTML", out)
    monkeypatch.setattr(source_review, "OUT_DATA", data_out)

    assert source_review.main([]) == 0
    html = out.read_text(encoding="utf-8")
    data = json.loads(data_out.read_text(encoding="utf-8"))

    assert "Source Review" in html
    assert "const DATA = {" in html
    head = html.split("<body>", 1)[0]
    assert '<script src' not in head
    assert "<link" not in head.lower()
    assert "@import" not in head
    assert 'src="http' not in head
    assert "cdn." not in head
    assert html.count("</script>") == 1
    assert all(tab in html for tab in ("Tổng quan", "Mã nguồn", "Điểm rủi ro", "Kiến trúc", "CLI"))
    assert data["metrics"]["files"] == len(data["files"])
    assert len(data["files"]) >= 100


def test_embed_escape_script_tag():
    data = source_review.build()
    data["files"][0]["text"] = "</script><script>alert(1)</script>"
    html = source_review.render_html(data)
    assert "</script><script>alert(1)" not in html
    assert "\\u003c/script" in html
    payload = html.split("const DATA = ", 1)[1].split(";\nconst BY_PATH", 1)[0]
    parsed = json.loads(payload)
    assert parsed["files"][0]["text"].startswith("</script>")
