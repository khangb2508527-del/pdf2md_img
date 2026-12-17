"""Đo chất lượng C1/C4/M3, 0 request mặc định.

- ``evaluate_recall``: recall@k tự giám sát trên chính kho (hiếm từ + tiêu đề mục).
- ``evaluate_formulas``: kiểm tra cấu trúc LaTeX, không tuyên bố đúng nghĩa hình học.
- ``load_questions``: nhận bộ câu hỏi vàng do người dùng cung cấp.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any, Iterable

from ..core.paths import BENCH_DIR, ROOT, book_work_dir
from ..core.schema import read_json, utc_iso, write_json

TOKEN = re.compile(r"[0-9A-Za-zÀ-ỹ]+", re.UNICODE)
UNRESOLVED = re.compile(r"⟦[^⟧]+⟧")
STOP = {
    "the", "and", "for", "with", "that", "this", "from", "which", "are", "was",
    "has", "have", "not", "can", "its", "their", "you", "your", "all", "any",
    "của", "và", "các", "những", "trong", "cho", "với", "một", "là", "có",
    "được", "không", "này", "đó", "khi", "thì", "về", "từ", "để", "như",
    "trên", "dưới", "theo", "bằng", "ra", "vào", "sẽ", "đã", "đang",
}


def _terms(text: str) -> list[str]:
    return [t.lower() for t in TOKEN.findall(text or "") if len(t) >= 3 and t.lower() not in STOP]


def _load_chunks(book_id: str) -> list[dict[str, Any]]:
    path = book_work_dir(book_id) / "chunks.v2.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def load_questions(path: str | Path) -> list[dict[str, Any]]:
    """Nạp câu hỏi vàng; khóa theo chunk_id hoặc (page, section) thay vì id."""
    data = read_json(path)
    if isinstance(data, dict):
        data = data.get("questions") or []
    out = []
    for item in data:
        query = str(item.get("q") or item.get("query") or "").strip()
        if not query:
            continue
        row: dict[str, Any] = {"q": query}
        if str(item.get("chunk_id") or "").strip():
            row["chunk_id"] = str(item["chunk_id"]).strip()
        if item.get("page") is not None:
            row["page"] = item["page"]
        if item.get("section") or item.get("heading"):
            row["section"] = str(item.get("section") or item.get("heading")).strip()
        if item.get("book_id"):
            row["book_id"] = str(item["book_id"])
        out.append(row)
    return out


def golden_questions_path(book_id: str) -> Path:
    return ROOT / "tests" / "golden" / book_id / "questions.json"


def _resolve_target(item: dict[str, Any], by_id: dict[str, dict[str, Any]]) -> str | None:
    """Tìm chunk đích từ (sách, trang, tiêu đề mục); không phụ thuộc chunk_id cũ."""
    if item.get("chunk_id") and item["chunk_id"] in by_id:
        return str(item["chunk_id"])
    pages = item.get("page")
    wanted_pages = {int(p) for p in (pages if isinstance(pages, list) else [pages]) if p is not None}
    heading = str(item.get("section") or "").strip().lower()
    candidates = []
    for chunk in by_id.values():
        chunk_pages = {int(p) for p in (chunk.get("pages") or []) if p is not None}
        if wanted_pages and not (wanted_pages & chunk_pages):
            continue
        section = str(chunk.get("section") or "").strip().lower()
        if heading and heading not in section and section not in heading:
            continue
        candidates.append(str(chunk["chunk_id"]))
    return sorted(candidates, key=_stable)[0] if candidates else None


def _self_supervised_queries(chunks: list[dict[str, Any]], max_queries: int) -> list[dict[str, Any]]:
    df = Counter()
    for chunk in chunks:
        df.update(set(_terms(str(chunk.get("text") or ""))))
    candidates = []
    for chunk in chunks:
        text = str(chunk.get("text") or "")
        if not 300 <= len(text) <= 4000:
            continue
        title = str(chunk.get("section") or "")
        title_text = ""
        if title:
            clean = re.sub(r"[^A-Za-zÀ-ỹ ]+", " ", title)
            title_text = " ".join(w for w in clean.split() if len(w) >= 4)
        rare = [
            t for t in _terms(text)
            if df.get(t, 0) <= 2 and len(t) >= 6 and t.isalpha()
        ]
        if not rare:
            continue
        rare.sort(key=lambda t: (df.get(t, 0), -len(t)))
        candidates.append((chunk, title_text, rare[:3]))
    candidates.sort(key=lambda item: _stable(item[0]["chunk_id"]))
    queries = []
    for chunk, title_text, rare in candidates[:max_queries]:
        query = " ".join([title_text] + rare).strip()
        if query:
            queries.append({"q": query, "chunk_id": chunk["chunk_id"], "source": "self-supervised"})
    return queries


def _run_queries(
    queries: list[dict[str, Any]],
    by_id: dict[str, dict[str, Any]],
    *,
    k: int,
    book_id: str,
    index_path: str | Path,
) -> dict[str, Any]:
    from .index import search_index

    rows: list[dict[str, Any]] = []
    hits = 0
    section_hits = 0
    reciprocal = 0.0
    for item in queries:
        target = by_id[item["chunk_id"]]
        results = search_index(item["q"], index_path, k=k, book=book_id)
        ids = [str(r.get("chunk_id")) for r in results]
        rank = ids.index(item["chunk_id"]) + 1 if item["chunk_id"] in ids else None
        hit = rank is not None
        section_hit = any(
            str(r.get("section")) == str(target.get("section")) and r.get("section") is not None
            for r in results
        )
        hits += int(hit)
        section_hits += int(section_hit)
        if rank:
            reciprocal += 1.0 / rank
        rows.append(
            {
                "q": item["q"],
                "target": item["chunk_id"],
                "target_page": (target.get("pages") or [None])[0],
                "target_section": target.get("section"),
                "rank": rank,
                "hit": hit,
                "section_hit": section_hit,
                "top1_section": (results[0].get("section") if results else None),
            }
        )
    total = len(rows)
    return {
        "mode": queries[0]["source"] if queries else "none",
        "queries": total,
        "hits": hits,
        "recall_at_k": round(hits / total, 4) if total else 0.0,
        "section_hits": section_hits,
        "section_recall_at_k": round(section_hits / total, 4) if total else 0.0,
        "mrr": round(reciprocal / total, 4) if total else 0.0,
        "rows": rows,
    }


def evaluate_recall(
    book_id: str,
    *,
    k: int = 8,
    max_queries: int = 30,
    index_path: str | Path | None = None,
    questions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    chunks = _load_chunks(book_id)
    if not chunks:
        raise FileNotFoundError(f"Chưa có chunks.v2.jsonl cho {book_id}")
    by_id = {str(c["chunk_id"]): c for c in chunks}
    db = Path(index_path) if index_path else book_work_dir(book_id) / "index.sqlite"

    reports: dict[str, Any] = {}
    unresolved = 0
    if questions is None:
        self_queries = _self_supervised_queries(chunks, max_queries)
        if self_queries:
            reports["self_supervised"] = _run_queries(
                self_queries, by_id, k=k, book_id=book_id, index_path=db
            )
        gold_path = golden_questions_path(book_id)
        gold_items = load_questions(gold_path) if gold_path.exists() else []
    else:
        gold_items = questions
    if gold_items or questions is not None:
        resolved = []
        for item in gold_items:
            target = _resolve_target(item, by_id)
            if target is None:
                unresolved += 1
                continue
            resolved.append({**item, "chunk_id": target, "source": "golden"})
        if resolved:
            reports["golden"] = _run_queries(
                resolved, by_id, k=k, book_id=book_id, index_path=db
            )

    if not reports:
        raise FileNotFoundError(
            f"Không có câu hỏi vàng cho {book_id}; tạo tests/golden/{book_id}/questions.json "
            "hoặc dùng tự giám sát (chunks quá ngắn/không có hiếm từ)."
        )
    primary_key = "golden" if "golden" in reports else "self_supervised"
    primary = reports[primary_key]
    summary = {
        "schema_version": "recall.v1",
        "book_id": book_id,
        "mode": primary["mode"],
        "k": k,
        "queries": primary["queries"],
        "hits": primary["hits"],
        "recall_at_k": primary["recall_at_k"],
        "section_hits": primary["section_hits"],
        "section_recall_at_k": primary["section_recall_at_k"],
        "mrr": primary["mrr"],
        "rows": primary["rows"],
        "unresolved_gold_questions": unresolved,
        "self_supervised": reports.get("self_supervised"),
        "golden": reports.get("golden"),
        "generated_at": utc_iso(),
    }
    out_dir = BENCH_DIR / book_id
    out_dir.mkdir(parents=True, exist_ok=True)
    write_json(out_dir / "recall.json", summary)
    write_json(book_work_dir(book_id) / "recall.summary.json", summary)
    return summary


def _stable(value: str) -> str:
    import hashlib

    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _balanced(text: str, open_ch: str, close_ch: str) -> bool:
    depth = 0
    escaped = False
    for ch in text:
        if escaped:
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            continue
        if ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def _math_segments(text: str) -> tuple[list[str], str]:
    """Tách đoạn display/inline math, trả (đoạn, phần còn lại đã bỏ math)."""
    pattern = re.compile(r"\$\$(.+?)\$\$|(?<!\\)\$([^$]+?)\$", re.S)
    segments: list[str] = []
    rest: list[str] = []
    last = 0
    for match in pattern.finditer(text):
        segments.append(match.group(1) if match.group(1) is not None else match.group(2))
        rest.append(text[last:match.start()])
        last = match.end()
    rest.append(text[last:])
    return segments, "".join(rest)


def check_formula(text: str) -> list[str]:
    problems: list[str] = []
    if UNRESOLVED.search(text):
        problems.append("unresolved_glyph")
    segments, rest = _math_segments(text)
    if "$" in rest:
        problems.append("unbalanced_dollar")
    if not segments:
        return sorted(set(problems))
    for segment in segments:
        if not segment.strip():
            problems.append("empty_math")
        if not _balanced(segment, "{", "}"):
            problems.append("unbalanced_braces")
        if not _balanced(segment, "[", "]"):
            problems.append("unbalanced_brackets")
        if re.search(r"(?<!\\)\^(\s*$|\s*[^\{A-Za-z0-9\\])", segment):
            problems.append("empty_superscript")
        if re.search(r"(?<!\\)_(\s*$|\s*[^\{A-Za-z0-9\\])", segment):
            problems.append("empty_subscript")
        if len(re.findall(r"\\frac", segment)) > len(re.findall(r"\\frac\s*\{", segment)):
            problems.append("frac_without_groups")
    return sorted(set(problems))


def evaluate_formulas(chunks: Iterable[dict[str, Any]], *, sample: int = 30) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    pool = [
        c for c in chunks
        if "$$" in str(c.get("text") or "") or "\\frac" in str(c.get("text") or "")
    ]
    pool.sort(key=lambda c: _stable(str(c.get("chunk_id"))))
    for chunk in pool[:sample]:
        text = str(chunk.get("text") or "")
        problems = check_formula(text)
        rows.append(
            {
                "chunk_id": chunk.get("chunk_id"),
                "citation": chunk.get("citation"),
                "problems": problems,
                "ok": not problems,
            }
        )
    total = len(rows)
    passed = sum(1 for r in rows if r["ok"])
    return {
        "schema_version": "formula-eval.v1",
        "sample": total,
        "passed": passed,
        "pass_rate": round(passed / total, 4) if total else 0.0,
        "rows": rows,
        "generated_at": utc_iso(),
    }
