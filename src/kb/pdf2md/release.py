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
DEFAULT_V7: dict[str, int] = {"formulas": 30, "figures": 10, "paragraphs": 10, "max_errors": 0}
# Giá trị lấy từ P1 (data/bench/v3_class_thresholds.json: word_ratio_min đo thật).
DEFAULT_RELEASE_THRESHOLDS: dict[str, dict[str, Any]] = {
    "textbook_en": {
        "ocr_match_min": 0.91, "v7": {"formulas": 30, "figures": 10, "paragraphs": 10, "max_errors": 0}
    },
    "textbook_vi": {
        "ocr_match_min": 0.73, "v7": {"formulas": 20, "figures": 10, "paragraphs": 10, "max_errors": 0}
    },
    "exercise_vn": {
        "ocr_match_min": 0.08, "v7": {"formulas": 10, "figures": 5, "paragraphs": 5, "max_errors": 0}
    },
    "slide": {
        "ocr_match_min": 0.45, "v7": {"formulas": 10, "figures": 10, "paragraphs": 10, "max_errors": 0}
    },
    "article": {
        "ocr_match_min": 0.89, "v7": {"formulas": 8, "figures": 5, "paragraphs": 8, "max_errors": 0}
    },
    "scan_book": {
        "ocr_match_min": 0.94, "v7": {"formulas": 10, "figures": 5, "paragraphs": 10, "max_errors": 0}
    },
    "handwritten_note": {
        "ocr_match_min": 0.0, "v7": {"formulas": 5, "figures": 3, "paragraphs": 5, "max_errors": 0}
    },
}
V7_GROUPS = ("formulas", "figures", "paragraphs")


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
    configured: dict[str, Any] = {k: dict(v) for k, v in DEFAULT_RELEASE_THRESHOLDS.items()}
    if thresholds:
        for key, value in (thresholds.get("review") or thresholds).items():
            if isinstance(value, dict):
                merged = {**configured.get(str(key), {}), **value}
                if isinstance(value.get("v7"), dict):
                    merged["v7"] = {**DEFAULT_V7, **(configured.get(str(key), {}).get("v7") or {}), **value["v7"]}
                configured[str(key)] = merged
    doc_class = str(review.get("doc_class") or "textbook_en")
    base = configured.get(doc_class) or configured.get("textbook_en") or {}
    v7 = {**DEFAULT_V7, **(base.get("v7") or {})}
    return {
        "doc_class": doc_class,
        "ocr_match_min": float(base.get("ocr_match_min", 0.97)),
        "v7": v7,
    }


def _check_v7_entry(entry: dict[str, Any], v7_limits: dict[str, Any]) -> tuple[list[str], dict[str, Any]]:
    """Kiểm tra khối ``v7`` của một chương: đủ mẫu, 0 lỗi, có người duyệt + bằng chứng."""
    problems: list[str] = []
    evidence: dict[str, Any] = {}
    if not isinstance(entry, dict):
        return ["v7_missing"], evidence
    for group in V7_GROUPS:
        item = entry.get(group)
        if not isinstance(item, dict):
            item = {}
        try:
            n = int(item.get("n") or 0)
            errors = int(item.get("errors") or 0)
        except (TypeError, ValueError):
            n, errors = 0, 0
        need = int(v7_limits.get(group, 0))
        if n < need:
            problems.append(f"v7_{group}_too_small")
        if errors > int(v7_limits.get("max_errors", 0)):
            problems.append(f"v7_{group}_errors")
        evidence[group] = {
            "n": n,
            "errors": errors,
            "min": need,
            "upper_bound_95": (round(3.0 / n, 4) if n > 0 else None),
        }
    for field in ("seed", "reviewer", "reviewed_at", "evidence"):
        value = entry.get(field)
        if value is None or (isinstance(value, str) and not value.strip()):
            problems.append(f"v7_{field}_missing")
    evidence["seed"] = entry.get("seed")
    evidence["reviewer"] = entry.get("reviewer")
    evidence["reviewed_at"] = entry.get("reviewed_at")
    evidence["evidence"] = entry.get("evidence")
    return problems, evidence


