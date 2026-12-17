#!/usr/bin/env python3
"""kb_vnmath.py: giải mã chữ Việt mã cũ + dựng công thức từ hình học trang (PowerPoint/Word xuất PDF).

Thử trên: Bài_Tập_Cơ_Học_Chương_2.pdf (VNI + Symbol + MT Extra) và
          Bài_Giảng_Quang_Lượng_Tử.pdf (Unicode + SymbolMT + Wingdings + bảng TCVN3/VNI).
  python kb_vnmath.py decode book.pdf            # tỷ lệ âm tiết hợp lệ trước/sau giải mã, từng trang
  python kb_vnmath.py spaces book.pdf 10         # các dòng bị dính chữ và bản dựng lại khoảng trắng
  python kb_vnmath.py frac   book.pdf 1 2 3      # các hàng có phân số dựng thành LaTeX
  python kb_vnmath.py text   book.pdf 69         # văn bản thô đã giải mã của một trang
Cần: pymupdf.
"""
import collections
import re
import sys
import unicodedata

import pymupdf

pymupdf.TOOLS.mupdf_display_errors(False)
GAP_RATIO = 0.18  # khoảng cách giữa 2 ký tự > 0,18 x cỡ chữ thì chèn khoảng trắng (đo ở mục 10.2 của plan)


# ------------------------------------------------------------- VNI -> Unicode (bảng tất định)
def build_vni():
    t = {}
    T = ["ø", "ù", "û", "õ", "ï"]  # huyền, sắc, hỏi, ngã, nặng
    CIRC = ["à", "á", "å", "ã", "ä"]  # thanh đặt trên â/ê/ô: nền + ký tự này (không kèm ký tự dấu mũ)
    BREVE = ["è", "é", "ú", "ü", "ë"]  # thanh đặt trên ă

    def add(base, plain, accented, tones):
        t[base] = plain
        for tn, u in zip(tones, accented):
            t[base + tn] = u

    add("a", "a", "àáảãạ", T)
    t["aê"], t["aâ"] = "ă", "â"
    for tn, u in zip(BREVE, "ằắẳẵặ"): t["a" + tn] = u
    for tn, u in zip(CIRC, "ầấẩẫậ"): t["a" + tn] = u
    add("e", "e", "èéẻẽẹ", T)
    t["eâ"] = "ê"
    for tn, u in zip(CIRC, "ềếểễệ"): t["e" + tn] = u
    add("o", "o", "òóỏõọ", T)
    t["oâ"] = "ô"
    for tn, u in zip(CIRC, "ồốổỗộ"): t["o" + tn] = u
    add("ô", "ơ", "ờớởỡợ", T)
    add("u", "u", "ùúủũụ", T)
    add("ö", "ư", "ừứửữự", T)
    add("y", "y", "ỳýỷỹ" + "ỵ", T[:4] + ["î"])
    for k, v in zip("ìíæóò", "ìíỉĩị"): t[k] = v
    t["ñ"] = "đ"
    out = dict(t)
    for k, v in t.items():
        if k.upper() != k:
            out[k.upper()] = v.upper()
    return out


VNI = build_vni()
_MAXK = max(len(k) for k in VNI)


def vni_to_unicode(s):
    out, i = [], 0
    while i < len(s):
        for n in range(min(_MAXK, len(s) - i), 0, -1):
            if s[i:i + n] in VNI:
                out.append(VNI[s[i:i + n]]); i += n
                break
        else:
            out.append(s[i]); i += 1
    return unicodedata.normalize("NFC", "".join(out))


# TCVN3 (.VnTime...): CHỈ các ô đã xác nhận bằng từ nhìn thấy trong tài liệu (Chất, Bạc, Đồng, Kẽm, Nhôm).
# Ô khác để lộ ra thành ⟦tcvn3:X⟧ rồi hiệu chỉnh bằng `kb fontmap calibrate`; không đoán.
TCVN3_CONFIRMED = {"Ê": "ấ", "¹": "ạ", "å": "ồ", "Ï": "ẽ", "«": "ô"}


def tcvn3_to_unicode(s):
    return "".join(TCVN3_CONFIRMED.get(c, f"⟦tcvn3:{c}⟧" if ord(c) > 127 else c) for c in s)


