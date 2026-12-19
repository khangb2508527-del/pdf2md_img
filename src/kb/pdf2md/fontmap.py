"""Nạp bản đồ font theo sách; ký tự chưa xác nhận phải được đánh dấu, không đoán."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from ..core.paths import ROOT, profile_path
from ..core.schema import read_json, sha256_file
from .symbol_tables import fold_math_alnum, map_pua, pua_hex

# Font ký hiệu đã biết: ký tự ASCII trong các font này thường mã hóa toán tử/ký hiệu,
# nên phải bọc ⟦font:char⟧ khi chưa có map. Font đổi tên chung (CIDFont+F*) thì
# ký tự ASCII đọc thẳng được, không cần đoán.
# WWDOC14 và các font nhãn hình (MetaOT, BundesbahnPi) chứa chữ/số đọc thẳng được;
# WWDOC01/02/03/07/08/11, Grk, MathematicalPi… là font ký hiệu thật.
SYMBOLIC_FONT = re.compile(
    r"(WWDOC(?!14)|Grk|EuropeanPi|MathematicalPi|Wingdings|Symbol|"
    r"CMSY|CMMI|CMEX|MSAM|MSBM|Euclid|MathPack|MathPlus|MTExtra)",
    re.IGNORECASE,
)

# Font toán Unicode thật: ký tự đọc thẳng được (không bọc glyph) nhưng vẫn là font toán.
UNICODE_MATH_FONT = re.compile(
    r"(CambriaMath|STIX|LatinModernMath|LMMath|XITSMath|AsanaMath|NotoSansMath|TeXGyre\w*Math)",
    re.IGNORECASE,
)


def is_symbolic_font(name: str) -> bool:
    return bool(SYMBOLIC_FONT.search(name or ""))


def is_unicode_math_font(name: str) -> bool:
    return bool(UNICODE_MATH_FONT.search(name or ""))

# Font nhãn hình / chữ thường bị đổi tên: text layer đã là ký tự thật, không bọc.
PLAIN_FONT = re.compile(r"(WWDOC14|MetaOT|BundesbahnPi)", re.IGNORECASE)


def is_control_char(ch: str) -> bool:
    """C0/DEL không phải TAB/LF/CR: không bao giờ là chữ nhìn thấy được trong text layer.

    Lưu ý ``str.isspace()``/``str.strip()`` coi ``\\x1c``–``\\x1f`` là khoảng trắng, nên
    không được dùng chúng để quyết định ký tự "rỗng" (font ký hiệu dùng các mã này
    cho ``=``, ``−``...).
    """
    code = ord(ch)
    return (code < 32 and ch not in "\t\n\r") or code == 0x7F


def _ordinary_char(ch: str) -> bool:
    return ord(ch) < 128 and (ch.isalnum() or ch in " .,;:!?()[]{}/%+-=<>*'\"")

DEFAULT_FONTMAP: dict[str, dict[str, str]] = {
    "WWDOC01": {"5": "=", "3": "\\times ", "2": "-", "r": "\\rho "},
    "WWDOC03": {"<": "\\approx "},
}


def _candidate_paths(book_id: str) -> list[Path]:
    return [
        ROOT / "configs" / "fontmaps" / f"{book_id}.yaml",
        ROOT / "fontmaps" / f"{book_id}.yaml",
    ]


def _active_profile_source(book_id: str) -> tuple[str | None, str]:
    """Return verified profile SHA and a diagnostic status."""
    path = profile_path(book_id)
    if not path.is_file():
        return None, "profile_missing"
    try:
        profile = read_json(path)
        expected = str(profile.get("source_sha256") or "").strip()
        source_path = str(profile.get("source_path") or "").strip()
        if not expected or not source_path or not Path(source_path).is_file():
            return None, "profile_source_missing"
        actual = sha256_file(source_path)
        if actual != expected:
            return None, "profile_source_changed"
        return actual, "verified"
    except (OSError, ValueError, TypeError):
        return None, "profile_invalid"


def load_fontmap(book_id: str | None, *, fallback_default: bool = True) -> tuple[dict[str, dict[str, str]], dict[str, Any]]:
    """Load a book map only when its calibration is bound to the active source.

    Legacy maps remain readable only when no profile exists (for offline unit
    fixtures/tools). Once a book profile exists, an unbound or mismatched map
    is ignored; the small built-in confirmed subset may still be used.
    """
    meta: dict[str, Any] = {"book_id": book_id, "source": "none", "confidence": "none"}
    mapping: dict[str, dict[str, str]] = {}
    if book_id:
        active_sha, profile_status = _active_profile_source(book_id)
        for path in _candidate_paths(book_id):
            if not path.is_file():
                continue
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            configured_sha = str(data.get("source_sha256") or "").strip()
            status = "unverified_no_profile"
            accepted = True
            if profile_status == "verified":
                if not configured_sha:
                    status, accepted = "legacy_unbound", False
                elif configured_sha != active_sha:
                    status, accepted = "stale_source", False
                else:
                    status = "source_verified"
            elif profile_status != "profile_missing":
                status, accepted = profile_status, False

            meta = {
                "book_id": book_id,
                "source": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),
                "confidence": str(data.get("confidence") or "unknown") if accepted else "untrusted",
                "source_sha256": configured_sha or None,
                "active_source_sha256": active_sha,
                "source_binding": status,
            }
            if accepted:
                raw = data.get("map") or {}
                mapping = {
                    str(font): {str(ch): str(rep) for ch, rep in (chars or {}).items()}
                    for font, chars in raw.items()
                }
            break
    if not mapping and fallback_default:
        mapping = {font: dict(chars) for font, chars in DEFAULT_FONTMAP.items()}
        meta = {
            **meta,
            "source": meta["source"] if meta["source"] != "none" else "builtin-default",
            "confidence": "confirmed-subset" if meta.get("source_binding") not in ("stale_source", "legacy_unbound") else "untrusted-book-map",
            "fallback": "builtin-default",
        }
    return mapping, meta


class FontMapper:
    """Ánh xạ ký tự theo font và ghi lại các cặp chưa map để audit."""

    def __init__(self, mapping: dict[str, dict[str, str]], *, body_is: Any = None):
        self.mapping = mapping
        self.body_is = body_is
        self.unmapped: dict[tuple[str, str], int] = {}
        self.mapped_counts: dict[tuple[str, str], int] = {}
        self.pua_unmapped: dict[tuple[str, str], int] = {}
        self.control_dropped: dict[tuple[str, str], int] = {}

    def _unmapped(self, name: str, ch: str, *, pua: bool = False) -> str:
        self.unmapped[(name, ch)] = self.unmapped.get((name, ch), 0) + 1
        if is_control_char(ch):
            # Không để ký tự điều khiển thô nằm trong Markdown: ghi mã U+XXXX nhìn thấy được.
            return f"\u27e6{name}:U+{ord(ch):04X}\u27e7"
        if pua:
            self.pua_unmapped[(name, ch)] = self.pua_unmapped.get((name, ch), 0) + 1
            label = pua_hex(ch) if 0xF000 <= ord(ch) <= 0xF0FF else f"{ord(ch):04X}"
            return f"\u27e6{name}:{label}\u27e7"
        return f"\u27e6{name}:{ch}\u27e7"

    def map_char(self, font: str, ch: str, *, math: bool = False) -> str:
        from .classify import strip_subset

        # Mathematical Alphanumeric Symbols (Word in nghiêng): hạ về chữ thường từng ký tự.
        folded = fold_math_alnum(ch)
        if folded != ch:
            return folded
        name = strip_subset(font)
        rep = self.mapping.get(name, {}).get(ch)
        if rep is not None:
            self.mapped_counts[(name, ch)] = self.mapped_counts.get((name, ch), 0) + 1
            return rep
        # Ký tự điều khiển: font ký hiệu / font không rõ vai trò => để lộ mã (không đoán);
        # font chữ thường => dấu hiệu vô hình (không vẽ gì), bỏ đi và đếm để audit.
        if is_control_char(ch):
            body_font = self.body_is(font) if self.body_is else True
            if SYMBOLIC_FONT.search(name) or not body_font:
                return self._unmapped(name, ch)
            self.control_dropped[(name, ch)] = self.control_dropped.get((name, ch), 0) + 1
            return ""
        # Font nhãn hình: text layer là chữ/số thật (kể cả Å, ký tự Unicode).
        if PLAIN_FONT.search(name):
            return ch
        code = ord(ch)
        is_pua = 0xF020 <= code <= 0xF0FF
        # Symbol/Wingdings: bảng tất định; ký tự không có trong bảng phải để lộ mã hex.
        if name.lower().startswith("symbol") and (is_pua or code < 128):
            value = map_pua("symbol", ch, font=name, math=math)
            if value is not None:
                self.mapped_counts[(name, ch)] = self.mapped_counts.get((name, ch), 0) + 1
                return value
            if is_pua:
                return self._unmapped(name, ch, pua=True)
        if name.lower().startswith("wingdings") and (is_pua or code < 128):
            value = map_pua("wingdings", ch, font=name, math=math)
            if value is not None:
                self.mapped_counts[(name, ch)] = self.mapped_counts.get((name, ch), 0) + 1
                return value
            if is_pua:
                return self._unmapped(name, ch, pua=True)
        # Symbol đôi khi đã trả về ký tự Unicode đúng (θ, °); không bọc lại.
        if name.startswith("Symbol") and code >= 128 and not is_pua:
            return ch
        # Font bị đổi tên (CIDFont+F*): KHÔNG đoán Symbol/Wingdings; để lộ mã hex.
        if is_pua:
            return self._unmapped(name, ch, pua=True)
        body = self.body_is(font) if self.body_is else True
        if not body and ch.strip():
            # Font đổi tên nhưng ký tự ASCII đọc thẳng được: không bọc, không đoán.
            if SYMBOLIC_FONT.search(name) or not _ordinary_char(ch):
                return self._unmapped(name, ch)
        return ch

    def summary(self) -> dict[str, Any]:
        return {
            "unmapped_pairs": len(self.unmapped),
            "unmapped_chars": sum(self.unmapped.values()),
            "pua_unmapped_pairs": len(self.pua_unmapped),
            "pua_unmapped_chars": sum(self.pua_unmapped.values()),
            "control_dropped_chars": sum(self.control_dropped.values()),
            "mapped_pairs": len(self.mapped_counts),
            "top_unmapped": [
                {"font": font, "char": ch, "count": count}
                for (font, ch), count in sorted(self.unmapped.items(), key=lambda kv: -kv[1])[:20]
            ],
        }