def _chapter_review_entry(review: dict[str, Any], chapter: dict[str, Any]) -> tuple[str | None, dict[str, Any] | None]:
    chapters = review.get("chapters")
    if not isinstance(chapters, dict):
        return None, None
    cid = str(chapter.get("chapter_id") or "")
    keys = [cid]
    number = chapter.get("number")
    if isinstance(number, int) or (isinstance(number, str) and number.isdigit()):
        keys.append(f"ch{int(number):02d}")
        keys.append(str(int(number)))
    for key in keys:
        if key and isinstance(chapters.get(key), dict):
            return key, chapters[key]
    return None, None


def check_chapter_review(
    review: dict[str, Any] | None,
    chapter: dict[str, Any],
    thresholds: dict[str, Any] | None = None,
) -> tuple[bool, list[str], dict[str, Any]]:
    """V7 + OCR theo chương (review schema v2). Trả (đạt?, lý do, bằng chứng)."""
    if not review:
        return False, ["review_missing"], {}
    limits = _threshold_for(review, thresholds)
    if int(review.get("schema_version") or 1) < 2 or not isinstance(review.get("chapters"), dict):
        return False, ["legacy_v1_review"], {
            "doc_class": limits["doc_class"],
            "chapter_key": None,
            "v7": {},
            "ocr_pass": None,
        }
    key, entry = _chapter_review_entry(review, chapter)
    problems: list[str] = []
    if entry is None:
        problems.append("review_chapter_missing")
        v7_problems: list[str] = ["v7_missing"]
        v7_evidence: dict[str, Any] = {}
    else:
        v7_problems, v7_evidence = _check_v7_entry(entry.get("v7") or {}, limits["v7"])
        problems.extend(v7_problems)
        if entry.get("ocr_pass") is not True:
            problems.append("ocr_chapter_not_pass")
        if str(entry.get("status") or "").lower() == "errata":
            problems.append("chapter_errata")
    evidence = {
        "doc_class": limits["doc_class"],
        "chapter_key": key,
        "v7": v7_evidence,
        "ocr_pass": (entry or {}).get("ocr_pass"),
    }
    return not problems, problems, evidence


