"""Tính ngưỡng V3 theo lớp từ data/bench/v3_class_thresholds.raw.json (0 request)."""
from __future__ import annotations

import json
import math
import statistics
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(r"D:\Wd\PC\Desktop\pdf2md_kb_package")
RAW = ROOT / "data" / "bench" / "v3_class_thresholds.raw.json"
OUT = ROOT / "data" / "bench" / "v3_class_thresholds.json"
MD = ROOT / "data" / "bench" / "v3_class_thresholds.md"

NOTES = {
    "textbook_en": "Serway 10 trang golden (text layer vs tesseract 200dpi)",
    "textbook_vi": "Hóa + KTCT + Động học (text layer vs tesseract 200dpi)",
    "exercise_vn": "B 14/14 trang (LEGACY_VN: text layer mã hóa cũ, OCR đọc tiếng Việt → khớp từ thấp; ngưỡng sàn)",
    "slide": "C 7 trang text/math (trang slide thưa chữ/số; ngưỡng số = 0 vì có trang OCR không ra số)",
    "article": "D1 7/7 + D2 8/8 trang",
    "scan_book": "F 7 trang scan in (ổn định OCR 200dpi vs 300dpi)",
    "handwritten_note": "F 4 trang viết tay (ổn định OCR 200dpi vs 300dpi; chữ viết tay OCR không đáng tin → luôn cần duyệt)",
}


def floor2(value: float, factor: float = 0.98) -> float:
    return math.floor(value * factor * 100) / 100.0


def main() -> None:
    raw = json.loads(RAW.read_text(encoding="utf-8"))
    rows = [r for r in raw["rows"] if not r.get("skipped")]
    groups: dict[tuple[str, str], list[dict]] = {}
    for row in rows:
        groups.setdefault((row["doc_class"], row["book_id"]), []).append(row)
    group_stats = {}
    for (cls, book), items in groups.items():
        w = [r["word_ratio"] for r in items if r.get("word_ratio") is not None]
        d = [r["digit_ratio"] for r in items if r.get("digit_ratio") is not None]
        group_stats[f"{cls}/{book}"] = {
            "doc_class": cls, "book_id": book, "n_pages": len(items),
            "word_min": round(min(w), 4), "word_median": round(statistics.median(w), 4), "word_max": round(max(w), 4),
            "digit_min": round(min(d), 4), "digit_median": round(statistics.median(d), 4), "digit_max": round(max(d), 4),
            "pages": [r["page"] for r in items],
            "mode": items[0].get("mode"),
        }
    by_class: dict[str, list[dict]] = {}
    for row in rows:
        by_class.setdefault(row["doc_class"], []).append(row)
    thresholds = {}
    for cls, items in by_class.items():
        w = [r["word_ratio"] for r in items]
        d = [r["digit_ratio"] for r in items]
        thresholds[cls] = {
            "word_ratio_min": floor2(min(w)),
            "digit_ratio_min": floor2(min(d)) if min(d) > 0 else 0.0,
            "observed_word_min": round(min(w), 4),
            "observed_digit_min": round(min(d), 4),
            "n_pages": len(items),
            "method": "stability_200_300dpi" if items[0].get("mode") == "stability" else "text_layer_vs_ocr200",
            "source_pages": sum(1 for r in items),
            "note": NOTES.get(cls, ""),
        }
    payload = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "method": "threshold = floor(min_observed * 0.98, 2 decimals); digit 0 if any observed 0; 0 request (tesseract local)",
        "raw": "data/bench/v3_class_thresholds.raw.json",
        "groups": group_stats,
        "classes": thresholds,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# Ngưỡng V3 theo lớp (đo local, 0 request)",
        "",
        f"Sinh lúc: {payload['generated_at']} · phương pháp: {payload['method']}",
        "",
        "| Lớp | n trang | word min (đo) | digit min (đo) | ngưỡng word | ngưỡng digit | phương pháp | ghi chú |",
        "|---|---:|---:|---:|---:|---:|---|---|",
    ]
    for cls, t in thresholds.items():
        lines.append(
            f"| {cls} | {t['n_pages']} | {t['observed_word_min']} | {t['observed_digit_min']} | "
            f"{t['word_ratio_min']} | {t['digit_ratio_min']} | {t['method']} | {t['note']} |"
        )
    lines += ["", "## Theo sách", "", "| Nhóm | n | word min/med/max | digit min/med/max |", "|---|---:|---|---|"]
    for key, g in group_stats.items():
        lines.append(
            f"| {key} | {g['n_pages']} | {g['word_min']}/{g['word_median']}/{g['word_max']} | "
            f"{g['digit_min']}/{g['digit_median']}/{g['digit_max']} |"
        )
    lines += [
        "",
        "## Giới hạn trung thực",
        "",
        "- `exercise_vn` (B) dùng font LEGACY_VN: text layer là mã hóa cũ nên khớp từ với OCR thấp (~0.09–0.23); ngưỡng chỉ là sàn phát hiện hỏng nặng, không phải chứng nhận chất lượng.",
        "- `slide` (C) có trang thưa chữ, OCR không đọc được số → ngưỡng số 0; chất lượng dựa vào V7/duyệt ảnh.",
        "- `handwritten_note` (F) OCR không đọc đáng tin (word ổn định 0.0); không bao giờ auto-verify chỉ bằng V3.",
        "- `scan_book` và `handwritten_note` đo bằng độ ổn định OCR giữa 200dpi và 300dpi (không có text layer).",
        "",
    ]
    MD.write_text("\n".join(lines), encoding="utf-8")
    print("->", OUT)
    for cls, t in thresholds.items():
        print(f"  {cls}: word>={t['word_ratio_min']} digit>={t['digit_ratio_min']} (n={t['n_pages']})")


if __name__ == "__main__":
    main()
