"""S0 Probe: đọc PDF, phân loại trang, ghi profile.v1.json. 0 request."""
from __future__ import annotations

import re
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

import pymupdf

from ..core.errors import ProbeError
from ..core.paths import profile_path
from ..core.schema import sha256_file, utc_iso, write_json
from .classify import FontRoles, page_features, resolve_printed_pages, strip_subset

pymupdf.TOOLS.mupdf_display_errors(False)


def infer_source_id(pdf: str | Path) -> str:
    stem = Path(pdf).stem
    cleaned = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in stem).strip("_")
    return cleaned or "source"


DOI_RE = re.compile(r"\b10\.\d{4,9}/[^\s\"'<>\]\)]+", re.IGNORECASE)


def detect_doi(doc: pymupdf.Document) -> str | None:
    """C4(d): nhận diện DOI từ metadata hoặc 5 trang đầu (định danh thật thay tên file hỏng)."""
    import re

    candidates: list[str] = []
    try:
        for key, value in (doc.metadata or {}).items():
            if value:
                candidates.append(str(value))
    except Exception:
        pass
    for index in range(min(5, doc.page_count)):
        try:
            candidates.append(doc[index].get_text("text") or "")
        except Exception:
            continue
    for text in candidates:
        match = DOI_RE.search(text)
        if match:
            return match.group(0).rstrip(".,;:")
    return None


def probe_pdf(
    pdf: str | Path,
    *,
    cfg: dict[str, Any] | None = None,
    source_id: str | None = None,
    book_id: str | None = None,
    sample: int | None = None,
    skip_drawings: bool | None = None,
    progress: bool = True,
) -> dict[str, Any]:
    cfg = dict(cfg or {})
    if skip_drawings is not None:
        cfg["skip_drawings"] = skip_drawings
    path = Path(pdf)
    if not path.exists():
        raise ProbeError(f"Không thấy PDF: {path}")
    started = time.time()
    try:
        doc = pymupdf.open(path)
    except Exception as exc:  # noqa: BLE001
        raise ProbeError(f"Không mở được PDF {path}: {exc}") from exc

    if doc.needs_pass:
        doc.close()
        raise ProbeError(f"PDF có mật khẩu: {path}")
    if not doc.is_pdf:
        doc.close()
        raise ProbeError(f"Không phải PDF: {path}")

    total_pages = doc.page_count
    limit = min(int(sample), total_pages) if sample else total_pages
    roles = FontRoles.from_doc(doc)
    font_meta: dict[str, dict[str, Any]] = {}
    for page in doc:
        try:
            for font in page.get_fonts(full=True):
                base = strip_subset(str(font[3] if len(font) > 3 else "?"))
                font_meta.setdefault(base, {"ext": font[1] if len(font) > 1 else None,
                                            "type": font[2] if len(font) > 2 else None,
                                            "embedded": font[1] not in (None, "", "n/a")})
        except Exception:
            continue

    rows: list[dict[str, Any]] = []
    for index, page in enumerate(doc):
        if index >= limit:
            break
        row = page_features(page, roles, cfg)
        try:
            row["page_label"] = page.get_label() or None
        except Exception:
            row["page_label"] = None
        rows.append(row)
        if progress and total_pages > 100 and (index + 1) % 50 == 0:
            print(f"\r  probe {index + 1}/{limit} trang", end="", file=sys.stderr, flush=True)
    if progress and total_pages > 100:
        print("\r" + " " * 40 + "\r", end="", file=sys.stderr, flush=True)
    printed_pages = resolve_printed_pages(rows, total_pages)

    try:
        toc = doc.get_toc(simple=True)
    except Exception:
        toc = []
    outline_source = "pdf_outline"
    if not toc:
        try:
            from kb.pdf2md.outline_fallback import infer_chapter_outline

            inferred = infer_chapter_outline(doc)
        except Exception:
            inferred = []
        if inferred:
            toc = [[e["level"], e["title"], e["page"]] for e in inferred]
            outline_source = "running_headers"
    metadata = {k: v for k, v in (doc.metadata or {}).items() if v is not None}
    doi = detect_doi(doc)
    sha = sha256_file(path)
    doc.close()

    classes = Counter(r["class"] for r in rows)
    totals = {
        key: sum(int(r.get(key, 0)) for r in rows)
        for key in ("chars", "sym", "legacy", "imgs", "big", "tiny", "draw", "caps")
    }
    source = source_id or infer_source_id(path)
    profile = {
        "schema_version": "profile.v1",
        "source_id": source,
        "book_id": book_id or source,
        "source_path": str(path.resolve()),
        "source_sha256": sha,
        "identity": {"doi": doi, "content_sha256": sha},
        "generated_at": utc_iso(),
        "generated_seconds": round(time.time() - started, 2),
        "page_count": total_pages,
        "sampled_pages": len(rows),
        "metadata": metadata,
        "outline": {
            "source": outline_source,
            "count": len(toc),
            "levels": dict(Counter(int(e[0]) for e in toc)) if toc else {},
            "items": [{"level": int(e[0]), "title": str(e[1]).strip(), "page": int(e[2])} for e in toc],
        },
        "fonts": {
            "mode": roles.mode,
            "name_share": round(roles.name_share, 4),
            "unique": len(roles.char_counts),
            "char_counts": dict(sorted(roles.char_counts.items(), key=lambda kv: kv[1], reverse=True)),
            "body": sorted(roles.body_fonts),
            "symbol": sorted(roles.symbol_fonts),
            "meta": font_meta,
        },
        "classes": dict(classes),
        "totals": totals,
        "printed_pages": printed_pages,
        "pages": rows,
    }
    return profile


def write_profile(profile: dict[str, Any], book_id: str | None = None) -> Path:
    bid = book_id or str(profile.get("book_id") or profile.get("source_id"))
    path = profile_path(bid)
    write_json(path, profile)
    return path


def load_profile(book_id: str) -> dict[str, Any]:
    path = profile_path(book_id)
    if not path.exists():
        raise ProbeError(f"Chưa có profile cho {book_id}: {path}")
    from ..core.schema import read_json

    return read_json(path)


def summarize(profile: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append(f"Nguồn: {profile.get('source_id')} -> {profile.get('book_id')}")
    lines.append(f"Trang: {profile.get('page_count')} (đã quét {profile.get('sampled_pages')})")
    lines.append(f"Outline: {profile.get('outline', {}).get('count', 0)} mục")
    lines.append(
        f"Font: {profile.get('fonts', {}).get('unique', 0)} font "
        f"(mode={profile.get('fonts', {}).get('mode')}, "
        f"body={len(profile.get('fonts', {}).get('body', []))}, "
        f"symbol={len(profile.get('fonts', {}).get('symbol', []))})"
    )
    lines.append("Phân loại:")
    for cls, count in sorted(profile.get("classes", {}).items(), key=lambda kv: -kv[1]):
        pct = 100 * count / max(1, int(profile.get("sampled_pages", 1)))
        lines.append(f"  {cls:14s} {count:5d}  ({pct:.0f}%)")
    totals = profile.get("totals", {})
    lines.append(
        f"Ảnh: {totals.get('imgs', 0)} | thật(>=100px): {totals.get('big', 0)} | "
        f"mảnh nhỏ: {totals.get('tiny', 0)} | lệnh vẽ: {totals.get('draw', 0)}"
    )
    lines.append(f"Ký tự: {totals.get('chars', 0)} | font ký hiệu: {totals.get('sym', 0)} | legacy: {totals.get('legacy', 0)}")
    return "\n".join(lines)
