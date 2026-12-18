"""Lập bản đồ ``old_chunk_id → new_chunk_id`` sau khi sửa văn bản.

Khớp theo thứ tự ưu tiên:
1. ``content_hash`` + ``book_id`` (nội dung không đổi),
2. ``(book_id, tuple(pages), section)`` rồi tới thứ tự xuất hiện,
3. ``(book_id, trang đầu, section)`` rồi tới thứ tự.

Kết quả ghi ``data/work/<book>/chunk_id_migration.json`` để câu hỏi vàng/trích dẫn
không phụ thuộc ``chunk_id`` cũ.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict, deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from kb.core.schema import utc_iso


def load(path: str | Path) -> list[dict]:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(p)
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def _key(row: dict, *, n_pages: int | None = None) -> tuple:
    pages = tuple(row.get("pages") or [])
    if n_pages is not None:
        pages = pages[:n_pages]
    return (str(row.get("book_id") or ""), pages, row.get("section"))


def migrate(old_rows: list[dict], new_rows: list[dict]) -> tuple[dict[str, str], list[str], list[str]]:
    new_by_hash: dict[tuple, deque] = defaultdict(deque)
    for row in new_rows:
        new_by_hash[(str(row.get("book_id") or ""), row.get("content_hash"))].append(row)

    pairs: dict[str, str] = {}
    used_new: set[str] = set()
    remaining_old: list[dict] = []
    for row in old_rows:
        bucket = new_by_hash.get((str(row.get("book_id") or ""), row.get("content_hash")))
        if bucket:
            candidate = bucket.popleft()
            pairs[str(row["chunk_id"])] = str(candidate["chunk_id"])
            used_new.add(str(candidate["chunk_id"]))
        else:
            remaining_old.append(row)

    remaining_new = [r for r in new_rows if str(r["chunk_id"]) not in used_new]

    for n_pages in (None, 1):
        if not remaining_old or not remaining_new:
            break
        buckets: dict[tuple, deque] = defaultdict(deque)
        for row in remaining_new:
            buckets[_key(row, n_pages=n_pages)].append(row)
        still_old: list[dict] = []
        for row in remaining_old:
            bucket = buckets.get(_key(row, n_pages=n_pages))
            if bucket:
                candidate = bucket.popleft()
                pairs[str(row["chunk_id"])] = str(candidate["chunk_id"])
                used_new.add(str(candidate["chunk_id"]))
            else:
                still_old.append(row)
        remaining_old = still_old
        remaining_new = [r for r in remaining_new if str(r["chunk_id"]) not in used_new]

    # Văn bản sửa có thể làm chunk lệch trang; khớp theo thứ tự + giao trang.
    if remaining_old and remaining_new:
        still_old = []
        for row in remaining_old:
            old_pages = {int(p) for p in (row.get("pages") or []) if p is not None}
            candidate = None
            for new_row in remaining_new:
                if str(new_row["chunk_id"]) in used_new:
                    continue
                new_pages = {int(p) for p in (new_row.get("pages") or []) if p is not None}
                if old_pages & new_pages:
                    candidate = new_row
                    break
            if candidate is None:
                still_old.append(row)
                continue
            pairs[str(row["chunk_id"])] = str(candidate["chunk_id"])
            used_new.add(str(candidate["chunk_id"]))
        remaining_old = still_old
        remaining_new = [r for r in remaining_new if str(r["chunk_id"]) not in used_new]

    # Tách chương/đổi biên chunk làm một chunk cũ bị chia vào nhiều chunk mới:
    # khớp theo độ trùng token cao nhất (cho phép nhiều cũ → một mới), ngưỡng Jaccard >= 0.15.
    if remaining_old and new_rows:
        def tokens(text: str) -> set[str]:
            return set(re.findall(r"\w+", str(text or "").lower()))

        new_tokens = [(row, tokens(row.get("text", ""))) for row in new_rows]
        still_old = []
        for row in remaining_old:
            old_tokens = tokens(row.get("text", ""))
            best_row = None
            best_score = 0.0
            for new_row, nt in new_tokens:
                if not old_tokens or not nt:
                    continue
                score = len(old_tokens & nt) / max(1, len(old_tokens | nt))
                if score > best_score:
                    best_score, best_row = score, new_row
            if best_row is not None and best_score >= 0.15:
                pairs[str(row["chunk_id"])] = str(best_row["chunk_id"])
                used_new.add(str(best_row["chunk_id"]))
            else:
                still_old.append(row)
        remaining_old = still_old

    unmatched_old = [str(r["chunk_id"]) for r in remaining_old]
    unmatched_new = [str(r["chunk_id"]) for r in remaining_new]
    return pairs, unmatched_old, unmatched_new


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--old", required=True)
    parser.add_argument("--new", required=True)
    parser.add_argument("--book", required=True)
    parser.add_argument("--out", help="mặc định data/work/<book>/chunk_id_migration.json")
    args = parser.parse_args(argv)
    old_rows = load(args.old)
    new_rows = load(args.new)
    pairs, unmatched_old, unmatched_new = migrate(old_rows, new_rows)
    out = Path(args.out or Path("data") / "work" / args.book / "chunk_id_migration.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": "chunk_id_migration.v1",
        "book_id": args.book,
        "generated_at": utc_iso(),
        "old_chunks": len(old_rows),
        "new_chunks": len(new_rows),
        "matched": len(pairs),
        "unmatched_old": unmatched_old,
        "unmatched_new": unmatched_new,
        "pairs": pairs,
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"{args.book}: {len(old_rows)} -> {len(new_rows)} chunk; "
        f"khớp {len(pairs)}, còn {len(unmatched_old)} cũ / {len(unmatched_new)} mới; -> {out}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
