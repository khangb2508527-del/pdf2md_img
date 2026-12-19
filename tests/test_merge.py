from __future__ import annotations

import hashlib
import json

import yaml

from kb.pdf2md import merge as merge_module
from kb.pdf2md.merge import chapter_markdown, merge_book


BOOK = {
    "book_id": "demo",
    "source_id": "S_Demo",
    "title": "Demo Book",
    "subject": "physics",
    "lang": "vi",
    "source_sha256": "abc",
    "page_map": [
        {"page": 1, "kind": "section", "chapter_id": "ch01", "section_id": "1.1"},
        {"page": 2, "kind": "section", "chapter_id": "ch01", "section_id": "1.2"},
    ],
    "chapters": [
        {
            "chapter_id": "ch01",
            "number": 1,
            "title": "Mở đầu",
            "page_start": 1,
            "page_end": 2,
            "sections": [
                {"section_id": "1.1", "title": "Khái niệm", "page_start": 1, "page_end": 1},
                {"section_id": "1.2", "title": "Ứng dụng", "page_start": 2, "page_end": 2},
            ],
        }
    ],
}

BLOCKS = [
    {"page": 1, "block": 0, "kind": "text", "markdown": "Đoạn một.", "flags": [], "confidence": 0.9},
    {"page": 1, "block": 1, "kind": "math", "markdown": "$$x^2$$", "flags": [], "confidence": 0.9},
    {"page": 1, "block": 2, "kind": "figure_label", "markdown": "A", "flags": ["figure_glyph"], "confidence": 0.5},
    {"page": 2, "block": 0, "kind": "text", "markdown": "Đoạn hai.", "flags": ["unmapped_glyph"], "confidence": 0.55},
]


def test_merge_writes_chapter_and_index(tmp_path):
    result = merge_book(BOOK, BLOCKS, library_dir=tmp_path)
    assert result["chapters"] == 1
    root = tmp_path / "physics" / "demo"
    text = (root / "ch01.md").read_text(encoding="utf-8")
    assert "# Ch 1: Mở đầu" in text
    assert "## 1.1 Khái niệm" in text
    assert "## 1.2 Ứng dụng" in text
    assert "Đoạn một." in text
    assert "$$x^2$$" in text
    assert "confidence thấp" in text
    assert "\nA\n" not in text  # nhãn hình không bị trộn vào văn bản
    front = text.split("---", 2)[1]
    meta = yaml.safe_load(front)
    assert meta["book_id"] == "demo"
    assert meta["chapter_number"] == 1
    assert (root / "index.md").exists()


def test_chapter_markdown_embeds_figure_with_relative_path():
    figures = {
        1: [
            {
                "number": "1.2",
                "caption": "Figure 1.2 (a) A graph",
                "library_file": "figures/fig-1-2.png",
            }
        ]
    }
    text = chapter_markdown(BOOK, BOOK["chapters"][0], {1: []}, figures)
    assert "![Figure 1.2: (a) A graph](figures/fig-1-2.png)" in text


def test_merge_can_filter_chapters(tmp_path):
    book = dict(BOOK)
    book["chapters"] = BOOK["chapters"] + [
        {
            "chapter_id": "ch02",
            "number": 2,
            "title": "Khác",
            "page_start": 2,
            "page_end": 2,
            "sections": [],
        }
    ]
    # Seed both chapter artifacts with a full merge, then rerun only chapter 2.
    merge_book(book, BLOCKS, library_dir=tmp_path)
    result = merge_book(book, BLOCKS, chapters={2}, library_dir=tmp_path)
    assert result["chapters"] == 1
    root = tmp_path / "physics" / "demo"
    assert (root / "ch02.md").exists()
    # A filtered merge must not remove a previously generated, unselected chapter.
    assert (root / "ch01.md").exists()
    index = (root / "index.md").read_text(encoding="utf-8")
    assert "(ch01.md)" in index and "(ch02.md)" in index


def test_filtered_merge_keeps_existing_unselected_chapter_content(tmp_path):
    book = dict(BOOK)
    book["chapters"] = BOOK["chapters"] + [
        {
            "chapter_id": "ch02",
            "number": 2,
            "title": "Khác",
            "page_start": 2,
            "page_end": 2,
            "sections": [],
        }
    ]
    root = tmp_path / "physics" / "demo"
    root.mkdir(parents=True)
    original = "# Ch 1: bản đã xử lý trước đó\n\nNội dung cần được giữ.\n"
    (root / "ch01.md").write_text(original, encoding="utf-8")
    merge_book(book, BLOCKS, chapters={2}, library_dir=tmp_path)
    assert (root / "ch01.md").read_text(encoding="utf-8") == original


