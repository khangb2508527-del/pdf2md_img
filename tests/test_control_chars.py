"""Ký tự điều khiển C0 không được lọt im lặng vào Markdown (bug \\x1c-\\x1f isspace)."""
from pathlib import Path

import yaml

from kb.md2chunk.qa import qa_chunks
from kb.pdf2md.fontmap import FontMapper, is_control_char, load_fontmap

SYM = "MathematicalPi-One"


def test_is_control_char_covers_isspace_trap():
    # str.isspace() coi 0x1c-0x1f là khoảng trắng; vẫn phải là ký tự điều khiển.
    for code in (0x00, 0x07, 0x0B, 0x0C, 0x18, 0x1C, 0x1D, 0x1E, 0x1F, 0x7F):
        assert is_control_char(chr(code)), hex(code)
    for ch in ("\t", "\n", "\r", " ", "=", "a", "\u00a0", "\u2002"):
        assert not is_control_char(ch), repr(ch)


def test_symbol_font_control_chars_are_marked_not_passed_through():
    mapper = FontMapper({}, body_is=lambda font: False)
    for code in (0x1C, 0x1D, 0x1E, 0x1F, 0x18, 0x07):
        out = mapper.map_char(SYM, chr(code))
        assert out == f"\u27e6{SYM}:U+{code:04X}\u27e7"
        assert not any(is_control_char(c) for c in out)
    assert mapper.summary()["unmapped_pairs"] == 6


def test_symbol_font_marked_even_when_font_counts_as_body():
    mapper = FontMapper({}, body_is=lambda font: True)
    assert mapper.map_char(SYM, "\x1f") == f"\u27e6{SYM}:U+001F\u27e7"


def test_body_font_invisible_marker_is_dropped_and_counted():
    mapper = FontMapper({}, body_is=lambda font: True)
    assert mapper.map_char("NewBaskervilleStd-Roman", "\x07") == ""
    assert mapper.summary()["control_dropped_chars"] == 1
    assert not mapper.unmapped


def test_unknown_role_font_control_char_is_marked_not_guessed():
    mapper = FontMapper({}, body_is=lambda font: False)
    assert mapper.map_char("CIDFont+F4", "\x07") == "\u27e6CIDFont+F4:U+0007\u27e7"


def test_tab_newline_carriage_return_untouched():
    mapper = FontMapper({}, body_is=lambda font: True)
    for ch in ("\t", "\n", "\r"):
        assert mapper.map_char("NewBaskervilleStd-Roman", ch) == ch


def test_confirmed_fontmap_entry_wins_over_control_handling():
    mapper = FontMapper({SYM: {"\x1d": "="}}, body_is=lambda font: False)
    assert mapper.map_char(SYM, "\x1d") == "="
    assert not mapper.unmapped


def test_serway_fontmap_confirmed_equals_and_minus():
    mapping, meta = load_fontmap("serway-9", fallback_default=False)
    assert meta["source"].endswith("serway-9.yaml")
    assert mapping[SYM]["\x1d"] == "="
    assert mapping[SYM]["\x1f"] == "-"
    mapper = FontMapper(mapping, body_is=lambda font: False)
    assert mapper.map_char(f"ABCDEF+{SYM}".split("+", 1)[1], "\x1f") == "-"
    # mã chưa xác nhận trong cùng font vẫn bị để lộ
    assert mapper.map_char(SYM, "\x1e") == f"\u27e6{SYM}:U+001E\u27e7"


def test_fontmap_yaml_keys_with_control_chars_roundtrip():
    path = Path(__file__).resolve().parents[1] / "configs" / "fontmaps" / "serway-9.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    keys = set(data["map"][SYM])
    assert {"\x19", "\x1a", "\x1b", "\x1d", "\x1f"} <= keys


def test_qa_flags_control_char_chunk():
    result = qa_chunks(
        [
            {"chunk_id": "c1", "text": "t D \x1d 5.00 s", "confidence": 0.9, "citation": "x"},
            {"chunk_id": "c2", "text": "t = 5.00 s\tđúng", "confidence": 0.9, "citation": "x"},
        ]
    )
    assert result["control_char"] == 1
    assert "control_char" in result["issues"]["c1"]
    assert "c2" not in result["issues"]


def test_table_with_control_char_is_left_to_line_rendering():
    import pymupdf

    from kb.pdf2md.fontmap import FontMapper
    from kb.pdf2md.textmath import _page_lines, _tables

    doc = pymupdf.open()
    page = doc.new_page()
    for x in (72, 172, 272):
        page.draw_line((x, 100), (x, 160))
    for y in (100, 130, 160):
        page.draw_line((72, y), (272, y))
    for (x, y), text in {(80, 120): "alpha", (180, 120): "\x07beta", (80, 150): "gamma", (180, 150): "delta"}.items():
        page.insert_text((x, y), text, fontsize=10)
    lines = _page_lines(page, gap_ratio=0.5)
    assert any(is_control_char(c) for ln in lines for s in ln.spans for c in s.text)
    assert _tables(page, lines, FontMapper({}, body_is=lambda f: True)) == []
