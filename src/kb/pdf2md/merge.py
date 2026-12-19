"""S7 (nền): ghép blocks S3 thành Markdown theo chương/mục, 0 request."""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any, Iterable

import yaml

from ..core.paths import LIBRARY_DIR, book_work_dir
from .structure import is_heading, place_blocks


def _slug(value: str, limit: int = 70) -> str:
    value = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
    return (value or "item")[:limit].strip("-")


def _front_matter(book: dict[str, Any], chapter: dict[str, Any]) -> str:
    meta = {
        "book_id": book.get("book_id"),
        "source_id": book.get("source_id"),
        "title": book.get("title") or "",
        "subject": book.get("subject") or "",
        "lang": book.get("lang") or "",
        "chapter_id": chapter.get("chapter_id"),
        "chapter_number": chapter.get("number"),
        "chapter_title": chapter.get("title"),
        "pages": [chapter.get("page_start"), chapter.get("page_end")],
        "source_sha256": book.get("source_sha256"),
    }
    return "---\n" + yaml.safe_dump(meta, allow_unicode=True, sort_keys=False).strip() + "\n---\n"


def _figure_line(figure: dict[str, Any]) -> str:
    number = str(figure.get("number") or "").strip()
    caption = str(figure.get("caption") or "").strip()
    caption = re.sub(r"^(?:Figure|Active\s+Figure|Hình)\s+[\d.\-]+\s*", "", caption, flags=re.IGNORECASE).strip()
    file = Path(str(figure.get("library_file") or figure.get("file") or "")).as_posix()
    label = f"Figure {number}" if number else "Hình"
    alt = f"{label}: {caption}" if caption else label
    line = f"![{alt}]({file})"
    chart_text = str(figure.get("chart_text") or "").strip()
    if chart_text:
        # C4(e)(i): chữ trong hình đi kèm dưới dạng sidecar, không trộn vào thân bài.
        quoted = "\n".join("> " + row.strip() for row in chart_text.splitlines() if row.strip())
        line += f"\n\n> chart_text{(' ' + label) if number else ''}:\n{quoted}"
    return line


def _plain_norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\wÀ-ỹ]+", " ", str(text or "").lower())).strip()


def _chart_sidecar(page_figures: list[dict[str, Any]]) -> list[str]:
    return [_plain_norm(f.get("chart_text")) for f in page_figures if str(f.get("chart_text") or "").strip()]


