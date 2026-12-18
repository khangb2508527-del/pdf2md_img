"""Shared heading-anchor helpers for mapping outline sections to extracted page blocks."""
from __future__ import annotations

import re
import unicodedata
from typing import Any


def normalize_heading(value: str) -> str:
    value = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return re.sub(r"[^\w]+", " ", value, flags=re.UNICODE).strip()


def section_heading_candidates(section: dict[str, Any]) -> list[str]:
    title = str(section.get("title") or "").strip()
    number = str(section.get("number") or "").strip()
    candidates = []
    if number and title:
        candidates.append(f"{number} {title}")
    if title:
        candidates.append(title)
    return [normalize_heading(candidate) for candidate in candidates if normalize_heading(candidate)]


def heading_line_match(line: str, section: dict[str, Any]) -> bool:
    normalized = normalize_heading(line.lstrip("#").strip())
    for candidate in section_heading_candidates(section):
        if normalized == candidate or normalized.startswith(candidate + " "):
            return True
    return False


def find_section_heading_block_index(
    blocks: list[dict[str, Any]], section: dict[str, Any]
) -> int | None:
    """Find an extracted block whose standalone line starts with the outline heading."""
    for index, block in enumerate(blocks):
        sources = [str(block.get("plain") or ""), str(block.get("markdown") or "")]
        if any(
            heading_line_match(line, section)
            for source in sources
            for line in source.splitlines()
        ):
            return index
    return None


def remove_section_heading_line(block: dict[str, Any], section: dict[str, Any]) -> dict[str, Any]:
    """Remove a standalone heading line from Markdown after it has become a Markdown heading."""
    updated = dict(block)
    markdown = str(updated.get("markdown") or "")
    lines = markdown.splitlines()
    removed = False
    kept = []
    for line in lines:
        if not removed and heading_line_match(line, section):
            removed = True
            continue
        kept.append(line)
    if removed:
        updated["markdown"] = "\n".join(kept).strip()
    return updated
