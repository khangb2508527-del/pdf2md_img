from __future__ import annotations

from kb.pdf2md.classify import FontRoles
from kb.pdf2md.fontmap import FontMapper, load_fontmap
from kb.pdf2md.textmath import Line, Span, _level, render_line

ROLES = FontRoles(
    mode="name",
    name_share=0.99,
    char_counts={"NewBaskerville-Roman": 100, "WWDOC01": 20, "WWDOC03": 5},
    roles=None,
)


def make_line(spans: list[tuple[str, str, float, tuple[float, float]]], bbox=(0, 0, 500, 20)) -> Line:
    return Line(
        spans=[
            Span(text=text, font=font, size=size, origin=origin, bbox=(origin[0], origin[1] - size, origin[0] + 6 * len(text), origin[1]))
            for text, font, size, origin in spans
        ],
        bbox=bbox,
        block=0,
        index=0,
    )


def serway_mapper() -> FontMapper:
    mapping, _ = load_fontmap("serway-9")
    return FontMapper(mapping, body_is=ROLES.is_body)


def test_level_detects_sup_and_sub():
    base = Span("P", "NewBaskerville-Roman", 9.5, (0, 100), (0, 90, 6, 100))
    sub = Span("bot", "NewBaskerville-Roman", 6.4, (7, 102), (7, 96, 20, 102))
    sup = Span("2", "NewBaskerville-Roman", 6.4, (7, 97), (7, 91, 12, 97))
    assert _level(base, 9.5, 100) == "base"
    assert _level(sub, 9.5, 100) == "sub"
    assert _level(sup, 9.5, 100) == "sup"


def test_pressure_formula_page_458():
    line = make_line(
        [
            ("P", "NewBaskervilleStd-Italic", 9.5, (262.51, 179.55)),
            ("bot", "NewBaskervilleStd-Roman", 6.4, (268.57, 181.93)),
            (" ", "NewBaskervilleStd-Roman", 9.5, (277.96, 179.55)),
            ("2", "WWDOC01", 9.5, (280.43, 179.55)),
            (" ", "NewBaskervilleStd-Roman", 9.5, (288.35, 179.55)),
            ("P", "NewBaskervilleStd-Italic", 9.5, (290.82, 179.55)),
            ("0", "NewBaskervilleStd-Roman", 6.4, (296.6, 181.93)),
            (" ", "NewBaskervilleStd-Roman", 9.5, (299.91, 179.55)),
            ("5", "WWDOC01", 9.5, (302.38, 179.55)),
            (" ", "NewBaskervilleStd-Roman", 9.5, (310.3, 179.55)),
            ("r", "WWDOC01", 9.5, (312.77, 179.55)),
            ("gh", "NewBaskervilleStd-Italic", 9.5, (317.61, 179.55)),
        ],
        bbox=(262.5, 170.9, 330.0, 183.0),
    )
    data = render_line(line, ROLES, serway_mapper())
    assert data["is_math"]
    assert data["display"]
    assert data["markdown"] == "$$P_{bot} - P_{0} = \\rho gh$$"


def test_area_has_power_of_ten():
    line = make_line(
        [
            ("1 ", "NewBaskervilleStd-Roman", 9.5, (42.0, 161.48)),
            ("cm", "NewBaskervilleStd-Roman", 9.5, (60.0, 161.48)),
            ("2", "NewBaskervilleStd-Roman", 6.4, (72.0, 158.34)),
            (" ", "NewBaskervilleStd-Roman", 9.5, (75.0, 161.48)),
            ("5", "WWDOC01", 9.5, (80.0, 161.48)),
            (" 1 ", "NewBaskervilleStd-Roman", 9.5, (88.0, 161.48)),
            ("3", "WWDOC01", 9.5, (100.0, 161.48)),
            (" 10", "NewBaskervilleStd-Roman", 9.5, (108.0, 161.48)),
            ("2", "WWDOC01", 6.4, (130.0, 158.34)),
            ("4", "NewBaskervilleStd-Roman", 6.4, (134.0, 158.34)),
        ]
    )
    data = render_line(line, ROLES, serway_mapper())
    assert "10^{-4}" in data["markdown"]
    assert "cm^{2}" in data["markdown"]