def chapter_markdown(
    book: dict[str, Any],
    chapter: dict[str, Any],
    blocks_by_page: dict[int, list[dict[str, Any]]],
    figures_by_page: dict[int, list[dict[str, Any]]] | None = None,
) -> str:
    lines: list[str] = [_front_matter(book, chapter), ""]
    number = chapter.get("number")
    heading = f"Ch {number}: {chapter.get('title')}" if number else str(chapter.get("title") or "")
    lines.append(f"# {heading}".strip())
    lines.append("")

    sections = {s["section_id"]: s for s in chapter.get("sections", [])}
    page_map = {int(item["page"]): item for item in book.get("page_map", [])}
    emitted_sections: set[str] = set()
    cid = chapter.get("chapter_id")

    pages = set(range(int(chapter["page_start"]), int(chapter["page_end"]) + 1))
    pages |= {p for p, rows in blocks_by_page.items() if any(b.get("chapter_id") == cid for b in rows)}
    for page in sorted(pages):
        entry = page_map.get(page) or {}
        page_blocks = [b for b in blocks_by_page.get(page, []) if b.get("chapter_id") in (cid, None)]
        if page > int(chapter["page_end"]):
            page_blocks = [b for b in page_blocks if b.get("chapter_id") == cid]
        in_range = int(chapter["page_start"]) <= page <= int(chapter["page_end"])
        page_figures = (figures_by_page or {}).get(page, []) if in_range else []
        if not page_blocks and not page_figures:
            continue
        if entry.get("orphan"):
            lines.append(f"<!-- trang {page}: mồ côi, cần duyệt -->")
        sidecars = _chart_sidecar(page_figures)
        for block in page_blocks:
            kind = block.get("kind")
            markdown = (block.get("markdown") or "").strip()
            if not markdown:
                continue
            if kind == "figure_label":
                continue
            if sidecars and kind != "table":
                plain = _plain_norm(block.get("plain") or re.sub(r"[$#*`>|]", " ", markdown))
                # C4(e)(i): bỏ khối thân bài trùng chữ đã nằm trong chart_text của hình cùng trang.
                if plain and len(plain) >= 3 and any(plain in side or side in plain for side in sidecars if len(side) >= 3):
                    continue
            section = sections.get(block.get("section_id"))
            if section and section["section_id"] not in emitted_sections:
                emitted_sections.add(section["section_id"])
                sid = section["section_id"]
                number_part = "" if "-s" in sid else f"{sid} "
                lines.extend([f"## {number_part}{section['title']}", ""])
            if block.get("heading"):
                title = (section or chapter)["title"]
                plain = str(block.get("plain") or "")
                # Bỏ khối chỉ chứa tiêu đề vì heading đã được ghi ở trên.
                if is_heading(plain, title) and len(plain) <= len(title) + 24:
                    continue
            if kind in ("math",) and not markdown.startswith("$$"):
                markdown = f"$$\n{markdown}\n$$"
            if block.get("confidence", 1.0) < 0.7:
                flags = ", ".join(block.get("flags") or [])
                lines.append(f"<!-- trang {page}, khối {block.get('block')}: confidence thấp; {flags} -->")
            lines.append(markdown)
            lines.append("")
        for figure in page_figures:
            lines.append(_figure_line(figure))
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _load_and_copy_figures(book_id: str, root: Path) -> dict[int, list[dict[str, Any]]]:
    """Đọc figures.v1.jsonl, chép ảnh vào library để link tương đối hoạt động."""
    path = book_work_dir(book_id) / "figures.v1.jsonl"
    by_page: dict[int, list[dict[str, Any]]] = {}
    if not path.exists():
        return by_page
    target_dir = root / "figures"
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        rel = row.get("file")
        if not rel:
            continue
        source = book_work_dir(book_id) / str(rel)
        if not source.exists():
            continue
        name = source.name
        dest = target_dir / name
        if not dest.exists() or dest.stat().st_size != source.stat().st_size:
            target_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, dest)
        row["library_file"] = f"figures/{name}"
        by_page.setdefault(int(row.get("page") or 0), []).append(row)
    for rows in by_page.values():
        rows.sort(key=lambda r: str(r.get("number") or ""))
    return by_page


def merge_book(
    book: dict[str, Any],
    blocks: Iterable[dict[str, Any]],
    *,
    chapters: set[int] | None = None,
    library_dir: Path | None = None,
) -> dict[str, Any]:
    by_page: dict[int, list[dict[str, Any]]] = {}
    for block in place_blocks(book, blocks):
        by_page.setdefault(int(block["page"]), []).append(block)
    for rows in by_page.values():
        rows.sort(key=lambda r: int(r.get("block", 0)))

    subject = str(book.get("subject") or "unknown")
    book_id = str(book.get("book_id") or "book")
    root = (library_dir or LIBRARY_DIR) / subject / book_id
    root.mkdir(parents=True, exist_ok=True)
    figures_by_page = _load_and_copy_figures(book_id, root)
    written = []
    index_lines = [
        "---",
        f"book_id: {book_id}",
        f"title: {yaml.safe_dump(book.get('title') or book_id, allow_unicode=True).strip()}",
        "---",
        "",
        f"# {book.get('title') or book_id}",
        "",
    ]
    expected_names: set[str] = set()
    for chapter in book.get("chapters", []):
        number = chapter.get("number")
        if chapters is not None and number not in chapters:
            continue
        markdown = chapter_markdown(book, chapter, by_page, figures_by_page)
        name = f"ch{number:02d}.md" if number else f"{chapter.get('chapter_id') or 'ch00'}.md"
        expected_names.add(name)
        target = root / name
        target.write_text(markdown, encoding="utf-8")
        written.append(str(target))
        label = f"Ch {number}: {chapter.get('title')}" if number else str(chapter.get("title"))
        index_lines.append(f"- [{label}]({name}) - trang {chapter.get('page_start')}–{chapter.get('page_end')}")
    # Dọn file chương cũ do lần merge trước sinh ra với tên khác.
    for stale in root.glob("ch*.md"):
        if stale.name not in expected_names and stale.name != "index.md":
            stale.unlink()
    (root / "index.md").write_text("\n".join(index_lines).rstrip() + "\n", encoding="utf-8")
    # Bản sao cấu trúc sách để md2chunk đọc trực tiếp library/<môn>/<sách>/book.v1.json
    (root / "book.v1.json").write_text(
        json.dumps(book, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return {
        "book_id": book_id,
        "subject": subject,
        "directory": str(root),
        "files": written,
        "chapters": len(written),
    }
