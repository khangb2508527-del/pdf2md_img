from __future__ import annotations

from kb.core.jobs import JobStore


def test_job_is_idempotent(tmp_path):
    store = JobStore(tmp_path / "work.sqlite")
    first = store.enqueue("s1", "page:1", {"page": 1})
    second = store.enqueue("s1", "page:1", {"page": 1})
    assert first == second
    assert store.counts() == {"pending": 1}


def test_claim_complete_and_no_repeat(tmp_path):
    store = JobStore(tmp_path / "work.sqlite")
    store.enqueue("s1", "page:1")
    assert store.claim("s1", "page:1") is True
    assert store.claim("s1", "page:1") is False
    store.complete("s1", "page:1")
    assert store.claim("s1", "page:1") is False
    assert store.get_job("s1", "page:1")["state"] == "done"


def test_attempt_cap(tmp_path):
    store = JobStore(tmp_path / "work.sqlite")
    store.enqueue("s1", "page:1")
    assert store.claim("s1", "page:1", max_attempts=2) is True
    store.fail("s1", "page:1", "boom")
    assert store.claim("s1", "page:1", max_attempts=2) is True
    store.fail("s1", "page:1", "boom")
    assert store.claim("s1", "page:1", max_attempts=2) is False
    assert store.get_job("s1", "page:1")["attempts"] == 2


def test_pages_upsert_and_status(tmp_path):
    store = JobStore(tmp_path / "work.sqlite")
    store.upsert_pages(
        [
            {"page": 1, "class": "TEXT", "chars": 10},
            {"page": 2, "class": "FIGURE", "imgs": 3},
        ]
    )
    store.upsert_page(1, "MATH", {"chars": 20})
    status = store.status()
    assert status["pages"] == 2
    assert status["classes"] == {"MATH": 1, "FIGURE": 1}
