from __future__ import annotations

import pytest

from kb.core.artifacts import merge_page_scoped_rows


def test_full_run_replaces_all_previous_rows():
    old = [{"page": 1, "block": 0}, {"page": 2, "block": 0}]
    new = [{"page": 1, "block": 0, "markdown": "fresh"}]

    result = merge_page_scoped_rows(
        old,
        new,
        selected_pages=None,
        source_sha256="same",
        previous_source_sha256="same",
    )

    assert result == new


def test_partial_run_preserves_only_unselected_pages_for_same_source():
    old = [{"page": 1, "block": 0}, {"page": 2, "block": 0}, {"page": 3, "block": 0}]
    new = [{"page": 2, "block": 0, "markdown": "updated"}]

    result = merge_page_scoped_rows(
        old,
        new,
        selected_pages=[2],
        source_sha256="same",
        previous_source_sha256="same",
    )

    assert [(r["page"], r.get("markdown")) for r in result] == [
        (1, None),
        (2, "updated"),
        (3, None),
    ]


def test_partial_run_does_not_preserve_rows_from_another_source():
    old = [{"page": 1, "block": 0}, {"page": 2, "block": 0}, {"page": 3, "block": 0}]
    new = [{"page": 2, "block": 0, "markdown": "pdf-b"}]

    result = merge_page_scoped_rows(
        old,
        new,
        selected_pages=[2],
        source_sha256="pdf-b",
        previous_source_sha256="pdf-a",
    )

    assert result == new


def test_partial_run_without_prior_source_hash_fails_safe():
    old = [{"page": 1, "block": 0}, {"page": 2, "block": 0}]
    new = [{"page": 2, "block": 0, "markdown": "fresh"}]

    result = merge_page_scoped_rows(
        old,
        new,
        selected_pages=[2],
        source_sha256="current",
        previous_source_sha256=None,
    )

    assert result == new


def test_partial_run_rejects_rows_outside_selected_pages():
    with pytest.raises(ValueError, match="unselected pages"):
        merge_page_scoped_rows(
            [],
            [{"page": 3, "block": 0}],
            selected_pages=[2],
            source_sha256="same",
            previous_source_sha256="same",
        )
