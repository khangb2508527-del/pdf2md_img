"""Thứ tự dòng trong block và phân biệt văn xuôi với display math."""
from kb.pdf2md.textmath import Line, Span, _prose_word_count, _reading_order


def _line(text, x0, y0, y1, base, index=0, block=0):
    span = Span(text=text, font="F", size=10.0, origin=(x0, base), bbox=(x0, y0, x0 + 50, y1), chars=[], reordered=False)
    return Line(spans=[span], bbox=(x0, y0, x0 + 50, y1), block=block, index=index)


def test_tall_radical_line_does_not_jump_above_previous_lines():
    # Dòng có dấu căn có bbox cao (y0=134) nhưng baseline nằm sau các dòng trên (y≈189).
    lines = [
        _line("instant across", 88, 156, 167, 165, 0),
        _line("of kinetic friction", 88, 167, 178, 176, 1),
        _line("tance d and comes", 88, 178, 189, 187, 2),
        _line("tions for the speed (a) v=!2mgd", 88, 134, 220, 198, 3),
        _line("(b) v=!2mgd (c)", 88, 145, 231, 209, 4),
        _line("(e) v=!2md", 88, 156, 242, 220, 5),
    ]
    out = _reading_order(list(reversed(lines)))
    assert [l.index for l in out] == [0, 1, 2, 3, 4, 5]


def test_same_row_cells_ordered_left_to_right_even_with_taller_value():
    label = _line("Distance from the Earth", 72, 100, 111, 109, 0)
    value = _line("1.4 x 10^26", 300, 96, 111, 109.3, 1)  # mũ làm y0 nhỏ hơn
    assert [l.index for l in _reading_order([value, label])] == [0, 1]


def test_prose_word_count_ignores_variable_products_and_function_names():
    run = lambda t: [{"math": False, "text": t}]
    assert _prose_word_count(run("(b) v_i = 2 mgd (c) gd")) == 0
    assert _prose_word_count(run("sin x cos x tan x")) == 0
    assert _prose_word_count(run("where 1 N = 1 kg m/s. What are the units of")) >= 3


def test_prose_word_count_vietnamese_and_math_runs_excluded():
    assert _prose_word_count([{"math": False, "text": "chiết suất không đơn vị"}]) >= 3
    assert _prose_word_count([{"math": True, "text": "chiết suất không đơn vị"}]) == 0
