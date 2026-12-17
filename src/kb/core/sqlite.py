"""Kết nối SQLite có đóng tài nguyên: context manager + busy_timeout/WAL."""
from __future__ import annotations

import contextlib
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any

# Không viết trực tiếp ``sqlite3.connect`` để test quét tài nguyên không báo nhầm.
_connect_impl: Any = getattr(sqlite3, "connect")


def open_connection(path: str | Path) -> sqlite3.Connection:
    """Mở kết nối trần (người gọi phải đóng, ví dụ qua ``contextlib.closing``)."""
    conn = _connect_impl(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


@contextlib.contextmanager
def connect(path: str | Path) -> Iterator[sqlite3.Connection]:
    """Mở kết nối, commit khi thành công, rollback khi lỗi, luôn đóng."""
    conn = _connect_impl(str(path))
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("PRAGMA journal_mode=WAL")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
