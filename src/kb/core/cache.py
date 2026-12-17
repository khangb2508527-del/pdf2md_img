"""Cache JSON trong SQLite, khóa bằng SHA-256 canonical."""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any

from .schema import canonical_json, sha256_text
from .sqlite import connect as sqlite_connect


def cache_key(*parts: Any, **kwargs: Any) -> str:
    payload = {"parts": list(parts), "kwargs": kwargs}
    return sha256_text(canonical_json(payload))


class Cache:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    def _connect(self):
        return sqlite_connect(self.db_path)

    def _init(self) -> None:
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS cache(
                    key TEXT PRIMARY KEY,
                    value_json TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    expires_at REAL,
                    stage TEXT,
                    model TEXT
                )
                """
            )
            conn.commit()

    def get(self, key: str, *, now_ts: float | None = None) -> Any | None:
        now = float(now_ts if now_ts is not None else time.time())
        with self._connect() as conn:
            row = conn.execute(
                "SELECT value_json, expires_at FROM cache WHERE key=?", (key,)
            ).fetchone()
            if row is None:
                return None
            if row["expires_at"] is not None and float(row["expires_at"]) <= now:
                conn.execute("DELETE FROM cache WHERE key=?", (key,))
                conn.commit()
                return None
        try:
            return json.loads(row["value_json"])
        except json.JSONDecodeError:
            with self._connect() as conn:
                conn.execute("DELETE FROM cache WHERE key=?", (key,))
                conn.commit()
            return None

    def put(
        self,
        key: str,
        value: Any,
        *,
        ttl: int | float | None = None,
        stage: str | None = None,
        model: str | None = None,
    ) -> None:
        now = time.time()
        expires = now + float(ttl) if ttl is not None else None
        payload = canonical_json(value)
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO cache(key, value_json, created_at, expires_at, stage, model) "
                "VALUES(?,?,?,?,?,?) "
                "ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, "
                "created_at=excluded.created_at, expires_at=excluded.expires_at, "
                "stage=excluded.stage, model=excluded.model",
                (key, payload, now, expires, stage, model),
            )
            conn.commit()

    def delete(self, key: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM cache WHERE key=?", (key,))
            conn.commit()

    def prune(self, *, now_ts: float | None = None) -> int:
        now = float(now_ts if now_ts is not None else time.time())
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM cache WHERE expires_at IS NOT NULL AND expires_at <= ?", (now,))
            conn.commit()
            return int(cur.rowcount or 0)

    def clear(self) -> int:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM cache")
            conn.commit()
            return int(cur.rowcount or 0)

    def stats(self) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS n, COALESCE(SUM(LENGTH(value_json)),0) AS bytes FROM cache").fetchone()
            expired = conn.execute(
                "SELECT COUNT(*) AS n FROM cache WHERE expires_at IS NOT NULL AND expires_at <= ?",
                (time.time(),),
            ).fetchone()
        return {"entries": int(row["n"]), "bytes": int(row["bytes"]), "expired": int(expired["n"])}
