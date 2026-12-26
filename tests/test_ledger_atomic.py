"""B5: reserve_slot nguyên tử, không vượt hạn mức khi chạy song song."""
import threading

from kb.core.ledger import Ledger


def test_two_threads_last_slot_only_one_wins(tmp_path):
    ledger = Ledger(tmp_path / "l.sqlite", {"daily_limit": 10, "reserve": 0})
    for _ in range(9):
        ledger.record(ok=True)
    results = []
    barrier = threading.Barrier(2)

    def worker():
        barrier.wait()
        results.append(ledger.reserve_slot())

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sum(1 for r in results if r is not None) == 1
    assert sum(1 for r in results if r is None) == 1
    assert ledger.used_today() == 10


def test_unsent_slot_is_removed(tmp_path):
    ledger = Ledger(tmp_path / "l.sqlite", {"daily_limit": 10, "reserve": 0})
    slot = ledger.reserve_slot()
    assert slot is not None
    assert ledger.used_today() == 1
    ledger.finish_slot(slot, sent=False)
    assert ledger.used_today() == 0


def test_finished_slot_counts(tmp_path):
    ledger = Ledger(tmp_path / "l.sqlite", {"daily_limit": 10, "reserve": 0})
    slot = ledger.reserve_slot()
    ledger.finish_slot(slot, ok=True, tokens_in=3)
    assert ledger.used_today() == 1


def test_hard_stop_below_daily_limit_is_enforced(tmp_path):
    ledger = Ledger(tmp_path / "hard.sqlite", {"daily_limit": 10, "reserve": 0, "hard_stop": 2})
    assert ledger.reserve_slot() is not None
    assert ledger.reserve_slot() is not None
    assert ledger.reserve_slot() is None
    assert not ledger.can_spend()


def test_pending_counts_but_unsuccessful_finished_does_not_when_configured(tmp_path):
    ledger = Ledger(tmp_path / "fail.sqlite", {"daily_limit": 1, "reserve": 0, "count_failed_attempts": False})
    slot = ledger.reserve_slot()
    assert slot is not None
    assert ledger.used_today() == 1
    assert ledger.reserve_slot() is None
    ledger.finish_slot(slot, ok=False, error_code="http_500")
    assert ledger.used_today() == 0
    assert ledger.reserve_slot() is not None
