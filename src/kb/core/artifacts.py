"""Helpers for safe, page-scoped artifact updates."""
from __future__ import annotations

import hashlib
import json
from typing import Any, Iterable


def artifact_fingerprint(
    stage: str,
    *,
    config: dict[str, Any] | None = None,
    version: str = "1",
) -> str:
    """Return a stable fingerprint for every output-affecting stage input."""
    payload = {"stage": stage, "version": version, "config": config or {}}
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def merge_page_scoped_rows(
    existing_rows: Iterable[dict[str, Any]],
    updated_rows: Iterable[dict[str, Any]],
    *,
    selected_pages: Iterable[int] | None,
    source_sha256: str,
    previous_source_sha256: str | None,
    stage_fingerprint: str | None = None,
    previous_stage_fingerprint: str | None = None,
) -> list[dict[str, Any]]:
    """Replace selected pages while preserving other pages only for the same source.

    A missing or different source hash or stage fingerprint disables preservation.
    Passing selected_pages=None means a full-book replacement.
    """
    updated = [dict(row) for row in updated_rows]
    if selected_pages is None:
        return _ordered(updated)

    selected = {int(page) for page in selected_pages}
    if (
        not selected
        or not source_sha256
        or previous_source_sha256 != source_sha256
        or not stage_fingerprint
        or previous_stage_fingerprint != stage_fingerprint
    ):
        return _ordered(updated)

    invalid = sorted(
        {int(row.get("page") or 0) for row in updated} - selected
    )
    if invalid:
        raise ValueError(f"Updated rows contain unselected pages: {invalid}")

    kept = [
        dict(row)
        for row in existing_rows
        if int(row.get("page") or 0) not in selected
    ]
    return _ordered([*kept, *updated])


def _ordered(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    def key(row: dict[str, Any]) -> tuple[Any, ...]:
        page = int(row.get("page") or 0)
        order = row.get("block")
        if order is None:
            order = row.get("index")
        if order is None:
            order = row.get("priority")
        if order is None:
            order = 0
        bbox = row.get("bbox") or []
        y = float(bbox[1]) if len(bbox) > 1 else 0.0
        identifier = str(row.get("eq_id") or row.get("fig_id") or "")
        return page, int(order), y, identifier

    return sorted(rows, key=key)
