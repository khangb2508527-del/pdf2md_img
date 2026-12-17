"""A1/A2: bảng Symbol/Wingdings, PUA không đoán, font toán Unicode."""
from kb.md2chunk.qa import qa_chunks
from kb.pdf2md.fontmap import FontMapper, fold_math_alnum, is_symbolic_font


def test_symbol_pua_maps_to_greek_and_operators():
    mapper = FontMapper({})
    assert mapper.map_char("SymbolMT", "\uf06c") in ("\u03bb", "\\lambda ", "\\lambda")
    assert mapper.map_char("Symbol", "\uf044") in ("\u0394", "\\Delta ")
    assert mapper.map_char("Symbol", "\uf03d") == "="
    assert mapper.map_char("Symbol", "\uf02b") == "+"


def test_symbol_math_context_returns_latex():
    mapper = FontMapper({})
    assert mapper.map_char("SymbolMT", "\uf06c", math=True).strip() == "\\lambda"


def test_unknown_symbol_glyph_is_marked_not_guessed():
    mapper = FontMapper({})
    assert mapper.map_char("SymbolMT", "\uf0ff") == "\u27e6SymbolMT:F0FF\u27e7"


def test_renamed_font_pua_is_marked_not_guessed():
    mapper = FontMapper({})
    assert mapper.map_char("CIDFont+F4", "\uf06c") == "\u27e6CIDFont+F4:F06C\u27e7"
    assert mapper.pua_unmapped


def test_wingdings_pua():
    mapper = FontMapper({})
    assert mapper.map_char("Wingdings", "\uf0e0") == "\u2192"


def test_math_font_not_symbolic_and_folds_alnum():
    mapper = FontMapper({})
    assert mapper.map_char("CambriaMath", "\U0001d45e") == "q"
    assert fold_math_alnum("\U0001d45e\U0001d452 = \U0001d436\U0001d45c") == "qe = Co"
    assert fold_math_alnum("m\u00b2") == "m\u00b2"
    assert not is_symbolic_font("CambriaMath")
    assert is_symbolic_font("MathematicalPi")


def test_qa_flags_pua_char_as_error():
    result = qa_chunks(
        [{"chunk_id": "c1", "text": "công thức \uf03d sai", "confidence": 0.9, "citation": "x"}]
    )
    assert result["pua_char"] == 1
    assert "pua_char" in result["issues"]["c1"]
