"""P1.6: golden các lớp mới (B, C, D1, D2, F + textbook_vi) đối chiếu profile thật."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "tests" / "golden"
NEW_CLASSES = ["exercise_vn", "slide", "article", "scan_book", "handwritten_note", "textbook_vi"]


def _rows(path: Path) -> dict[int, dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = data["pages"] if isinstance(data, dict) else data
    return {int(r["page"]): r for r in rows}


def _manifests() -> list[tuple[str, dict]]:
    out = []
    for cls in NEW_CLASSES:
        for path in sorted((GOLD / cls).glob("*.json")):
            out.append((path.stem, json.loads(path.read_text(encoding="utf-8"))))
    return out


def test_new_class_manifests_present_and_counts():
    got = {(cls, name): data for (name, data) in _manifests() for cls in [data["doc_class"]]}
    expected = {
        ("exercise_vn", "co-hoc-bai-tap-ch2"): 14,
        ("slide", "quang-luong-tu"): 8,
        ("article", "jca-bai-bao"): 7,
        ("article", "ctu-bai-bao"): 8,
        ("scan_book", "cnxhkh"): 6,
        ("handwritten_note", "cnxhkh"): 2,
    }
    for key, count in expected.items():
        assert key in got, key
        assert got[key]["count"] == count == len(got[key]["pages"])
    for manifest in got.values():
        assert manifest["golden_version"] == 1
        assert manifest["review_status"] == "auto_from_profile_unreviewed"
        pages = [p["page"] for p in manifest["pages"]]
        assert len(pages) == len(set(pages))


@pytest.mark.parametrize("name,manifest", _manifests())
def test_manifest_expected_matches_profile(name, manifest):
    profile_path = ROOT / manifest["source_profile"]
    rows = _rows(profile_path)
    for item in manifest["pages"]:
        source = rows[int(item["page"])]
        for key, value in item["expected"].items():
            actual = source.get(key)
            if key == "source_kind" and actual is None:
                actual = "printed"
            assert actual == value, (name, item["page"], key, actual, value)


def test_scan_and_handwritten_class_coverage():
    scan = json.loads((GOLD / "scan_book" / "cnxhkh.json").read_text(encoding="utf-8"))
    hand = json.loads((GOLD / "handwritten_note" / "cnxhkh.json").read_text(encoding="utf-8"))
    assert all(p["expected"]["source_kind"] == "printed" for p in scan["pages"])
    assert all(p["expected"]["source_kind"] == "handwritten_note" for p in hand["pages"])
    assert all(p["expected"]["class"] == "IMAGE_ONLY" for p in scan["pages"])
    assert all(p["expected"]["class"] == "FIGURE" for p in hand["pages"])
