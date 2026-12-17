"""Bảng Symbol/Wingdings và quy ước ký tự vùng riêng (PUA).

Port từ ``scripts/kb_vnmath.py``. Ký tự PUA không có trong bảng **không được
đoán**: trả ``⟦font:HEX⟧`` để người dùng hiệu chỉnh.
"""
from __future__ import annotations

import re
import unicodedata

# Adobe Symbol: mã PUA = 0xF000 + mã gốc.
_GREEK_U = dict(zip("ABCDEFGHIKLMNOPQRSTUWXYZ", "ΑΒΧΔΕΦΓΗΙΚΛΜΝΟΠΘΡΣΤΥΩΞΨΖ"))
_GREEK_L = dict(zip("abcdefghiklmnopqrstuwxyz", "αβχδεφγηικλμνοπθρστυωξψζ"))

SYMBOL: dict[int, str] = {
    0x2B: "+", 0x2D: "−", 0x3D: "=", 0x28: "(", 0x29: ")", 0x2F: "/",
    0x3C: "<", 0x3E: ">", 0xB1: "±", 0xB4: "×", 0xB8: "÷", 0xA3: "≤",
    0xB3: "≥", 0xB9: "≠", 0xBB: "≈", 0xB0: "°", 0xA5: "∞", 0xAE: "→",
    0xDE: "⇒", 0xDB: "⇔", 0xD6: "√", 0xB6: "∂", 0xD1: "∇", 0xE5: "∑",
    0xF2: "∫",
}
for ch, greek in {**_GREEK_U, **_GREEK_L}.items():
    SYMBOL[ord(ch)] = greek

WINGDINGS: dict[int, str] = {0xE0: "→", 0xA7: "▪"}

GREEK_LATEX = {
    "α": "\\alpha", "β": "\\beta", "χ": "\\chi", "δ": "\\delta", "ε": "\\epsilon",
    "φ": "\\phi", "γ": "\\gamma", "η": "\\eta", "ι": "\\iota", "κ": "\\kappa",
    "λ": "\\lambda", "μ": "\\mu", "ν": "\\nu", "ο": "o", "π": "\\pi", "θ": "\\theta",
    "ρ": "\\rho", "σ": "\\sigma", "τ": "\\tau", "υ": "\\upsilon", "ω": "\\omega",
    "ξ": "\\xi", "ψ": "\\psi", "ζ": "\\zeta",
}
GREEK_LATEX.update(
    {
        "Α": "A", "Β": "B", "Χ": "X", "Δ": "\\Delta", "Ε": "E", "Φ": "\\Phi",
        "Γ": "\\Gamma", "Η": "H", "Ι": "I", "Κ": "K", "Λ": "\\Lambda", "Μ": "M",
        "Ν": "N", "Ο": "O", "Π": "\\Pi", "Θ": "\\Theta", "Ρ": "P", "Σ": "\\Sigma",
        "Τ": "T", "Υ": "\\Upsilon", "Ω": "\\Omega", "Ξ": "\\Xi", "Ψ": "\\Psi", "Ζ": "Z",
    }
)


def map_pua(kind: str, ch: str, *, font: str = "", math: bool = False) -> str | None:
    """Ánh xạ ký tự PUA; ``None`` nghĩa là không có trong bảng (không đoán)."""
    code = ord(ch)
    base = code - 0xF000 if 0xF020 <= code <= 0xF0FF else code
    table = SYMBOL if kind == "symbol" else WINGDINGS
    value = table.get(base)
    if value is None:
        return None
    if math and value in GREEK_LATEX:
        return GREEK_LATEX[value] + " "
    return value


def pua_hex(ch: str) -> str:
    return f"F{ord(ch) - 0xF000:03X}" if 0xF000 <= ord(ch) <= 0xF0FF else f"{ord(ch):04X}"


def fold_math_alnum(text: str) -> str:
    """Chữ/số toán in nghiêng U+1D400–1D7FF -> chữ thường.

    Chỉ NFKC từng ký tự: NFKC cả chuỗi sẽ làm mất chỉ số Unicode (m² -> m2).
    """
    return "".join(
        unicodedata.normalize("NFKC", ch) if 0x1D400 <= ord(ch) <= 0x1D7FF else ch
        for ch in text
    )


def has_pua(text: str) -> bool:
    return any(0xE000 <= ord(ch) <= 0xF8FF for ch in text)
