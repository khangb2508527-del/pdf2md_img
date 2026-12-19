"""S1: dựng cấu trúc sách (book.v1.json) từ outline S0, 0 request."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from ..core.errors import ProbeError
from ..core.paths import work_db_path
from ..core.schema import read_json, utc_iso, write_json

PART_RE = re.compile(r"^Part\s+(\d+)\s*:\s*(.+)$", re.IGNORECASE)
CHAPTER_RE = re.compile(r"^Ch\s*(\d+)\s*:\s*(.+)$", re.IGNORECASE)
SECTION_RE = re.compile(r"^(\d+\.\d+)\b\s*(.*)$")


def _slug(value: str, limit: int = 60) -> str:
    value = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return (value or "item")[:limit].strip("-")


def _node(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "level": int(item.get("level", 1)),
        "title": str(item.get("title", "")).strip(),
        "page_start": int(item.get("page", 1)),
        "page_end": None,
        "children": [],
        "parent": None,
    }


def _tree(items: list[dict[str, Any]], page_count: int) -> list[dict[str, Any]]:
    roots: list[dict[str, Any]] = []
    stack: list[dict[str, Any]] = []
    for raw in items:
        node = _node(raw)
        while stack and stack[-1]["level"] >= node["level"]:
            done = stack.pop()
            done["page_end"] = max(done["page_start"], node["page_start"] - 1)
        if stack:
            node["parent"] = stack[-1]
            stack[-1]["children"].append(node)
        else:
            roots.append(node)
        stack.append(node)
    while stack:
        done = stack.pop()
        done["page_end"] = max(done["page_start"], page_count)
    return roots


def _flatten(roots: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    stack = list(reversed(roots))
    while stack:
        node = stack.pop()
        out.append(node)
        stack.extend(reversed(node["children"]))
    return out


def _ancestor(node: dict[str, Any], predicate) -> dict[str, Any] | None:
    cur = node
    while cur is not None:
        if predicate(cur):
            return cur
        cur = cur.get("parent")
    return None


def _is_part(node: dict[str, Any]) -> bool:
    return bool(PART_RE.match(node["title"] or ""))


def _is_chapter(node: dict[str, Any]) -> bool:
    return bool(CHAPTER_RE.match(node["title"] or ""))


def _chapter_meta(
    node: dict[str, Any],
    *,
    part_id: str | None = None,
    ordinal: int = 1,
    duplicate_count: int = 1,
) -> dict[str, Any]:
    match = CHAPTER_RE.match(node["title"] or "")
    number = int(match.group(1)) if match else None
    title = match.group(2).strip() if match else node["title"]
    base = f"{part_id}-ch{number:02d}" if part_id and number else (
        f"ch{number:02d}" if number else f"{part_id}-ch-{_slug(title)}" if part_id else f"ch-{_slug(title)}"
    )
    cid = f"{base}-{ordinal:02d}" if duplicate_count > 1 else base
    return {"chapter_id": cid, "number": number, "title": title}


def _section_rows(chapter_node: dict[str, Any], chapter_id: str) -> list[dict[str, Any]]:
    sections = []
    for sec_ordinal, sec in enumerate(
        (node for node in chapter_node["children"] if node["level"] == 3),
        start=1,
    ):
        match = SECTION_RE.match(sec["title"])
        number = match.group(1) if match else None
        sec_title = (match.group(2).strip() if match and match.group(2).strip() else sec["title"])
        section_id = f"{chapter_id}-sec{sec_ordinal:02d}"
        sec["_section_id"] = section_id
        sections.append(
            {
                "section_id": section_id,
                "number": number,
                "title": sec_title,
                "page_start": sec["page_start"],
                "page_end": sec["page_end"],
            }
        )
    return sections


def build_book(
    profile: dict[str, Any],
    *,
    subject: str = "",
    title: str = "",
    lang: str = "",
    version: str = "2",
) -> dict[str, Any]:
    """Dựng cây Part → Chapter → Section và ánh xạ từng trang.

    Không gọi API. Outline thiếu/sai vẫn trả book có cờ ``structure_incomplete``
    thay vì đoán bừa.
    """
    page_count = int(profile.get("page_count") or 0)
    raw_items = (profile.get("outline") or {}).get("items") or []
    items = [item for item in raw_items if int(item.get("page", 0)) >= 1]
    roots = _tree(items, page_count)
    all_nodes = _flatten(roots)
    flags: list[str] = []

    if not raw_items:
        flags.append("no_outline")
    elif (profile.get("outline") or {}).get("source") == "running_headers":
        flags.append("outline_inferred")
    if len(items) != len(raw_items):
        flags.append("outline_invalid_pages")
    if int((profile.get("outline") or {}).get("count", 0)) != len(raw_items):
        flags.append("outline_count_mismatch")

    parts: list[dict[str, Any]] = []
    part_nodes = [node for node in roots if _is_part(node)]
    part_number_counts: dict[int, int] = {}
    for node in part_nodes:
        match = PART_RE.match(node["title"])
        number = int(match.group(1)) if match else 0
        part_number_counts[number] = part_number_counts.get(number, 0) + 1

    for part_ordinal, node in enumerate(part_nodes, start=1):
        match = PART_RE.match(node["title"])
        number = int(match.group(1)) if match else part_ordinal
        part_title = match.group(2).strip() if match else node["title"]
        base_part_id = f"part-{number}"
        part_id = (
            f"{base_part_id}-{part_ordinal:02d}"
            if part_number_counts.get(number, 0) > 1
            else base_part_id
        )
        node["_part_id"] = part_id
        chapter_nodes = [
            child for child in node["children"]
            if child["level"] == 2 and _is_chapter(child)
        ]
        chapter_number_counts: dict[int | None, int] = {}
        for child in chapter_nodes:
            chapter_match = CHAPTER_RE.match(child["title"] or "")
            chapter_number = int(chapter_match.group(1)) if chapter_match else None
            chapter_number_counts[chapter_number] = chapter_number_counts.get(chapter_number, 0) + 1

        chapters = []
        intros = []
        for child in node["children"]:
            if child["level"] != 2:
                continue
            if _is_chapter(child):
                chapter_match = CHAPTER_RE.match(child["title"] or "")
                chapter_number = int(chapter_match.group(1)) if chapter_match else None
                same_number_nodes = [
                    candidate for candidate in chapter_nodes
                    if (
                        int(CHAPTER_RE.match(candidate["title"]).group(1))
                        if CHAPTER_RE.match(candidate["title"] or "")
                        else None
                    ) == chapter_number
                ]
                ordinal = same_number_nodes.index(child) + 1
                meta = _chapter_meta(
                    child,
                    part_id=part_id,
                    ordinal=ordinal,
                    duplicate_count=chapter_number_counts[chapter_number],
                )
                child["_chapter_id"] = meta["chapter_id"]
                child["_part_id"] = part_id
                sections = _section_rows(child, meta["chapter_id"])
                chapters.append(
                    {
                        **meta,
                        "part_id": part_id,
                        "page_start": child["page_start"],
                        "page_end": child["page_end"],
                        "sections": sections,
                        "flags": [] if sections else ["no_sections"],
                    }
                )
            else:
                intros.append(
                    {
                        "title": child["title"],
                        "page_start": child["page_start"],
                        "page_end": child["page_end"],
                    }
                )
        parts.append(
            {
                "part_id": part_id,
                "number": number,
                "title": part_title,
                "page_start": node["page_start"],
                "page_end": node["page_end"],
                "intros": intros,
                "chapters": chapters,
            }
        )

    # Fallback: outline không có Part; vẫn giữ Section cấp 3 và dùng ID duy nhất.
    if not parts:
        chapter_nodes = [
            node for node in all_nodes
            if node["level"] == 2 and _is_chapter(node)
        ]
        chapter_number_counts: dict[int | None, int] = {}
        for node in chapter_nodes:
            chapter_match = CHAPTER_RE.match(node["title"] or "")
            chapter_number = int(chapter_match.group(1)) if chapter_match else None
            chapter_number_counts[chapter_number] = chapter_number_counts.get(chapter_number, 0) + 1

        chapters = []
        for node in chapter_nodes:
            chapter_match = CHAPTER_RE.match(node["title"] or "")
            chapter_number = int(chapter_match.group(1)) if chapter_match else None
            same_number_nodes = [
                candidate for candidate in chapter_nodes
                if (
                    int(CHAPTER_RE.match(candidate["title"]).group(1))
                    if CHAPTER_RE.match(candidate["title"] or "")
                    else None
                ) == chapter_number
            ]
            ordinal = same_number_nodes.index(node) + 1
            meta = _chapter_meta(
                node,
                ordinal=ordinal,
                duplicate_count=chapter_number_counts[chapter_number],
            )
            node["_chapter_id"] = meta["chapter_id"]
            sections = _section_rows(node, meta["chapter_id"])
            chapters.append(
                {
                    **meta,
                    "part_id": None,
                    "page_start": node["page_start"],
                    "page_end": node["page_end"],
                    "sections": sections,
                    "flags": [] if sections else ["no_sections"],
                }
            )
        if chapters:
            parts.append(
                {
                    "part_id": "part-1",
                    "number": 1,
                    "title": title or "Book",
                    "page_start": chapters[0]["page_start"],
                    "page_end": page_count,
                    "intros": [],
                    "chapters": chapters,
                }
            )

    first_chapter = min((c["page_start"] for p in parts for c in p["chapters"]), default=1)
    last_chapter = max((c["page_end"] for p in parts for c in p["chapters"]), default=page_count)

    front_matter = [
        {"title": n["title"], "page_start": n["page_start"], "page_end": n["page_end"]}
        for n in roots
        if n["page_end"] < first_chapter and not _is_part(n)
    ]
    back_matter = [
        {"title": n["title"], "page_start": n["page_start"], "page_end": n["page_end"]}
        for n in roots
        if n["page_start"] > last_chapter and not _is_part(n)
    ]

    # Không có outline/chương: mọi trang thuộc một chương tổng hợp ch00.
    # Không đánh dấu orphan vì nội dung vẫn thuộc sách; trạng thái bị flagged.
    chapters_count = sum(len(p["chapters"]) for p in parts)
    synthetic = None
    if chapters_count == 0 and page_count > 0:
        synthetic = {
            "chapter_id": "ch00",
            "number": 0,
            "title": title or "Unstructured",
            "part_id": None,
            "page_start": 1,
            "page_end": page_count,
            "sections": [],
            "flags": ["synthetic"],
        }
        flags.append("synthetic_chapter")

    # Ánh xạ trang; không ép một section duy nhất nếu nhiều heading cùng bắt đầu trang.
    page_map: list[dict[str, Any]] = []
    previous: dict[str, Any] | None = None
    ambiguous_section_pages: list[int] = []
    for page in range(1, page_count + 1):
        if synthetic is not None:
            entry = {
                "page": page,
                "kind": "chapter",
                "part_id": None,
                "chapter_id": "ch00",
                "section_id": None,
            }
            page_map.append(entry)
            previous = entry
            continue

        candidates = [
            node for node in all_nodes
            if node["page_start"] <= page <= node["page_end"]
        ]
        if candidates:
            node = max(candidates, key=lambda item: (item["level"], item["page_start"]))
            part = _ancestor(node, _is_part)
            chapter = _ancestor(node, _is_chapter)
            if _is_chapter(node):
                chapter = node

            active_sections = [
                candidate for candidate in all_nodes
                if candidate["level"] == 3
                and _ancestor(candidate, _is_chapter) is chapter
                and candidate["page_start"] <= page <= candidate["page_end"]
                and candidate.get("_section_id")
            ] if chapter is not None else []
            section_ids = [str(candidate["_section_id"]) for candidate in active_sections]
            section_start_ids = [
                str(candidate["_section_id"])
                for candidate in active_sections
                if int(candidate["page_start"]) == page
            ]
            ambiguous = len(section_ids) > 1

            if active_sections:
                kind = "section"
            elif chapter is not None and node is chapter:
                kind = "chapter"
            elif node["level"] == 1 and node in roots and node["page_start"] < first_chapter:
                kind = "front_matter"
            elif node["level"] == 1 and node in roots and node["page_start"] > last_chapter:
                kind = "back_matter"
            elif node["level"] == 2:
                kind = "part_intro"
            else:
                kind = "part"

            entry = {
                "page": page,
                "kind": kind,
                "part_id": part.get("_part_id") if part else None,
                "chapter_id": chapter.get("_chapter_id") if chapter else None,
                "section_id": section_ids[0] if len(section_ids) == 1 else None,
            }
            if section_start_ids:
                entry["section_start_ids"] = section_start_ids
                entry["section_anchor_required"] = True
            if ambiguous:
                entry["section_ids"] = section_ids
                entry["section_ambiguous"] = True
                ambiguous_section_pages.append(page)
        else:
            if previous is not None:
                entry = {
                    key: value
                    for key, value in previous.items()
                    if key not in {
                        "section_ids",
                        "section_start_ids",
                        "section_ambiguous",
                        "section_anchor_required",
                    }
                }
                entry.update({"page": page, "orphan": True})
                flags.append(f"orphan_page:{page}")
            else:
                entry = {
                    "page": page,
                    "kind": "front_matter",
                    "part_id": None,
                    "chapter_id": None,
                    "section_id": None,
                    "orphan": True,
                }
                flags.append(f"orphan_page:{page}")
        page_map.append(entry)
        previous = entry

    # Same-page section starts are pending text-anchor resolution in the chunk stage.
    # Keep page-level evidence without marking the whole book failed prematurely.

    if chapters_count == 0:
        flags.append("no_chapters")
    if any(item.get("orphan") for item in page_map):
        flags.append("orphan_pages")

    return {
        "schema_version": "book.v1",
        "book_id": str(profile.get("book_id") or profile.get("source_id")),
        "source_id": str(profile.get("source_id") or ""),
        "subject": subject,
        "title": title,
        "lang": lang,
        "source_path": profile.get("source_path"),
        "source_sha256": profile.get("source_sha256"),
        "page_count": page_count,
        "outline": profile.get("outline") or {},
        "parts": parts,
        "chapters": [c for p in parts for c in p["chapters"]] or ([synthetic] if synthetic else []),
        "front_matter": front_matter,
        "back_matter": back_matter,
        "page_map": page_map,
        "stats": {
            "parts": len(parts),
            "chapters": chapters_count,
            "sections": sum(len(c["sections"]) for p in parts for c in p["chapters"]),
            "mapped_pages": len(page_map),
            "orphan_pages": sum(1 for item in page_map if item.get("orphan")),
            "front_matter_pages": sum(1 for item in page_map if item["kind"] == "front_matter"),
            "back_matter_pages": sum(1 for item in page_map if item["kind"] == "back_matter"),
            "section_ambiguous_pages": len(ambiguous_section_pages),
        },
        "stage_versions": {"s1": version},
        "status": "built" if chapters_count and not any(f.startswith("orphan_page:") for f in flags) else "flagged",
        "flags": flags,
        "generated_at": utc_iso(),
    }


def book_path(book_id: str) -> Path:
    from ..core.paths import book_work_dir

    return book_work_dir(book_id) / "book.v1.json"


def write_book(book: dict[str, Any], book_id: str | None = None) -> Path:
    bid = book_id or str(book["book_id"])
    path = book_path(bid)
    write_json(path, book)
    return path


def load_book(book_id: str) -> dict[str, Any]:
    path = book_path(book_id)
    if not path.exists():
        raise ProbeError(f"Chưa có book.v1.json cho {book_id}: {path}")
    return read_json(path)
