"""Đo recall trên snapshot ``chunks.v2.jsonl`` cũ mà không đụng kho hiện tại.

Dùng cho báo cáo before/after: dựng index BM25 trong thư mục tạm từ file chunk cũ,
gọi ``evaluate_recall`` với dữ liệu được vá tạm, rồi ghi kết quả ra ``--out``.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from kb.md2chunk import evaluate as ev
from kb.md2chunk.index import build_index


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--book", required=True)
    parser.add_argument("--chunks", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--k", type=int, default=8)
    parser.add_argument("--max-queries", type=int, default=30)
    args = parser.parse_args(argv)

    chunks = [json.loads(line) for line in Path(args.chunks).read_text(encoding="utf-8").splitlines() if line.strip()]
    with tempfile.TemporaryDirectory(prefix="kb-eval-before-") as tmp:
        tmp_path = Path(tmp)
        work = tmp_path / "work"
        work.mkdir()
        bench = tmp_path / "bench"
        index = tmp_path / "index.sqlite"
        build_index(chunks, index)
        ev._load_chunks = lambda _book: chunks
        ev.book_work_dir = lambda _book: work
        ev.BENCH_DIR = bench
        summary = ev.evaluate_recall(args.book, k=args.k, max_queries=args.max_queries, index_path=index)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{args.book}: recall@{args.k}={summary['recall_at_k']} ({summary['hits']}/{summary['queries']}), MRR={summary['mrr']} -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
