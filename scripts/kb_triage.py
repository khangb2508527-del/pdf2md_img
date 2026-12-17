#!/usr/bin/env python3
"""kb_triage.py: khám nghiệm một PDF TRƯỚC KHI viết pipeline.

Tái lập đúng quy trình đã chạy trên Serway 9th. Cần: pymupdf, poppler-utils
(pdfinfo/pdffonts/pdfimages/pdfdetach), và tesseract nếu dùng `ocrcheck`.

  python kb_triage.py inventory  book.pdf
  python kb_triage.py profile    book.pdf --out profile.json
  python kb_triage.py outline    book.pdf
  python kb_triage.py fontcensus book.pdf --out pairs.json
  python kb_triage.py spans      book.pdf 458 --grep rgh
  python kb_triage.py ocrcheck   book.pdf 13 68 458 [--lang eng]
  python kb_triage.py repair     book.pdf 458 --grep rgh [--fontmap fm.json]
  python kb_triage.py scan       book.pdf --lang vie --first 1 --last 60 --out scan.jsonl [--max-seconds 250]
"""
import argparse
import collections
import json
import os
import re
import subprocess
import tempfile

import pymupdf

pymupdf.TOOLS.mupdf_display_errors(False)

# Font thân bài: chỉnh theo từng sách (xem `fontcensus`: font nhiều ký tự nhất thường là font thân).
# Mọi font KHÔNG khớp regex này được coi là font ký hiệu/ứng viên lỗi ánh xạ.
BODY_FONTS = (r"(NewBaskerville|Rotis|Kievit|MinionPro|UniversLT|GillSans|TimesLT|"
              r"Helvetica|Times|Arial|Calibri|Cambria|Garamond|Palatino|VNI|VnTime|\.Vn)")
# Font chữ Việt mã cũ (VNI-*, VnTime*, .Vn*): là font thân bài nhưng text layer sai mã, cần giải mã (kb_vnmath.py)
LEGACY_VN = re.compile(r"^(VNI|VnTime|\.Vn)")
CAPTION = re.compile(r"^(Figure|Active Figure|Hình)\s+\d+[.\-]\d+", re.M)

# Chỉ các ô đã XÁC NHẬN bằng ngữ cảnh vật lý ở trang 458. Ô khác: KHÔNG đoán.
DEFAULT_FONTMAP = {
    "WWDOC01": {"5": "=", "3": "\\times ", "2": "-", "r": "\\rho "},
    "WWDOC03": {"<": "\\approx "},
}


def strip_subset(name):
    return re.sub(r"^[A-Z]{6}\+", "", name)


ROLE = None  # None = phân loại theo tên font; dict = phân loại theo tỷ trọng ký tự (xem ensure_roles)


def is_body(name):
    f = strip_subset(name)
    if ROLE is not None and f in ROLE:
        return ROLE[f]
    return re.match(r"^" + BODY_FONTS, f) is not None


def ensure_roles(doc):
    """Danh sách tên font chỉ là heuristic: tài liệu đổi tên font (CIDFont+F1...) hoặc dùng font lạ (SegoeUI) sẽ làm
    mọi trang thành 'toán'. Nếu font khớp tên chỉ chiếm < 80% ký tự, chuyển sang quy tắc tỷ trọng:
    font nào chiếm >= 1% ký tự là font thân bài, phần đuôi còn lại là ứng viên font ký hiệu."""
    global ROLE
    cnt = collections.Counter()
    for p in doc:
        for sps in spans_of(p):
            for sp in sps:
                cnt[strip_subset(sp["font"])] += len(sp["text"])
    tot = sum(cnt.values()) or 1
    name_share = sum(n for f, n in cnt.items() if re.match(r"^" + BODY_FONTS, f)) / tot
    if name_share >= 0.8:
        ROLE = None
        return "name", name_share
    ROLE = {f: (n / tot >= 0.01) for f, n in cnt.items()}
    return "share", name_share


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True).stdout


def spans_of(page):
    d = page.get_text("dict", flags=pymupdf.TEXTFLAGS_TEXT)
    for b in d["blocks"]:
        for line in b.get("lines", []):
            yield line["spans"]


# ---------------------------------------------------------------- inventory
def cmd_inventory(a):
    for c in (["pdfinfo", a.pdf], ["pdffonts", a.pdf], ["pdfdetach", "-list", a.pdf]):
        out = run(c).splitlines()
        print("$", " ".join(c))
        print("\n".join(out[:25]))
        if len(out) > 25:
            print(f"... (+{len(out) - 25} dòng)")
        print()
    n = max(0, len(run(["pdfimages", "-list", a.pdf]).splitlines()) - 2)
    print(f"pdfimages -list: {n} dòng. CHƯA lọc mảnh nhỏ: đừng tin con số này, xem `profile`.")


