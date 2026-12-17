"""Đường dẫn chuẩn của project, có thể override bằng biến môi trường."""
from __future__ import annotations

import os
from pathlib import Path


def project_root() -> Path:
    """Gốc project: env KB_ROOT, hoặc thư mục chứa src/kb."""
    env = os.environ.get("KB_ROOT")
    if env:
        return Path(env).expanduser().resolve()
    # .../src/kb/core/paths.py -> parents[3] = project root
    return Path(__file__).resolve().parents[3]


ROOT = project_root()


def _env_path(name: str, default: Path) -> Path:
    value = os.environ.get(name)
    return Path(value).expanduser().resolve() if value else default


DATA_DIR = _env_path("KB_DATA", ROOT / "data")
CONFIG_DIR = _env_path("KB_CONFIG", ROOT / "configs")
SCHEMA_DIR = _env_path("KB_SCHEMA", ROOT / "schemas")
LIBRARY_DIR = _env_path("KB_LIBRARY", ROOT / "library")
WORK_DIR = DATA_DIR / "work"
CACHE_DIR = DATA_DIR / "cache"
LOG_DIR = DATA_DIR / "logs"
BENCH_DIR = DATA_DIR / "bench"
TESTS_DIR = ROOT / "tests"
GOLDEN_DIR = TESTS_DIR / "golden"


def ensure_dirs() -> None:
    for d in (DATA_DIR, WORK_DIR, CACHE_DIR, LOG_DIR, BENCH_DIR, LIBRARY_DIR):
        d.mkdir(parents=True, exist_ok=True)


def book_work_dir(book_id: str) -> Path:
    d = WORK_DIR / book_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def profile_path(book_id: str) -> Path:
    return book_work_dir(book_id) / "profile.v1.json"


def work_db_path(book_id: str) -> Path:
    return book_work_dir(book_id) / "work.sqlite"


def catalog_cache_path() -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return CACHE_DIR / "openrouter_models.json"


def global_cache_path() -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return CACHE_DIR / "kb_cache.sqlite"
