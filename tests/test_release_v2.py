"""B1: ``verified`` chỉ khi có review.v1.json đạt ngưỡng theo lớp tài liệu."""
import pytest

from kb.pdf2md.release import check_review, release_book

BOOK = {
    "book_id": "b",
    "title": "B",
    "chapters": [
        {"chapter_id": "ch01", "number": 1, "title": "A", "page_start": 1, "page_end": 2, "sections": []},
    ],
}
BLOCKS = [
    {"page": 1, "block": 0, "markdown": "x" * 100},
    {"page": 2, "block": 1, "markdown": "y" * 100},
]
CHUNKS = [{"chunk_id": "c1", "chapter": 1, "text": "x y", "confidence": 0.9, "needs_review": False, "citation": "B, Ch 1, pp. 1-2"}]
PAGES = [{"page": 1, "class": "TEXT"}, {"page": 2, "class": "TEXT"}]


def _review(**overrides):
    review = {
        "doc_class": "textbook_en",
        "ocr_check": {"match_ratio": 0.98, "pages_checked": 400},
        "sample_review": {
            "n": 20,
            "errors": 0,
            "reviewer": "Khang",
            "reviewed_at": "2026-12-15",
        },
    }
    review.update(overrides)
    return review


def test_no_review_is_auto_clean_not_verified():
    report = release_book(BOOK, BLOCKS, CHUNKS, pages=PAGES)
    assert report["status"] == "auto_clean"
    assert report["chapters"][0]["status"] == "auto_clean"
    assert report["review"]["problems"] == ["review_missing"]


def test_valid_review_promotes_to_verified():
    report = release_book(BOOK, BLOCKS, CHUNKS, pages=PAGES, review=_review())
    assert report["status"] == "verified"
    assert report["review"]["passed"] is True


def test_missing_sample_stays_below_verified():
    review = _review()
    review["sample_review"] = {"n": 3, "errors": 0, "reviewer": "Khang", "reviewed_at": "2026-12-15"}
    report = release_book(BOOK, BLOCKS, CHUNKS, pages=PAGES, review=review)
    assert report["status"] != "verified"
    assert "review_invalid:sample_too_small" in report["chapters"][0]["reasons"]


def test_threshold_is_per_doc_class():
    review = _review(
        doc_class="article",
        ocr_check={"match_ratio": 0.955, "pages_checked": 80},
        sample_review={"n": 5, "errors": 0, "reviewer": "A", "reviewed_at": "2026-12-15"},
    )
    assert check_review(review)[0] is True
    strict = dict(review, doc_class="textbook_en")
    ok, problems, _ = check_review(strict)
    assert ok is False
    assert "ocr_below_threshold" in problems


def test_needs_review_reason_is_explicit():
    chunks = [dict(CHUNKS[0], confidence=0.9, needs_review=True)]
    report = release_book(BOOK, BLOCKS, chunks, pages=PAGES)
    assert report["status"] == "flagged"
    reasons = report["chapters"][0]["reasons"]
    assert "low_confidence_chunks:0" in reasons
    assert "needs_review_chunks:1" in reasons


def test_thin_page_ratio_flags_chapter():
    report = release_book(
        BOOK,
        BLOCKS,
        CHUNKS,
        pages=PAGES,
        page_chars={1: 1000, 2: 1000},
    )
    assert report["status"] == "flagged"
    assert report["totals"]["thin_pages"] == 2
    assert "thin_pages:2" in report["chapters"][0]["reasons"]


def test_reviewer_and_date_required():
    review = _review()
    review["sample_review"] = {"n": 20, "errors": 0, "reviewer": "", "reviewed_at": ""}
    ok, problems, _ = check_review(review)
    assert ok is False
    assert "reviewer_missing" in problems and "review_date_missing" in problems



@pytest.mark.parametrize(
    ("overrides", "expected_issue"),
    [
        ({"text": "x " + chr(0xE000) + " y"}, "pua_char"),
        ({"text": "[không đọc được]"}, "unreadable_placeholder"),
        ({"citation": ""}, "missing_citation"),
        ({"text": "x" * 5000}, "over_max_tokens"),
        ({"text": ""}, "empty_text"),
    ],
)
def test_release_flags_every_blocking_qa_finding(overrides, expected_issue):
    chunk = {**CHUNKS[0], **overrides}
    report = release_book(BOOK, BLOCKS, [chunk], pages=PAGES)

    assert report["status"] == "flagged"
    row = report["chapters"][0]
    assert row["qa_ok"] is False
    assert expected_issue in row["qa_findings"]
    assert any(reason.startswith("qa_blocking_findings:") for reason in row["reasons"])
