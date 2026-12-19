"""Giải mã font tiếng Việt mã cũ (VNI, TCVN3) ở mức span.

Bảng VNI port từ `scripts/kb_vnmath.py`; TCVN3 chỉ có các ô đã xác nhận.
Ô TCVN3 chưa xác nhận để `⟦tcvn3:X⟧` và gắn cờ, không đoán.
"""
from __future__ import annotations

import re
import unicodedata

TCVN3_CONFIRMED = {"Ê": "ấ", "¹": "ạ", "å": "ồ", "Ï": "ẽ", "«": "ô"}


def _build_vni() -> dict[str, str]:
    t: dict[str, str] = {}
    tones = ["ø", "ù", "û", "õ", "ï"]  # huyền, sắc, hỏi, ngã, nặng
    circ = ["à", "á", "å", "ã", "ä"]  # thanh trên â/ê/ô
    breve = ["è", "é", "ú", "ü", "ë"]  # thanh trên ă

    def add(base: str, plain: str, accented: str, marks: list[str]) -> None:
        t[base] = plain
        for mark, char in zip(marks, accented):
            t[base + mark] = char

    add("a", "a", "àáảãạ", tones)
    t["aê"], t["aâ"] = "ă", "â"
    for mark, char in zip(breve, "ằắẳẵặ"):
        t["a" + mark] = char
    for mark, char in zip(circ, "ầấẩẫậ"):
        t["a" + mark] = char
    add("e", "e", "èéẻẽẹ", tones)
    t["eâ"] = "ê"
    for mark, char in zip(circ, "ềếểễệ"):
        t["e" + mark] = char
    add("o", "o", "òóỏõọ", tones)
    t["oâ"] = "ô"
    for mark, char in zip(circ, "ồốổỗộ"):
        t["o" + mark] = char
    add("ô", "ơ", "ờớởỡợ", tones)
    add("u", "u", "ùúủũụ", tones)
    add("ö", "ư", "ừứửữự", tones)
    add("y", "y", "ỳýỷỹ" + "ỵ", tones[:4] + ["î"])
    for k, v in zip("ìíæóò", "ìíỉĩị"):
        t[k] = v
    t["ñ"] = "đ"
    out = dict(t)
    for k, v in t.items():
        if k.upper() != k:
            out[k.upper()] = v.upper()
    return out


VNI = _build_vni()
_MAX_KEY = max(len(k) for k in VNI)


def vni_to_unicode(text: str) -> str:
    out: list[str] = []
    i = 0
    while i < len(text):
        for n in range(min(_MAX_KEY, len(text) - i), 0, -1):
            if text[i : i + n] in VNI:
                out.append(VNI[text[i : i + n]])
                i += n
                break
        else:
            out.append(text[i])
            i += 1
    return unicodedata.normalize("NFC", "".join(out))


def tcvn3_to_unicode(text: str) -> str:
    return "".join(
        TCVN3_CONFIRMED.get(ch, f"⟦tcvn3:{ch}⟧" if ord(ch) > 127 else ch) for ch in text
    )


def font_kind(name: str) -> str:
    base = (name or "").split("+")[-1]
    if re.match(r"^VNI", base):
        return "vni"
    if re.match(r"^(VnTime|\.Vn)", base):
        return "tcvn3"
    return ""


def legacy_evidence_count(text: str) -> int:
    """Count characters that can carry legacy Vietnamese text.

    Whitespace and ASCII page numbers commonly use a legacy font in PDF
    footers, but are not evidence that the page body needs legacy decoding.
    Keep known non-alphabetic TCVN3 code points (for example superscript ¹).
    """
    return sum(1 for char in text if char.isalpha() or char in TCVN3_CONFIRMED)


def decode_legacy(font: str, text: str) -> tuple[str, str] | None:
    """Trả (text_đã_giải, kind) hoặc None nếu không phải font legacy VN."""
    kind = font_kind(font)
    if not kind or legacy_evidence_count(text) == 0:
        return None
    if kind == "vni":
        return vni_to_unicode(text), kind
    if kind == "tcvn3":
        return tcvn3_to_unicode(text), kind
    return None
