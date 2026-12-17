from __future__ import annotations

import json

import pytest

from kb.core.schema import SchemaError, read_json, utc_iso, validate, write_json


def test_valid_profile_passes():
    profile = {
        "schema_version": "profile.v1",
        "source_id": "x",
        "source_sha256": "0" * 64,
        "book_id": "x",
        "generated_at": utc_iso(),
        "page_count": 1,
        "sampled_pages": 1,
        "sampling": "all",
        "pages": [
            {
                "page": 1,
                "class": "TEXT",
                "chars": 10,
                "sym": 0,
                "legacy": 0,
                "imgs": 0,
                "big": 0,
                "tiny": 0,
                "draw": 0,
                "caps": 0,
            }
        ],
        "classes": {"TEXT": 1},
        "fonts": {"mode": "name", "unique": 1, "body": ["Body"], "symbol": []},
        "images": {"total": 0},
        "outline": {"count": 0, "levels": {}, "items": []},
        "totals": {},
        "features": {},
    }
    validate(profile, "profile.v1.json")


def test_missing_required_key_fails():
    with pytest.raises(SchemaError):
        validate({"schema_version": "profile.v1"}, "profile.v1.json")


def test_json_roundtrip(tmp_path):
    path = tmp_path / "x.json"
    payload = {"a": 1, "vi": "tiếng Việt"}
    write_json(path, payload)
    assert read_json(path) == payload
    assert "tiếng Việt" in path.read_text(encoding="utf-8")


def test_utc_iso_shape():
    value = utc_iso()
    assert value.endswith("+00:00")
    assert "T" in value
    assert json.loads(json.dumps(value)) == value
