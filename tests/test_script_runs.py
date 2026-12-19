from kb.pdf2md.textmath import _merge_segments, _runs


def _seg(text, level="base", math=False):
    return {"text": text, "level": level, "math": math, "math_chars": 1 if math else 0}


def _render(segs):
    return "".join(r["text"] for r in _runs(_merge_segments(segs)))


def test_greek_base_gets_subscript_without_duplicate_letter():
    assert _render([_seg("c² ≈ 511 keV · λ"), _seg("C", "sub", True), _seg(" =")]) == "c² ≈ 511 keV · λ_{C} ="


def test_ascii_base_still_works():
    assert _render([_seg("m"), _seg("e", "sub", True), _seg("c")]) == "m_{e}c"


def test_subscript_with_no_base_is_not_duplicated():
    assert _render([_seg("1", "sub", True)]) == "_{1}"
