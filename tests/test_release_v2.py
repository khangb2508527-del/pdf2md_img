"""B1/P2: ``verified`` chỉ khi review.v1.json schema v2 đạt V7 + OCR theo TỪNG chương."""
from kb.pdf2md.release import check_chapter_review, check_review, release_book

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
CHUNKS = [{"chunk_id": "c1", "chapter": 1, "text": "x y", "confidence": 0.9, "needs_review": False}]
PAGES = [{"page": 1, "class": "TEXT"}, {"page": 2, "class": "TEXT"}]


def _v7(**overrides):
    entry = {
        "formulas": {"n": 30, "errors": 0},
        "figures": {"n": 10, "errors": 0},
        "paragraphs": {"n": 10, "errors": 0},
        "seed": 20261218,
        "reviewer": "Khang",
        "reviewed_at": "2026-12-18",
        "evidence": "_qa/review/b/ch01.md",
    }
    entry.update(overrides)
    return entry


def _review(**overrides):
    classes = {
        "textbook_en": {"formulas": 30, "figures": 10, "paragraphs": 10},
        "article": {"formulas": 8, "figures": 5, "paragraphs": 8},
    }
    review = {
        "schema_version": 2,
        "book_id": "b",
        "doc_class": "textbook_en",
        "ocr_check": {"match_ratio": 0.98, "pages_checked": 400},
        "chapters": {"ch01": {"ocr_pass": True, "v7": _v7(), "flags_resolved": []}},
    }
    review.update(overrides)
    return review


def test_no_review_is_auto_clean_not_verified():
    report = release_book(BOOK, BLOCKS, CHUNKS, pages=PAGES)
    assert report["status"] == "auto_clean"
    assert report["chapters"][0]["status"] == "auto_clean"
    assert report["review"]["problems"] == ["review_missing"]


def test_valid_v2_review_promotes_to_verified():
    report = release_book(BOOK, BLOCKS, CHUNKS, pages=PAGES, review=_review())
    assert report["status"] == "verified"
    assert report["review"]["passed"] is True
    row = report["chapters"][0]
    assert row["status"] == "verified"
    assert row["review"]["evidence"]["v7"]["formulas"]["upper_bound_95"] == 0.1


def test_legacy_v1_book_level_review_is_not_enough():
    legacy = {
        "doc_class": "textbook_en",
        "ocr_check": {"match_ratio": 0.98, "pages_checked": 400},
        "sample_review": {"n": 20, "errors": 0, "reviewer": "Khang", "reviewed_at": "2026-12-15"},
    }
    report = release_book(BOOK, BLOCKS, CHUNKS, pages=PAGES, review=legacy)
    assert report["status"] == "flagged"
    assert "review_invalid:legacy_v1_review" in report["chapters"][0]["reasons"]


def test_missing_chapter_review_flags_with_explicit_reason():
    review = _review(chapters={})
    report = release_book(BOOK, BLOCKS, CHUNKS, pages=PAGES, review=review)
    assert report["status"] == "flagged"
    assert "review_chapter_missing" in report["chapters"][0]["reasons"]


def test_small_v7_sample_does_not_verify():
    review = _review()
    review["chapters"]["ch01"]["v7"] = _v7(formulas={"n": 3, "errors": 0})
    report = release_book(BOOK, BLOCKS, CHUNKS, pages=PAGES, review=review)
    assert report["chapters"][0]["status"] == "flagged"
    assert "review_invalid:v7_formulas_too_small" in report["chapters"][0]["reasons"]


def test_v7_error_blocks_verify():
    review = _review()
    review["chapters"]["ch01"]["v7"] = _v7(formulas={"n": 30, "errors": 1})
    ok, problems, _ = check_review(review)
    assert ok is False
    assert "ch01:v7_formulas_errors" in problems


def test_chapter_ocr_pass_required():
    review = _review()
    review["chapters"]["ch01"]["ocr_pass"] = False
    ok, problems, _ = check_chapter_review(review, BOOK["chapters"][0])
    assert ok is False and "ocr_chapter_not_pass" in problems


def test_threshold_is_per_doc_class():
    review = _review(
        doc_class="article",
        ocr_check={"match_ratio": 0.955, "pages_checked": 80},
        chapters={
            "ch01": {
                "ocr_pass": True,
                "v7": _v7(
                    formulas={"n": 8, "errors": 0},
                    figures={"n": 5, "errors": 0},
                    paragraphs={"n": 8, "errors": 0},
                ),
            }
        },
    )
    assert check_review(review)[0] is True
    strict = dict(review, doc_class="textbook_en")
    ok, problems, _ = check_review(strict)
    assert ok is False
    assert "ocr_below_threshold" in problems
    assert "ch01:v7_formulas_too_small" in problems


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


def test_reviewer_date_seed_evidence_required():
    review = _review()
    review["chapters"]["ch01"]["v7"] = _v7(reviewer="", reviewed_at="", seed=None, evidence="")
    ok, problems, _ = check_review(review)
    assert ok is False
    for name in ("reviewer_missing", "reviewed_at_missing", "seed_missing", "evidence_missing"):
        # tên lý do: ch01:v7_<field>_missing
        assert f"ch01:v7_{name}" in problems


def test_thresholds_can_be_overridden_from_pipeline_yaml():
    from kb.core.config import load_config

    cfg = load_config()
    review = _review()
    # textbook_en yaml yêu cầu đúng 30/10/10; giảm ngưỡng qua tham số phải hạ được yêu cầu.
    low = {"review": {"textbook_en": {"ocr_match_min": 0.5, "v7": {"formulas": 1, "figures": 1, "paragraphs": 1}}}}
    review["chapters"]["ch01"]["v7"] = _v7(formulas={"n": 1, "errors": 0}, figures={"n": 1, "errors": 0}, paragraphs={"n": 1, "errors": 0})
    assert check_review(review, cfg.get("release", {}))[0] is False
    assert check_review(review, low)[0] is True