# ------------------------------------------------------------------ profile
def classify(r):
    if r["chars"] < 50 and r["big"] == 0 and r["draw"] < 20:
        return "BLANK"
    if r["chars"] < 50 and r["big"] > 0:
        return "IMAGE_ONLY"
    cls = []
    if r["sym"] >= 20:
        cls.append("MATH")
    if r["caps"] or r["big"] or r["draw"] > 50:
        cls.append("FIGURE")
    if r.get("legacy", 0) >= 5:
        cls.insert(0, "LEGACY_VN")  # text layer dùng mã Việt cũ: phải giải mã trước khi dùng
    return "+".join(cls) or "TEXT"


def cmd_profile(a):
    doc = pymupdf.open(a.pdf)
    mode, ns = ensure_roles(doc)
    print(f"phân loại font theo: {mode} (font khớp danh sách tên chiếm {ns:.0%} ký tự)")
    rows = []
    for i, p in enumerate(doc):
        chars = sym = legacy = 0
        for sps in spans_of(p):
            for sp in sps:
                n = len(sp["text"])
                chars += n
                if not is_body(sp["font"]):
                    sym += n
                elif LEGACY_VN.match(strip_subset(sp["font"])):
                    legacy += n
        imgs = p.get_image_info()
        big = sum(1 for im in imgs if im["width"] >= 100 and im["height"] >= 100)
        r = dict(page=i + 1, chars=chars, sym=sym, legacy=legacy, imgs=len(imgs), big=big,
                 tiny=len(imgs) - big, draw=len(p.get_drawings()),
                 caps=len(CAPTION.findall(p.get_text("text"))))
        r["class"] = classify(r)
        rows.append(r)
    json.dump(rows, open(a.out, "w"))
    cnt = collections.Counter(r["class"] for r in rows)
    print(f"{len(rows)} trang. Phân loại:")
    for k, v in cnt.most_common():
        print(f"  {k:14s} {v:5d}  ({100 * v / len(rows):.0f}%)")
    print("trang có chữ Việt mã cũ (VNI/TCVN3):", sum(r["legacy"] >= 5 for r in rows),
          "| ký tự:", sum(r["legacy"] for r in rows))
    print("ảnh tổng:", sum(r["imgs"] for r in rows),
          "| ảnh thật (>=100px):", sum(r["big"] for r in rows),
          "| mảnh nhỏ:", sum(r["tiny"] for r in rows))
    print("trang nhiều mảnh nhỏ nhất:",
          [(r["page"], r["tiny"]) for r in sorted(rows, key=lambda r: -r["tiny"])[:5]])
    print("trang nhiều lệnh vẽ nhất:",
          [(r["page"], r["draw"]) for r in sorted(rows, key=lambda r: -r["draw"])[:5]])
    print("->", a.out)


# ------------------------------------------------------------------ outline
def cmd_outline(a):
    toc = pymupdf.open(a.pdf).get_toc()
    print("số mục outline:", len(toc))
    if not toc:
        print("KHÔNG có outline: dùng heuristic cỡ chữ/regex heading + 1 request xác nhận.")
        return
    print("phân bố theo cấp:", dict(collections.Counter(e[0] for e in toc)))
    for lvl, title, page in toc[:15]:
        print(f"  {'  ' * (lvl - 1)}{title.strip()}  (tr.{page})")
    print("  ...")
    for lvl, title, page in toc[-3:]:
        print(f"  {'  ' * (lvl - 1)}{title.strip()}  (tr.{page})")


# --------------------------------------------------------------- fontcensus
def cmd_fontcensus(a):
    doc = pymupdf.open(a.pdf)
    mode, ns = ensure_roles(doc)
    print(f"phân loại font theo: {mode} (font khớp danh sách tên chiếm {ns:.0%} ký tự)")
    pairs = collections.Counter()
    fonts = collections.Counter()
    body_total = 0
    pages_with = collections.defaultdict(set)
    for i, p in enumerate(doc):
        for sps in spans_of(p):
            for sp in sps:
                if is_body(sp["font"]):
                    body_total += len(sp["text"])
                    continue
                fn = strip_subset(sp["font"])
                fonts[fn] += len(sp["text"])
                pages_with[fn].add(i + 1)
                for ch in sp["text"]:
                    if ch.strip():
                        pairs[(fn, ch)] += 1
    total = sum(pairs.values())
    print(f"ký tự font thân: {body_total} | ký tự font ký hiệu: {total} | số font ký hiệu: {len(fonts)}")
    for fn, n in fonts.most_common(10):
        print(f"  {fn:28s} ký tự={n:7d} trang={len(pages_with[fn])}")
    cum = k = 0
    for _, n in pairs.most_common():
        cum += n
        k += 1
        if cum >= 0.99 * total:
            break
    print(f"cặp (font,ký tự) khác nhau: {len(pairs)} | cần {k} cặp để phủ 99% ký tự ký hiệu")
    json.dump([[f, c, n] for (f, c), n in pairs.most_common()], open(a.out, "w"), ensure_ascii=False)
    print("->", a.out, "(dùng để lập bảng mẫu glyph cho hiệu chỉnh)")


