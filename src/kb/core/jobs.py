"""SQLite điều phối: pages, jobs, artifacts. Idempotent theo (stage, key)."""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any, Iterable

from .sqlite import connect as sqlite_connect


class JobStore:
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
                CREATE TABLE IF NOT EXISTS pages(
                    page INTEGER PRIMARY KEY,
                    class TEXT,
                    features_json TEXT,
                    status TEXT NOT NULL DEFAULT 'done',
                    confidence REAL NOT NULL DEFAULT 1.0,
                    flags_json TEXT NOT NULL DEFAULT '[]',
                    updated_at REAL NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    stage TEXT NOT NULL,
                    key TEXT NOT NULL,
                    payload_json TEXT,
                    state TEXT NOT NULL DEFAULT 'pending',
                    attempts INTEGER NOT NULL DEFAULT 0,
                    error TEXT,
                    updated_at REAL NOT NULL,
                    UNIQUE(stage, key)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS artifacts(
                    path TEXT PRIMARY KEY,
                    sha256 TEXT,
                    stage TEXT,
                    version TEXT,
                    created_at REAL NOT NULL
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_state ON jobs(state, stage)")
            conn.commit()

    # ---------------------------------------------------------------- pages
    def upsert_page(
        self,
        page: int,
        cls: str | None,
        features: dict[str, Any] | None = None,
        *,
        status: str = "done",
        confidence: float = 1.0,
        flags: Iterable[str] = (),
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO pages(page, class, features_json, status, confidence, flags_json, updated_at)
                VALUES(?,?,?,?,?,?,?)
                ON CONFLICT(page) DO UPDATE SET
                    class=excluded.class, features_json=excluded.features_json,
                    status=excluded.status, confidence=excluded.confidence,
                    flags_json=excluded.flags_json, updated_at=excluded.updated_at
                """,
                (
                    int(page),
                    cls,
                    json.dumps(features or {}, ensure_ascii=False),
                    status,
                    float(confidence),
                    json.dumps(list(flags), ensure_ascii=False),
                    time.time(),
                ),
            )
            conn.commit()

    def upsert_pages(self, rows: Iterable[dict[str, Any]]) -> int:
        n = 0
        now = time.time()
        with self._connect() as conn:
            for r in rows:
                features = {k: v for k, v in r.items() if k not in ("page", "class")}
                conn.execute(
                    """
                    INSERT INTO pages(page, class, features_json, status, confidence, flags_json, updated_at)
                    VALUES(?,?,?,?,?,?,?)
                    ON CONFLICT(page) DO UPDATE SET
                        class=excluded.class, features_json=excluded.features_json,
                        status=excluded.status, confidence=excluded.confidence,
                        flags_json=excluded.flags_json, updated_at=excluded.updated_at
                    """,
                    (
                        int(r["page"]),
                        r.get("class"),
                        json.dumps(features, ensure_ascii=False),
                        r.get("status", "done"),
                        float(r.get("confidence", 1.0)),
                        json.dumps(list(r.get("flags", ())), ensure_ascii=False),
                        now,
                    ),
                )
                n += 1
            conn.commit()
        return n

    def pages_summary(self) -> dict[str, Any]:
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) AS n FROM pages").fetchone()["n"]
            rows = conn.execute(
                "SELECT class, COUNT(*) AS n FROM pages GROUP BY class ORDER BY n DESC"
            ).fetchall()
        return {"pages": int(total), "classes": {r["class"] or "UNKNOWN": int(r["n"]) for r in rows}}

    # ----------------------------------------------------------------- jobs
    def enqueue(self, stage: str, key: str, payload: dict[str, Any] | None = None) -> int:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO jobs(stage, key, payload_json, state, attempts, updated_at) "
                "VALUES(?,?,?, 'pending', 0, ?)",
                (stage, key, json.dumps(payload or {}, ensure_ascii=False), time.time()),
            )
            conn.commit()
            row = conn.execute("SELECT id FROM jobs WHERE stage=? AND key=?", (stage, key)).fetchone()
        return int(row["id"])

    def claim(self, stage: str, key: str, *, max_attempts: int = 3) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE jobs SET state='running', attempts=attempts+1, updated_at=?
                WHERE stage=? AND key=? AND state IN ('pending','failed') AND attempts < ?
                """,
                (time.time(), stage, key, int(max_attempts)),
            )
            conn.commit()
            return (cur.rowcount or 0) > 0

    def complete(self, stage: str, key: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE jobs SET state='done', error=NULL, updated_at=? WHERE stage=? AND key=?",
                (time.time(), stage, key),
            )
            conn.commit()

    def fail(self, stage: str, key: str, error: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE jobs SET state='failed', error=?, updated_at=? WHERE stage=? AND key=?",
                (error[:2000], time.time(), stage, key),
            )
            conn.commit()

    def get_job(self, stage: str, key: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE stage=? AND key=?", (stage, key)).fetchone()
        return dict(row) if row else None

    def counts(self) -> dict[str, int]:
        with self._connect() as conn:
            rows = conn.execute("SELECT state, COUNT(*) AS n FROM jobs GROUP BY state").fetchall()
        return {r["state"]: int(r["n"]) for r in rows}

    def pending(self, stage: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if stage:
                rows = conn.execute(
                    "SELECT * FROM jobs WHERE state='pending' AND stage=? ORDER BY id", (stage,)
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM jobs WHERE state='pending' ORDER BY id").fetchall()
        return [dict(r) for r in rows]

    def status(self) -> dict[str, Any]:
        summary = self.pages_summary()
        summary["jobs"] = self.counts()
        return summary

    # ------------------------------------------------------------ artifacts
    def add_artifact(self, path: str, sha256: str, stage: str, version: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO artifacts(path, sha256, stage, version, created_at) VALUES(?,?,?,?,?)",
                (path, sha256, stage, version, time.time()),
            )
            conn.commit()
