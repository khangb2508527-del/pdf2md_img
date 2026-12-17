"""Đo chất lượng kho theo sách (0 request), dùng cho before/after của AGENT_GUIDE.

Định nghĩa số đo (ghi rõ để không so sánh mơ hồ):

- ``chunks``: số dòng ``chunks.v2.jsonl``.
- ``placeholder_chunks``: chunk chứa ít nhất một ``⟦...⟧`` (glyph/omml/tcvn3 chưa xử lý).
- ``placeholders``: tổng số cụm ``⟦...⟧``.
- ``pua_chars``: số ký tự trong vùng Private Use ``U+E000..U+F8FF`` (PUA).
- ``glued_tokens``: token không có khoảng trắng, dài ≥ 6, chứa dấu tiếng Việt và có
  ≥ 3 cụm nguyên âm — dấu hiệu nhiều âm tiết bị dính (ví dụ ``xétoán``).
  Đây là proxy; không phải từ điển âm tiết đầy đủ, nên chỉ so before/after cùng quy tắc.
- ``needs_vision``: số phương trình ``needs_vision=true`` trong ``equations.v1.jsonl``.
- ``unresolved_glyph``: số chunk bị QA gắn ``unresolved_glyph`` (nếu có ``qa.summary.json``).
- ``release_status``: đếm trạng thái chương trong file release (``release.v2.json`` ưu tiên,
  fallback ``release.v1.json``).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

PLACEHOLDER = re.compile(r"⟦[^⟧]*⟧")
TOKEN = re.compile(r"\S+")
VOWELS = re.compile(r"[aeiouyàáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ]+", re.I)
VIET = re.compile(r"[ăâđêôơưàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ]", re.I)


def glued_token(token: str) -> bool:
    if len(token) < 6 or not VIET.search(token):
        return False
    return len(VOWELS.findall(token)) >= 3


def _chunks(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def measure_book(work: Path) -> dict:
    chunks = _chunks(work / "chunks.v2.jsonl")
    texts = [str(c.get("text") or "") for c in chunks]
    placeholders = sum(len(PLACEHOLDER.findall(t)) for t in texts)
    placeholder_chunks = sum(1 for t in texts if PLACEHOLDER.search(t))
    pua = sum(
        1 for t in texts for ch in t if "\ue000" <= ch <= "\uf8ff"
    )
    glued = sum(1 for t in texts for token in TOKEN.findall(t) if glued_token(token))

    needs_vision = 0
    eq_path = work / "equations.v1.jsonl"
    if eq_path.exists():
        for line in eq_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            needs_vision += int(bool(row.get("needs_vision")))

    unresolved = None
    qa_path = work / "qa.summary.json"
    if qa_path.exists():
        try:
            unresolved = int(json.loads(qa_path.read_text(encoding="utf-8")).get("unresolved_glyph") or 0)
        except (OSError, json.JSONDecodeError):
            unresolved = None

    release_status: dict[str, int] = {}
    for name in ("release.v2.json", "release.v1.json"):
        path = work / name
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        chapters = data.get("chapters") or []
        release_status = dict(Counter(str(c.get("status")) for c in chapters))
        break

    return {
        "book_id": work.name,
        "chunks": len(chunks),
        "placeholder_chunks": placeholder_chunks,
        "placeholders": placeholders,
        "pua_chars": pua,
        "glued_tokens": glued,
        "needs_vision": needs_vision,
        "unresolved_glyph": unresolved,
        "release_status": release_status,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Đo chunk/glyph/PUA/công thức theo sách.")
    parser.add_argument("work_root", nargs="?", default="data/work", help="thư mục chứa <book>/")
    parser.add_argument("--books", nargs="*", help="chỉ đo các sách này")
    parser.add_argument("--out", help="ghi JSON tổng hợp (mặc định in ra stdout)")
    args = parser.parse_args(argv)
    root = Path(args.work_root)
    books = args.books or sorted(p.name for p in root.iterdir() if (p / "chunks.v2.jsonl").exists())
    rows = [measure_book(root / book) for book in books]
    payload = {"schema_version": "library_metrics.v1", "work_root": str(root), "books": rows}
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
