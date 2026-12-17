from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "golden" / "serway-9" / "golden.json"
PROFILE = ROOT / "data" / "profile" / "A_Serway.profile.json"
NEEDS_PROFILE = pytest.mark.skipif(
    not PROFILE.exists(),
    reason="Thiếu data/profile/A_Serway.profile.json (snapshot code không kèm PDF gốc)",
)


def load_pick_golden():
    spec = importlib.util.spec_from_file_location("pick_golden", ROOT / "scripts" / "pick_golden.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_golden_manifest_is_complete():
    manifest = load_json(GOLDEN)
    assert manifest["book_id"] == "serway-9"
    assert manifest["source_id"] == "A_Serway"
    assert manifest["count"] == 12
    assert len(manifest["pages"]) == 12
    pages = [item["page"] for item in manifest["pages"]]
    assert len(set(pages)) == 12
    classes = {item["class"] for item in manifest["pages"]}
    assert classes == {"IMAGE_ONLY", "FIGURE", "MATH", "TEXT", "MATH+FIGURE", "BLANK"}
    assert {458, 68} <= set(pages)
    notes = {item["page"]: item["notes"] for item in manifest["pages"]}
    assert notes[458]
    assert notes[68]


@NEEDS_PROFILE
def test_golden_expected_matches_profile():
    manifest = load_json(GOLDEN)
    profile = {int(row["page"]): row for row in load_json(PROFILE)}
    for item in manifest["pages"]:
        source = profile[item["page"]]
        for key, value in item["expected"].items():
            assert source.get(key) == value, (item["page"], key)


@NEEDS_PROFILE
def test_selection_is_deterministic_and_reproducible():
    module = load_pick_golden()
    pages = module.load_pages(PROFILE)
    first = module.select(pages, 12)
    second = module.select(pages, 12)
    assert first == second
    manifest = load_json(GOLDEN)
    assert first == [item["page"] for item in manifest["pages"]]