def test_unmapped_symbol_char_is_marked_not_guessed():
    mapper = serway_mapper()
    line = make_line([("Z", "WWDOC01", 9.5, (100.0, 200.0))])
    data = render_line(line, ROLES, mapper)
    assert "⟦WWDOC01:Z⟧" in data["markdown"]
    summary = mapper.summary()
    assert summary["unmapped_pairs"] == 1
    assert summary["top_unmapped"][0]["font"] == "WWDOC01"


def test_loaded_fontmap_has_confirmed_ops():
    mapping, meta = load_fontmap("serway-9")
    assert mapping["WWDOC01"]["5"] == "="
    assert mapping["WWDOC01"]["r"] == "\\rho "
    assert meta["confidence"] == "confirmed"


def test_fontmap_greek_and_units_confirmed_from_context():
    mapping, _ = load_fontmap("serway-9")
    assert mapping["WWDOC01"]["u"] == "\\theta "
    assert mapping["WWDOC01"]["V"] == "\\Omega "
    assert mapping["WWDOC01"]["8"] == "°"
    assert mapping["Grk"]["u"] == "\\theta "
    assert mapping["WWDOC02"][","] == "\\ell "
    assert mapping["WWDOC07"]["3"] == "\\int "
    assert mapping["MathematicalPi-One"]["5"] == "="
    assert mapping["WWDOC01"]["C"] == "\\Psi "
    assert mapping["WWDOC13"]["c"] == "\\Sigma "
    assert mapping["Wingdings3"]["W"] == "◀"
    assert mapping["WWDOC08"]["0"] == "\\partial "
    assert mapping["WWDOC01"]["b"] == "\\beta "
    assert mapping["WWDOC01"]["#"] == "≤"
    assert mapping["WWDOC03"]["e"] == "\\int "
    assert mapping["Grk"]["v"] == "\\omega "


def test_figure_label_fonts_kept_plain():
    roles = FontRoles(mode="share", name_share=0.1, char_counts={"WWDOC14": 10}, roles={"WWDOC14": False})
    mapper = FontMapper(load_fontmap("serway-9")[0], body_is=roles.is_body)
    for font, text in (("WWDOC14", "24"), ("MetaOT-Medium", "a"), ("BundesbahnPi-Three", "A")):
        line = make_line([(text, font, 8.0, (100.0, 200.0))])
        data = render_line(line, roles, mapper)
        assert "⟦" not in data["markdown"]
        assert text in data["markdown"]
    assert mapper.summary()["unmapped_pairs"] == 0


def test_legacy_vni_decode_and_flag():
    from kb.pdf2md.legacy_vn import decode_legacy, tcvn3_to_unicode, vni_to_unicode

    assert vni_to_unicode("aø") == "à"
    assert vni_to_unicode("ñ") == "đ"
    assert tcvn3_to_unicode("«") == "ô"
    assert "⟦tcvn3:" in tcvn3_to_unicode("É")
    assert decode_legacy("VNI-Times", "aø") == ("à", "vni")
    assert decode_legacy("Times New Roman", "abc") is None


def test_renamed_unicode_font_kept_as_text_not_marked():
    roles = FontRoles(mode="share", name_share=0.1, char_counts={"CIDFont+F2": 10}, roles={"CIDFont+F2": False})
    mapper = FontMapper({}, body_is=roles.is_body)
    line = make_line([("TÓM TẮT BÀI GIẢNG", "CIDFont+F2", 14.0, (40.0, 100.0))])
    data = render_line(line, roles, mapper)
    assert data["markdown"] == "TÓM TẮT BÀI GIẢNG"
    assert not data["is_math"]
    assert mapper.summary()["unmapped_pairs"] == 0


def test_generic_renamed_font_ascii_not_marked():
    roles = FontRoles(mode="share", name_share=0.1, char_counts={"CIDFont+F8": 10}, roles={"CIDFont+F8": False})
    mapper = FontMapper({}, body_is=roles.is_body)
    line = make_line([("12.4 s", "CIDFont+F8", 9.5, (40.0, 100.0))])
    data = render_line(line, roles, mapper)
    assert data["markdown"] == "12.4 s"
    assert mapper.summary()["unmapped_pairs"] == 0


def test_short_symbol_label_still_marked():
    roles = FontRoles(mode="share", name_share=0.1, char_counts={"WWDOC01": 10}, roles={"WWDOC01": False})
    mapper = FontMapper({}, body_is=roles.is_body)
    line = make_line([("A", "WWDOC01", 10.0, (100.0, 200.0))])
    data = render_line(line, roles, mapper)
    assert "⟦WWDOC01:A⟧" in data["markdown"]
