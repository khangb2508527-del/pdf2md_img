"""S0+: font census cho sách mới, 0 request.

Đếm cặp ``(font, ký tự)`` trên text layer, kèm dòng ngữ cảnh để người duyệt
hoặc vision đối chiếu. Không tự đoán ký tự: cặp chưa xác nhận vẫn nằm trong
file gợi ý và chỉ được chép sang map chính thức sau khi kiểm chứng.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any, Iterable

import pymupdf

from ..core.paths import DATA_DIR, book_work_dir
from ..core.schema import sha256_file, utc_iso, write_json
from .classify import strip_subset
from .fontmap import PLAIN_FONT, SYMBOLIC_FONT, load_fontmap


def _slug(value: str, limit: int = 60) -> str:
    value = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
    return (value or "book")[:limit].strip("-")


def _iter_spans(page: Any) -> Iterable[tuple[str, str, str]]:
    for block in page.get_text("dict").get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            line_text = "".join(str(s.get("text") or "") for s in line.get("spans", []))
            for span in line.get("spans", []):
                yield str(span.get("font") or ""), str(span.get("text") or ""), line_text


def census_pdf(
    pdf: str | Path,
    *,
    pages: list[int] | None = None,
    max_pages: int | None = None,
    include_plain: bool = False,
) -> dict[str, Any]:
    """Đếm cặp font/ký tự. ``include_plain=False`` bỏ font chữ thường."""
    doc = pymupdf.open(str(pdf))
    selected = sorted(set(pages)) if pages else list(range(1, doc.page_count + 1))
    if max_pages:
        selected = selected[:max_pages]
    counts: Counter[tuple[str, str]] = Counter()
    contexts: dict[str, dict[str, Any]] = {}
    for pn in selected:
        if pn < 1 or pn > doc.page_count:
            continue
        for font, text, line in _iter_spans(doc[pn - 1]):
            name = strip_subset(font)
            if not name:
                continue
            if not include_plain and PLAIN_FONT.search(name):
                continue
            for ch in text:
                if ch.isspace():
                    continue
                key = (name, ch)
                counts[key] += 1
                tag = f"{name}\x1f{ch}"
                if tag not in contexts:
                    contexts[tag] = {"font": name, "char": ch, "page": pn, "line": line.strip()[:200]}
    pairs = [
        {"font": font, "char": ch, "count": count}
        for (font, ch), count in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0][0], kv[0][1]))
    ]
    result = {
        "schema_version": "fontcensus.v1",
        "pdf": str(Path(pdf).resolve()),
        "source_sha256": sha256_file(pdf),
        "page_count": doc.page_count,
        "pages_scanned": len(selected),
        "pairs": pairs,
        "contexts": list(contexts.values()),
        "generated_at": utc_iso(),
    }
    doc.close()
    return result


def unmapped_pairs(result: dict[str, Any], mapping: dict[str, dict[str, str]]) -> list[dict[str, Any]]:
    """Lọc các cặp còn thiếu map, chỉ giữ font ký hiệu hoặc font đã có map."""
    out: list[dict[str, Any]] = []
    for row in result.get("pairs", []):
        font, ch = str(row["font"]), str(row["char"])
        if mapping.get(font, {}).get(ch) is not None:
            continue
        if font in mapping or SYMBOLIC_FONT.search(font):
            out.append(row)
    return out


def write_census(result: dict[str, Any], name: str) -> dict[str, str]:
    out_dir = DATA_DIR / "fontcensus"
    out_dir.mkdir(parents=True, exist_ok=True)
    rich = write_json(out_dir / f"{_slug(name)}.census.json", result)
    pairs = write_json(
        out_dir / f"{_slug(name)}.pairs.json",
        [[row["font"], row["char"], row["count"]] for row in result.get("pairs", [])],
    )
    return {"census": str(rich), "pairs": str(pairs)}


def suggested_yaml(
    book_id: str,
    *,
    census: dict[str, Any],
    mapping: dict[str, dict[str, str]],
    limit_per_font: int = 40,
) -> str:
    """Sinh file gợi ý có ngữ cảnh; giữ nguyên các cặp đã xác nhận."""
    contexts = {
        (c["font"], c["char"]): c
        for c in census.get("contexts", [])
        if isinstance(c, dict) and "font" in c and "char" in c
    }
    rows = unmapped_pairs(census, mapping)
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(str(row["font"]), []).append(row)
    lines = [
        "# Gợi ý từ fontcensus — KHÔNG tự động xác nhận.",
        "# Cặp đã có trong map chính thức được giữ ở khối 'confirmed'.",
        'schema_version: "2026-12-12.1"',
        f"book_id: {book_id}",
        f"source_sha256: {census.get('source_sha256') or ''}",
        "confidence: suggested",
        "map:",
    ]
    if not grouped:
        lines.append("  {}")
    for font in sorted(grouped):
        confirmed = mapping.get(font, {})
        if confirmed:
            lines.append(f"  {json.dumps(font)}:")
            for ch, rep in sorted(confirmed.items()):
                lines.append(f"    {json.dumps(ch)}: {json.dumps(rep)}  # confirmed")
        candidates = sorted(grouped[font], key=lambda r: -int(r["count"]))[:limit_per_font]
        if candidates:
            lines.append(f"  # --- {font}: {len(candidates)} cặp cần duyệt ---")
            for row in candidates:
                ch = str(row["char"])
                ctx = contexts.get((font, ch)) or {}
                where = f"tr.{ctx.get('page')}: {ctx.get('line', '')}" if ctx else ""
                lines.append(
                    f"  # {json.dumps(ch)} x{row['count']} | {where}".rstrip()
                )
    return "\n".join(lines) + "\n"


def census_for_book(book_id: str, *, max_pages: int | None = None) -> dict[str, Any]:
    """Đọc profile của sách để lấy PDF gốc rồi chạy census."""
    from .probe import load_profile

    profile = load_profile(book_id)
    pdf = str(profile.get("source_path") or "")
    if not pdf or not Path(pdf).exists():
        raise FileNotFoundError(f"Không thấy PDF gốc của {book_id}: {pdf!r}")
    expected_sha = str(profile.get("source_sha256") or "")
    actual_sha = sha256_file(pdf)
    if not expected_sha or actual_sha != expected_sha:
        raise ValueError(
            f"PDF nguồn của {book_id} đã thay đổi hoặc profile thiếu SHA-256; chạy probe/batch lại trước fontcensus."
        )
    result = census_pdf(pdf, max_pages=max_pages)
    if result.get("source_sha256") != expected_sha:
        raise ValueError(
            f"PDF nguồn của {book_id} thay đổi trong lúc fontcensus; bỏ kết quả và chạy lại."
        )
    result["book_id"] = book_id
    paths = write_census(result, book_id)
    mapping, meta = load_fontmap(book_id)
    result["paths"] = paths
    result["fontmap"] = meta
    result["unmapped"] = unmapped_pairs(result, mapping)
    write_json(book_work_dir(book_id) / "fontcensus.summary.json", {
        k: v for k, v in result.items() if k not in ("pairs", "contexts", "paths")
    })
    return result
