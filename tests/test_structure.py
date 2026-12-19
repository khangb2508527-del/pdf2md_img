from __future__ import annotations

from kb.core.schema import validate
from kb.pdf2md.pages import build_pages, normalize_class
from kb.pdf2md.structure import build_book

OUTLINE = [
    {"level": 1, "title": "Cover", "page": 1},
    {"level": 1, "title": "Contents", "page": 2},
    {"level": 1, "title": "Part 1: Mechanics", "page": 3},
    {"level": 2, "title": "Introduction", "page": 3},
    {"level": 2, "title": "Ch 1: Physics and Measurement", "page": 4},
    {"level": 3, "title": "1.1 Standards", "page": 5},
    {"level": 3, "title": "1.2 Models", "page": 7},
    {"level": 2, "title": "Ch 2: Motion", "page": 9},
    {"level": 3, "title": "2.1 Position", "page": 10},
    {"level": 1, "title": "Appendix A: Tables", "page": 15},
    {"level": 1, "title": "Index", "page": 18},
]


def profile_with(outline=OUTLINE, pages=20):
    rows = []
    for page in range(1, pages + 1):
        rows.append(
            {
                "page": page,
                "class": "BLANK" if page == 20 else "TEXT",
                "chars": 0 if page == 20 else 100,
                "sym": 0,
                "legacy": 0,
                "imgs": 0,
                "big": 0,
                "tiny": 0,
                "draw": 0,
                "caps": 0,
            }
        )
    return {
        "book_id": "test-book",
        "source_id": "test",
        "page_count": pages,
        "sampled_pages": pages,
        "outline": {"count": len(outline), "levels": {}, "items": outline},
        "fonts": {"unique": 1},
        "pages": rows,
    }


def test_chapters_sections_and_ranges():
    book = build_book(profile_with(), subject="physics", title="T", lang="en")
    assert book["stats"] == {
        "parts": 1,
        "chapters": 2,
        "sections": 3,
        "mapped_pages": 20,
        "orphan_pages": 0,
        "front_matter_pages": 2,
        "back_matter_pages": 6,
        "section_ambiguous_pages": 0,
    }
    ch1, ch2 = book["chapters"]
    assert (ch1["chapter_id"], ch1["number"], ch1["page_start"], ch1["page_end"]) == ("part-1-ch01", 1, 4, 8)
    assert [s["section_id"] for s in ch1["sections"]] == ["part-1-ch01-sec01", "part-1-ch01-sec02"]
    assert [s["number"] for s in ch1["sections"]] == ["1.1", "1.2"]
    assert ch2["page_start"] == 9
    assert book["status"] == "built"
    assert book["flags"] == []
    validate(book, "book.v1.json")


def test_page_map_has_no_orphans_or_duplicates():
    book = build_book(profile_with())
    pages = [item["page"] for item in book["page_map"]]
    assert pages == list(range(1, 21))
    assert all(not item.get("orphan") for item in book["page_map"])
    assert book["page_map"][4]["section_id"] == "part-1-ch01-sec01"
    assert book["page_map"][4]["section_anchor_required"] is True
    assert book["page_map"][4]["section_start_ids"] == ["part-1-ch01-sec01"]
    assert book["page_map"][19]["kind"] == "back_matter"


def test_missing_outline_is_flagged():
    book = build_book(profile_with(outline=[], pages=3))
    assert "no_outline" in book["flags"]
    assert "no_chapters" in book["flags"]
    assert book["status"] == "flagged"


def test_pages_keeps_blank_inside_index():
    profile = profile_with()
    book = build_book(profile)
    rows = build_pages(profile, book)
    assert len(rows) == 20
    assert rows[18]["class"] == "INDEX"
    assert rows[19]["class"] == "BLANK"
    assert normalize_class("MATH+FIGURE") == "TEXT_MATH"
    assert normalize_class("TEXT", book=book, page=19) == "INDEX"
    assert normalize_class("BLANK", book=book, page=20) == "BLANK"
    validate(rows[0], "page.v1.json")
    validate(rows[19], "page.v1.json")



def test_chapter_and_section_ids_are_unique_across_parts():
    outline = [
        {"level": 1, "title": "Part 1: Mechanics", "page": 1},
        {"level": 2, "title": "Ch 1: Motion", "page": 2},
        {"level": 3, "title": "1.1 Position", "page": 3},
        {"level": 1, "title": "Part 2: Fields", "page": 6},
        {"level": 2, "title": "Ch 1: Electromagnetism", "page": 7},
        {"level": 3, "title": "1.1 Field", "page": 8},
    ]
    book = build_book(profile_with(outline, pages=10))

    chapters = book["chapters"]
    assert [chapter["chapter_id"] for chapter in chapters] == [
        "part-1-ch01",
        "part-2-ch01",
    ]
    section_ids = [
        section["section_id"]
        for chapter in chapters
        for section in chapter["sections"]
    ]
    assert len(section_ids) == len(set(section_ids)) == 2
    assert [chapter["sections"][0]["number"] for chapter in chapters] == ["1.1", "1.1"]
    assert book["page_map"][2]["section_id"] == "part-1-ch01-sec01"
    assert book["page_map"][7]["section_id"] == "part-2-ch01-sec01"


def test_same_page_section_starts_are_preserved_and_marked_ambiguous():
    outline = [
        {"level": 1, "title": "Part 1: Mechanics", "page": 1},
        {"level": 2, "title": "Ch 1: Motion", "page": 2},
        {"level": 3, "title": "1.1 Position", "page": 3},
        {"level": 3, "title": "1.2 Velocity", "page": 3},
        {"level": 3, "title": "1.3 Acceleration", "page": 4},
    ]
    book = build_book(profile_with(outline, pages=5))

    page = book["page_map"][2]
    assert page["section_id"] is None
    assert page["section_ambiguous"] is True
    assert page["section_ids"] == [
        "part-1-ch01-sec01",
        "part-1-ch01-sec02",
    ]
    assert book["stats"]["section_ambiguous_pages"] == 1
    assert book["status"] == "built"


def test_unparted_duplicate_chapter_numbers_and_sections_get_unique_ids():
    outline = [
        {"level": 1, "title": "Book", "page": 1},
        {"level": 2, "title": "Ch 1: First", "page": 2},
        {"level": 3, "title": "1.1 Overview", "page": 3},
        {"level": 2, "title": "Ch 1: Second", "page": 5},
        {"level": 3, "title": "1.1 Overview", "page": 6},
    ]
    book = build_book(profile_with(outline, pages=8))

    assert [chapter["chapter_id"] for chapter in book["chapters"]] == ["ch01-01", "ch01-02"]
    ids = [chapter["sections"][0]["section_id"] for chapter in book["chapters"]]
    assert ids == ["ch01-01-sec01", "ch01-02-sec01"]