# -------------------------------------------------------------------- spans
def cmd_spans(a):
    p = pymupdf.open(a.pdf)[a.page - 1]
    for sps in spans_of(p):
        raw = "".join(sp["text"] for sp in sps)
        if a.grep in raw:
            print("LINE:", repr(raw))
            for sp in sps:
                print("   font=%-26s size=%.1f y=%.1f text=%r"
                      % (strip_subset(sp["font"]), sp["size"], sp["origin"][1], sp["text"]))


# ----------------------------------------------------------------- ocrcheck
def _words(t):
    return re.findall(r"[A-Za-z]{4,}", t.lower())


def _nums(t):
    return re.findall(r"\d+(?:\.\d+)?", t)


def cmd_ocrcheck(a):
    doc = pymupdf.open(a.pdf)
    with tempfile.TemporaryDirectory() as tmp:
        for pn in a.pages:
            p = doc[pn - 1]
            png = os.path.join(tmp, f"p{pn}.png")
            p.get_pixmap(dpi=200).save(png)
            r = subprocess.run(["tesseract", png, "-", "--psm", "3", "-l", a.lang], capture_output=True, text=True)
            if r.returncode != 0 or not r.stdout.strip():
                raise SystemExit(f"tesseract không trả về văn bản (lang={a.lang}): {r.stderr.strip()[:200]}\n"
                                 "Kiểm tra `tesseract --list-langs` và biến TESSDATA_PREFIX.")
            ocr = r.stdout
            ext = p.get_text("text")
            ow, ew = set(_words(ocr)), set(_words(ext))
            co, ce = collections.Counter(_nums(ocr)), collections.Counter(_nums(ext))
            wa = len(ow & ew) / max(1, len(ew))
            na = sum((co & ce).values()) / max(1, sum(ce.values()))
            flag = "FLAGGED" if (na < 0.90 or wa < 0.97) else "ok"
            print(f"trang {pn}: khớp từ={wa:.1%} khớp số={na:.1%} [{flag}] "
                  f"số chỉ có ở text layer={sorted(set(ce) - set(co))[:6]} "
                  f"chỉ có ở OCR={sorted(set(co) - set(ce))[:6]}")


# ------------------------------------------------------------------- repair
def level(size, y, base_size, base_y):
    if size < 0.8 * base_size:
        dy = y - base_y  # origin y nhỏ hơn = cao hơn
        if dy < -0.20 * base_size:
            return "sup"
        if dy > 0.15 * base_size:
            return "sub"
    return "base"


def map_char(font, ch, fm):
    f = strip_subset(font)
    m = fm.get(f, {}).get(ch)
    if m:
        return m
    if not is_body(font) and ch.strip():
        return f"⟦{f}:{ch}⟧"  # không đoán: đánh dấu để hiệu chỉnh/duyệt
    return ch


def line_tex(spans, fm):
    sizes = collections.Counter()
    for sp in spans:
        sizes[round(sp["size"], 1)] += len(sp["text"])
    base_size = sizes.most_common(1)[0][0]
    base_y = next(sp["origin"][1] for sp in spans if abs(sp["size"] - base_size) < 0.3)
    out, prev = [], "base"
    for sp in spans:
        lv = level(sp["size"], sp["origin"][1], base_size, base_y)
        if lv != prev:
            if prev != "base":
                out.append("}")
            if lv == "sup":
                out.append("^{")
            if lv == "sub":
                out.append("_{")
            prev = lv
        out.append("".join(map_char(sp["font"], c, fm) for c in sp["text"]))
    if prev != "base":
        out.append("}")
    return "".join(out)


def cmd_repair(a):
    fm = json.load(open(a.fontmap)) if a.fontmap else DEFAULT_FONTMAP
    p = pymupdf.open(a.pdf)[a.page - 1]
    for sps in spans_of(p):
        raw = "".join(sp["text"] for sp in sps)
        if a.grep in raw and any(not is_body(sp["font"]) for sp in sps):
            print("RAW :", raw.strip())
            print("FIX :", line_tex(sps, fm).strip())
            print()


