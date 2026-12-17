"""A8: verify_latex loại tên lệnh LaTeX, so multiset, chuẩn hóa dấu thập phân."""
from kb.pdf2md.vision import verify_latex


def test_command_letters_do_not_hide_missing_variable():
    assert "variable_mismatch" in verify_latex("v t", r"\vec{x} t")


def test_decimal_comma_equivalent():
    assert verify_latex("0,4", r"\frac{1}{0.4}") == []


def test_digit_mismatch_with_few_numbers():
    assert "digit_mismatch" in verify_latex("15 - 25 = 10", r"\frac{1-2}{10}")


def test_fraction_keeps_variables():
    assert "variable_mismatch" not in verify_latex("F = m a", r"\frac{F}{m} a")


def test_multiset_repetition_is_checked():
    # local có hai biến x, cloud chỉ một -> thiếu 1 (local <= 3 biến nên phải cờ).
    assert "variable_mismatch" in verify_latex("x x", r"x")
