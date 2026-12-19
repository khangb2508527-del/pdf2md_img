"""S7 (nền): ghép blocks S3 thành Markdown theo chương/mục, 0 request."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any, Iterable

import yaml

from ..core.paths import LIBRARY_DIR, book_work_dir
from ..core.provenance import active_source_sha256, vision_equation_input_fingerprint
from ..core.schema import read_json, read_jsonl, sha256_file
from .anchors import find_section_heading_block_index, remove_section_heading_line



def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _atomic_write_text(path: Path, content: str) -> None:
    """Write one artifact through a sibling temp file, then atomically replace it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    temp_path = Path(temp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)
    finally:
        temp_path.unlink(missing_ok=True)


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


def _natural_key(value: Any) -> tuple:
    """\"2.2\" < \"2.10\" (sắp theo số, không theo chuỗi)."""
    return tuple(int(t) if t.isdigit() else t for t in re.split(r"(\d+)", str(value or "")))


def _area(b: list[float]) -> float:
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def _inter(a: list[float], b: list[float]) -> float:
    return _area([max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])])


def load_vision_equations(book_id: str) -> dict[int, list[dict[str, Any]]]:
    """Load only Vision rows bound to the active PDF and current equation candidates."""
    work = book_work_dir(book_id)
    source_sha256 = active_source_sha256(book_id)
    vision_path = work / "vision.v1.jsonl"
    equation_path = work / "equations.v1.jsonl"
    summary_path = work / "s6.summary.json"
    if (
        not source_sha256
        or not vision_path.is_file()
        or not equation_path.is_file()
        or not summary_path.is_file()
    ):
        return {}

    summary = read_json(summary_path)
    stage_fingerprint = str(summary.get("stage_fingerprint") or "")
    if summary.get("source_sha256") != source_sha256 or not stage_fingerprint:
        return {}

    expected_inputs: set[str] = set()
    for equation in read_jsonl(equation_path):
        if equation.get("source_sha256") != source_sha256:
            continue
        expected_inputs.add(
            vision_equation_input_fingerprint(
                equation,
                source_sha256=source_sha256,
                stage_fingerprint=stage_fingerprint,
            )
        )

    latest: dict[str, dict[str, Any]] = {}
    for line in vision_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        input_fingerprint = str(row.get("input_fingerprint") or "")
        if (
            input_fingerprint in expected_inputs
            and row.get("source_sha256") == source_sha256
            and row.get("stage_fingerprint") == stage_fingerprint
        ):
            latest[input_fingerprint] = row

    out: dict[int, list[dict[str, Any]]] = {}
    for row in latest.values():
        if str(row.get("latex") or "").strip() and row.get("bbox"):
            out.setdefault(int(row["page"]), []).append(row)
    for rows in out.values():
        rows.sort(key=lambda row: (float((row.get("bbox") or [0, 0])[1]), str(row.get("eq_id") or "")))
    return out