# --------------------------------------------------------------------- scan (OCR cục bộ, chạy tiếp được)
def classify_ocr(words, conf, syl):
    if words < 5:
        return "BLANK_OR_COVER"
    if conf >= 80 and (syl or 0) >= 0.85:
        return "PRINTED"
    if conf >= 65:
        return "PRINTED_LOW"
    return "HANDWRITTEN_OR_HARD"


def cmd_scan(a):
    """OCR từng trang (ảnh nhúng, hoặc render 110 dpi nếu trang không có ảnh) bằng tesseract + độ tin cậy,
    ghi từng dòng JSON để dừng/chạy lại không mất việc. Cần `vie.traineddata` cho tiếng Việt (tesseract --list-langs)."""
    import csv, io, statistics, tempfile, time
    from PIL import Image
    try:
        from kb_vnmath import syl_ratio
    except Exception:
        syl_ratio = lambda t: None
    doc = pymupdf.open(a.pdf)
    done = set()
    if os.path.exists(a.out):
        done = {json.loads(l)["page"] for l in open(a.out, encoding="utf-8")}
    last = min(a.last or len(doc), len(doc))
    t0, n_new = time.time(), 0
    with open(a.out, "a", encoding="utf-8") as f:
        for pn in range(a.first, last + 1):
            if pn in done:
                continue
            if time.time() - t0 > a.max_seconds:
                print(f"dừng ở trang {pn} do hết --max-seconds; chạy lại cùng lệnh để tiếp tục")
                break
            p = doc[pn - 1]
            imgs = p.get_images(full=True)
            if imgs:
                im = Image.open(io.BytesIO(doc.extract_image(imgs[0][0])["image"])).convert("RGB")
            else:
                pix = p.get_pixmap(dpi=110)
                im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            with tempfile.TemporaryDirectory() as tmp:
                png = os.path.join(tmp, "p.png")
                im.save(png)
                r = subprocess.run(["tesseract", png, os.path.join(tmp, "o"), "-l", a.lang, "--psm", "6",
                                    "-c", "tessedit_create_tsv=1"], capture_output=True, text=True)
                if r.returncode != 0 or not os.path.exists(os.path.join(tmp, "o.tsv")):
                    raise SystemExit(f"tesseract lỗi ở trang {pn} (lang={a.lang}): {r.stderr.strip()[:200]}\n"
                                     "Kiểm tra `tesseract --list-langs` và biến TESSDATA_PREFIX. Trang này CHƯA được ghi.")
                ws = []
                try:
                    for r in csv.DictReader(open(os.path.join(tmp, "o.tsv"), encoding="utf-8"),
                                            delimiter="\t", quoting=csv.QUOTE_NONE):
                        if r.get("text", "").strip() and float(r["conf"]) >= 0:
                            ws.append((r["text"], float(r["conf"])))
                except OSError:
                    pass
            confs = [c for _, c in ws]
            txt = " ".join(w for w, _ in ws)
            conf = round(statistics.mean(confs), 1) if confs else 0.0
            sy = syl_ratio(txt)
            row = dict(page=pn, words=len(ws), conf=conf, syl=None if sy is None else round(sy, 3),
                       size=im.size, cls=classify_ocr(len(ws), conf, sy), text=txt[:120])
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            n_new += 1
    rows = [json.loads(l) for l in open(a.out, encoding="utf-8")]
    cnt = collections.Counter(r["cls"] for r in rows)
    print(f"đã xử lý thêm {n_new} trang; tổng trong {a.out}: {len(rows)}/{len(doc)}; phân loại: {dict(cnt)}")


# --------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, *args):
        sp = sub.add_parser(name)
        sp.add_argument("pdf")
        for arg, kw in args:
            sp.add_argument(arg, **kw)
        sp.set_defaults(fn=fn)

    add("inventory", cmd_inventory)
    add("profile", cmd_profile, ("--out", dict(default="profile.json")))
    add("outline", cmd_outline)
    add("fontcensus", cmd_fontcensus, ("--out", dict(default="pairs.json")))
    add("spans", cmd_spans, ("page", dict(type=int)), ("--grep", dict(default="")))
    add("ocrcheck", cmd_ocrcheck, ("pages", dict(type=int, nargs="+")), ("--lang", dict(default="eng")))
    add("repair", cmd_repair, ("page", dict(type=int)), ("--grep", dict(default="")),
        ("--fontmap", dict(default=None)))
    add("scan", cmd_scan, ("--lang", dict(default="vie")), ("--first", dict(type=int, default=1)),
        ("--last", dict(type=int, default=0)), ("--out", dict(default="scan.jsonl")),
        ("--max-seconds", dict(type=float, default=250)))
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
