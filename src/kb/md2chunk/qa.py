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
        "needs_review": needs_review,
        "low_confidence": low_conf,
        "unresolved_glyph": unresolved,
        "pua_char": pua,
        "control_char": control,
        "empty_text": empty,
        "over_max_tokens": too_long,
        "flagged_chunks": len(issues),
        "issues": issues,
        # over_max_tokens là cảnh báo chất lượng, không phải lỗi chặn xuất kho.
        "ok": not empty,
    }


def verify_book(
    book: dict[str, Any],
    chunks: Iterable[dict[str, Any]],
    *,
    source_path: str | None = None,
    check_source: bool = True,
    figures: Iterable[dict[str, Any]] | None = None,
    summaries: dict[str, str] | None = None,
) -> dict[str, Any]:
    chunks = list(chunks)
    warnings: list[str] = []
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
    if check_source and source_path:
        from pathlib import Path

        if Path(source_path).exists():
            actual = sha256_file(source_path)
            source = {
                "checked": True,
                "ok": actual == expected,
                "path": source_path,
                "expected": expected,
                "actual": actual,
            }
            if actual != expected:
                problems.append({"kind": "source_sha_mismatch", "expected": expected, "actual": actual})
    # C4(c): tham chiếu hình + cặp (đối tượng, giá trị) tóm tắt–thân bài (cảnh báo, không chặn verify).
    qa_checks: dict[str, Any] = {}
    body_text = "\n\n".join(str(c.get("text") or "") for c in chunks)
    if figures is not None:
        defined = [str(f.get("number")) for f in figures if f.get("number") not in (None, "")]
        fig_check = check_figure_references(body_text, defined=defined)
        qa_checks["figure_refs"] = fig_check
        for num in fig_check["dangling"]:
            warnings.append(f"figure_reference_dangling:{num}")
    if summaries:
        pair_rows = []
        for name, summary_text in summaries.items():
            pairs = check_object_value_pairs(summary_text, body_text)
            pair_rows.append({"name": name, **pairs})
            for mismatch in pairs["mismatches"]:
                warnings.append(f"object_value_mismatch:{name}:{mismatch['object']}:{mismatch['summary_value']}")
        qa_checks["object_pairs"] = pair_rows
    return {
        "chunks": len(chunks),
        "problems": problems,
        "warnings": warnings,
        "qa_checks": qa_checks,
        "source": source,
        "ok": not problems,
    }


_NUM = r"(\d+(?:[.,]\d+)?)"
_UNIT = r"(%|‰|kg|mg|g|tấn|tạ|km|cm|mm|m|ha|năm|triệu|tỷ)?"
_VALUE_HINT = r"(?:[:=–—-]|là|chiếm|đạt|khoảng|bằng)"


def _to_float(value: str) -> float:
    return float(str(value).replace(",", "."))


def _pairs_for_object(text: str, name: str) -> list[float]:
    pattern = re.compile(
        re.escape(name) + r"\s*(?:\([^)]{0,20}\))?\s*" + _VALUE_HINT + r"?\s*" + _NUM + r"\s*" + _UNIT,
        re.IGNORECASE,
    )
    return [_to_float(m.group(1)) for m in pattern.finditer(text or "")]


def check_object_value_pairs(
    summary_text: str,
    body_text: str,
    *,
    objects: list[str] | None = None,
    rel_tol: float = 0.05,
) -> dict[str, Any]:
    """C4(c): kiểm cặp (đối tượng, giá trị) giữa tóm tắt và thân bài.

    Trả về danh sách lệch: cùng đối tượng, giá trị trong tóm tắt không khớp bất kỳ
    giá trị nào của đối tượng đó trong thân bài (sai lệch tương đối > ``rel_tol``).
    Nếu không chỉ định ``objects`` thì lấy các cặp dạng ``X: số``/``X là số``/``X chiếm số``
    trong tóm tắt làm ứng viên.
    """
    candidates: list[str] = list(objects or [])
    if not candidates:
        for m in re.finditer(
            r"([A-Za-zÀ-ỹ][A-Za-zÀ-ỹ\s-]{1,30}?)\s*" + _VALUE_HINT + r"\s*" + _NUM + r"\s*" + _UNIT,
            summary_text or "",
        ):
            name = m.group(1).strip()
            if name and name not in candidates:
                candidates.append(name)
    checked = 0
    mismatches: list[dict[str, Any]] = []
    for name in candidates:
        summary_values = _pairs_for_object(summary_text, name)
        if not summary_values:
            continue
        body_values = _pairs_for_object(body_text, name)
        checked += 1
        if not body_values:
            continue
        for value in summary_values:
            if not any(abs(value - other) <= rel_tol * max(1.0, abs(other)) for other in body_values):
                mismatches.append(
                    {"object": name, "summary_value": value, "body_values": body_values}
                )
    return {"checked": checked, "mismatches": mismatches, "ok": not mismatches}


_FIG_DEF = re.compile(r"^\s*(?:Hình|Figure|Fig\.)\s+(\d+(?:\.\d+)?)\s*[.:]", re.IGNORECASE)
_FIG_REF = re.compile(r"\b(?:Hình|Figure|Fig\.)\s+(\d+(?:\.\d+)?)", re.IGNORECASE)


def check_figure_references(text: str, *, defined: Iterable[str] | None = None) -> dict[str, Any]:
    """C4(c): mọi tham chiếu ``Hình N``/``Figure N`` phải có caption định nghĩa.

    ``defined`` = số hiệu hình đã biết (từ figures.v1.jsonl); nếu None thì lấy từ
    các dòng mở đầu bằng ``Hình N.``/``Figure N:`` trong chính văn bản.
    """
    refs: set[str] = set()
    found_defs: set[str] = set()
    for line in (text or "").splitlines():
        head = _FIG_DEF.match(line)
        if head:
            found_defs.add(head.group(1))
            continue
        for m in _FIG_REF.finditer(line):
            refs.add(m.group(1))
    defined_set = {str(d) for d in (defined if defined is not None else found_defs)}
    dangling = sorted(refs - defined_set)
    return {
        "defined": sorted(defined_set),
        "references": sorted(refs),
        "dangling": dangling,
        "ok": not dangling,
    }
