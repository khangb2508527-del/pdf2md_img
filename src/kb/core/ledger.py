"""Ledger SQLite: đếm request theo ngày UTC, hạn mức, cache hit."""
from __future__ import annotations

import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .schema import utc_today
from .sqlite import connect as sqlite_connect, open_connection


class Ledger:
    def __init__(self, db_path: str | Path, budget: dict[str, Any], provider: str = "openrouter"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.budget = dict(budget or {})
        self.provider = provider
        self.runtime_limit: int | None = None
        self.runtime_source: str | None = None
        self._init()

    # ------------------------------------------------------------------ db
    def _connect(self):
        return sqlite_connect(self.db_path)

    def _init(self) -> None:
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS api_calls(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL NOT NULL,
                    day TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT,
                    role TEXT,
                    book_id TEXT,
                    stage TEXT,
                    ok INTEGER NOT NULL,
                    http_status INTEGER,
                    cache_hit INTEGER NOT NULL DEFAULT 0,
                    tokens_in INTEGER NOT NULL DEFAULT 0,
                    tokens_out INTEGER NOT NULL DEFAULT 0,
                    cost REAL NOT NULL DEFAULT 0,
                    error_code TEXT,
                    request_sent INTEGER NOT NULL DEFAULT 1
                )
                """
            )
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(api_calls)")}
            if "request_sent" not in columns:
                conn.execute("ALTER TABLE api_calls ADD COLUMN request_sent INTEGER NOT NULL DEFAULT 1")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_api_day ON api_calls(day, provider)")
            conn.commit()

    # --------------------------------------------------------------- limits
    def set_runtime_limit(self, limit: int | None, source: str | None = None) -> None:
        self.runtime_limit = int(limit) if limit is not None else None
        self.runtime_source = source

    def daily_limit(self) -> int:
        configured = int(self.budget.get("daily_limit", 1000))
        if self.runtime_limit is None:
            return configured
        return min(configured, int(self.runtime_limit))

    def reserve(self) -> int:
        return int(self.budget.get("reserve", 100))

    def soft_stop(self) -> int:
        configured = int(self.budget.get("soft_stop", 900))
        return min(configured, self.daily_limit() - self.reserve())

    def hard_stop(self) -> int:
        configured = int(self.budget.get("hard_stop", 950))
        return min(configured, self.daily_limit())

    def count_failed(self) -> bool:
        return bool(self.budget.get("count_failed_attempts", True))

    def spend_limit(self) -> int:
        """Maximum usable request slots, honoring both the reserve and hard cap."""
        return max(0, min(self.daily_limit() - self.reserve(), self.hard_stop()))

    def _counted_clause(self) -> str:
        # Pending reservations count even when completed failures don't.
        return "" if self.count_failed() else " AND (ok=1 OR request_sent=0)"

    # --------------------------------------------------------------- record
    def record(
        self,
        *,
        provider: str | None = None,
        model: str | None = None,
        role: str | None = None,
        book_id: str | None = None,
        stage: str | None = None,
        ok: bool = True,
        http_status: int | None = None,
        cache_hit: bool = False,
        tokens_in: int = 0,
        tokens_out: int = 0,
        cost: float = 0.0,
        error_code: str | None = None,
        ts: float | None = None,
    ) -> int:
        ts = float(ts if ts is not None else time.time())
        day = utc_today(ts)
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO api_calls(ts, day, provider, model, role, book_id, stage, ok,
                                      http_status, cache_hit, tokens_in, tokens_out, cost, error_code)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    ts,
                    day,
                    provider or self.provider,
                    model,
                    role,
                    book_id,
                    stage,
                    int(bool(ok)),
                    http_status,
                    int(bool(cache_hit)),
                    int(tokens_in or 0),
                    int(tokens_out or 0),
                    float(cost or 0),
                    error_code,
                ),
            )
            conn.commit()
            return int(cur.lastrowid)

    # ------------------------------------------------------- atomic reserve
    def _reserved_today(self, conn: sqlite3.Connection, day: str, provider: str) -> int:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM api_calls WHERE day=? AND provider=? AND cache_hit=0" + self._counted_clause(),
            (day, provider),
        ).fetchone()
        return int(row["n"] if row else 0)

    def reserve_slot(
        self,
        *,
        provider: str | None = None,
        model: str | None = None,
        role: str | None = None,
        stage: str | None = None,
        now_ts: float | None = None,
    ) -> int | None:
        """Giữ một suất trong giao dịch BEGIN IMMEDIATE; trả id hoặc None nếu hết hạn mức."""
        ts = float(now_ts if now_ts is not None else time.time())
        day = utc_today(ts)
        provider = provider or self.provider
        conn = open_connection(self.db_path)
        try:
            conn.execute("BEGIN IMMEDIATE")
            used = self._reserved_today(conn, day, provider)
            if used >= self.spend_limit():
                conn.rollback()
                return None
            cur = conn.execute(
                """
                INSERT INTO api_calls(ts, day, provider, model, role, stage, ok,
                                      http_status, cache_hit, tokens_in, tokens_out, cost,
                                      error_code, request_sent)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (ts, day, provider, model, role, stage, 0, None, 0, 0, 0, 0.0, None, 0),
            )
            conn.commit()
            return int(cur.lastrowid)
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def finish_slot(
        self,
        slot_id: int,
        *,
        ok: bool = True,
        http_status: int | None = None,
        tokens_in: int = 0,
        tokens_out: int = 0,
        cost: float = 0.0,
        error_code: str | None = None,
        sent: bool = True,
    ) -> None:
        """Chốt suất: ``sent=False`` (gate/key lỗi trước khi gửi) xóa dòng, không tính hạn mức."""
        with self._connect() as conn:
            if not sent:
                conn.execute("DELETE FROM api_calls WHERE id=? AND request_sent=0", (slot_id,))
                return
            conn.execute(
                """
                UPDATE api_calls SET ok=?, http_status=?, tokens_in=?, tokens_out=?,
                       cost=?, error_code=?, request_sent=1 WHERE id=? AND request_sent=0
                """,
                (int(bool(ok)), http_status, int(tokens_in or 0), int(tokens_out or 0),
                 float(cost or 0), error_code, slot_id),
            )
            conn.commit()

    # ---------------------------------------------------------------- usage
    def used_today(self, provider: str | None = None, *, now_ts: float | None = None) -> int:
        day = utc_today(now_ts)
        provider = provider or self.provider
        clause = "day=? AND provider=? AND cache_hit=0"
        params: list[Any] = [day, provider]
        clause += self._counted_clause()
        with self._connect() as conn:
            row = conn.execute(f"SELECT COUNT(*) AS n FROM api_calls WHERE {clause}", params).fetchone()
        return int(row["n"] if row else 0)

    def cache_hits_today(self, provider: str | None = None, *, now_ts: float | None = None) -> int:
        day = utc_today(now_ts)
        provider = provider or self.provider
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS n FROM api_calls WHERE day=? AND provider=? AND cache_hit=1",
                (day, provider),
            ).fetchone()
        return int(row["n"] if row else 0)

    def remaining(self, provider: str | None = None, *, now_ts: float | None = None) -> int:
        return max(0, self.daily_limit() - self.used_today(provider, now_ts=now_ts))

    def can_spend(self, provider: str | None = None, *, now_ts: float | None = None) -> bool:
        return self.used_today(provider, now_ts=now_ts) < self.spend_limit()

    def batch_should_stop(self, provider: str | None = None, *, now_ts: float | None = None) -> bool:
        return self.used_today(provider, now_ts=now_ts) >= self.soft_stop()

    # --------------------------------------------------------------- status
    def reset_local(self, now: datetime | None = None) -> datetime:
        """Lần reset kế tiếp: 00:00 UTC, hiển thị theo giờ máy."""
        now = now or datetime.now(timezone.utc)
        next_utc = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        return next_utc.astimezone()

    def status(self, provider: str | None = None, *, now_ts: float | None = None) -> dict[str, Any]:
        provider = provider or self.provider
        used = self.used_today(provider, now_ts=now_ts)
        limit = self.daily_limit()
        reserve = self.reserve()
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT model, role, COUNT(*) AS n FROM api_calls "
                "WHERE day=? AND provider=? AND cache_hit=0 GROUP BY model, role ORDER BY n DESC",
                (utc_today(now_ts), provider),
            ).fetchall()
        by_model = [{"model": r["model"], "role": r["role"], "requests": r["n"]} for r in rows]
        return {
            "provider": provider,
            "day_utc": utc_today(now_ts),
            "used": used,
            "cache_hits": self.cache_hits_today(provider, now_ts=now_ts),
            "limit": limit,
            "configured_limit": int(self.budget.get("daily_limit", 1000)),
            "runtime_limit": self.runtime_limit,
            "runtime_source": self.runtime_source,
            "reserve": reserve,
            "usable": self.spend_limit(),
            "remaining": max(0, limit - used),
            "soft_stop": self.soft_stop(),
            "hard_stop": self.hard_stop(),
            "reset_local": self.reset_local().strftime("%Y-%m-%d %H:%M:%S %Z"),
            "can_spend": used < self.spend_limit(),
            "by_model": by_model,
        }