# ------------------------------------------------------------- Symbol (Adobe Symbol, mã PUA = 0xF000 + mã gốc)
_GREEK_U = dict(zip("ABCDEFGHIKLMNOPQRSTUWXYZ", "ΑΒΧΔΕΦΓΗΙΚΛΜΝΟΠΘΡΣΤΥΩΞΨΖ"))
_GREEK_L = dict(zip("abcdefghiklmnopqrstuwxyz", "αβχδεφγηικλμνοπθρστυωξψζ"))
SYMBOL = {0x2B: "+", 0x2D: "−", 0x3D: "=", 0x28: "(", 0x29: ")", 0x2F: "/", 0x3C: "<", 0x3E: ">",
          0xB1: "±", 0xB4: "×", 0xB8: "÷", 0xA3: "≤", 0xB3: "≥", 0xB9: "≠", 0xBB: "≈", 0xB0: "°", 0xA5: "∞",
          0xAE: "→", 0xDE: "⇒", 0xDB: "⇔", 0xD6: "√", 0xB6: "∂", 0xD1: "∇", 0xE5: "∑", 0xF2: "∫"}
for ch, g in {**_GREEK_U, **_GREEK_L}.items():
    SYMBOL[ord(ch)] = g
WINGDINGS = {0xE0: "→", 0xA7: "▪"}  # mũi tên và gạch đầu dòng hay gặp trong slide


def map_pua(kind, ch):
    c = ord(ch)
    base = c - 0xF000 if 0xF020 <= c <= 0xF0FF else c
    tab = SYMBOL if kind == "symbol" else WINGDINGS
    return tab.get(base, f"⟦{kind}:{base:02X}⟧" if 0xF020 <= c <= 0xF0FF else ch)


def font_kind(name):
    f = name.split("+")[-1]
    if re.match(r"^VNI", f): return "vni"
    if re.match(r"^(VnTime|\.Vn)", f): return "tcvn3"
    if re.match(r"^Symbol", f): return "symbol"
    if re.match(r"^Wingdings", f): return "wingdings"
    if re.match(r"^MT Extra", f): return "mtextra"
    return "unicode"


# ------------------------------------------------------------- kiểm tra âm tiết tiếng Việt (bộ phát hiện, không phải trọng tài)
_V = "aăâeêioôơuưyàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ"
_ON = r"(?:ngh|ng|nh|ch|gh|gi|kh|ph|th|tr|qu|[bcdđghklmnpqrstvx])?"
_CO = r"(?:ch|ng|nh|[cmnpt])?"
SYL = re.compile(rf"^{_ON}[{_V}]+{_CO}$", re.I)


def syl_ratio(text):
    ws = re.findall(r"[^\W\d_]{2,}", text.lower())
    return None if not ws else sum(1 for w in ws if SYL.match(w)) / len(ws)


# ------------------------------------------------------------- chữ theo hình học: thứ tự + khoảng trắng
def chars_to_text(chars, size):
    xs = [c["origin"][0] for c in chars]
    if any(xs[i] > xs[i + 1] + 0.01 for i in range(len(xs) - 1)):  # thứ tự lưu != thứ tự hiển thị
        chars = sorted(chars, key=lambda c: c["origin"][0])
    out, prev = [], None
    for c in chars:
        if prev is not None and c["c"] != " " and prev["c"] != " " and c["bbox"][0] - prev["bbox"][2] > GAP_RATIO * size:
            out.append(" ")
        out.append(c["c"]); prev = c
    return "".join(out)


def fold_math_alnum(text):
    """Chữ/số 'toán in nghiêng' của Word (U+1D400-1D7FF, ví dụ 𝑞𝑒) -> chữ thường; KHÔNG dùng NFKC toàn chuỗi
    vì NFKC làm mất chỉ số trên/dưới Unicode (m² thành m2)."""
    return "".join(unicodedata.normalize("NFKC", c) if 0x1D400 <= ord(c) <= 0x1D7FF else c for c in text)


def decode_span(font, text):
    text = fold_math_alnum(text)
    k = font_kind(font)
    if k == "vni": return vni_to_unicode(text)
    if k == "tcvn3": return tcvn3_to_unicode(text)
    if k in ("symbol", "wingdings"): return "".join(map_pua(k, c) for c in text)
    return text


def atoms_of(page, geometry=True):
    d = page.get_text("rawdict", flags=pymupdf.TEXTFLAGS_TEXT)
    out = []
    for b in d["blocks"]:
        for l in b.get("lines", []):
            for sp in l["spans"]:
                f = sp["font"].split("+")[-1]
                k = font_kind(f)
                raw = chars_to_text(sp["chars"], sp["size"]) if geometry else "".join(c["c"] for c in sp["chars"])
                txt = "\x01ACC" if k == "mtextra" else decode_span(f, raw)
                if not txt.strip() and k != "mtextra":
                    continue
                x0, y0, x1, y1 = sp["bbox"]
                out.append(dict(x0=x0, y0=y0, x1=x1, y1=y1, size=sp["size"], oy=sp["origin"][1],
                                font=f, kind=k, text=txt))
    return out


