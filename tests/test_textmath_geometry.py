"""A3/A4: sắp ký tự theo tọa độ và dựng khoảng trắng hình học."""
from kb.pdf2md.textmath import chars_to_text


def _ch(c, x0, x1, y=0.0):
    return {"c": c, "origin": (x0, y), "bbox": (x0, y, x1, y + 10.0)}


def test_reorders_chars_by_x():
    chars = [_ch("4", 315.5, 321.0), _ch(",", 311.4, 314.0), _ch("0", 303.1, 310.0)]
    text, reordered = chars_to_text(chars, 10.0, gap_ratio=0.18)
    assert text == "0,4"
    assert reordered is True


def test_correct_order_unchanged():
    chars = [_ch("0", 10.0, 16.0), _ch(",", 16.0, 18.0), _ch("4", 18.0, 24.0)]
    text, reordered = chars_to_text(chars, 10.0, gap_ratio=0.18)
    assert text == "0,4"
    assert reordered is False


def test_gap_ratio_inserts_space():
    chars = [_ch("a", 0.0, 5.0), _ch("b", 10.0, 15.0)]
    text, _ = chars_to_text(chars, 10.0, gap_ratio=0.18)
    assert text == "a b"


def test_small_gap_no_space():
    chars = [_ch("a", 0.0, 5.0), _ch("b", 5.5, 10.5)]
    text, _ = chars_to_text(chars, 10.0, gap_ratio=0.18)
    assert text == "ab"


def test_space_not_doubled():
    chars = [_ch("a", 0.0, 5.0), _ch(" ", 6.0, 8.0), _ch("b", 10.0, 15.0)]
    text, _ = chars_to_text(chars, 10.0, gap_ratio=0.18)
    assert text == "a b"
