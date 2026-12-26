"""Shared source and stage provenance helpers for reusable extraction artifacts."""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any, Iterable

from .paths import book_work_dir
from .schema import canonical_json, read_json, sha256_file, sha256_text


def artifact_fingerprint(
    stage: str, config: dict[str, Any] | None = None, *, version: str = "1"
) -> str:
    """Stable SHA-256 for output configuration; preserves the v1 encoding."""
    payload = {"stage": stage, "version": version, "config": config or {}}
    return sha256_text(json.dumps(payload, ensure_ascii=False, sort_keys=True,
                                  separators=(",", ":"), allow_nan=False))


@dataclass(frozen=True)
class StageStamp:
    """A reusable artifact must match both source and stage provenance."""
    source_sha256: str
    stage_fingerprint: str

    def stamp(self, row: dict[str, Any]) -> dict[str, Any]:
        return {**row, "source_sha256": self.source_sha256, "stage_fingerprint": self.stage_fingerprint}

    def matches(self, row: dict[str, Any]) -> bool:
        return bool(self.source_sha256 and self.stage_fingerprint
                    and row.get("source_sha256") == self.source_sha256
                    and row.get("stage_fingerprint") == self.stage_fingerprint)


def make_stamp(stage: str, config: dict[str, Any], *, version: str,
               book_id: str, source_path: str | Path) -> StageStamp:
    return StageStamp(verify_source_for_book(book_id, source_path),
                      artifact_fingerprint(stage, config, version=version))


def active_source_sha256(book_id: str) -> str | None:
    """Return the source hash recorded by the current profile, if available."""
    profile_path = book_work_dir(book_id) / "profile.v1.json"
    if not profile_path.is_file():
        return None
    profile = read_json(profile_path)
    value = str(profile.get("source_sha256") or "").strip()
    source_path = str(profile.get("source_path") or "").strip()
    if not value or not source_path or not Path(source_path).is_file():
        return None
    try:
        return value if sha256_file(source_path) == value else None
    except OSError:
        return None


def verify_source_for_book(book_id: str, source_path: str | Path) -> str:
    """Require a supplied source file to match the active book profile exactly."""
    expected = active_source_sha256(book_id)
    if not expected:
        raise ValueError(
            f"Book {book_id!r} has no profile source SHA-256; rerun probe/batch before OCR or Vision."
        )
    path = Path(source_path)
    if not path.is_file():
        raise FileNotFoundError(f"Source PDF does not exist: {path}")
    actual = sha256_file(path)
    if actual != expected:
        raise ValueError(
            f"Source PDF SHA-256 mismatch for {book_id!r}; rerun probe/batch before OCR or Vision."
        )
    return actual


def vision_equation_input_fingerprint(
    equation: dict[str, Any],
    *,
    source_sha256: str,
    stage_fingerprint: str,
) -> str:
    """Bind one Vision result to its source, candidate geometry and local hint."""
    payload = {
        "source_sha256": source_sha256,
        "stage_fingerprint": stage_fingerprint,
        "eq_id": str(equation.get("eq_id") or ""),
        "page": int(equation.get("page") or 0),
        "bbox": [round(float(v), 3) for v in (equation.get("bbox") or [])],
        "priority": int(equation.get("priority") or 4),
        "local_latex": str(equation.get("local_latex") or ""),
        "equation_stage_fingerprint": str(equation.get("stage_fingerprint") or ""),
    }
    return sha256_text(canonical_json(payload))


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
    invalid = sorted(
        {int(row.get("page") or 0) for row in updated} - selected
    )
    if invalid:
        raise ValueError(f"Updated rows contain unselected pages: {invalid}")

    stamp = StageStamp(source_sha256, stage_fingerprint or "")
    if not selected or not stamp.matches({
        "source_sha256": previous_source_sha256,
        "stage_fingerprint": previous_stage_fingerprint,
    }):
        return _ordered(updated)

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
