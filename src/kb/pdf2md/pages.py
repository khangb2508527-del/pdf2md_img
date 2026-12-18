"""S2: chuẩn hóa nhãn trang và ghi pages.jsonl, 0 request."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from ..core.schema import write_jsonl
from .classify import is_cloud_page

V2_CLASSES = {
    "TEXT": "TEXT",
    "MATH": "TEXT_MATH",
    "MATH+FIGURE": "TEXT_MATH",
    "FIGURE": "FIGURE",
    "BLANK": "BLANK",
    "IMAGE_ONLY": "IMAGE_ONLY",
    "LEGACY_VN": "LEGACY_VN",
    "HANDWRITTEN": "HANDWRITTEN",
}


def normalize_source_kind(row: dict[str, Any]) -> str:
    """``handwritten_note`` khi trang là nét vector viết tay (C4b); mặc định ``printed``."""
    kind = str(row.get("source_kind") or "").strip()
    return kind or "printed"


def normalize_class(raw: str, *, book: dict[str, Any] | None = None, page: int | None = None) -> str:
    cls = raw or "TEXT"
    if cls.startswith("LEGACY_VN"):
        return "LEGACY_VN"
    if cls == "BLANK":
        return "BLANK"
    if book and page is not None:
        entry = next((e for e in book.get("page_map", []) if e.get("page") == page), None)
        if entry and entry.get("kind") == "back_matter":
            title = ""
            for item in book.get("back_matter", []):
                if item["page_start"] <= page <= item["page_end"]:
                    title = item["title"].lower()
                    break
            if "index" in title:
                return "INDEX"
    return V2_CLASSES.get(cls, cls)


def confidence_for(row: dict[str, Any], normalized: str) -> float:
    chars = int(row.get("chars", 0))
    big = int(row.get("big", 0))
    draw = int(row.get("draw", 0))
    caps = int(row.get("caps", 0))
    raw = str(row.get("class", ""))
    if normalized == "HANDWRITTEN":
        return 0.6
    if normalized == "BLANK":
        return 0.98 if chars == 0 else 0.8
    if normalized == "IMAGE_ONLY":
        return 0.95 if big > 0 else 0.7
    if normalized == "INDEX":
        return 0.75
    if "+" in raw:
        return 0.65
    if normalized == "FIGURE":
        return 0.7 if caps == 0 else 0.85
    if normalized == "TEXT":
        return 0.95 if chars >= 200 and draw < 50 else 0.75
    return 0.9


def flags_for(row: dict[str, Any], normalized: str) -> list[str]:
    raw = str(row.get("class", ""))
    flags: list[str] = []
    if "+" in raw:
        flags.append("mixed_class")
    if normalized == "TEXT_MATH" and int(row.get("caps", 0)):
        flags.append("caption_on_math_page")
    if normalized == "FIGURE" and int(row.get("caps", 0)) == 0:
        flags.append("figure_without_caption")
    if int(row.get("tiny", 0)) > 100:
        flags.append("many_tiny_images")
    if int(row.get("draw", 0)) > 500:
        flags.append("heavy_vectors")
    if normalized == "HANDWRITTEN":
        flags.append("handwritten_note")
    return flags


def build_pages(profile: dict[str, Any], book: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for row in profile.get("pages") or []:
        page = int(row["page"])
        source_kind = normalize_source_kind(row)
        normalized = "HANDWRITTEN" if source_kind == "handwritten_note" else normalize_class(
            str(row.get("class", "")), book=book, page=page
        )
        rows.append(
            {
                "page": page,
                "printed_page": row.get("printed_page"),
                "source_kind": source_kind,
                "class": normalized,
                "raw_class": row.get("class"),
                "confidence": round(confidence_for(row, normalized), 3),
                "flags": flags_for(row, normalized),
                "text_chars": int(row.get("chars", 0)),
                "symbol_chars": int(row.get("sym", 0)),
                "legacy_chars": int(row.get("legacy", 0)),
                "images": int(row.get("imgs", 0)),
                "big_images": int(row.get("big", 0)),
                "vectors": int(row.get("draw", 0)),
                "captions": int(row.get("caps", 0)),
                "route": "cloud" if is_cloud_page(str(row.get("class"))) else "local",
            }
        )
    return rows


def pages_path(book_id: str) -> Path:
    from ..core.paths import book_work_dir

    return book_work_dir(book_id) / "pages.jsonl"


def write_pages(rows: list[dict[str, Any]], book_id: str) -> Path:
    path = pages_path(book_id)
    write_jsonl(path, rows)
    return path
