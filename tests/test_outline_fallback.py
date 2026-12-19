import pymupdf

from kb.pdf2md.outline_fallback import infer_chapter_outline
from kb.pdf2md.structure import build_book


def _pdf(pages):
    doc = pymupdf.open()
    for top, body in pages:
        page = doc.new_page()
        for offset, line in enumerate((top or "").split("\n")):
            page.insert_text((72, 40 + 40 * offset), line, fontsize=10)
        page.insert_text((72, 300), body, fontsize=11)
    return doc


def _book(chapters=3, per=3, opener=True):
    pages = []
    for n in range(1, chapters + 1):
        for k in range(per):
            if k == 0 and opener:
                pages.append((f"c h a p t e r\n{n} Title number {n}", "opening"))
            else:
                pages.append((f"{k + 4} Chapter {n} Title number {n}", "body text"))
    return _pdf(pages)


def test_infers_chapters_with_opener_pages():
    items = infer_chapter_outline(_book())
    assert [(i["page"], i["title"]) for i in items] == [
        (1, "Chapter 1: Title number 1"), (4, "Chapter 2: Title number 2"), (7, "Chapter 3: Title number 3"),
    ]
    assert all(i["level"] == 2 and i["synthetic"] for i in items)


def test_falls_back_to_first_header_page_without_opener():
    items = infer_chapter_outline(_book(opener=False))
    assert [i["page"] for i in items] == [1, 4, 7]


def test_single_chapter_or_no_headers_returns_nothing():
    assert infer_chapter_outline(_book(chapters=1)) == []
    assert infer_chapter_outline(_pdf([(None, "plain")] * 5)) == []


def test_body_text_mentioning_chapter_is_ignored():
    pages = [(None, "as we show in Chapter 2 Motion in One Dimension")] * 6
    assert infer_chapter_outline(_pdf(pages)) == []


def test_out_of_order_chapters_are_rejected():
    pages = [("1 Chapter 2 Beta title", "x")] * 2 + [("1 Chapter 1 Alpha title", "x")] * 2
    assert infer_chapter_outline(_pdf(pages)) == []


def test_build_book_uses_inferred_outline_and_flags_it():
    items = infer_chapter_outline(_book())
    profile = {"page_count": 9, "outline": {"source": "running_headers", "count": 3, "items": items}}
    book = build_book(profile, subject="physics", title="T")
    chapters = [c for p in book["parts"] for c in p["chapters"]]
    assert [c["chapter_id"] for c in chapters] == ["ch01", "ch02", "ch03"]
    assert [(c["page_start"], c["page_end"]) for c in chapters] == [(1, 3), (4, 6), (7, 9)]
    assert "outline_inferred" in book["flags"]
    assert "synthetic_chapter" not in book["flags"]


def test_trailing_page_number_stripped_only_when_it_varies():
    pages = [("c h a p t e r\n1 Alpha beta", "o")] + [(f"Chapter 1 Alpha beta {n}", "b") for n in (5, 7, 9)]
    pages += [("c h a p t e r\n2 Gamma delta", "o")] + [(f"Chapter 2 Gamma delta {n}", "b") for n in (11, 13)]
    assert [i["title"] for i in infer_chapter_outline(_pdf(pages))] == ["Chapter 1: Alpha beta", "Chapter 2: Gamma delta"]
