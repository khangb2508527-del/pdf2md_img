"""M6: tóm tắt phân cấp chương/sách, có cache + ledger; hỗ trợ chế độ offline.

Cloud chỉ dùng khi có model free và còn ngân sách. Chế độ ``offline`` tạo bản
tóm tắt trích xuất (extractive) 0 request, gắn nhãn rõ để không nhầm với LLM.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Iterable

from ..core.errors import QuotaExhausted
from ..core.paths import LIBRARY_DIR, book_work_dir
from ..core.schema import utc_iso, write_json
from ..providers.or_client import ORFreeClient

SYSTEM = (
    "Bạn là trợ lý học tập. Chỉ tóm tắt dựa trên các đoạn được cung cấp, "
    "không thêm kiến thức ngoài. Luôn trả JSON hợp lệ."
)

PROMPT = """Tóm tắt chương sau bằng {lang}, 5-9 gạch đầu dòng, giữ ký hiệu/công thức quan trọng.
Mỗi ý phải kèm chunk_id nguồn trong trường citations.
Không bịa số liệu hoặc công thức không có trong đoạn.

Trả đúng JSON:
{{"summary":"...","key_points":["..."],"citations":["chunk_id"],"confidence":0.0,"flags":[]}}

Các đoạn:
{context}
"""


def _chunk_lines(chunks: Iterable[dict[str, Any]], *, max_chars: int = 12000) -> tuple[str, list[str]]:
    parts: list[str] = []
    ids: list[str] = []
    used = 0
    for chunk in chunks:
        text = str(chunk.get("text") or "").strip()
        if not text:
            continue
        piece = f"[{chunk.get('chunk_id')}] {text}"
        if used + len(piece) > max_chars and parts:
            break
        parts.append(piece)
        ids.append(str(chunk.get("chunk_id")))
        used += len(piece)
    return "\n\n".join(parts), ids


def _sentences(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text or "").strip()
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if len(s.strip()) >= 25]


def extractive_summary(chunks: Iterable[dict[str, Any]], *, max_points: int = 7) -> dict[str, Any]:
    """Tóm tắt không dùng LLM: câu đầu, công thức và câu có số liệu."""
    chunks = [c for c in chunks if str(c.get("text") or "").strip()]
    points: list[str] = []
    citations: list[str] = []
    for chunk in chunks:
        if len(points) >= max_points:
            break
        text = str(chunk.get("text") or "")
        sentences = _sentences(text)
        chosen = ""
        for sentence in sentences:
            has_number = bool(re.search(r"\d", sentence))
            has_math = bool(re.search(r"\$|\\frac|\\Delta|=", sentence))
            if has_number or has_math:
                chosen = sentence
                break
        if not chosen and sentences:
            chosen = sentences[0]
        if not chosen:
            chosen = re.sub(r"\s+", " ", text).strip()[:300]
        if chosen:
            points.append(chosen[:300])
            citations.append(str(chunk.get("chunk_id")))
    return {
        "summary": " ".join(points)[:2000],
        "key_points": points,
        "citations": citations,
        "confidence": 1.0,
        "flags": ["extractive"],
    }


def summarize_book(
    book: dict[str, Any],
    chunks: list[dict[str, Any]],
    *,
    client: ORFreeClient | None = None,
    offline: bool = False,
    level: str = "chapter",
    max_requests: int = 40,
    max_chars: int = 12000,
    progress: bool = True,
) -> dict[str, Any]:
    book_id = str(book.get("book_id") or "book")
    subject = str(book.get("subject") or "unknown")
    out_dir = LIBRARY_DIR / subject / book_id
    summary_dir = out_dir / "summaries"
    summary_dir.mkdir(parents=True, exist_ok=True)
    lang = "tiếng Việt" if str(book.get("lang") or "").lower().startswith("vi") else "tiếng Anh"

    by_chapter: dict[Any, list[dict[str, Any]]] = {}
    for chunk in chunks:
        by_chapter.setdefault(chunk.get("chapter"), []).append(chunk)
    groups = [(key, by_chapter[key]) for key in sorted(by_chapter, key=lambda v: (v is None, str(v)))]

    rows: list[dict[str, Any]] = []
    requests = 0
    stopped = None
    for key, group in groups:
        name = f"ch{int(key):02d}" if isinstance(key, int) else f"ch-{re.sub(r'[^A-Za-z0-9]+', '-', str(key or 'all'))}"
        target = summary_dir / f"{name}.md"
        if offline:
            result = extractive_summary(group)
            mode = "extractive"
        else:
            if client is None:
                raise ValueError("Cần client cloud hoặc offline=True")
            if requests >= max_requests:
                stopped = "max_requests"
                break
            context, ids = _chunk_lines(group, max_chars=max_chars)
            if not context:
                continue
            prompt = PROMPT.format(lang=lang, context=context)
            try:
                answer = client.chat(
                    [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}],
                    task="text",
                    json_mode=True,
                    temperature=0.1,
                    stage="M6-summary",
                    ttl=30 * 24 * 3600,
                )
            except QuotaExhausted:
                stopped = "quota"
                break
            requests += 1
            try:
                from ..providers.or_client import extract_json

                result = extract_json(answer.text)
            except Exception:  # noqa: BLE001 - lưu nguyên văn để không mất dữ liệu
                result = {"summary": answer.text.strip(), "key_points": [], "citations": [], "confidence": 0.0,
                          "flags": ["json_parse_failed"]}
            result["model"] = answer.model
            result["usage"] = answer.usage
            mode = "cloud"
        citations = [str(c) for c in (result.get("citations") or [])]
        valid = [c for c in citations if any(str(x.get("chunk_id")) == c for x in group)]
        body = [
            "---",
            f"book_id: {book_id}",
            f"chapter: {key}",
            f"mode: {mode}",
            "---",
            "",
            f"# Tóm tắt chương {key}",
            "",
            str(result.get("summary") or "").strip(),
            "",
        ]
        for point in result.get("key_points") or []:
            body.append(f"- {point}")
        if valid:
            body.extend(["", "## Nguồn", ""])
            body.extend(f"- `{cid}`" for cid in valid)
        target.write_text("\n".join(body).rstrip() + "\n", encoding="utf-8")
        rows.append(
            {
                "chapter": key,
                "file": str(target),
                "mode": mode,
                "citations": valid,
                "confidence": result.get("confidence"),
                "flags": result.get("flags") or [],
                "model": result.get("model"),
            }
        )
        if progress:
            print(f"  chương {key}: {mode}, {len(valid)} trích dẫn -> {target.name}")

    book_summary = None
    if level == "book" and rows and not offline and client is not None and requests < max_requests:
        context = "\n\n".join(
            f"[{r['chapter']}] {Path(r['file']).read_text(encoding='utf-8')[:3000]}" for r in rows
        )
        try:
            answer = client.chat(
                [
                    {"role": "system", "content": SYSTEM},
                    {"role": "user", "content": f"Tóm tắt toàn sách bằng {lang}, 8-12 gạch đầu dòng, nêu cấu trúc và chủ đề chính.\nTrả JSON {{\"summary\":\"...\",\"key_points\":[]}}\n\n{context}"},
                ],
                task="text",
                json_mode=True,
                stage="M6-book",
                ttl=30 * 24 * 3600,
            )
            requests += 1
            from ..providers.or_client import extract_json

            data = extract_json(answer.text)
            target = summary_dir / "book.md"
            target.write_text(
                f"---\nbook_id: {book_id}\nmode: cloud\n---\n\n# Tóm tắt sách\n\n{data.get('summary', '')}\n\n"
                + "\n".join(f"- {p}" for p in data.get("key_points") or [])
                + "\n",
                encoding="utf-8",
            )
            book_summary = str(target)
        except Exception as exc:  # noqa: BLE001
            stopped = f"book_summary_error:{type(exc).__name__}"
    elif level == "book" and offline:
        result = extractive_summary(chunks, max_points=12)
        target = summary_dir / "book.md"
        target.write_text(f"# Tóm tắt sách (trích xuất)\n\n" + "\n".join(f"- {p}" for p in result["key_points"]) + "\n", encoding="utf-8")
        book_summary = str(target)

    meta = {
        "schema_version": "summary.v1",
        "book_id": book_id,
        "level": level,
        "mode": "offline" if offline else "cloud",
        "chapters": len(rows),
        "requests": requests,
        "stopped": stopped,
        "rows": rows,
        "book_summary": book_summary,
        "generated_at": utc_iso(),
    }
    write_json(summary_dir / "summaries.json", meta)
    write_json(book_work_dir(book_id) / "summaries.summary.json", meta)
    return meta
