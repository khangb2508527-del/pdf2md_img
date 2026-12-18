"""Phát hành từng chương: auto_clean / flagged / errata / verified, 0 request.

Không che lỗi: trang thiếu, trang chỉ có ảnh chưa OCR, glyph chưa map và
confidence thấp đều được đếm và gắn trạng thái tương ứng. ``verified`` chỉ
khi có ``review.v1.json`` ghi kết quả đối chiếu OCR theo lớp tài liệu và
nghiệm thu lấy mẫu; còn lại là ``auto_clean`` (chưa phát hiện lỗi).
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Iterable

from ..core.paths import LIBRARY_DIR, book_work_dir
from ..core.schema import utc_iso, write_json

UNRESOLVED = re.compile(r"⟦[^⟧]+⟧")
THIN_PAGE_RATIO = 0.6
DEFAULT_RELEASE_THRESHOLDS: dict[str, dict[str, Any]] = {
    "textbook_en": {"ocr_match_min": 0.97, "min_sample": 10, "max_sample_errors": 0},
    "article": {"ocr_match_min": 0.95, "min_sample": 5, "max_sample_errors": 0},
    "handwritten_note": {"ocr_match_min": 0.90, "min_sample": 10, "max_sample_errors": 1},
}


def _chapter_rows(book: dict[str, Any]) -> list[dict[str, Any]]:
    return [c for c in book.get("chapters", []) if c.get("chapter_id")]


def load_review(book_id: str) -> dict[str, Any] | None:
    path = book_work_dir(book_id) / "review.v1.json"
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def page_text_chars(pdf: str | Path, page_numbers: Iterable[int]) -> dict[int, int]:
    """Số ký tự ``page.get_text()`` theo trang, dùng cho tỷ lệ phủ trang."""
    import pymupdf

    wanted = {int(p) for p in page_numbers}
    out: dict[int, int] = {}
    doc = pymupdf.open(str(pdf))
    try:
        for number in wanted:
            if 1 <= number <= doc.page_count:
                out[number] = len(doc[number - 1].get_text("text") or "")
    finally:
        doc.close()
    return out


def _threshold_for(review: dict[str, Any], thresholds: dict[str, Any] | None) -> dict[str, Any]:
    configured = dict(DEFAULT_RELEASE_THRESHOLDS)
    if thresholds:
        for key, value in (thresholds.get("review") or thresholds).items():
            if isinstance(value, dict):
                configured[str(key)] = {**configured.get(str(key), {}), **value}
    doc_class = str(review.get("doc_class") or "textbook_en")
    base = configured.get(doc_class) or configured.get("textbook_en") or {}
    return {
        "doc_class": doc_class,
        "ocr_match_min": float(base.get("ocr_match_min", 0.97)),
        "min_sample": int(base.get("min_sample", 10)),
        "max_sample_errors": int(base.get("max_sample_errors", 0)),
    }


def check_review(
    review: dict[str, Any] | None, thresholds: dict[str, Any] | None = None
) -> tuple[bool, list[str], dict[str, Any]]:
    """Kiểm tra ``review.v1.json``; trả (đạt?, lý do thiếu, bằng chứng)."""
    if not review:
        return False, ["review_missing"], {}
    limits = _threshold_for(review, thresholds)
    ocr = review.get("ocr_check") or {}
    sample = review.get("sample_review") or {}
    problems: list[str] = []
    try:
        match_ratio = float(ocr.get("match_ratio"))
        pages_checked = int(ocr.get("pages_checked"))
    except (TypeError, ValueError):
        match_ratio, pages_checked = 0.0, 0
    if pages_checked <= 0:
        problems.append("ocr_pages_missing")
    if match_ratio < limits["ocr_match_min"]:
        problems.append("ocr_below_threshold")
    try:
        n = int(sample.get("n"))
        errors = int(sample.get("errors"))
    except (TypeError, ValueError):
        n, errors = 0, 0
    if n < limits["min_sample"]:
        problems.append("sample_too_small")
    if errors > limits["max_sample_errors"]:
        problems.append("sample_errors")
    if not str(sample.get("reviewer") or "").strip():
        problems.append("reviewer_missing")
    if not str(sample.get("reviewed_at") or "").strip():
        problems.append("review_date_missing")
    evidence = {
        "doc_class": limits["doc_class"],
        "ocr_match_ratio": match_ratio,
        "ocr_match_min": limits["ocr_match_min"],
        "ocr_pages_checked": pages_checked,
        "sample_n": n,
        "sample_min": limits["min_sample"],
        "sample_errors": errors,
    }
    return not problems, problems, evidence


def release_book(
    book: dict[str, Any],
    blocks: Iterable[dict[str, Any]],
    chunks: Iterable[dict[str, Any]],
    *,
    pages: list[dict[str, Any]] | None = None,
    review: dict[str, Any] | None = None,
    thresholds: dict[str, Any] | None = None,
    page_chars: dict[int, int] | None = None,
) -> dict[str, Any]:
    from ..md2chunk.qa import qa_chunks

    blocks = list(blocks)
    chunks = list(chunks)
    book_id = str(book.get("book_id") or "book")
    page_class = {int(p["page"]): str(p.get("class") or "") for p in (pages or []) if p.get("page")}
    block_pages = {int(b["page"]) for b in blocks}
    image_only = {p for p, cls in page_class.items() if cls in ("IMAGE_ONLY", "SCAN")}
    blank = {p for p, cls in page_class.items() if cls == "BLANK"}
    page_text_count = {
        int(p["page"]): int(p.get("text_chars") or p.get("chars") or 0)
        for p in (pages or [])
        if p.get("page")
    }
    for page, count in (page_chars or {}).items():
        page_text_count[int(page)] = max(page_text_count.get(int(page), 0), int(count or 0))
    blank_with_text = {p for p in blank if page_text_count.get(p, 0) > 0}
    trusted_blank = blank - blank_with_text
    structure_flags = [str(flag) for flag in (book.get("flags") or []) if str(flag)]
    if book.get("status") == "flagged" and not structure_flags:
        structure_flags.append("book_status_flagged")
    block_chars: dict[int, int] = {}
    for block in blocks:
        page = int(block["page"])
        block_chars[page] = block_chars.get(page, 0) + len(str(block.get("markdown") or ""))

    if review is None:
        review = load_review(book_id)
    review_ok, review_problems, review_evidence = check_review(review, thresholds)

    rows: list[dict[str, Any]] = []
    for chapter in _chapter_rows(book):
        start = int(chapter.get("page_start") or 1)
        end = int(chapter.get("page_end") or start)
        expected = set(range(start, end + 1))
        covered = {p for p in block_pages if start <= p <= end}
        missing = sorted(p for p in expected - covered if p not in trusted_blank)
        scan_missing = sorted(p for p in missing if p in image_only)
        real_missing = sorted(p for p in missing if p not in image_only)
        chapter_chunks = [
            c for c in chunks
            if c.get("chapter") == chapter.get("number")
            or (c.get("chapter") is None and chapter.get("number") is None)
        ]
        chapter_qa = qa_chunks(chapter_chunks)
        qa_findings: dict[str, int] = {}
        for chunk_flags in (chapter_qa.get("issues") or {}).values():
            for flag in set(chunk_flags):
                qa_findings[flag] = qa_findings.get(flag, 0) + 1
        qa_findings = dict(sorted(qa_findings.items()))
        glyph = sum(1 for c in chapter_chunks if UNRESOLVED.search(str(c.get("text") or "")))
        low = sum(1 for c in chapter_chunks if float(c.get("confidence") or 0) < 0.7)
        empty = sum(1 for c in chapter_chunks if not str(c.get("text") or "").strip())
        flagged = sum(1 for c in chapter_chunks if c.get("needs_review"))
        thin: list[int] = []
        ratios: list[float] = []
        if page_chars:
            for page in sorted(expected & set(page_chars)):
                source_chars = int(page_chars.get(page) or 0)
                if source_chars <= 0:
                    continue
                ratio = block_chars.get(page, 0) / source_chars
                ratios.append(round(ratio, 3))
                if ratio < THIN_PAGE_RATIO:
                    thin.append(page)
        reasons: list[str] = []
        status = "verified" if review_ok else "auto_clean"
        contradictory_blank_pages = sorted(expected & blank_with_text)
        if contradictory_blank_pages:
            status = "flagged" if status in ("verified", "auto_clean") else status
            reasons.append(f"blank_with_text_pages:{len(contradictory_blank_pages)}")
        if structure_flags:
            status = "flagged" if status in ("verified", "auto_clean") else status
            reasons.append("book_structure_flagged:" + ",".join(structure_flags))
        if real_missing:
            status = "errata"
            reasons.append(f"missing_pages:{len(real_missing)}")
        if not chapter_chunks:
            status = "errata"
            reasons.append("no_chunks")
        if scan_missing:
            status = "errata" if status == "errata" else "flagged"
            reasons.append(f"image_only_pages:{len(scan_missing)}")
        if glyph:
            status = "flagged" if status in ("verified", "auto_clean") else status
            reasons.append(f"unresolved_glyph_chunks:{glyph}")
        if low or flagged:
            status = "flagged" if status in ("verified", "auto_clean") else status
            reasons.append(f"low_confidence_chunks:{low}")
            if flagged:
                reasons.append(f"needs_review_chunks:{flagged}")
        if thin:
            status = "flagged" if status in ("verified", "auto_clean") else status
            reasons.append(f"thin_pages:{len(thin)}")
        if review and not review_ok and status in ("verified", "auto_clean"):
            status = "flagged"
            reasons.append("review_invalid:" + ",".join(review_problems))
        if not chapter_qa.get("ok"):
            if status in ("verified", "auto_clean"):
                status = "flagged"
            findings = ",".join(qa_findings) or "no_chunks"
            reasons.append("qa_blocking_findings:" + findings)
        rows.append(
            {
                "chapter_id": chapter.get("chapter_id"),
                "number": chapter.get("number"),
                "title": chapter.get("title"),
                "pages": [start, end],
                "pages_expected": len(expected),
                "pages_covered": len(covered),
                "missing_pages": real_missing[:20],
                "image_only_pages": scan_missing[:20],
                "thin_pages": thin[:20],
                "chars_ratio_min": min(ratios) if ratios else None,
                "chunks": len(chapter_chunks),
                "chunks_flagged": flagged,
                "unresolved_glyph_chunks": glyph,
                "low_confidence_chunks": low,
                "empty_chunks": empty,
                "qa_ok": bool(chapter_qa.get("ok")),
                "qa_flagged_chunks": int(chapter_qa.get("flagged_chunks") or 0),
                "qa_findings": qa_findings,
                "status": status,
                "reasons": reasons,
            }
        )
    overall = "verified" if rows and all(r["status"] == "verified" for r in rows) else "auto_clean"
    if any(r["status"] == "errata" for r in rows):
        overall = "errata"
    elif any(r["status"] == "flagged" for r in rows):
        overall = "flagged"
    elif not rows:
        overall = "errata"
    report = {
        "schema_version": "release.v2",
        "book_id": book_id,
        "title": book.get("title") or "",
        "status": overall,
        "review": {
            "present": review is not None,
            "passed": review_ok,
            "problems": review_problems,
            "evidence": review_evidence,
        },
        "chapters": rows,
        "totals": {
            "chapters": len(rows),
            "verified": sum(1 for r in rows if r["status"] == "verified"),
            "auto_clean": sum(1 for r in rows if r["status"] == "auto_clean"),
            "flagged": sum(1 for r in rows if r["status"] == "flagged"),
            "errata": sum(1 for r in rows if r["status"] == "errata"),
            "chunks": len(chunks),
            "missing_pages": sum(len(r["missing_pages"]) for r in rows),
            "image_only_pages": sum(len(r["image_only_pages"]) for r in rows),
            "thin_pages": sum(len(r["thin_pages"]) for r in rows),
        },
        "generated_at": utc_iso(),
    }
    return report


def write_release(report: dict[str, Any], book: dict[str, Any]) -> dict[str, str]:
    work = book_work_dir(str(book.get("book_id") or "book"))
    work_path = write_json(work / "release.v2.json", report)
    subject = str(book.get("subject") or "unknown")
    book_id = str(book.get("book_id") or "book")
    lib_dir = LIBRARY_DIR / subject / book_id
    lib_path = None
    if lib_dir.exists():
        lib_path = write_json(lib_dir / "release.v2.json", report)
    return {"work": str(work_path), "library": str(lib_path) if lib_path else ""}


def load_pages(book_id: str) -> list[dict[str, Any]]:
    path = book_work_dir(book_id) / "pages.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
