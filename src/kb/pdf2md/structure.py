"""S1: dựng cấu trúc sách (book.v1.json) từ outline S0, 0 request."""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path
from typing import Any

from ..core.errors import ProbeError
from ..core.paths import CONFIG_DIR, work_db_path
from ..core.schema import read_json, utc_iso, write_json


def load_chapter_overrides() -> dict[str, Any]:
    """Biên chương thủ công (configs/chapters.yaml) cho sách không có outline dùng được."""
    path = CONFIG_DIR / "chapters.yaml"
    if not path.exists():
        return {}
    try:
        import yaml

        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001 - config hỏng thì bỏ qua, giữ fallback ch00
        return {}
    books = data.get("books") if isinstance(data, dict) else None
    return books if isinstance(books, dict) else {}


def _override_outline(override: dict[str, Any]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for entry in override.get("chapters") or []:
        if not isinstance(entry, dict) or not entry.get("page_start"):
            continue
        if entry.get("kind") == "chapter":
            number = int(entry.get("number") or 0)
            title = str(entry.get("title") or "").strip()
            items.append({"level": 2, "title": f"Chapter {number}: {title}", "page": int(entry["page_start"])})
        else:
            items.append({"level": 1, "title": str(entry.get("title") or "").strip(), "page": int(entry["page_start"])})
    return items

PART_RE = re.compile(r"^Part\s+(\d+)\s*:\s*(.+)$", re.IGNORECASE)
CHAPTER_RE = re.compile(
    r"^(?:ch|chapter|chương)\b\.?\s*(\d+|[IVXL]+\b)\s*[:.\-–—]?\s*(.*)$", re.IGNORECASE
)
ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50}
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


def _number(value: str) -> int:
    if value.isdigit():
        return int(value)
    digits = [ROMAN[c] for c in value.upper()]
    return sum(-d if d < nxt else d for d, nxt in zip(digits, digits[1:] + [0]))


def _is_part(node: dict[str, Any]) -> bool:
    return bool(PART_RE.match(node["title"] or ""))


def _is_chapter(node: dict[str, Any]) -> bool:
    return bool(CHAPTER_RE.match(unicodedata.normalize("NFC", node["title"] or "")))


def _chapter_meta(node: dict[str, Any]) -> dict[str, Any]:
    raw = unicodedata.normalize("NFC", node["title"] or "")
    match = CHAPTER_RE.match(raw)
    number = _number(match.group(1)) if match else None
    title = (match.group(2).strip() or raw) if match else raw
    cid = f"ch{number:02d}" if number else f"ch-{_slug(title)}"
    return {"chapter_id": cid, "number": number, "title": title}


