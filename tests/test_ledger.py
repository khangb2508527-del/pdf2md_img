from __future__ import annotations

import time

from kb.core.ledger import Ledger


def make(tmp_path, **overrides):
    budget = {
        "daily_limit": 10,
        "reserve": 2,
        "soft_stop": 8,
        "hard_stop": 9,
        "count_failed_attempts": True,
    }
    budget.update(overrides)
    return Ledger(tmp_path / "work.sqlite", budget)


def test_budget_and_soft_stop(tmp_path):
    ledger = make(tmp_path)
    for _ in range(7):
        ledger.record(ok=True)
    assert ledger.used_today() == 7
    assert ledger.can_spend() is True
    ledger.record(ok=True)
    assert ledger.used_today() == 8
    assert ledger.can_spend() is False
    assert ledger.batch_should_stop() is True


def test_cache_hit_not_counted(tmp_path):
    ledger = make(tmp_path)
    ledger.record(ok=True)
    ledger.record(cache_hit=True, ok=True)
    assert ledger.used_today() == 1
    assert ledger.cache_hits_today() == 1


def test_failed_attempts_counted(tmp_path):
    ledger = make(tmp_path)
    ledger.record(ok=False, error_code="rate_limited")
    assert ledger.used_today() == 1
    ledger2 = make(tmp_path / "x", count_failed_attempts=False)
    ledger2.record(ok=False, error_code="rate_limited")
    assert ledger2.used_today() == 0


def test_day_boundary(tmp_path):
    ledger = make(tmp_path)
    now = time.time()
    ledger.record(ok=True, ts=now - 86400)
    ledger.record(ok=True, ts=now)
    assert ledger.used_today(now_ts=now) == 1


def test_runtime_limit_lowers_cap(tmp_path):
    ledger = make(tmp_path)
    ledger.set_runtime_limit(5, source="header")
    assert ledger.daily_limit() == 5
    assert ledger.hard_stop() == 5
    status = ledger.status()
    assert status["limit"] == 5
    assert status["runtime_source"] == "header"


def test_record_fields(tmp_path):
    ledger = make(tmp_path)
    ledger.record(
        model="m",
        role="vision",
        book_id="b",
        stage="s6",
        ok=True,
        http_status=200,
        tokens_in=10,
        tokens_out=5,
    )
    status = ledger.status()
    assert status["used"] == 1
    assert status["by_model"][0]["model"] == "m"
    assert status["by_model"][0]["requests"] == 1
