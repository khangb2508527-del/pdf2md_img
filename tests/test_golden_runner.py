"""Bộ golden: logic chấm điểm, case local bị thiếu, và chạy pipeline thật trên PDF tổng hợp."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from kb.golden import runner
from kb.golden.runner import Artifacts, evaluate_check, load_cases, norm, run_golden

CASES = Path(__file__).resolve().parent / "golden" / "cases"


def _art(**kw):
    base = dict(
        book_id="x",
        profile={"pages": [{"page": 1, "class": "TEXT"}]},
        blocks=[
            {"page": 1, "block": 0, "kind": "math", "plain": "hello  v = s/t"},
            {"page": 1, "block": 1, "kind": "text", "plain": "second"},
        ],
        figures=[{"page": 1, "number": "1.1", "caption": "Figure 1.1 A grid"}],
        release={"status": "flagged", "totals": {"image_only_pages": 2}},
        batch_row={"status": "review"},
    )
    base.update(kw)
    return Artifacts(**base)


@pytest.mark.parametrize(
    "check,expected",
    [
        ({"type": "page_class", "page": 1, "equals": "TEXT"}, "pass"),
        ({"type": "page_class", "page": 1, "equals": "BLANK"}, "fail"),
        ({"type": "text_contains", "page": 1, "text": "hello v = s/t"}, "pass"),  # khoảng trắng được chuẩn hóa
        ({"type": "text_contains", "page": 1, "text": "absent"}, "fail"),
        ({"type": "text_absent", "page": 1, "text": "absent"}, "pass"),
        ({"type": "text_absent", "page": 1, "text": "second"}, "fail"),
        ({"type": "order", "page": 1, "texts": ["hello", "second"]}, "pass"),
        ({"type": "order", "page": 1, "texts": ["second", "hello"]}, "fail"),
        ({"type": "order", "page": 1, "texts": ["hello", "missing"]}, "fail"),
        ({"type": "block_kind_not", "page": 1, "contains": "hello", "kinds": ["math"]}, "fail"),
        ({"type": "block_kind_not", "page": 1, "contains": "second", "kinds": ["math"]}, "pass"),
        ({"type": "block_kind_not", "page": 1, "contains": "nothing", "kinds": ["math"]}, "fail"),
        ({"type": "figure_count", "page": 1, "min": 1, "max": 1}, "pass"),
        ({"type": "figure_count", "page": 2, "min": 1}, "fail"),
        ({"type": "figure_caption", "number": "1.1", "contains": "A grid"}, "pass"),
        ({"type": "figure_caption", "number": "9.9"}, "fail"),
        ({"type": "release_not_clean"}, "pass"),
        ({"type": "release_total_min", "field": "image_only_pages", "min": 2}, "pass"),
        ({"type": "release_total_min", "field": "image_only_pages", "min": 3}, "fail"),
        ({"type": "batch_ok"}, "pass"),
    ],
)
def test_check_types(check, expected):
    assert evaluate_check(_art(), {"id": "c", **check})["status"] == expected


def test_clean_release_is_rejected_by_honesty_check():
    for status in ("auto_clean", "verified"):
        art = _art(release={"status": status, "totals": {}})
        assert evaluate_check(art, {"id": "c", "type": "release_not_clean"})["status"] == "fail"


def test_known_issue_is_expected_to_fail_and_flags_when_fixed():
    failing = {"id": "c", "type": "page_class", "page": 1, "equals": "BLANK", "known_issue": "ghi chú"}
    assert evaluate_check(_art(), failing)["status"] == "known"
    passing = {"id": "c", "type": "page_class", "page": 1, "equals": "TEXT", "known_issue": "ghi chú"}
    assert evaluate_check(_art(), passing)["status"] == "fixed"


def test_unknown_check_type_is_an_error():
    with pytest.raises(ValueError):
        evaluate_check(_art(), {"id": "c", "type": "nope"})


def test_malformed_check_fails_instead_of_crashing():
    assert evaluate_check(_art(), {"id": "c", "type": "page_class"})["status"] == "fail"


def test_norm_collapses_whitespace_and_unicode_forms():
    assert norm("a \n b") == "a b"
    assert norm("e\u0301") == norm("\u00e9")


def test_bundled_cases_are_wellformed_and_unique():
    cases = load_cases(CASES)
    assert {c["id"] for c in cases} >= {"plain-text", "scanned-page", "serway-9"}
    for case in cases:
        assert case["checks"], case["id"]
        ids = [c["id"] for c in case["checks"]]
        assert len(ids) == len(set(ids)), case["id"]
        assert all(c["type"] in runner.CHECKS for c in case["checks"]), case["id"]
        assert ("generator" in case["source"]) != ("local" in case["source"])


def test_duplicate_case_ids_are_rejected(tmp_path):
    for name in ("a.json", "b.json"):
        (tmp_path / name).write_text(json.dumps({"id": "same", "source": {"generator": "plain_text"}, "checks": []}))
    with pytest.raises(ValueError):
        load_cases(tmp_path)


def test_missing_local_pdf_is_skipped_never_passed(tmp_path):
    only = tmp_path / "cases"
    only.mkdir()
    (only / "local.json").write_text(json.dumps({"id": "local", "source": {"local": {"name": "missing.pdf"}}, "checks": [{"id": "b", "type": "batch_ok"}]}))
    report = run_golden(only, pdf_dir=tmp_path)
    assert report["cases"][0]["status"] == "skipped" and report["totals"]["pass"] == 0 and report["ok"]
    strict = run_golden(only, pdf_dir=tmp_path, require_local=True)
    assert strict["cases"][0]["status"] == "fail" and not strict["ok"]


def test_local_pdf_is_found_by_sha256(tmp_path):
    pdf = tmp_path / "renamed.pdf"
    pdf.write_bytes(b"%PDF-1.4 demo" + b"0" * 2000)
    found, _ = runner.find_local_pdf({"name": "other.pdf", "sha256": runner._sha256(pdf)}, tmp_path)
    assert found == pdf
    missing, why = runner.find_local_pdf({"name": "x.pdf", "sha256": "0" * 64}, tmp_path)
    assert missing is None and why


def test_pipeline_on_synthetic_pdfs_meets_golden_expectations():
    report = run_golden(CASES, only={"plain-text", "two-columns", "scanned-page", "figure-with-caption", "blank-page", "short-text-page"})
    detail = [(r["id"], c["id"], c["detail"]) for r in report["cases"] for c in r["checks"] if c["status"] in ("fail", "fixed")]
    assert report["ok"], detail
    assert report["totals"]["pass"] == 6
