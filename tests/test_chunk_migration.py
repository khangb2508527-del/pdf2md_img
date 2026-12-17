"""Bản đồ chunk_id cũ → mới sau khi sửa văn bản."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("chunk_id_migration", ROOT / "tools" / "chunk_id_migration.py")
migration = importlib.util.module_from_spec(spec)
spec.loader.exec_module(migration)


def _chunk(cid, text, page, section, hash_):
    return {
        "chunk_id": cid,
        "book_id": "b",
        "pages": [page],
        "section": section,
        "content_hash": hash_,
        "text": text,
    }


def test_unchanged_content_maps_by_hash_even_when_index_moves():
    old = [_chunk("b:1:a:0001:h1", "một", 1, "a", "h1")]
    new = [_chunk("b:1:a:0009:h1", "một", 1, "a", "h1")]
    pairs, old_left, new_left = migration.migrate(old, new)
    assert pairs == {"b:1:a:0001:h1": "b:1:a:0009:h1"}
    assert old_left == [] and new_left == []


def test_changed_text_maps_by_page_and_section_order():
    old = [
        _chunk("b:1:a:0001:h1", "xétoán", 1, "a", "h1"),
        _chunk("b:1:a:0002:h2", "giữ nguyên", 1, "a", "h2"),
    ]
    new = [
        _chunk("b:1:a:0001:h9", "xé toán", 1, "a", "h9"),
        _chunk("b:1:a:0002:h2", "giữ nguyên", 1, "a", "h2"),
    ]
    pairs, old_left, new_left = migration.migrate(old, new)
    assert pairs["b:1:a:0002:h2"] == "b:1:a:0002:h2"
    assert pairs["b:1:a:0001:h1"] == "b:1:a:0001:h9"
    assert old_left == [] and new_left == []


def test_page_shift_still_maps_by_order_and_overlap():
    old = [
        _chunk("b:1:a:0002:h1", "phần cũ", 10, None, "h1"),
        _chunk("b:1:a:0003:h2", "phần cũ 2", 13, None, "h2"),
    ]
    new = [
        _chunk("b:1:a:0002:h8", "phần mới", 9, None, "h8"),
        _chunk("b:1:a:0003:h9", "phần mới 2", 12, None, "h9"),
    ]
    old[0]["pages"] = [10, 11]
    new[0]["pages"] = [9, 10]
    old[1]["pages"] = [13, 14]
    new[1]["pages"] = [12, 13]
    pairs, old_left, new_left = migration.migrate(old, new)
    assert pairs["b:1:a:0002:h1"] == "b:1:a:0002:h8"
    assert pairs["b:1:a:0003:h2"] == "b:1:a:0003:h9"
    assert old_left == [] and new_left == []


def test_unmatched_are_reported():
    old = [_chunk("b:1:a:0001:h1", "cũ", 1, "a", "h1")]
    new = [_chunk("b:2:z:0001:h9", "mới", 9, "z", "h9")]
    pairs, old_left, new_left = migration.migrate(old, new)
    assert pairs == {}
    assert old_left == ["b:1:a:0001:h1"]
    assert new_left == ["b:2:z:0001:h9"]