def build_book(
    profile: dict[str, Any],
    *,
    subject: str = "",
    title: str = "",
    lang: str = "",
    version: str = "1",
) -> dict[str, Any]:
    """Dựng cây Part → Chapter → Section và ánh xạ từng trang.

    Không gọi API. Outline thiếu/sai vẫn trả book có cờ ``structure_incomplete``
    thay vì đoán bừa.
    """
    page_count = int(profile.get("page_count") or 0)
    flags: list[str] = []
    overrides = load_chapter_overrides()
    ov = overrides.get(str(profile.get("book_id") or "")) or overrides.get(str(profile.get("source_id") or ""))
    used_override = False
    if isinstance(ov, dict) and ov.get("chapters"):
        override_items = _override_outline(ov)
        if override_items:
            raw_items = override_items
            used_override = True
            flags.append("chapter_override")
        else:
            raw_items = (profile.get("outline") or {}).get("items") or []
    else:
        raw_items = (profile.get("outline") or {}).get("items") or []
    items = [item for item in raw_items if int(item.get("page", 0)) >= 1]
    roots = _tree(items, page_count)
    all_nodes = _flatten(roots)

    if not raw_items:
        flags.append("no_outline")
    elif (profile.get("outline") or {}).get("source") == "running_headers" and not used_override:
        flags.append("outline_inferred")
    if not used_override:
        if len(items) != len(raw_items):
            flags.append("outline_invalid_pages")
        if int((profile.get("outline") or {}).get("count", 0)) != len(raw_items):
            flags.append("outline_count_mismatch")

    parts: list[dict[str, Any]] = []
    part_nodes = [n for n in roots if _is_part(n)]
    for index, node in enumerate(part_nodes, start=1):
        match = PART_RE.match(node["title"])
        number = int(match.group(1)) if match else index
        part_title = match.group(2).strip() if match else node["title"]
        node["_part_id"] = f"part-{number}"
        chapters = []
        intros = []
        for child in node["children"]:
            if child["level"] != 2:
                continue
            if _is_chapter(child):
                meta = _chapter_meta(child)
                child["_chapter_id"] = meta["chapter_id"]
                child["_part_id"] = node["_part_id"]
                sections = []
                for sec in child["children"]:
                    if sec["level"] != 3:
                        continue
                    sm = SECTION_RE.match(sec["title"])
                    sid = sm.group(1) if sm else f"{meta['chapter_id']}-s{len(sections) + 1:02d}"
                    sec["_section_id"] = sid
                    sec_title = (sm.group(2).strip() if sm and sm.group(2).strip() else sec["title"])
                    sections.append(
                        {
                            "section_id": sid,
                            "title": sec_title,
                            "page_start": sec["page_start"],
                            "page_end": sec["page_end"],
                        }
                    )
                chapters.append(
                    {
                        **meta,
                        "part_id": f"part-{number}",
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
                "part_id": f"part-{number}",
                "number": number,
                "title": part_title,
                "page_start": node["page_start"],
                "page_end": node["page_end"],
                "intros": intros,
                "chapters": chapters,
            }
        )

    # Fallback: outline không có Part, lấy chapter ở level nông nhất có chương.
    if not parts:
        chapters = []
        top = min((n["level"] for n in all_nodes if _is_chapter(n)), default=None)
        for node in all_nodes:
            if node["level"] == top and _is_chapter(node):
                meta = _chapter_meta(node)
                node["_chapter_id"] = meta["chapter_id"]
                sections = []
                for sec in node["children"]:
                    sm = SECTION_RE.match(sec["title"] or "")
                    sid = sm.group(1) if sm else f"{meta['chapter_id']}-s{len(sections) + 1:02d}"
                    sec["_section_id"] = sid
                    sections.append(
                        {
                            "section_id": sid,
                            "title": sm.group(2).strip() if sm and sm.group(2).strip() else sec["title"],
                            "page_start": sec["page_start"],
                            "page_end": sec["page_end"],
                        }
                    )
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

    # Ánh xạ trang: chọn node sâu nhất chứa trang; ưu tiên section > chapter.
    profile_pages = {
        int(p["page"]): p for p in (profile.get("pages") or []) if isinstance(p, dict) and p.get("page")
    }
    page_map: list[dict[str, Any]] = []
    previous: dict[str, Any] | None = None
    for page in range(1, page_count + 1):
        if synthetic is not None:
            entry = {
                "page": page,
                "kind": "chapter",
                "part_id": None,
                "chapter_id": "ch00",
                "section_id": None,
            }
            src = profile_pages.get(page) or {}
            entry["printed_page"] = src.get("printed_page")
            entry["source_kind"] = src.get("source_kind") or "printed"
            page_map.append(entry)
            previous = entry
            continue
        candidates = [n for n in all_nodes if n["page_start"] <= page <= n["page_end"]]
        if candidates:
            node = max(candidates, key=lambda n: (n["level"], n["page_start"]))
            part = _ancestor(node, _is_part)
            chapter = _ancestor(node, _is_chapter)
            if node is not chapter and _is_chapter(node):
                chapter = node
            section = _ancestor(node, lambda n: "_section_id" in n)
            if section is not None:
                kind = "section"
            elif chapter is not None and node is chapter:
                kind = "chapter"
            elif node["level"] == 1 and node in roots and node["page_start"] < first_chapter:
                kind = "front_matter"
            elif node["level"] == 1 and node in roots and node["page_start"] > last_chapter:
                kind = "back_matter"
            elif part is not None and node["level"] == 2:
                kind = "part_intro"
            else:
                kind = "part"
            entry = {
                "page": page,
                "kind": kind,
                "part_id": part.get("_part_id") if part else None,
                "chapter_id": chapter.get("_chapter_id") if chapter else None,
                "section_id": section["_section_id"] if section else None,
            }
        else:
            if previous is not None:
                entry = {**previous, "page": page, "orphan": True}
                flags.append(f"orphan_page:{page}")
            else:
                entry = {"page": page, "kind": "front_matter", "part_id": None, "chapter_id": None, "section_id": None, "orphan": True}
                flags.append(f"orphan_page:{page}")
        src = profile_pages.get(page) or {}
        entry["printed_page"] = src.get("printed_page")
        entry["source_kind"] = src.get("source_kind") or "printed"
        page_map.append(entry)
        previous = entry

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
        "doi": (profile.get("identity") or {}).get("doi"),
        "identity": profile.get("identity") or {"content_sha256": profile.get("source_sha256")},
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
        },
        "stage_versions": {"s1": version},
        "status": "built" if chapters_count and not any(f.startswith("orphan_page:") for f in flags) else "flagged",
        "flags": flags,
        "generated_at": utc_iso(),
    }


