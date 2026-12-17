#!/usr/bin/env python
"""Chọn 12 trang golden từ profile S0 và ghi manifest kỳ vọng.

Script chỉ đọc số đo đã có, không mở PDF, không gọi mạng. Nhờ vậy golden set
tái lập được trên mọi máy, kể cả khi file PDF gốc không nằm trong gói.

Cách chọn (deterministic):
1. Luôn lấy các trang "trọng tài" ghi trong plan (mặc định 458 và 68).
2. Lấy một trang đại diện cho mỗi lớp trang, ưu tiên lớp hiếm.
3. Lấp đủ số trang bằng tham lam theo độ mới của đặc trưng (blank, ảnh lớn,
   ảnh nhỏ, caption, nét vẽ, font ký hiệu, legacy, chữ dày, trang hỗn hợp).

Ví dụ:
    python scripts/pick_golden.py
    python scripts/pick_golden.py --book serway-9 --count 12
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PRIORITY_PAGES = (458, 68)
COUNT = 12
BOOK_ID = "serway-9"
SOURCE_ID = "A_Serway"
SOURCE_PDF = "Serway_Physics_for_Scientists_Engineers_Modern_Physics_9th_Ed.pdf"

NOTES = {
    458: [
        "Trang nghiệm thu công thức: phải cho 1\\times10^{-4}\\,\\mathrm{m^2} "
        "và P_{bot}-P_0=\\rho g h (hoặc tương đương).",
        "Có 1233 ảnh mảnh nhỏ và 1250 lệnh vẽ: kiểm tra gộp mảnh, không sinh file rác.",
    ],
    68: [
        "Trang để lại cờ phân số: không được đoán phân số khi hình học không rõ.",
        "MATH+FIGURE có caption: kiểm tra tách công thức khỏi hình.",
    ],
}

FEATURES = {
    "blank": lambda r: r.get("chars", 0) == 0 and r.get("imgs", 0) == 0,
    "image_only": lambda r: r.get("class") == "IMAGE_ONLY",
    "big": lambda r: r.get("big", 0) > 0,
    "tiny": lambda r: r.get("tiny", 0) > 0,
    "caps": lambda r: r.get("caps", 0) > 0,
    "draw": lambda r: r.get("draw", 0) > 20,
    "sym": lambda r: r.get("sym", 0) > 0,
    "legacy": lambda r: r.get("legacy", 0) > 0,
    "dense": lambda r: r.get("chars", 0) >= 3000,
    "mixed": lambda r: "+" in str(r.get("class", "")),
}


def load_pages(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise SystemExit(f"Profile phải là list trang: {path}")
    pages = []
    seen = set()
    for row in data:
        page = int(row["page"])
        if page in seen:
            raise SystemExit(f"Trang trùng trong profile: {page}")
        seen.add(page)
        pages.append(row)
    return sorted(pages, key=lambda r: r["page"])


def features(row: dict) -> set[str]:
    return {name for name, test in FEATURES.items() if test(row)}


def select(pages: list[dict], count: int = COUNT, priority=PRIORITY_PAGES) -> list[int]:
    if count < 1:
        raise SystemExit("--count phải >= 1")
    by_page = {int(r["page"]): r for r in pages}
    selected: list[int] = []

    def add(page: int) -> None:
        if page in by_page and page not in selected and len(selected) < count:
            selected.append(page)

    for page in priority:
        add(int(page))

    counts = Counter(str(r.get("class")) for r in pages)
    classes = [cls for cls, _n in counts.most_common()]
    classes.sort(key=lambda cls: counts[cls])
    for cls in classes:
        if any(by_page[p].get("class") == cls for p in selected):
            continue
        candidates = [r for r in pages if r.get("class") == cls]
        candidates.sort(key=lambda r: (-len(features(r)), int(r["page"])))
        add(int(candidates[0]["page"]))

    covered: set[str] = set()
    for page in selected:
        covered |= features(by_page[page])

    # Ưu tiên trang mang đặc trưng chưa xuất hiện; không lấp bằng các trang
    # BLANK giống hệt nhau chỉ vì lớp đó hiếm.
    while len(selected) < count:
        best = None
        best_key = None
        for row in pages:
            page = int(row["page"])
            if page in selected:
                continue
            feats = features(row)
            new = len(feats - covered)
            if new == 0:
                continue
            rare = 1 if counts[str(row.get("class"))] <= 20 else 0
            key = (new, rare, len(feats), int(row.get("chars", 0)), -page)
            if best_key is None or key > best_key:
                best_key = key
                best = row
        if best is None:
            break
        selected.append(int(best["page"]))
        covered |= features(best)

    # Nếu vẫn thiếu (profile ít đặc trưng), lấp cân bằng lớp: mỗi lượt chọn
    # lớp đang có ít trang nhất, rồi trang nhiều đặc trưng nhất của lớp đó.
    chosen_classes = Counter(str(by_page[p].get("class")) for p in selected)
    while len(selected) < count:
        candidates = {}
        for row in pages:
            page = int(row["page"])
            if page in selected:
                continue
            candidates.setdefault(str(row.get("class")), []).append(row)
        if not candidates:
            break
        pool = {
            cls: rows
            for cls, rows in candidates.items()
            if not (cls == "BLANK" and chosen_classes[cls] > 0)
        } or candidates
        cls = min(pool, key=lambda c: (chosen_classes[c], c))
        row = max(pool[cls], key=lambda r: (len(features(r)), -int(r["page"])))
        selected.append(int(row["page"]))
        chosen_classes[cls] += 1
    return sorted(selected)


def manifest(pages: list[dict], selected: list[int], source: Path) -> dict:
    by_page = {int(r["page"]): r for r in pages}
    items = []
    for page in sorted(selected):
        row = by_page[page]
        items.append(
            {
                "page": page,
                "class": row.get("class"),
                "features": sorted(features(row)),
                "expected": {
                    key: row.get(key)
                    for key in ("class", "chars", "sym", "legacy", "imgs", "big", "tiny", "draw", "caps")
                },
                "notes": NOTES.get(page, []),
            }
        )
    return {
        "golden_version": 1,
        "book_id": BOOK_ID,
        "source_id": SOURCE_ID,
        "source_pdf": SOURCE_PDF,
        "profile": source.resolve().relative_to(ROOT).as_posix()
        if source.resolve().is_relative_to(ROOT)
        else str(source),
        "count": len(items),
        "selection": "priority + class coverage + feature novelty",
        "pages": items,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Chọn trang golden từ profile S0")
    parser.add_argument("--profile", type=Path, default=ROOT / "data/profile/A_Serway.profile.json")
    parser.add_argument("--book", default=BOOK_ID)
    parser.add_argument("--count", type=int, default=COUNT)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--print", dest="print_only", action="store_true", help="chỉ in JSON")
    args = parser.parse_args(argv)

    if args.book != BOOK_ID:
        parser.error(f"M0 chỉ cấu hình golden cho {BOOK_ID!r}, nhận {args.book!r}")
    pages = load_pages(args.profile)
    selected = select(pages, args.count)
    if len(selected) < args.count:
        print(f"Cảnh báo: chỉ chọn được {len(selected)}/{args.count} trang.", file=sys.stderr)
    payload = manifest(pages, selected, args.profile)
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if args.print_only:
        print(text, end="")
        return 0
    out = args.out or (ROOT / "tests" / "golden" / args.book / "golden.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8", newline="\n")
    print(f"Đã ghi {len(selected)} trang golden -> {out}")
    for item in payload["pages"]:
        print(f"  p{item['page']:>4d}  {item['class']:<14s} {','.join(item['features'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