# ------------------------------------------------------------- phân số từ thanh ngang
def hbars(page):
    return [(r.x0, r.x1, (r.y0 + r.y1) / 2) for r in (dr["rect"] for dr in page.get_drawings())
            if r.width >= 4 and r.height <= 1.6]


def frac_tokens(atoms, bars):
    toks, used = [], set()
    szs = [a["size"] for a in atoms if a["text"] != "\x01ACC"]
    modal = collections.Counter(round(z) for z in szs).most_common(1)[0][0] if szs else 16
    WIN = 2.5 * modal

    def pick(side, bx0, bx1, by):
        c = [i for i, a in enumerate(atoms) if i not in used and a["text"] != "\x01ACC"
             and bx0 - 3 <= (a["x0"] + a["x1"]) / 2 <= bx1 + 3]
        c = [i for i in c if (atoms[i]["y1"] <= by + 2 and atoms[i]["y0"] >= by - WIN)] if side == "num" else \
            [i for i in c if (atoms[i]["y0"] >= by - 2 and atoms[i]["y1"] <= by + WIN)]
        base = [i for i in c if atoms[i]["size"] >= 0.8 * modal]
        if not base: return []
        ref = max(atoms[i]["oy"] for i in base) if side == "num" else min(atoms[i]["oy"] for i in base)
        row = [i for i in base if abs(atoms[i]["oy"] - ref) <= 0.45 * modal]  # chỉ hàng gần thanh nhất
        small = [i for i in c if atoms[i]["size"] < 0.8 * modal and any(
            abs(atoms[i]["oy"] - atoms[j]["oy"]) <= 0.6 * modal
            and atoms[i]["x0"] - atoms[j]["x1"] <= 0.4 * modal and atoms[j]["x0"] - atoms[i]["x1"] <= 0.4 * modal
            for j in row)]  # chỉ số phải kề một chữ trong hàng đó
        return row + small

    for (bx0, bx1, by) in bars:
        top, bot = pick("num", bx0, bx1, by), pick("den", bx0, bx1, by)
        if top and bot:
            used.update(top); used.update(bot)
            toks.append(dict(x0=bx0, x1=bx1, y=by, num=top, den=bot))
    return toks, used


