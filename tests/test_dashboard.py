"""Dashboard: HTML tự chứa, không tham chiếu mạng, số liệu khớp artifact."""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("dashboard", ROOT / "tools" / "dashboard.py")
dashboard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dashboard)


def test_dashboard_builds_self_contained_html(tmp_path, monkeypatch):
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

    assert len(data["books"]) == 4
    assert {b["id"] for b in data["books"]} == {"serway-9", "hoa-dai-cuong-1", "dong-hoc-chat-diem", "ktct-mac-lenin"}
    # 2435 + 9 chunk mới sau khi tách chương thật (Hóa +4, KTCT +4, Động học +1) ở P2.
    assert data["kpi"]["chunks"] == 2444
    assert data["kpi"]["tests"] >= 100
    assert len(data["modules"]) == len(list((ROOT / "src" / "kb").glob("**/*.py")))
    assert len(data["tests"]) >= 30
    assert len(data["commands"]) >= 30
    assert len(data["schemas"]) == len(list((ROOT / "schemas").glob("*.json")))
    assert all(b["artifacts"] for b in data["books"])


def test_every_book_has_migration_and_release_reason(tmp_path, monkeypatch):
    monkeypatch.setattr(dashboard, "OUT_HTML", tmp_path / "d.html")
    monkeypatch.setattr(dashboard, "OUT_DATA", tmp_path / "d.json")
    dashboard.main()
    data = json.loads((tmp_path / "d.json").read_text(encoding="utf-8"))
    for book in data["books"]:
        # Mọi chunk cũ phải có đích (kể cả khi tách chương làm tăng số chunk mới).
        assert book["migration"]["unmatched_old"] == 0
        assert book["migration"]["matched"] > 0
        # Chunk mới không có nguồn cũ chỉ hợp lệ khi số chunk mới > cũ (biên chương đổi).
        assert book["migration"]["unmatched_new"] == 0 or book["migration"]["new_chunks"] > book["migration"]["old_chunks"]
        # Sách còn flagged/errata phải nêu lý do; auto_clean (vd KTCT sau tách chương) có thể rỗng.
        if book["release"].get("status") in ("flagged", "errata"):
            assert book["release"]["reasons"], book["id"]
