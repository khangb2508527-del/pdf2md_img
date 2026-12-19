"""S8/C2 QA + verify: kiểm tra chunk và hash nguồn, 0 request."""
from __future__ import annotations

import re
from typing import Any, Iterable

from ..core.schema import sha256_file, sha256_text

UNRESOLVED = re.compile(r"⟦[^⟧]+⟧")
PUA_CHAR = re.compile(r"[\ue000-\uf8ff]")
CONTROL_CHAR = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
PLACEHOLDER = re.compile(r"\[không đọc được\]|\[khong doc duoc\]", re.IGNORECASE)
MATHISH = re.compile(r"\$|\\[A-Za-z]+|[_^]\{")


def qa_chunks(chunks: Iterable[dict[str, Any]], *, max_tokens: int = 1200) -> dict[str, Any]:
    chunks = list(chunks)
    issues: dict[str, list[str]] = {}
    needs_review = 0
    unresolved = 0
    empty = 0
    too_long = 0
    low_conf = 0
    pua = 0
    control = 0
    for chunk in chunks:
        cid = str(chunk.get("chunk_id"))
        text = str(chunk.get("text") or "")
        flags: list[str] = []
        if not text.strip():
            empty += 1
            flags.append("empty_text")
        if chunk.get("needs_review"):
            needs_review += 1
            flags.append("needs_review")
        if float(chunk.get("confidence") or 0) < 0.7:
            low_conf += 1
            flags.append("low_confidence")
        if UNRESOLVED.search(text):
            unresolved += 1
            flags.append("unresolved_glyph")
        if PUA_CHAR.search(text):
            pua += 1
            flags.append("pua_char")
        if CONTROL_CHAR.search(text):
            control += 1
            flags.append("control_char")
        if PLACEHOLDER.search(text):
            flags.append("unreadable_placeholder")
        if len(text) // 4 > max_tokens:
            too_long += 1
            flags.append("over_max_tokens")
        if not chunk.get("citation"):
            flags.append("missing_citation")
        if flags:
            issues[cid] = flags
    return {
        "chunks": len(chunks),
        "no_chunks": not chunks,
        "needs_review": needs_review,
        "low_confidence": low_conf,
        "unresolved_glyph": unresolved,
        "pua_char": pua,
        "control_char": control,
        "empty_text": empty,
        "over_max_tokens": too_long,
        "flagged_chunks": len(issues),
        "issues": issues,
        # QA is fail-closed: every reported issue requires resolution or an explicit waiver.
        "ok": bool(chunks) and not issues,
    }


def verify_book(
    book: dict[str, Any],
    chunks: Iterable[dict[str, Any]],
    *,
    source_path: str | None = None,
    check_source: bool = True,
) -> dict[str, Any]:
    chunks = list(chunks)
    problems: list[dict[str, Any]] = []
    ids = [str(c.get("chunk_id")) for c in chunks]
    if len(ids) != len(set(ids)):
        problems.append({"kind": "duplicate_chunk_id", "count": len(ids) - len(set(ids))})
    by_id = {str(c.get("chunk_id")): c for c in chunks}
    for chunk in chunks:
        cid = str(chunk.get("chunk_id"))
        recomputed = sha256_text(str(chunk.get("text") or ""))
        if recomputed != chunk.get("content_hash"):
            problems.append({"kind": "content_hash_mismatch", "chunk_id": cid})
        prev_id, next_id = chunk.get("prev_id"), chunk.get("next_id")
        if prev_id and prev_id not in by_id:
            problems.append({"kind": "prev_missing", "chunk_id": cid, "ref": prev_id})
        if next_id and next_id not in by_id:
            problems.append({"kind": "next_missing", "chunk_id": cid, "ref": next_id})
        pages = chunk.get("pages") or []
        page_count = int(book.get("page_count") or 0)
        if page_count and any(int(p) < 1 or int(p) > page_count for p in pages):
            problems.append({"kind": "page_out_of_range", "chunk_id": cid, "pages": pages})
    source = {
        "checked": False,
        "ok": None,
        "path": source_path,
    }
    expected = str(book.get("source_sha256") or "")
    if check_source:
        from pathlib import Path

        if not source_path:
            source = {"checked": False, "ok": False, "path": source_path, "error": "source_path_missing"}
            problems.append({"kind": "source_path_missing"})
        elif not Path(source_path).is_file():
            source = {"checked": False, "ok": False, "path": source_path, "error": "source_file_missing"}
            problems.append({"kind": "source_file_missing", "path": source_path})
        else:
            actual = sha256_file(source_path)
            source = {
                "checked": True,
                "ok": bool(expected) and actual == expected,
                "path": source_path,
                "expected": expected,
                "actual": actual,
            }
            if not expected:
                problems.append({"kind": "source_sha_missing", "actual": actual})
            elif actual != expected:
                problems.append({"kind": "source_sha_mismatch", "expected": expected, "actual": actual})
    return {
        "chunks": len(chunks),
        "problems": problems,
        "source": source,
        "ok": not problems,
    }
