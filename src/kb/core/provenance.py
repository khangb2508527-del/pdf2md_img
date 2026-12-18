"""Shared source and stage provenance helpers for reusable extraction artifacts."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .paths import book_work_dir
from .schema import canonical_json, read_json, sha256_file, sha256_text


def artifact_fingerprint(stage: str, config: dict[str, Any], *, version: str) -> str:
    """Stable SHA-256 of an output-affecting stage configuration."""
    return sha256_text(canonical_json({"stage": stage, "version": version, "config": config}))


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
