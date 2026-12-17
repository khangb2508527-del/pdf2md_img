"""Hồi quy đầu ra: chương tiếng Việt, vị trí mục giữa trang, bảng, danh sách."""
import pymupdf

from kb.pdf2md.structure import build_book, place_blocks


def _profile(items, pages):
    return {"page_count": pages, "outline": {"count": len(items), "items": items}}


def test_chuong_tieng_viet_o_level_1_va_muc():
    items = [
        {"level": 1, "title": "Chương 1. Động lực học", "page": 1},
        {"level": 2, "title": "1.1 Định luật Newton", "page": 1},
        {"level": 1, "title": "CHƯƠNG II: Năng lượng", "page": 2},
    ]
    book = build_book(_profile(items, 3))
    assert [c["number"] for c in book["chapters"]] == [1, 2]
    assert book["chapters"][0]["sections"][0]["section_id"] == "1.1"


def test_muc_bat_dau_giua_trang():
    items = [
        {"level": 1, "title": "Chương 1. A", "page": 1},
        {"level": 2, "title": "1.1 Mở đầu", "page": 1},
        {"level": 2, "title": "1.2 Kết quả", "page": 2},
    ]
    texts = [(1, "Chương 1. A"), (1, "1.1 Mở đầu"), (1, "x"), (2, "phần còn lại của 1.1"), (2, "1.2 Kết quả"), (2, "y")]
    blocks = [{"page": p, "block": i, "plain": t, "markdown": t} for i, (p, t) in enumerate(texts)]
    placed = place_blocks(build_book(_profile(items, 2)), blocks)
    assert [b["section_id"] for b in placed] == [None, "1.1", "1.1", "1.1", "1.2", "1.2"]


def test_bang_va_danh_sach(tmp_path):
    from kb.pdf2md.textmath import extract_document

    doc = pymupdf.open()
    page = doc.new_page()
    for r, row in enumerate([["a", "b"], ["1", "2"]]):
        for c, value in enumerate(row):
            page.draw_rect(pymupdf.Rect(72 + c * 100, 100 + r * 20, 172 + c * 100, 120 + r * 20))
            page.insert_text((78 + c * 100, 114 + r * 20), value)
    writer = pymupdf.TextWriter(page.rect)
    font = pymupdf.Font("cjk")
    writer.append((72, 220), "\u2022 one", font=font)
    writer.append((72, 234), "\u2022 two", font=font)
    writer.write_text(page)
    path = tmp_path / "t.pdf"
    doc.save(path)
    text = "\n".join(b["markdown"] for b in extract_document(str(path))["blocks"])
    assert "| a | b |" in text and "| 1 | 2 |" in text
    assert "- one" in text and "- two" in text