def render(idxs, atoms):
    seq = sorted(idxs, key=lambda i: atoms[i]["x0"])
    if not seq: return ""
    mx = max(atoms[i]["size"] for i in seq)
    base = collections.Counter(round(atoms[i]["size"]) for i in seq if atoms[i]["size"] >= 0.8 * mx).most_common(1)[0][0]
    ys = sorted(atoms[i]["oy"] for i in seq if abs(atoms[i]["size"] - base) < 1.5)
    base_y = ys[len(ys) // 2] if ys else atoms[seq[0]]["oy"]
    out, prev, last_x1 = [], "base", atoms[seq[0]]["x0"]
    for i in seq:
        a = atoms[i]
        lv = "base"
        if a["size"] < 0.8 * base:
            dy = a["oy"] - base_y
            lv = "sup" if dy < -0.2 * base else ("sub" if dy > 0.15 * base else "base")
        if lv != prev:
            if prev != "base": out.append("}")
            if lv == "sup": out.append("^{")
            if lv == "sub": out.append("_{")
            prev = lv
        elif out and lv == "base" and a["x0"] - last_x1 > 0.22 * base:
            out.append(" ")
        out.append(a["text"]); last_x1 = a["x1"]
    if prev != "base": out.append("}")
    return "".join(out).strip()


def equation_rows(page):
    atoms = atoms_of(page)
    fr, used = frac_tokens(atoms, hbars(page))
    acc = [i for i, a in enumerate(atoms) if a["text"] == "\x01ACC"]
    base_idx = [i for i in range(len(atoms)) if i not in used and i not in acc]
    for i in acc:  # mũi tên vectơ (MT Extra) nằm ngay trên chữ cái nó che
        a = atoms[i]
        c = [j for j in base_idx if 0 <= atoms[j]["y0"] - a["y0"] < 22
             and min(atoms[j]["x1"], a["x1"]) - max(atoms[j]["x0"], a["x0"]) > 0.3 * (a["x1"] - a["x0"])]
        if c:
            j = min(c, key=lambda j: atoms[j]["y0"] - a["y0"])
            atoms[j]["text"] = "\\vec{" + atoms[j]["text"].strip() + "}"
    szs = [a["size"] for a in atoms if a["text"] != "\x01ACC"]
    modal = collections.Counter(round(z) for z in szs).most_common(1)[0][0] if szs else 12
    rows, seen = [], set()
    for fi, f in enumerate(fr):
        sz = atoms[f["num"][0]]["size"]
        band = [j for j in base_idx if abs((atoms[j]["y0"] + atoms[j]["y1"]) / 2 - f["y"]) < 0.75 * sz and j not in used]
        toks = [("A", j, atoms[j]["x0"]) for j in band] + [("F", k, g["x0"]) for k, g in enumerate(fr)
                                                          if abs(g["y"] - f["y"]) < 0.75 * sz]
        toks.sort(key=lambda t: t[2])
        # Công thức là một dải liên tục theo x: tách ở khoảng trống lớn (rãnh giữa hai cột, số hiệu căn lề phải)
        groups, run_x1 = [[toks[0]]], (atoms[toks[0][1]]["x1"] if toks[0][0] == "A" else fr[toks[0][1]]["x1"])
        for t in toks[1:]:
            if t[2] - run_x1 > 1.3 * modal:
                groups.append([t]); run_x1 = 0
            groups[-1].append(t) if groups[-1] and groups[-1][-1] is not t else None
            run_x1 = max(run_x1, atoms[t[1]]["x1"] if t[0] == "A" else fr[t[1]]["x1"])
        grp = next((g for g in groups if ("F", fi) in [(x[0], x[1]) for x in g]), None)
        if not grp: continue
        key = tuple(sorted((t[0], t[1]) for t in grp))
        if key in seen: continue
        seen.add(key)
        label = ""
        gi = groups.index(grp)
        if gi + 1 < len(groups):
            nxt = "".join(atoms[t[1]]["text"] for t in groups[gi + 1] if t[0] == "A").strip()
            if re.fullmatch(r"\(\d+\)", nxt): label = "  " + nxt
        s_out, buf = "", []
        for kind, idx, _ in grp:
            if kind == "A":
                buf.append(idx)
            else:
                if buf: s_out += render(buf, atoms); buf = []
                g = fr[idx]
                s_out += "\\frac{" + render(g["num"], atoms) + "}{" + render(g["den"], atoms) + "}"
        if buf: s_out += render(buf, atoms)
        # cổng chất lượng: tử/mẫu có từ ≥ 4 chữ cái là văn xuôi bị gom nhầm; dấu gạch chéo Unicode (⁄) là phân số lồng trong số mũ.
        # Hai trường hợp này không dựng được bằng hình học: đẩy sang vision thay vì xuất LaTeX sai.
        bad = any(re.search(r"[^\W\d_]{4,}", render(g["num"], atoms) + render(g["den"], atoms))
                  for g in (fr[t[1]] for t in grp if t[0] == "F")) or "\u2044" in s_out
        rows.append(("⟦NEEDS_VISION⟧ " if bad else "") + s_out + label)
    return rows


# ------------------------------------------------------------- CLI
def page_text(page):
    return "\n".join(a["text"] for a in atoms_of(page) if not a["text"].startswith("\x01"))


def main():
    if len(sys.argv) < 3:
        print(__doc__); return
    cmd, pdf, rest = sys.argv[1], sys.argv[2], sys.argv[3:]
    doc = pymupdf.open(pdf)
    if cmd == "decode":
        for i, p in enumerate(doc):
            raw, dec = [], []
            for a in atoms_of(p, geometry=False):
                pass
            d = p.get_text("dict", flags=pymupdf.TEXTFLAGS_TEXT)
            for b in d["blocks"]:
                for l in b.get("lines", []):
                    for sp in l["spans"]:
                        if font_kind(sp["font"]) in ("vni", "tcvn3"):
                            raw.append(sp["text"]); dec.append(decode_span(sp["font"], sp["text"]))
            if raw:
                r, s = syl_ratio(" ".join(raw)), syl_ratio(" ".join(dec))
                print(f"trang {i + 1:2d}: âm tiết hợp lệ trước={None if r is None else round(r, 3)} sau={None if s is None else round(s, 3)}")
    elif cmd == "spaces":
        p = doc[int(rest[0]) - 1]
        d = p.get_text("rawdict", flags=pymupdf.TEXTFLAGS_TEXT)
        n = 0
        for b in d["blocks"]:
            for l in b.get("lines", []):
                chars = [c for sp in l["spans"] for c in sp["chars"]]
                if not chars: continue
                size = l["spans"][0]["size"]
                old, new = "".join(c["c"] for c in chars), chars_to_text(chars, size)
                if old != new and n < 8:
                    print("LƯU :", old); print("DỰNG:", new); n += 1
    elif cmd == "frac":
        for pn in map(int, rest):
            print(f"=== trang {pn} ===")
            for s in equation_rows(doc[pn - 1]): print("  ", s)
    elif cmd == "text":
        print(page_text(doc[int(rest[0]) - 1]))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
