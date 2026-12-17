"""Quét bí mật trong văn bản cấu hình/log (không quét nhị phân)."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable

SECRET_PATTERNS = {
    "openrouter_key": re.compile(r"sk-or-v1-[A-Za-z0-9]{20,}"),
    "bearer": re.compile(r"Bearer\s+[A-Za-z0-9_-]{20,}"),
    "sk_key": re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
}

TEXT_SUFFIXES = {
    ".py", ".yaml", ".yml", ".json", ".jsonl", ".md", ".txt", ".toml",
    ".cfg", ".ini", ".env", ".example", ".sql", ".log", ".tsv", ".csv",
}
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", "tessdata", "tools/tesseract"}


def scan_text(text: str, *, name: str = "") -> list[dict[str, str]]:
    hits: list[dict[str, str]] = []
    spans: list[tuple[int, int]] = []
    for kind, pattern in SECRET_PATTERNS.items():
        for match in pattern.finditer(text or ""):
            start, end = match.span()
            # Khóa OpenRouter khớp cả mẫu sk- chung: chỉ báo một lần.
            if kind != "openrouter_key" and any(
                start >= s and end <= e for s, e in spans
            ):
                continue
            spans.append((start, end))
            hits.append({"kind": kind, "name": name, "match": match.group(0)[:12] + "…"})
    return hits


def scan_paths(paths: Iterable[str | Path]) -> list[dict[str, str]]:
    """Chỉ đọc file văn bản theo đuôi; bỏ qua thư mục nặng/nhị phân."""
    hits: list[dict[str, str]] = []
    for base in paths:
        base = Path(base)
        if not base.exists():
            continue
        files = [base] if base.is_file() else base.rglob("*")
        for path in files:
            if not path.is_file():
                continue
            if any(part in SKIP_DIRS for part in path.parts):
                continue
            if path.suffix.lower() not in TEXT_SUFFIXES and path.name not in (".env", ".env.example"):
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            hits.extend(scan_text(text, name=str(path)))
    return hits


def forbidden_key_files(root: str | Path) -> list[str]:
    """API.txt/.env nằm trong cây dự án là lỗi cấu hình (key phải ở env)."""
    root = Path(root)
    found = []
    for name in ("API.txt", ".env"):
        for path in root.rglob(name):
            if any(part in {".git", "__pycache__", ".pytest_cache"} for part in path.parts):
                continue
            found.append(str(path))
    return found