def test_figure_copy_replaces_same_size_stale_destination(tmp_path, monkeypatch):
    from kb.core import provenance

    work = tmp_path / "work" / "demo"
    source_dir = work / "figures"
    source_dir.mkdir(parents=True)
    source = source_dir / "figure.png"
    source.write_bytes(b"new-image")
    pdf = tmp_path / "source.pdf"
    pdf.write_bytes(b"%PDF-demo")
    source_sha = hashlib.sha256(b"%PDF-demo").hexdigest()
    (work / "profile.v1.json").write_text(
        json.dumps({"book_id": "demo", "source_path": str(pdf), "source_sha256": source_sha}),
        encoding="utf-8",
    )
    manifest = {
        "page": 1,
        "number": "1.1",
        "file": "figures/figure.png",
        "sha256": hashlib.sha256(b"new-image").hexdigest(),
        "source_sha256": source_sha,
        "stage_fingerprint": "fp",
    }
    (work / "figures.v1.jsonl").write_text(json.dumps(manifest) + "\n", encoding="utf-8")
    (work / "s5.summary.json").write_text(
        json.dumps({"source_sha256": source_sha, "stage_fingerprint": "fp"}), encoding="utf-8"
    )
    monkeypatch.setattr(merge_module, "book_work_dir", lambda _book_id: work)
    monkeypatch.setattr(provenance, "book_work_dir", lambda _book_id: work)

    root = tmp_path / "library" / "physics" / "demo"
    dest = root / "figures" / "figure.png"
    dest.parent.mkdir(parents=True)
    dest.write_bytes(b"old-image")  # Same byte length; size-only checks would miss this.

    rows = merge_module._load_and_copy_figures("demo", root)
    assert rows[1][0]["library_file"] == "figures/figure.png"
    assert dest.read_bytes() == b"new-image"


def test_same_page_section_headings_are_anchored_to_their_text_blocks():
    book = {
        **BOOK,
        "page_map": [
            {
                "page": 1,
                "kind": "section",
                "chapter_id": "part-1-ch01",
                "section_id": None,
                "section_ids": ["part-1-ch01-sec01", "part-1-ch01-sec02"],
                "section_start_ids": ["part-1-ch01-sec01", "part-1-ch01-sec02"],
                "section_anchor_required": True,
                "section_ambiguous": True,
            }
        ],
        "chapters": [
            {
                "chapter_id": "part-1-ch01",
                "number": 1,
                "title": "Motion",
                "page_start": 1,
                "page_end": 1,
                "sections": [
                    {
                        "section_id": "part-1-ch01-sec01",
                        "number": "1.1",
                        "title": "Position",
                        "page_start": 1,
                        "page_end": 1,
                    },
                    {
                        "section_id": "part-1-ch01-sec02",
                        "number": "1.2",
                        "title": "Velocity",
                        "page_start": 1,
                        "page_end": 1,
                    },
                ],
            }
        ],
    }
    blocks = {
        1: [
            {"page": 1, "block": 0, "kind": "text", "plain": "1.1 Position", "markdown": "1.1 Position\nPosition is a coordinate.", "confidence": 0.9},
            {"page": 1, "block": 1, "kind": "text", "plain": "1.2 Velocity", "markdown": "1.2 Velocity\nVelocity changes with time.", "confidence": 0.9},
        ]
    }

    text = chapter_markdown(book, book["chapters"][0], blocks)

    assert text.index("## 1.1 Position") < text.index("Position is a coordinate.")
    assert text.index("Position is a coordinate.") < text.index("## 1.2 Velocity")
    assert text.index("## 1.2 Velocity") < text.index("Velocity changes with time.")
    assert "1.1 Position\nPosition is a coordinate." not in text
    assert "1.2 Velocity\nVelocity changes with time." not in text
    assert "heading đặt đầu trang" not in text


def test_unmatched_section_heading_is_preserved_with_review_note():
    book = {
        **BOOK,
        "page_map": [{"page": 1, "kind": "section", "chapter_id": "ch01", "section_id": "1.1"}],
        "chapters": [
            {
                **BOOK["chapters"][0],
                "page_start": 1,
                "page_end": 1,
                "sections": [
                    {"section_id": "ch01-sec01", "number": "1.1", "title": "Position", "page_start": 1, "page_end": 1}
                ],
            }
        ],
    }
    text = chapter_markdown(book, book["chapters"][0], {1: [{"page": 1, "block": 0, "kind": "text", "plain": "Body", "markdown": "Body text."}]})

    assert "## 1.1 Position" in text
    assert "Không tìm thấy anchor văn bản" in text


def test_duplicate_chapter_numbers_do_not_overwrite_markdown_files(tmp_path):
    book = {
        **BOOK,
        "chapters": [
            {
                "chapter_id": "part-1-ch01",
                "number": 1,
                "title": "Mechanics",
                "page_start": 1,
                "page_end": 1,
                "sections": [],
            },
            {
                "chapter_id": "part-2-ch01",
                "number": 1,
                "title": "Fields",
                "page_start": 2,
                "page_end": 2,
                "sections": [],
            },
        ],
    }
    result = merge_book(book, BLOCKS, library_dir=tmp_path)
    root = tmp_path / "physics" / "demo"

    assert result["chapters"] == 2
    assert (root / "ch01-part-1-ch01.md").exists()
    assert (root / "ch01-part-2-ch01.md").exists()
    index = (root / "index.md").read_text(encoding="utf-8")
    assert "Mechanics" in index and "Fields" in index
