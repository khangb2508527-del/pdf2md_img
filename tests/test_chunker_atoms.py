"""B2: _split_long bảo vệ bảng/công thức và không mất nội dung."""
import random
import re

from kb.md2chunk.chunker import _split_long, estimate_tokens


def _norm(text: str) -> str:
    return re.sub(r"\s+", "", text)


def test_table_and_formula_are_not_cut():
    table = "| 1. 5 | x |\n| 2. 6 | y |"
    assert _split_long(table, max_tokens=1) == [table]
    text = "$$a. b = c$$\n\nvăn bản. tiếp"
    parts = _split_long(text, max_tokens=1)
    assert all(p.count("$$") % 2 == 0 for p in parts)
    assert _norm("".join(parts)) == _norm(text)


def test_abbreviation_not_split():
    text = "Xem Fig. 2.1 và tr. 5 để biết thêm. Đây là câu sau."
    parts = _split_long(text, max_tokens=1)
    assert any("Fig. 2.1" in p for p in parts)
    assert _norm("".join(parts)) == _norm(text)


def test_random_text_roundtrip_property():
    rng = random.Random(7)
    words = ["alpha", "beta", "gamma", "delta", "nhỏ", "lớn", "$$x = y$$", "| a | b |"]
    for _ in range(30):
        text = " ".join(rng.choice(words) for _ in range(80))
        parts = _split_long(text, max_tokens=20)
        assert _norm("".join(parts)) == _norm(text)
        assert all(p.count("$$") % 2 == 0 for p in parts)
        assert all(estimate_tokens(p) > 0 for p in parts)