def _key(text: str) -> str:
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFC", str(text or "")).lower())


def is_heading(text: str, title: str) -> bool:
    """Khối chữ có mở đầu bằng tiêu đề chương/mục (bỏ qua tiền tố đánh số)."""
    raw = unicodedata.normalize("NFC", str(text or "")).strip()
    match = CHAPTER_RE.match(raw)
    if match:
        raw = match.group(2)
    raw = re.sub(r"^\d+(?:\.\d+)*\.?\s+", "", raw)
    want = _key(title)
    return bool(want) and _key(raw).startswith(want)


def place_blocks(book: dict[str, Any], blocks: Any) -> list[dict[str, Any]]:
    """Gán chapter_id/section_id cho từng block theo VỊ TRÍ tiêu đề, không theo đầu trang.

    Không tìm thấy tiêu đề trên trang bắt đầu thì chuyển ngay đầu trang (như cũ).
    """
    rows = [dict(b) for b in sorted(blocks, key=lambda b: (int(b["page"]), int(b.get("block", 0))))]
    heads = []
    for chapter in book.get("chapters", []):
        if "synthetic" in (chapter.get("flags") or []):
            return rows
        heads.append((int(chapter["page_start"]), chapter, None))
        heads.extend((int(s["page_start"]), chapter, s) for s in chapter.get("sections", []))
    anchors: dict[int, list] = {}
    by_page_start: dict[int, list] = {}
    used: set[int] = set()
    for page, chapter, section in heads:
        title = (section or chapter)["title"]
        for i, row in enumerate(rows):
            if int(row["page"]) == page and i not in used and is_heading(row.get("plain") or row.get("markdown"), title):
                used.add(i)
                anchors.setdefault(i, []).append((chapter, section))
                break
        else:
            by_page_start.setdefault(page, []).append((chapter, section))
    current: tuple = (None, None)
    last_page = 0
    for i, row in enumerate(rows):
        page = int(row["page"])
        for start in sorted(p for p in by_page_start if last_page < p <= page):
            current = by_page_start[start][-1]
        last_page = page
        for current in anchors.get(i, []):
            row["heading"] = True
        chapter, section = current
        if chapter is None or page > int(chapter["page_end"]) + 1 or row.get("chapter_id"):
            continue
        row["chapter_id"] = chapter["chapter_id"]
        row["section_id"] = section["section_id"] if section else None
    return rows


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
