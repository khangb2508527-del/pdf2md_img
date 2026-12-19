"""P1: hiệu chỉnh ngưỡng V3 (đối chiếu OCR local ↔ văn bản) theo lớp tài liệu.

0 request: chỉ tesseract local + PyMuPDF. Với lớp có text layer, so tesseract
(ảnh render 200 dpi) với text layer gốc (``before``) và với markdown đã ghép
trong ``data/work/<book>/blocks.jsonl`` nếu có (``after``). Với lớp scan/
viết tay (không có text layer), đo độ ổn định OCR giữa 2 lần render (200 dpi
làm "ocr", 300 dpi làm "đối chứng").

Cách dùng:
  python scripts/bench_v3_thresholds.py            # đo + ghi báo cáo
  python scripts/bench_v3_thresholds.py --pages 3  # thử nhanh vài trang/lớp
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

BENCH_DIR = ROOT / "data" / "bench"
TESS = ROOT / "tools" / "tesseract" / "tesseract.exe"
TESSDATA = ROOT / "tessdata"

P_SERWAY = r"D:\Wd\PC\Desktop\file\Serway_Physics_for_Scientists_Engineers_Modern_Physics_9th_Ed_Serway_Jewett.pdf"
P_B = r"D:\Wd\01-Study\University\Physics\01_Mechanics\Bài Tập Cơ Học Chương 2.pdf"
P_C = r"D:\Wd\01-Study\University\Physics\05_Optics\Bài Giảng Quang Lượng Tử.pdf"
P_D1 = r"D:\Wd\01-Study\University\Chemistry\Research_Papers\1.+SPB-501-Dinh+Van+Phuc+(1-7).pdf"
P_D2 = r"D:\Wd\01-Study\University\Chemistry\Research_Papers\4972-14215.pdf"  # tên thật có NBSP; _resolve tìm theo "14215"
P_E = r"D:\Wd\PC\Desktop\file\HOÁ ĐC 1 GIÁO TRÌNH.pdf"
P_F = r"D:\Wd\01-Study\University\Political_Theory\Chu_Nghia_Xa_Hoi_Khoa_Hoc\CNXHKH.pdf"
P_G = r"D:\Wd\PC\Desktop\file\Động học chất điểm.pdf"
P_H = r"D:\Wd\PC\Desktop\file\GIÁO TRÌNH KINH TẾ CHÍNH TRỊ MÁC - LÊ NIN (KHÔNG CHUYÊN).pdf"


def _resolve(path: str, needles: list[str], size: int | None = None) -> str:
    """Tên file Unicode có thể khác chuẩn hóa NFC/NFD; tìm lại theo thư mục/size."""
    if Path(path).exists():
        return path
    folder = Path(path).parent
    if folder.exists():
        for cand in folder.glob("*.pdf"):
            try:
                if size is not None and cand.stat().st_size == size:
                    return str(cand)
                if any(n.lower() in cand.name.lower() for n in needles):
                    return str(cand)
            except OSError:
                continue
    return path


P_B = _resolve(P_B, ["01_Mechanics", "2"], 242902)
P_D2 = _resolve(P_D2, ["14215"], 460873)
P_D1 = _resolve(P_D1, ["SPB-501"], 667820)
P_H = _resolve(P_H, ["KINH"], 10145838)
P_G = _resolve(P_G, ["ng H", "Cha"], None) or _resolve(r"D:\Wd\PC\Desktop\file\Động Học Chất Điểm.pdf", ["ng H"], None)


def _golden_serway_pages() -> list[int]:
    data = json.loads((ROOT / "tests" / "golden" / "serway-9" / "golden.json").read_text(encoding="utf-8"))
    return [int(p["page"]) for p in data["pages"] if int(p["expected"].get("chars") or 0) > 0]


# (doc_class, book_id, pdf, pages, lang, mode)
# mode: "text" = so text layer/markdown; "stability" = so OCR 200dpi với OCR 300dpi
GROUPS: list[tuple[str, str, str, list[int], str, str]] = [
    ("textbook_en", "serway-9", P_SERWAY, _golden_serway_pages(), "eng", "text"),
    ("exercise_vn", "co-hoc-bai-tap-ch2", P_B, list(range(1, 15)), "vie", "text"),
    ("slide", "quang-luong-tu", P_C, [9, 10, 14, 17, 25, 29, 31, 69], "vie", "text"),
    ("article", "jca-bai-bao", P_D1, list(range(1, 8)), "vie+eng", "text"),
    ("article", "ctu-bai-bao", P_D2, list(range(1, 9)), "vie+eng", "text"),
    ("textbook_vi", "hoa-dai-cuong-1", P_E, [5, 24, 45, 61, 100, 150], "vie", "text"),
    ("textbook_vi", "ktct-mac-lenin", P_H, [10, 50, 100, 150, 220], "vie", "text"),
    ("textbook_vi", "dong-hoc-chat-diem", P_G, [1, 4, 8, 12, 16], "vie", "text"),
    ("scan_book", "cnxhkh", P_F, [2, 50, 52, 60, 75, 100, 200, 250], "vie", "stability"),
    ("handwritten_note", "cnxhkh", P_F, [133, 134, 137, 149, 169], "vie", "stability"),
]

WORD_RE = re.compile(r"[^\W\d_]{3,}", re.UNICODE)
NUM_RE = re.compile(r"\d+(?:[.,]\d+)?")
LATEX_CMD = re.compile(r"\\[A-Za-z]+")
MD_NOISE = re.compile(r"[#*_`>|$~]+")


def words(text: str) -> list[str]:
    return WORD_RE.findall((text or "").lower())


def nums(text: str) -> list[str]:
    return NUM_RE.findall(text or "")


def ratios(target: str, other: str) -> tuple[float, float]:
    tw, ow = set(words(target)), set(words(other))
    word = len(tw & ow) / max(1, len(tw))
    tc, oc = collections.Counter(nums(target)), collections.Counter(nums(other))
    digit = sum((tc & oc).values()) / max(1, sum(tc.values())) if tc else 1.0
    return round(word, 4), round(digit, 4)


def clean_markdown(md: str) -> str:
    md = LATEX_CMD.sub(" ", md or "")
    return MD_NOISE.sub(" ", md)


def ocr_png(png: Path, lang: str) -> str:
    env = dict(os.environ)
    env["TESSDATA_PREFIX"] = str(TESSDATA)
    r = subprocess.run(
        [str(TESS), str(png), "-", "--psm", "3", "-l", lang],
        capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
        timeout=180,
    )
    if r.returncode != 0:
        # Trang trắng/hình không chữ: tesseract trả mã khác 0 kèm "Empty page!!" → coi như OCR rỗng.
        if not (r.stdout or "").strip() and "Empty page" in (r.stderr or ""):
            return ""
        raise RuntimeError(f"tesseract lỗi (lang={lang}): {(r.stderr or '')[:200]}")
    return r.stdout


def _blocks_text(book_id: str) -> dict[int, str]:
    path = ROOT / "data" / "work" / book_id / "blocks.jsonl"
    out: dict[int, str] = {}
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        page = int(row.get("page") or 0)
        if page:
            md = row.get("markdown")
            if md is None:
                md = row.get("text") or ""
            out[page] = out.get(page, "") + "\n" + str(md)
    return out


def measure_group(doc_class: str, book_id: str, pdf: str, pages: list[int], lang: str, mode: str,
                  limit: int | None = None) -> list[dict[str, Any]]:
    import pymupdf

    if not Path(pdf).exists():
        raise SystemExit(f"Không thấy PDF {pdf!r}")
    if limit:
        pages = pages[:limit]
    doc = pymupdf.open(pdf)
    merged = _blocks_text(book_id) if mode == "text" else {}
    rows: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory() as tmp:
        for pn in pages:
            p = doc[pn - 1]
            png200 = Path(tmp) / f"{book_id}-{pn}-200.png"
            p.get_pixmap(dpi=200).save(str(png200))
            ocr200 = ocr_png(png200, lang)
            row: dict[str, Any] = {"doc_class": doc_class, "book_id": book_id, "page": pn, "lang": lang, "mode": mode}
            if mode == "stability":
                png300 = Path(tmp) / f"{book_id}-{pn}-300.png"
                p.get_pixmap(dpi=300).save(str(png300))
                ocr300 = ocr_png(png300, lang)
                if not ocr200.strip() and not ocr300.strip():
                    row.update({"skipped": "empty_page"})
                    rows.append(row)
                    continue
                w, d = ratios(ocr300, ocr200)
                row.update({"word_ratio": w, "digit_ratio": d, "target": "ocr300", "target_chars": len(ocr300), "ocr_chars": len(ocr200)})
            else:
                raw = p.get_text("text") or ""
                if not raw.strip():
                    row.update({"skipped": "no_text_layer"})
                    rows.append(row)
                    continue
                wb, db = ratios(raw, ocr200)
                row.update({"before": {"word_ratio": wb, "digit_ratio": db, "chars": len(raw)}})
                after_md = merged.get(pn)
                if after_md and after_md.strip():
                    wa, da = ratios(clean_markdown(after_md), ocr200)
                    row["after"] = {"word_ratio": wa, "digit_ratio": da, "chars": len(after_md)}
                row["word_ratio"] = row.get("after", row["before"])["word_ratio"]
                row["digit_ratio"] = row.get("after", row["before"])["digit_ratio"]
            rows.append(row)
            print(f"  {doc_class}/{book_id} p{pn}: word={row.get('word_ratio')} digit={row.get('digit_ratio')}", flush=True)
    doc.close()
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", type=int, default=None, help="giới hạn số trang mỗi nhóm (thử nhanh)")
    ap.add_argument("--force", action="store_true", help="đo lại dù đã có cache từng nhóm")
    cli = ap.parse_args()
    raw_dir = BENCH_DIR / "v3_raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    all_rows: list[dict[str, Any]] = []
    for doc_class, book_id, pdf, pages, lang, mode in GROUPS:
        cache = raw_dir / f"{doc_class}__{book_id}.json"
        if cache.exists() and not cli.force and not cli.pages:
            rows = json.loads(cache.read_text(encoding="utf-8"))["rows"]
            print(f"[{doc_class}] {book_id}: cache {len(rows)} trang", flush=True)
            all_rows.extend(rows)
            continue
        print(f"[{doc_class}] {book_id} ({len(pages)} trang)", flush=True)
        rows = measure_group(doc_class, book_id, pdf, pages, lang, mode, limit=cli.pages)
        cache.write_text(json.dumps({"rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
        all_rows.extend(rows)
    out = BENCH_DIR / "v3_class_thresholds.raw.json"
    out.write_text(json.dumps({"generated_at": datetime.now(timezone.utc).isoformat(), "rows": all_rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"-> {out} ({len(all_rows)} dòng)")