def apply_vision_equations(blocks: list[dict[str, Any]], rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Đưa LaTeX từ vision vào block.

    - Block toán (math/text_math) phủ >= 60% vùng công thức và không lớn hơn nhiều: thay bằng $$...$$.
    - Trường hợp khác (công thức nằm giữa đoạn văn, phân số): không đụng vào chữ local, chèn thêm
      chú thích ``<!-- vision eq_id: ... -->`` sau khối để không mất kết quả và không nhân đôi nội dung.
    Công thức cần duyệt được gắn chú thích để người/bước sau kiểm tra.
    """
    out = [dict(b) for b in blocks]
    for row in rows:
        eq_box = [float(v) for v in row["bbox"]]
        eq_area = max(_area(eq_box), 1.0)
        latex = str(row["latex"]).strip()
        best, best_cover = None, 0.0
        for block in out:
            bbox = block.get("bbox")
            if not bbox:
                continue
            cover = _inter(eq_box, [float(v) for v in bbox]) / eq_area
            if cover > best_cover:
                best, best_cover = block, cover
        if best is None or best_cover < 0.5:
            continue
        note = ""
        if row.get("needs_review") or row.get("source") == "local_fallback":
            flags = ", ".join(row.get("flags") or [])
            note = f"\n<!-- công thức {row.get('eq_id')} cần duyệt: {flags} -->"
        block_area = _area([float(v) for v in best["bbox"]])
        replaceable = best.get("kind") in ("math", "text_math") and block_area <= 1.8 * eq_area
        if replaceable:
            best["markdown"] = f"$$\n{latex}\n$$" + note
            best["source"] = "vision"
            best.setdefault("flags", [])
            best["flags"] = list(best["flags"]) + ["vision_equation"]
        else:
            safe = latex.replace("--", "- -").replace("\n", " ")
            best["markdown"] = (best.get("markdown") or "") + f"\n<!-- vision {row.get('eq_id')}: {safe} -->" + note
    return out


def _figure_slot(figure: dict[str, Any], page_blocks: list[dict[str, Any]]) -> int:
    """Chỉ số block mà hình nên đứng TRƯỚC (thường là khối caption/đoạn ngay dưới hình, cùng cột)."""
    bbox = figure.get("bbox")
    if not bbox:
        return len(page_blocks)
    fx0, fy0, fx1, fy1 = [float(v) for v in bbox]
    for index, block in enumerate(page_blocks):
        bb = block.get("bbox")
        if not bb:
            continue
        x_overlap = min(fx1, float(bb[2])) - max(fx0, float(bb[0]))
        if x_overlap >= 0.3 * min(fx1 - fx0, float(bb[2]) - float(bb[0])) and float(bb[1]) >= fy1 - 2:
            return index
    return len(page_blocks)


def _figure_line(figure: dict[str, Any]) -> str:
    number = str(figure.get("number") or "").strip()
    caption = str(figure.get("caption") or "").strip()
    caption = re.sub(
        r"^(?:Active\s+Figure|Figure|Fig\.?|Hình(?:\s+vẽ)?|Sơ\s+đồ|Đồ\s+thị)\s+(?:[A-Z][.\-])?[\d.\-]+\s*",
        "",
        caption,
        flags=re.IGNORECASE,
    ).strip()
    caption = re.sub(r"\s+", " ", caption).replace("[", "(").replace("]", ")")
    file = Path(str(figure.get("library_file") or figure.get("file") or "")).as_posix()
    label = f"Figure {number}" if number else "Hình"
    alt = f"{label}: {caption}" if caption else label
    return f"![{alt}]({file})"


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

    sections_by_page: dict[int, list[dict[str, Any]]] = {}
    for section in chapter.get("sections", []):
        sections_by_page.setdefault(int(section["page_start"]), []).append(section)
    page_map = {int(item["page"]): item for item in book.get("page_map", [])}

    for page in range(int(chapter["page_start"]), int(chapter["page_end"]) + 1):
        entry = page_map.get(page) or {}
        page_blocks = [dict(block) for block in blocks_by_page.get(page, [])]
        page_figures = (figures_by_page or {}).get(page, [])
        sections = sections_by_page.get(page, [])

        section_anchors: dict[int, list[dict[str, Any]]] = {}
        fallback_sections = []
        for section in sections:
            anchor = find_section_heading_block_index(page_blocks, section)
            if anchor is None:
                anchor = 0
                fallback_sections.append(section)
            else:
                page_blocks[anchor] = remove_section_heading_line(page_blocks[anchor], section)
            section_anchors.setdefault(anchor, []).append(section)

        if entry.get("orphan"):
            lines.append(f"<!-- trang {page}: mồ côi, cần duyệt -->")
        if fallback_sections:
            ids = ", ".join(str(section.get("section_id")) for section in fallback_sections)
            lines.append(
                f"<!-- Không tìm thấy anchor văn bản cho section {ids}; heading đặt đầu trang và cần duyệt. -->"
            )

        pending = sorted(page_figures, key=lambda f: _natural_key(f.get("number")))
        slots = {id(f): _figure_slot(f, page_blocks) for f in pending}
        for index, block in enumerate(page_blocks + [None]):
            anchored_sections = section_anchors.get(index, [])
            if len(anchored_sections) > 1:
                ids = ", ".join(str(section.get("section_id")) for section in anchored_sections)
                lines.append(
                    f"<!-- Nhiều section cùng khớp một block văn bản ({ids}); ranh giới cần duyệt. -->"
                )
            for section in anchored_sections:
                label = section.get("number") or section.get("section_id") or ""
                title_text = str(section.get("title") or "").strip()
                heading_text = f"{label} {title_text}".strip()
                lines.append(f"## {heading_text}".strip())
                lines.append("")

            for figure in [f for f in pending if slots[id(f)] == index]:
                lines.append(_figure_line(figure))
                lines.append("")

            if block is None:
                continue
            kind = block.get("kind")
            markdown = (block.get("markdown") or "").strip()
            if not markdown:
                continue
            if kind == "figure_label":
                continue
            if kind in ("math",) and not markdown.startswith("$$"):
                markdown = f"$$\n{markdown}\n$$"
            if block.get("confidence", 1.0) < 0.7:
                flags = ", ".join(block.get("flags") or [])
                lines.append(f"<!-- trang {page}, khối {block.get('block')}: confidence thấp; {flags} -->")
            lines.append(markdown)
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _load_and_copy_figures(book_id: str, root: Path) -> dict[int, list[dict[str, Any]]]:
    """Copy only figure files bound to the active PDF and S5 stage summary."""
    work = book_work_dir(book_id)
    path = work / "figures.v1.jsonl"
    summary_path = work / "s5.summary.json"
    by_page: dict[int, list[dict[str, Any]]] = {}
    source_sha256 = active_source_sha256(book_id)
    if not source_sha256 or not path.is_file() or not summary_path.is_file():
        return by_page
    summary = read_json(summary_path)
    stage_fingerprint = str(summary.get("stage_fingerprint") or "")
    if summary.get("source_sha256") != source_sha256 or not stage_fingerprint:
        return by_page

    target_dir = root / "figures"
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if (
            row.get("source_sha256") != source_sha256
            or row.get("stage_fingerprint") != stage_fingerprint
        ):
            continue
        rel = row.get("file")
        expected_image_sha = str(row.get("sha256") or "")
        if not rel or not expected_image_sha:
            continue
        source = work / str(rel)
        if not source.is_file():
            continue
        if sha256_file(source) != expected_image_sha:
            continue
        name = source.name
        dest = target_dir / name
        if not dest.exists() or sha256_file(dest) != expected_image_sha:
            target_dir.mkdir(parents=True, exist_ok=True)
            fd, temp_name = tempfile.mkstemp(
                prefix=f".{name}.", suffix=".copy", dir=str(target_dir)
            )
            os.close(fd)
            temp_path = Path(temp_name)
            try:
                shutil.copy2(source, temp_path)
                if sha256_file(temp_path) != expected_image_sha:
                    raise OSError(f"figure copy verification failed: {source}")
                os.replace(temp_path, dest)
            finally:
                temp_path.unlink(missing_ok=True)
        row["library_file"] = f"figures/{name}"
        by_page.setdefault(int(row.get("page") or 0), []).append(row)
    for rows in by_page.values():
        rows.sort(key=lambda r: _natural_key(r.get("number")))
    return by_page


def merge_book(
    book: dict[str, Any],
    blocks: Iterable[dict[str, Any]],
    *,
    chapters: set[int] | None = None,
    library_dir: Path | None = None,
) -> dict[str, Any]:
    by_page: dict[int, list[dict[str, Any]]] = {}
    for block in blocks:
        by_page.setdefault(int(block["page"]), []).append(block)
    for rows in by_page.values():
        rows.sort(key=lambda r: int(r.get("block", 0)))

    subject = str(book.get("subject") or "unknown")
    book_id = str(book.get("book_id") or "book")
    for page, rows in load_vision_equations(book_id).items():
        if page in by_page:
            by_page[page] = apply_vision_equations(by_page[page], rows)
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
    chapter_number_counts: dict[int, int] = {}
    for chapter in book.get("chapters", []):
        number = chapter.get("number")
        if number is not None:
            chapter_number_counts[int(number)] = chapter_number_counts.get(int(number), 0) + 1
    for chapter in book.get("chapters", []):
        number = chapter.get("number")
        if chapters is not None and number not in chapters:
            continue
        markdown = chapter_markdown(book, chapter, by_page, figures_by_page)
        chapter_id = str(chapter.get("chapter_id") or "ch00")
        if number is not None and chapter_number_counts.get(int(number), 0) == 1:
            name = f"ch{int(number):02d}.md"
        elif number is not None:
            name = f"ch{int(number):02d}-{_slug(chapter_id, 50)}.md"
        else:
            name = f"ch-{_slug(chapter_id, 60)}.md"
        expected_names.add(name)
        target = root / name
        _atomic_write_text(target, markdown)
        written.append(str(target))
    # The navigation index always describes the complete book, not just this filtered run.
    # Filtered merges update selected chapter files only and must preserve all other chapters.
    for chapter in book.get("chapters", []):
        number = chapter.get("number")
        name = f"ch{number:02d}.md" if number else f"{chapter.get('chapter_id') or 'ch00'}.md"
        if chapters is not None and name not in expected_names and not (root / name).is_file():
            continue
        label = f"Ch {number}: {chapter.get('title')}" if number else str(chapter.get("title"))
        index_lines.append(f"- [{label}]({name}) - trang {chapter.get('page_start')}–{chapter.get('page_end')}")
    _atomic_write_text(root / "index.md", "\n".join(index_lines).rstrip() + "\n")
    # Bản sao cấu trúc sách để md2chunk đọc trực tiếp library/<môn>/<sách>/book.v1.json
    _atomic_write_text(
        root / "book.v1.json",
        json.dumps(book, ensure_ascii=False, indent=2) + "\n",
    )
    # Delete obsolete chapters only after all replacement metadata was written successfully.
    if chapters is None:
        for stale in root.glob("ch*.md"):
            if stale.name not in expected_names and stale.name != "index.md":
                stale.unlink()
    return {
        "book_id": book_id,
        "subject": subject,
        "directory": str(root),
        "files": written,
        "chapters": len(written),
    }
