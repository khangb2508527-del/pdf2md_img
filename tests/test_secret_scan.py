"""B6: quét bí mật và cấm API.txt/.env trong cây dự án."""
from pathlib import Path

from kb.core.secrets import forbidden_key_files, scan_paths, scan_text


def test_scan_finds_planted_openrouter_key(tmp_path):
    (tmp_path / "leak.yaml").write_text("key: sk-or-v1-" + "a" * 32 + "\n", encoding="utf-8")
    hits = scan_paths([tmp_path])
    assert len(hits) == 1
    assert hits[0]["kind"] == "openrouter_key"
    assert "sk-or-v1" not in hits[0]["match"] or hits[0]["match"].endswith("…")


def test_scan_finds_bearer_token(tmp_path):
    (tmp_path / "log.txt").write_text("Authorization: Bearer " + "b" * 30 + "\n", encoding="utf-8")
    kinds = {h["kind"] for h in scan_paths([tmp_path])}
    assert "bearer" in kinds


def test_scan_skips_binary_suffix(tmp_path):
    (tmp_path / "image.png").write_bytes(b"sk-or-v1-" + b"c" * 32)
    assert scan_paths([tmp_path]) == []


def test_scan_text_does_not_echo_full_key():
    hits = scan_text("sk-or-v1-" + "d" * 40)
    assert hits and hits[0]["match"].endswith("…")
    assert len(hits[0]["match"]) <= 13


def test_forbidden_key_files_detected(tmp_path):
    (tmp_path / "API.txt").write_text("nothing", encoding="utf-8")
    (tmp_path / ".env").write_text("X=1", encoding="utf-8")
    found = {Path(p).name for p in forbidden_key_files(tmp_path)}
    assert found == {"API.txt", ".env"}
