"""md2chunk: chia Markdown/blocks thành chunk.v2 có metadata và citation."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Iterable

from ..core.schema import canonical_json, sha256_text, utc_iso, write_json, write_jsonl
from ..pdf2md.anchors import find_section_heading_block_index

TYPE_PATTERNS = [
    ("example", re.compile(r"^(Example|Ví dụ|Ví dụ\s+\d)", re.IGNORECASE)),
    ("quiz", re.compile(r"^(Quick Quiz|What If|Câu hỏi|Trắc nghiệm)", re.IGNORECASE)),
    ("problem", re.compile(r"^(Problems|Bài tập|Câu hỏi ôn tập|Vấn đề thảo luận)", re.IGNORECASE)),
    ("summary", re.compile(r"^(Summary|Tóm tắt|TÓM TẮT)", re.IGNORECASE)),
    ("answer", re.compile(r"^(Answer|Trả lời|Lời giải)", re.IGNORECASE)),
]
MATH_HINT = re.compile(r"\$\$|\\frac|\\lim|\\Delta|\\rho|\\sqrt|\\sum|\\int|\\equiv|\\vec|\\partial")

# Cờ chỉ mô tả nội dung, không phải lỗi cần review.
BENIGN_FLAGS = {"has_math", "fraction_candidates", "legacy_vn_decoded"}


def estimate_tokens(text: str) -> int:
    return max(1, len(re.findall(r"\S+", text)) if any(ord(c) > 127 for c in text) else len(text) // 4)


def _slug(value: str, limit: int = 40) -> str:
    value = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
    return (value or "x")[:limit].strip("-")


def classify_type(title: str, text: str) -> str:
    for kind, pattern in TYPE_PATTERNS:
        if pattern.search(title or ""):
            return kind
    if MATH_HINT.search(text):
        return "equations"
    return "concept"


# Nguyên tử không được cắt: code fence, công thức hiển thị, công thức nội dòng, khối bảng.
_ATOM = re.compile(
    r"(?ms)"
    r"(```.*?```"
    r"|\$\$.*?\$\$"
    r"|(?<!\$)\$(?!\$).*?(?<!\$)\$(?!\$)"
    r"|(?:^\|.*\|\s*$)(?:\n(?:^\|.*\|\s*$))*"
    r"|!\[[^\]]*\]\([^)]*\))"
)
ABBREVIATIONS = {
    "fig", "figs", "eq", "eqs", "tr", "vd", "vđ", "tp", "p", "pp", "ch", "sec",
    "mr", "mrs", "dr", "prof", "vs", "etc", "al", "no", "vol", "ed", "eds",
}
_SENTENCE = re.compile(r"(?<=[.!?])\s+")


def _split_sentences(paragraph: str) -> list[str]:
    """Chia câu có bảo vệ viết tắt và câu bắt đầu bằng chữ thường/chữ số."""
    pieces = _SENTENCE.split(paragraph)
    out: list[str] = []
    for piece in pieces:
        piece = piece.strip()
        if not piece:
            continue
        if out:
            prev = out[-1]
            tail = re.search(r"([A-Za-zÀ-ỹ.]+)$", prev)
            token = (tail.group(1) if tail else "").strip(".").lower()
            starts_lower = bool(re.match(r"^[a-zà-ỹ0-9]", piece))
            if (tail and len(tail.group(1)) <= 3) or token in ABBREVIATIONS or starts_lower:
                out[-1] = prev + " " + piece
                continue
        out.append(piece)
    return out


def _atoms(text: str) -> list[str]:
    """Tách thành nguyên tử bảo vệ; phần văn xuôi chia đoạn rồi chia câu."""
    out: list[str] = []
    pos = 0
    for match in _ATOM.finditer(text):
        out.extend(_prose_atoms(text[pos : match.start()]))
        out.append(match.group(0).strip())
        pos = match.end()
    out.extend(_prose_atoms(text[pos:]))
    return [atom for atom in out if atom]


def _prose_atoms(text: str) -> list[str]:
    atoms: list[str] = []
    for paragraph in re.split(r"\n\s*\n", text or ""):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        for line in re.split(r"\n+", paragraph):
            line = line.strip()
            if not line:
                continue
            atoms.extend(_split_sentences(line))
    return atoms


def _split_long(text: str, max_tokens: int) -> list[str]:
    """Chia ở ranh giới nguyên tử; một nguyên tử quá lớn vẫn đứng riêng (không cắt bảng/công thức)."""
    if estimate_tokens(text) <= max_tokens:
        return [text]
    parts: list[str] = []
    current = ""
    for atom in _atoms(text):
        if current and estimate_tokens(current + "\n" + atom) > max_tokens:
            parts.append(current)
            current = atom
        else:
            current = (current + "\n" + atom).strip() if current else atom
    if current:
        parts.append(current)
    return parts


def chunk_book(
    book: dict[str, Any],
    blocks: Iterable[dict[str, Any]],
    *,
    target_tokens: int = 700,
    max_tokens: int = 1000,
    min_tokens: int = 300,
    config_version: str = "v2",
) -> list[dict[str, Any]]:
    book_id = str(book.get("book_id") or "book")
    subject = str(book.get("subject") or "")
    lang = str(book.get("lang") or "")
    source_file = str(book.get("source_path") or "")
    source_sha = str(book.get("source_sha256") or "")
    page_map = {int(e["page"]): e for e in book.get("page_map", [])}
    chapters = {c.get("chapter_id"): c for c in book.get("chapters", [])}
    sections_by_id: dict[str, dict[str, Any]] = {}
    for chapter in book.get("chapters", []):
        for section in chapter.get("sections", []):
            sections_by_id[str(section.get("section_id"))] = {**section, "chapter": chapter}
    ordered = sorted(blocks, key=lambda b: (int(b["page"]), int(b.get("block", 0))))
    ambiguous_section_by_block: dict[int, dict[str, Any]] = {}
    ambiguous_block_ids: set[int] = set()
    for page, entry in page_map.items():
        if not (entry.get("section_anchor_required") or entry.get("section_ambiguous")):
            continue
        page_blocks = [block for block in ordered if int(block["page"]) == page]
        candidate_ids = (
            entry.get("section_start_ids")
            or entry.get("section_ids")
            or ([entry.get("section_id")] if entry.get("section_id") else [])
        )
        candidates = [
            sections_by_id[section_id]
            for section_id in candidate_ids
            if section_id in sections_by_id
        ]
        anchors = [
            find_section_heading_block_index(page_blocks, candidate)
            for candidate in candidates
        ]
        layout_is_unambiguous = (
            bool(candidates)
            and len(anchors) == len(candidates)
            and all(anchor is not None for anchor in anchors)
            and len(set(anchors)) == len(anchors)
            and anchors == sorted(anchors)
        )
        if layout_is_unambiguous:
            active_section = None
            sections_at_anchor = {
                int(anchor): candidate
                for anchor, candidate in zip(anchors, candidates)
                if anchor is not None
            }
            for index, block in enumerate(page_blocks):
                if index in sections_at_anchor:
                    active_section = sections_at_anchor[index]
                if active_section is None:
                    ambiguous_block_ids.add(id(block))
                else:
                    ambiguous_section_by_block[id(block)] = active_section
        else:
            ambiguous_block_ids.update(id(block) for block in page_blocks)

    chunks: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None

    def flush() -> None:
        nonlocal current
        if current is None:
            return
        text = "\n\n".join(current["parts"]).strip()
        if not text:
            current = None
            return
        chapter = current.get("chapter") or {}
        section = current.get("section") or {}
        index = len(chunks)
        prefix = f"{book_id}:{chapter.get('chapter_id') or 'ch'}:{section.get('section_id') or 'sec'}:{index:04d}"
        kind = classify_type(str(section.get("title") or chapter.get("title") or ""), text)
        confidence = min((p["confidence"] for p in current["parts_meta"]), default=0.9)
        flags: list[str] = []
        for meta in current["parts_meta"]:
            flags.extend(str(f) for f in (meta.get("flags") or []))
        pages = sorted({p for meta in current["parts_meta"] for p in meta.get("pages", [])})
        citation = _citation(book, chapter, section, pages)
        chunk = {
            "chunk_id": prefix + ":" + sha256_text(canonical_json({"text": text, "pages": pages}))[:6],
            "book_id": book_id,
            "subject": subject,
            "part": chapter.get("number"),
            "chapter": chapter.get("number"),
            "section": section.get("section_id"),
            "type": kind,
            "lang": lang,
            "pages": pages,
            "text": text,
            "equations": re.findall(r"\$\$(.+?)\$\$", text, flags=re.S)[:20],
            "figures": [],
            "prev_id": None,
            "next_id": None,
            "parent_id": None,
            "chunk_index": index,
            "source_file": source_file,
            "source_sha256": source_sha,
            "content_hash": sha256_text(text),
            "config_version": config_version,
            "parser_tier": "hybrid",
            "confidence": round(float(confidence), 3),
            "qa_flags": sorted(set(flags)),
            # has_math/fraction_candidates chỉ là thông tin, không buộc review.
            "needs_review": bool(confidence < 0.7 or any(f not in BENIGN_FLAGS for f in flags)),
            "citation": citation,
            "generated_at": utc_iso(),
        }
        chunks.append(chunk)
        current = None

    for block in ordered:
        page = int(block["page"])
        if block.get("chapter_id"):
            chapter = chapters.get(block["chapter_id"]) or {
                "chapter_id": block.get("chapter_id"),
                "number": block.get("chapter_number"),
                "title": block.get("chapter_title") or "",
            }
            sec_id = block.get("section_id")
            section = sections_by_id.get(str(sec_id)) if sec_id else None
            if sec_id and section is None:
                section = {"section_id": sec_id, "title": block.get("section_title") or ""}
        else:
            entry = page_map.get(page) or {}
            chapter = chapters.get(entry.get("chapter_id")) or {}
            if entry.get("section_anchor_required") or entry.get("section_ambiguous"):
                section = ambiguous_section_by_block.get(id(block))
                if id(block) in ambiguous_block_ids:
                    block["_section_mapping_ambiguous"] = True
            else:
                section = sections_by_id.get(str(entry.get("section_id"))) if entry.get("section_id") else None
        key = (chapter.get("chapter_id"), (section or {}).get("section_id"))
        text = str(block.get("markdown") or "").strip()
        if not text or block.get("kind") == "figure_label":
            continue
        if current is None or current["key"] != key:
            flush()
            current = {
                "key": key,
                "chapter": chapter,
                "section": section,
                "parts": [],
                "parts_meta": [],
                "tokens": 0,
            }
        pieces = _split_long(text, max_tokens)
        for piece in pieces:
            tokens = estimate_tokens(piece)
            piece_flags = list(block.get("flags") or [])
            if block.get("_section_mapping_ambiguous"):
                piece_flags.append("section_mapping_ambiguous")
            if tokens > max_tokens:
                piece_flags.append("oversize_atom")
            if current["parts"] and current["tokens"] + tokens > target_tokens:
                flush()
                current = {
                    "key": key,
                    "chapter": chapter,
                    "section": section,
                    "parts": [],
                    "parts_meta": [],
                    "tokens": 0,
                }
            current["parts"].append(piece)
            current["parts_meta"].append(
                {
                    "pages": [page],
                    "confidence": float(block.get("confidence", 0.9)),
                    "flags": piece_flags,
                }
            )
            current["tokens"] += tokens
    flush()

    # Nối dây prev/next trong cùng sách.
    for i, chunk in enumerate(chunks):
        if i:
            chunk["prev_id"] = chunks[i - 1]["chunk_id"]
        if i + 1 < len(chunks):
            chunk["next_id"] = chunks[i + 1]["chunk_id"]
    # Gắn hình vào chunk theo trang.
    figure_by_page = _figures_by_page(book_id)
    for chunk in chunks:
        figs = []
        for page in chunk["pages"]:
            figs.extend(figure_by_page.get(page, []))
        chunk["figures"] = sorted(set(figs))
    return chunks


def _figures_by_page(book_id: str) -> dict[int, list[str]]:
    from ..core.paths import book_work_dir

    path = book_work_dir(book_id) / "figures.v1.jsonl"
    out: dict[int, list[str]] = {}
    if not path.exists():
        return out
    import json

    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        out.setdefault(int(row["page"]), []).append(str(row.get("file") or row.get("fig_id")))
    return out


def _citation(book: dict[str, Any], chapter: dict[str, Any], section: dict[str, Any], pages: list[int]) -> str:
    title = book.get("title") or book.get("book_id") or ""
    bits = [str(title)]
    if chapter.get("number"):
        bits.append(f"Ch {chapter['number']}")
    if section.get("section_id"):
        bits.append(f"§{section.get('number') or section['section_id']}")
    if pages:
        label = str(book.get("page_label") or "tr.")
        bits.append(f"{label} {pages[0]}" if len(pages) == 1 else f"{label} {pages[0]}–{pages[-1]}")
    return ", ".join(bits)


def write_chunks(chunks: list[dict[str, Any]], book_id: str, *, library_dir: Path | None = None) -> dict[str, Any]:
    from ..core.paths import LIBRARY_DIR, book_work_dir

    work = book_work_dir(book_id)
    work_path = work / "chunks.v2.jsonl"
    write_jsonl(work_path, chunks)
    subject = str(chunks[0].get("subject") or "unknown") if chunks else "unknown"
    lib_dir = (library_dir or LIBRARY_DIR) / subject / book_id
    lib_dir.mkdir(parents=True, exist_ok=True)
    lib_path = lib_dir / "chunks.jsonl"
    write_jsonl(lib_path, chunks)
    meta = {
        "book_id": book_id,
        "chunks": len(chunks),
        "types": _count(chunks, "type"),
        "needs_review": sum(1 for c in chunks if c.get("needs_review")),
        "avg_tokens": round(sum(estimate_tokens(c["text"]) for c in chunks) / max(1, len(chunks)), 1),
        "work_file": str(work_path),
        "library_file": str(lib_path),
        "generated_at": utc_iso(),
    }
    write_json(work / "chunks.summary.json", meta)
    return meta


def _count(rows: list[dict[str, Any]], key: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for row in rows:
        out[str(row.get(key))] = out.get(str(row.get(key)), 0) + 1
    return out