def check_review(
    review: dict[str, Any] | None, thresholds: dict[str, Any] | None = None
) -> tuple[bool, list[str], dict[str, Any]]:
    """Kiểm tra ``review.v1.json`` (schema v2 theo chương; v1 cấp sách không đủ).

    Trả (đạt?, lý do thiếu, bằng chứng). ``ok`` chỉ đúng khi OCR sách đạt và
    mọi chương có trong ``chapters`` đều có V7 đạt; việc một chương cụ thể có
    được ``verified`` hay không còn do ``check_chapter_review`` + release quyết.
    """
    if not review:
        return False, ["review_missing"], {}
    limits = _threshold_for(review, thresholds)
    ocr = review.get("ocr_check") or {}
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
    chapters = review.get("chapters")
    is_v2 = int(review.get("schema_version") or 1) >= 2 and isinstance(chapters, dict)
    if not is_v2:
        problems.append("legacy_v1_review")
        chapters = {}
    chapter_evidence: dict[str, Any] = {}
    for key, entry in (chapters or {}).items():
        v7_problems, v7_evidence = _check_v7_entry((entry or {}).get("v7") or {}, limits["v7"])
        chap_problems = list(v7_problems)
        if (entry or {}).get("ocr_pass") is not True:
            chap_problems.append("ocr_chapter_not_pass")
        chapter_evidence[str(key)] = {"ok": not chap_problems, "problems": chap_problems, **v7_evidence}
        for p in chap_problems:
            tag = f"{key}:{p}"
            if tag not in problems:
                problems.append(tag)
    if is_v2 and not chapters:
        problems.append("chapters_empty")
    evidence = {
        "doc_class": limits["doc_class"],
        "schema_version": review.get("schema_version", 1),
        "ocr_match_ratio": match_ratio,
        "ocr_match_min": limits["ocr_match_min"],
        "ocr_pages_checked": pages_checked,
        "chapters": chapter_evidence,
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
    blocks = list(blocks)
    chunks = list(chunks)
    book_id = str(book.get("book_id") or "book")
    page_class = {int(p["page"]): str(p.get("class") or "") for p in (pages or []) if p.get("page")}
    block_pages = {int(b["page"]) for b in blocks}
    image_only = {p for p, cls in page_class.items() if cls in ("IMAGE_ONLY", "SCAN")}
    blank = {p for p, cls in page_class.items() if cls == "BLANK"}
    # C4(b): trang viết tay (nét vector) mặc định KHÔNG tự coi là sạch — phải duyệt riêng.
    handwritten = {
        int(p["page"])
        for p in (pages or [])
        if p.get("page") and (p.get("source_kind") == "handwritten_note" or str(p.get("class") or "") == "HANDWRITTEN")
    }
    block_chars: dict[int, int] = {}
    for block in blocks:
        page = int(block["page"])
        block_chars[page] = block_chars.get(page, 0) + len(str(block.get("markdown") or ""))

    if review is None:
        review = load_review(book_id)
    review_ok, review_problems, review_evidence = check_review(review, thresholds)
    book_ocr_ok = not any(
        p in ("ocr_pages_missing", "ocr_below_threshold") for p in review_problems
    )
    doc_class = str((review or {}).get("doc_class") or "textbook_en")
    limits = _threshold_for(review or {}, thresholds)

    rows: list[dict[str, Any]] = []
    for chapter in _chapter_rows(book):
        chapter_ok, chapter_problems, chapter_evidence = check_chapter_review(review, chapter, thresholds)
        _, chapter_review_entry = _chapter_review_entry(review, chapter) if review else (None, None)
        start = int(chapter.get("page_start") or 1)
        end = int(chapter.get("page_end") or start)
        expected = set(range(start, end + 1))
        covered = {p for p in block_pages if start <= p <= end}
        missing = sorted(p for p in expected - covered if p not in blank)
        scan_missing = sorted(p for p in missing if p in image_only)
        real_missing = sorted(p for p in missing if p not in image_only)
        chapter_chunks = [
            c for c in chunks
            if c.get("chapter") == chapter.get("number")
            or (c.get("chapter") is None and chapter.get("number") is None)
        ]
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
        # Trạng thái nền: chỉ verified khi review v2 theo chương đạt + OCR sách đạt.
        if review is None:
            status = "auto_clean"
        elif not book_ocr_ok:
            status = "flagged"
            reasons.append("review_invalid:" + ",".join(review_problems))
        elif chapter_ok:
            status = "verified"
        else:
            status = "flagged"
            if "review_chapter_missing" in chapter_problems:
                reasons.append("review_chapter_missing")
            else:
                reasons.append("review_invalid:" + ",".join(chapter_problems))
        flagged_before = list(chapter_problems)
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
        handwritten_pages = sorted(p for p in expected if p in handwritten)
        if handwritten_pages and not (
            isinstance(chapter_review_entry, dict) and chapter_review_entry.get("handwritten_pass") is True
        ):
            status = "flagged" if status in ("verified", "auto_clean") else status
            reasons.append(f"handwritten_pages:{len(handwritten_pages)}")
        integrity_flags = sorted(
            name for name, bad in (
                ("unresolved_glyph", bool(glyph)),
                ("low_confidence", bool(low or flagged)),
                ("thin_pages", bool(thin)),
                ("image_only_pages", bool(scan_missing)),
            ) if bad
        )
        if status == "verified":
            resolved = (chapter_review_entry or {}).get("flags_resolved") if isinstance(chapter_review_entry, dict) else None
            missing_resolved = [f for f in integrity_flags if not isinstance(resolved, list) or f not in resolved]
            if missing_resolved:
                status = "flagged"
                reasons.append("flags_unresolved:" + ",".join(missing_resolved))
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
                "status": status,
                "reasons": reasons,
                "doc_class": doc_class,
                "review": {
                    "passed": chapter_ok,
                    "problems": list(flagged_before),
                    "evidence": chapter_evidence,
                },
                "integrity_flags": integrity_flags,
            }
        )
    if not rows:
        overall = "errata"
    elif any(r["status"] == "errata" for r in rows):
        overall = "errata"
    elif any(r["status"] == "flagged" for r in rows):
        overall = "flagged"
    elif all(r["status"] == "verified" for r in rows):
        overall = "verified"
    else:
        overall = "auto_clean"
    report = {
        "schema_version": "release.v2",
        "book_id": book_id,
        "title": book.get("title") or "",
        "status": overall,
        "review": {
            "present": review is not None,
            "passed": review_ok,
            "doc_class": doc_class,
            "schema_version": (review or {}).get("schema_version", 1 if review else None),
            "problems": review_problems,
            "evidence": review_evidence,
            "v7_thresholds": limits["v7"],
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
