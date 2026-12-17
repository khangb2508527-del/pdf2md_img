#!/usr/bin/env python3
"""Tái hiện 11 phát hiện của AGENT_GUIDE_kb_fixes.md (không gọi mạng).

Chạy: python tools/repro_findings.py --json [> data/bench/before_repro.json]
Mỗi mục PASS nghĩa là lỗi đã được sửa; snapshot gốc cho 11/11 FAIL.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def check_a1() -> tuple[bool, str]:
    from kb.pdf2md.fontmap import FontMapper

    mapper = FontMapper({})
    lam = mapper.map_char("SymbolMT", "\uf06c")
    delta = mapper.map_char("Symbol", "\uf044")
    eq = mapper.map_char("Symbol", "\uf03d")
    cid = mapper.map_char("CIDFont+F4", "\uf06c")
    ok = lam in ("\u03bb", "\\lambda ", "\\lambda") and delta in ("\u0394", "\\Delta ") and eq == "="
    ok = ok and cid == "\u27e6CIDFont+F4:F06C\u27e7"
    return ok, f"SymbolMT f06c={lam!r}, f044={delta!r}, f03d={eq!r}, CIDFont+F4={cid!r}"


def check_a2() -> tuple[bool, str]:
    from kb.pdf2md.fontmap import FontMapper, fold_math_alnum, is_symbolic_font

    mapper = FontMapper({})
    q = mapper.map_char("CambriaMath", "\U0001d45e")
    folded = fold_math_alnum("\U0001d45e\U0001d452 = \U0001d436\U0001d45c")
    ok = q == "q" and folded == "qe = Co" and "m\u00b2" == fold_math_alnum("m\u00b2")
    ok = ok and not is_symbolic_font("CambriaMath")
    return ok, f"map={q!r}, fold={folded!r}, symbolic(CambriaMath)={is_symbolic_font('CambriaMath')}"


def check_a3() -> tuple[bool, str]:
    from kb.pdf2md.textmath import chars_to_text

    chars = [
        {"c": "4", "origin": (315.5, 0.0), "bbox": (315.5, 0.0, 321.0, 10.0)},
        {"c": ",", "origin": (311.4, 0.0), "bbox": (311.4, 0.0, 314.0, 10.0)},
        {"c": "0", "origin": (303.1, 0.0), "bbox": (303.1, 0.0, 310.0, 10.0)},
    ]
    text, reordered = chars_to_text(chars, 10.0, gap_ratio=0.18)
    return (text == "0,4" and reordered), f"text={text!r}, reordered={reordered}"


def check_a4() -> tuple[bool, str]:
    from kb.pdf2md.textmath import chars_to_text

    def ch(c, x0, x1):
        return {"c": c, "origin": (x0, 0.0), "bbox": (x0, 0.0, x1, 10.0)}

    spaced, _ = chars_to_text([ch("a", 0, 5), ch("b", 10, 15)], 10.0, gap_ratio=0.18)
    tight, _ = chars_to_text([ch("a", 0, 5), ch("b", 5.5, 10.5)], 10.0, gap_ratio=0.18)
    return (spaced == "a b" and tight == "ab"), f"spaced={spaced!r}, tight={tight!r}"


def check_a5() -> tuple[bool, str]:
    import tempfile

    from kb.pdf2md.vision import _load_done

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "vision.v1.jsonl"
        path.write_text(
            "\n".join(
                [
                    json.dumps({"eq_id": "a", "status": "ok"}),
                    json.dumps({"eq_id": "b", "status": "error", "attempts": 1}),
                    json.dumps({"eq_id": "c", "status": "empty", "attempts": 1}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        done = _load_done(path)
    ok = set(done) == {"a"} and int(done["a"].get("attempts", 1)) >= 1
    return ok, f"done_keys={sorted(done)}"


def check_a6() -> tuple[bool, str]:
    import pymupdf

    from kb.pdf2md.equations import _fractions
    from kb.pdf2md.textmath import _page_lines

    doc = pymupdf.open()
    page = doc.new_page(width=300, height=200)
    page.insert_text((80, 80), "1", fontsize=12)
    page.insert_text((80, 110), "2", fontsize=12)
    page.draw_rect(pymupdf.Rect(70, 90, 110, 90.7), color=None, fill=(0, 0, 0))
    rects = [(pymupdf.Rect(line.bbox), line) for line in _page_lines(page)]
    found = _fractions(page, rects)
    doc.close()
    return (len(found) >= 1), f"fractions={len(found)}"


def check_a7() -> tuple[bool, str]:
    text = (ROOT / "src/kb/providers/or_client.py").read_text(encoding="utf-8")
    fixture = ROOT / "tests/fixtures/openrouter_429_daily.json"
    ok = "free-models-per-day" in text and fixture.exists() and "trust_rate_headers" in text
    return ok, f"daily_detect={'free-models-per-day' in text}, fixture={fixture.exists()}, trust_flag={'trust_rate_headers' in text}"


def check_a8() -> tuple[bool, str]:
    from kb.pdf2md.vision import verify_latex

    a = verify_latex("v t", r"\vec{x} t")
    b = verify_latex("0,4", r"\frac{1}{0.4}")
    c = verify_latex("15 - 25 = 10", r"\frac{1-2}{10}")
    d = verify_latex("F = m a", r"\frac{F}{m} a")
    ok = "variable_mismatch" in a and not b and "digit_mismatch" in c and "variable_mismatch" not in d
    return ok, f"a={a}, b={b}, c={c}, d={d}"


def check_b2() -> tuple[bool, str]:
    from kb.md2chunk.chunker import _split_long

    table = "| 1. 5 | x |\n| 2. 6 | y |"
    parts = _split_long(table, max_tokens=1)
    ok = len(parts) == 1 or not any(p.strip().endswith("1.") or p.strip().startswith("5") for p in parts)
    formula = "$$a. b = c$$\n\nvăn bản. tiếp"
    parts2 = _split_long(formula, max_tokens=1)
    ok = ok and all(p.count("$$") % 2 == 0 for p in parts2)
    return ok, f"table_parts={parts!r}, math_parts={parts2!r}"


def check_b4() -> tuple[bool, str]:
    core = SRC / "kb/core/sqlite.py"
    hits = 0
    for path in SRC.rglob("*.py"):
        text = path.read_text(encoding="utf-8", errors="ignore")
        hits += len(re.findall(r"sqlite3\.connect\(", text))
    ok = core.exists() and hits == 0
    return ok, f"core/sqlite.py={core.exists()}, raw_connect={hits}"


def check_b6() -> tuple[bool, str]:
    providers = (ROOT / "configs/providers.yaml").read_text(encoding="utf-8")
    client = (SRC / "kb/providers/or_client.py").read_text(encoding="utf-8")
    scan = (ROOT / "tests/test_secret_scan.py").exists()
    ok = "legacy_key_file" not in providers and "legacy_key_file" not in client and scan
    return ok, f"config_legacy={'legacy_key_file' in providers}, code_legacy={'legacy_key_file' in client}, secret_test={scan}"


CHECKS = [
    ("A1", check_a1),
    ("A2", check_a2),
    ("A3", check_a3),
    ("A4", check_a4),
    ("A5", check_a5),
    ("A6", check_a6),
    ("A7", check_a7),
    ("A8", check_a8),
    ("B2", check_b2),
    ("B4", check_b4),
    ("B6", check_b6),
]


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    rows = []
    for name, fn in CHECKS:
        if args.only and name not in args.only.split(","):
            continue
        try:
            ok, detail = fn()
        except Exception as exc:  # noqa: BLE001
            ok, detail = False, f"{type(exc).__name__}: {exc}"
        rows.append({"id": name, "status": "PASS" if ok else "FAIL", "detail": detail})
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        for row in rows:
            print(f"{row['id']:3s} {row['status']:4s} {row['detail']}")
    failed = sum(1 for r in rows if r["status"] == "FAIL")
    if not args.json:
        print(f"\n{len(rows) - failed}/{len(rows)} PASS")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
