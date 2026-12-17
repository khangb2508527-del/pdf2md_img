"""M6: tổng hợp một chương mới từ nhiều nguồn, có trích dẫn chunk_id.

Chế độ ``offline`` (0 request) tạo bản trích xuất có cấu trúc và trích dẫn;
chế độ cloud dùng model free qua router chung, lưu audit trail đầy đủ.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Iterable

from .core.paths import LIBRARY_DIR, book_work_dir
from .core.schema import sha256_text, utc_iso, write_json
from .providers.or_client import ORFreeClient, extract_json

SYSTEM = (
    "Bạn là biên tập viên học thuật. Chỉ dùng các đoạn được cung cấp. "
    "Mỗi đoạn lấy ý phải giữ nguyên mã nguồn dạng [chunk_id]."
)

CITE = re.compile(r"\[([A-Za-z0-9_:.\-]+)\]")


def _search_sources(sources: Iterable[dict[str, Any]], query: str, *, k: int) -> list[dict[str, Any]]:
    from .md2chunk.index import TOKEN, search_index

    words = [t.lower() for t in TOKEN.findall(query or "") if len(t) >= 2]
    qterms = set(words)
    bigrams = [f"{a} {b}" for a, b in zip(words, words[1:])]
    hits: list[dict[str, Any]] = []
    seen: set[str] = set()
    for book in sources:
        book_id = str(book.get("book_id") or "")
        candidates = sorted(LIBRARY_DIR.glob(f"*/{book_id}/index.sqlite")) or sorted(
            LIBRARY_DIR.glob(f"*/{book_id}/**/index.sqlite")
        )
        if not candidates:
            continue
        db = candidates[0]
        for row in search_index(query, db, k=k):
            key = str(row.get("content_hash") or row.get("chunk_id"))
            if key in seen:
                continue
            seen.add(key)
            row["_source_book"] = book_id
            text = str(row.get("text") or "")
            text_terms = {t.lower() for t in TOKEN.findall(text)}
            row["_coverage"] = len(qterms & text_terms) / max(1, len(qterms))
            flat = re.sub(r"\s+", " ", text.lower())
            row["_phrase"] = sum(1 for b in bigrams if b in flat) / max(1, len(bigrams))
            hits.append(row)
    hits.sort(
        key=lambda r: (
            -float(r.get("_phrase") or 0.0),
            -float(r.get("_coverage") or 0.0),
            float(r.get("score") or 0),
        )
    )
    return hits[:k]


def _context(hits: list[dict[str, Any]], *, max_chars: int = 14000) -> str:
    parts = []
    used = 0
    for hit in hits:
        piece = f"[{hit.get('chunk_id')}] ({hit.get('citation')})\n{hit.get('text')}"
        if used + len(piece) > max_chars and parts:
            break
        parts.append(piece)
        used += len(piece)
    return "\n\n".join(parts)


def _offline_body(query: str, hits: list[dict[str, Any]]) -> str:
    lines = [
        f"# {query}",
        "",
        "> Bản tổng hợp trích xuất (offline, 0 request). Câu chữ giữ nguyên từ nguồn.",
        "",
        "## Các ý chính",
        "",
    ]
    for hit in hits:
        text = re.sub(r"\s+", " ", str(hit.get("text") or "")).strip()
        sentences = re.split(r"(?<=[.!?])\s+", text)
        excerpt = ""
        for sentence in sentences:
            if len(sentence) >= 60:
                excerpt = sentence[:400]
                break
        excerpt = excerpt or text[:400]
        lines.append(f"- {excerpt} [{hit.get('chunk_id')}]")
    lines.extend(["", "## Nguồn", ""])
    for hit in hits:
        lines.append(f"- `{hit.get('chunk_id')}` — {hit.get('citation')}")
    return "\n".join(lines) + "\n"


def _unverified_chapters(sources: Iterable[dict[str, Any]]) -> set[tuple[str, int]]:
    """(book_id, chapter) chưa ``verified`` theo release.v2 trong data/work."""
    out: set[tuple[str, int]] = set()
    for book in sources:
        book_id = str(book.get("book_id") or "")
        path = book_work_dir(book_id) / "release.v2.json"
        if not path.exists():
            for chapter in book.get("chapters", []):
                if chapter.get("number") is not None:
                    out.add((book_id, int(chapter["number"])))
            continue
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for row in report.get("chapters", []):
            if row.get("number") is not None and row.get("status") != "verified":
                out.add((book_id, int(row["number"])))
    return out


def compose_chapter(
    sources: list[dict[str, Any]],
    *,
    query: str,
    subject: str,
    target_book_id: str,
    title: str | None = None,
    client: ORFreeClient | None = None,
    offline: bool = True,
    k: int = 12,
    max_requests: int = 2,
) -> dict[str, Any]:
    if not sources:
        raise ValueError("Cần ít nhất một nguồn")
    hits = _search_sources(sources, query, k=k)
    unverified = _unverified_chapters(sources)
    unverified_used: list[str] = []
    for hit in hits:
        book_id = str(hit.get("_source_book") or "")
        chapter = hit.get("chapter")
        if chapter is None:
            continue
        if (book_id, int(chapter)) in unverified:
            unverified_used.append(str(hit.get("chunk_id")))
    requests = 0
    mode = "extractive" if offline else "cloud"
    model = None
    flags: list[str] = []
    if offline:
        body = _offline_body(query, hits)
    else:
        if client is None:
            raise ValueError("Cần client cloud khi offline=False")
        context = _context(hits)
        prompt = (
            f"Viết một mục học tập bằng tiếng Việt trả lời: {query!r}.\n"
            "Cấu trúc: mở bài ngắn, 3-6 mục nhỏ, kết luận. Mỗi ý phải có [chunk_id] ngay sau câu.\n"
            "Không bịa thêm dữ kiện ngoài các đoạn. Trả Markdown thuần, không JSON.\n\n"
            f"{context}"
        )
        answer = client.chat(
            [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}],
            task="text",
            temperature=0.2,
            max_tokens=2500,
            stage="M6-compose",
            ttl=30 * 24 * 3600,
        )
        requests += 1
        body = answer.text.strip()
        model = answer.model
        if not body:
            body = _offline_body(query, hits)
            mode = "extractive"
            flags.append("empty_cloud_fallback")
    if not body.lstrip().startswith("#"):
        body = f"# {query}\n\n" + body

    valid_ids = {str(h.get("chunk_id")) for h in hits}
    cited = set(CITE.findall(body))
    invalid = sorted(c for c in cited if c not in valid_ids)
    if invalid:
        flags.append("unverified_citations")
    if unverified_used:
        flags.append("unverified_chapter_citations")
    root = LIBRARY_DIR / subject / target_book_id
    root.mkdir(parents=True, exist_ok=True)
    target = root / "ch01.md"
    target.write_text(
        "---\n"
        f"book_id: {target_book_id}\nsubject: {subject}\nmode: {mode}\n"
        f"query: {json.dumps(query, ensure_ascii=False)}\n"
        "---\n\n" + body.rstrip() + "\n",
        encoding="utf-8",
    )
    book = {
        "schema_version": "book.v1",
        "book_id": target_book_id,
        "source_id": f"compose-{target_book_id}",
        "subject": subject,
        "title": title or query,
        "lang": "vie",
        "source_path": str(target),
        "source_sha256": sha256_text(body),
        "page_count": 1,
        "page_label": "mục",
        "status": "composed",
        "kind": "composed",
        "chapters": [
            {
                "chapter_id": "ch01",
                "number": 1,
                "title": title or query,
                "page_start": 1,
                "page_end": 1,
                "sections": [],
            }
        ],
        "page_map": [{"page": 1, "chapter_id": "ch01", "section_id": None, "orphan": False}],
        "stats": {"parts": 0, "chapters": 1, "sections": 0, "mapped_pages": 1, "orphan_pages": 0},
        "generated_at": utc_iso(),
    }
    write_json(root / "book.v1.json", book)
    audit = {
        "schema_version": "compose.v1",
        "target_book_id": target_book_id,
        "subject": subject,
        "query": query,
        "mode": mode,
        "model": model,
        "requests": requests,
        "sources": [str(b.get("book_id")) for b in sources],
        "used_chunks": [h.get("chunk_id") for h in hits],
        "citations": sorted(cited),
        "invalid_citations": invalid,
        "unverified_chapter_chunks": unverified_used,
        "flags": flags,
        "file": str(target),
        "generated_at": utc_iso(),
    }
    write_json(root / "compose.v1.json", audit)
    write_json(book_work_dir(target_book_id) / "compose.v1.json", audit)

    from .md2chunk.chunker import chunk_book, write_chunks
    from .md2chunk.index import build_index

    blocks = [
        {
            "page": 1,
            "block": 0,
            "kind": "text",
            "markdown": body,
            "confidence": 1.0 if mode != "cloud" else 0.9,
            "flags": ["composed", f"mode:{mode}"],
        }
    ]
    chunks = chunk_book(book, blocks)
    write_chunks(chunks, target_book_id)
    build_index(chunks, root / "index.sqlite")
    audit["chunks"] = len(chunks)
    write_json(root / "compose.v1.json", audit)
    write_json(book_work_dir(target_book_id) / "compose.v1.json", audit)
    return audit
