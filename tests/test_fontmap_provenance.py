from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
import yaml

from kb.core.errors import ProbeError
from kb.core.schema import sha256_file, write_json
from kb.pdf2md import fontmap


def _seed(tmp_path, monkeypatch, *, source_text="PDF A", map_source_sha=None):
    root = tmp_path / "repo"
    (root / "configs" / "fontmaps").mkdir(parents=True)
    work = tmp_path / "work"
    work.mkdir()
    pdf = tmp_path / "lesson.pdf"
    pdf.write_text(source_text, encoding="utf-8")
    sha = sha256_file(pdf)

    monkeypatch.setattr(fontmap, "ROOT", root)
    monkeypatch.setattr(fontmap, "profile_path", lambda book_id: work / "profile.v1.json")
    write_json(
        work / "profile.v1.json",
        {"book_id": "lesson", "source_path": str(pdf), "source_sha256": sha},
    )
    data = {
        "book_id": "lesson",
        "confidence": "confirmed",
        "map": {"WWDOC01": {"5": "="}, "Grk": {"u": r"\\theta "}},
    }
    if map_source_sha is not None:
        data["source_sha256"] = map_source_sha
    (root / "configs" / "fontmaps" / "lesson.yaml").write_text(
        yaml.safe_dump(data, allow_unicode=True), encoding="utf-8"
    )
    return root, work, pdf, sha


def test_load_fontmap_accepts_map_bound_to_current_profile(tmp_path, monkeypatch):
    _, _, _, sha = _seed(tmp_path, monkeypatch, map_source_sha=None)
    path = fontmap.ROOT / "configs" / "fontmaps" / "lesson.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["source_sha256"] = sha
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")

    mapping, meta = fontmap.load_fontmap("lesson")

    assert mapping["WWDOC01"]["5"] == "="
    assert mapping["Grk"]["u"] == r"\\theta "
    assert meta["source_binding"] == "source_verified"
    assert meta["source_sha256"] == sha


def test_load_fontmap_rejects_stale_source_binding(tmp_path, monkeypatch):
    _, _, _, sha = _seed(tmp_path, monkeypatch, map_source_sha="old-pdf-sha")

    mapping, meta = fontmap.load_fontmap("lesson")

    assert mapping == fontmap.DEFAULT_FONTMAP
    assert meta["source_binding"] == "stale_source"
    assert meta["source_sha256"] == "old-pdf-sha"
    assert meta["confidence"] == "untrusted-book-map"
    assert sha != meta["source_sha256"]


def test_load_fontmap_rejects_legacy_unbound_map_when_profile_exists(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch, map_source_sha=None)

    mapping, meta = fontmap.load_fontmap("lesson")

    assert mapping == fontmap.DEFAULT_FONTMAP
    assert meta["source_binding"] == "legacy_unbound"
    assert meta["confidence"] == "untrusted-book-map"


def test_load_fontmap_rejects_profile_when_pdf_changed_after_probe(tmp_path, monkeypatch):
    _, _, pdf, _ = _seed(tmp_path, monkeypatch, map_source_sha="matching-before-change")
    pdf.write_text("PDF B replaced at same path", encoding="utf-8")

    mapping, meta = fontmap.load_fontmap("lesson")

    assert mapping == fontmap.DEFAULT_FONTMAP
    assert meta["source_binding"] == "profile_source_changed"


def test_suggested_yaml_records_source_sha256():
    census = {
        "source_sha256": "abc123",
        "pairs": [{"font": "WWDOC01", "char": "5", "count": 3}],
        "contexts": [{"font": "WWDOC01", "char": "5", "page": 1, "line": "x = 5"}],
    }
    from kb.pdf2md.fontcensus import suggested_yaml

    text = suggested_yaml(
        "lesson",
        census=census,
        mapping={},
    )
    assert "source_sha256: abc123" in text



def test_calibrate_requires_matching_census_and_writes_source_sha(tmp_path, monkeypatch):
    from kb.commands import formulas
    from kb.core import paths

    pdf = tmp_path / "lesson.pdf"
    pdf.write_text("current PDF", encoding="utf-8")
    sha = sha256_file(pdf)
    data_dir = tmp_path / "data" / "fontcensus"
    data_dir.mkdir(parents=True)
    pairs_path = data_dir / "lesson.pairs.json"
    census_path = data_dir / "lesson.census.json"
    pairs = [["WWDOC01", "5", 3]]
    pairs_path.write_text(json.dumps(pairs), encoding="utf-8")
    census_path.write_text(
        json.dumps({
            "pdf": str(pdf.resolve()),
            "source_sha256": sha,
            "pairs": [{"font": "WWDOC01", "char": "5", "count": 3}],
        }),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        formulas,
        "load_profile",
        lambda _book: {"source_path": str(pdf), "source_sha256": sha},
    )
    config_dir = tmp_path / "configs"
    monkeypatch.setattr(paths, "CONFIG_DIR", config_dir)

    formulas.cmd_fontmap(
        None,
        SimpleNamespace(action="calibrate", book="lesson", pairs=str(pairs_path)),
    )

    suggested = config_dir / "fontmaps" / "lesson.suggested.yaml"
    payload = yaml.safe_load(suggested.read_text(encoding="utf-8"))
    assert payload["source_sha256"] == sha
    assert payload["book_id"] == "lesson"


def test_calibrate_rejects_pairs_from_different_source(tmp_path, monkeypatch):
    from kb.commands import formulas
    from kb.core import paths

    pdf = tmp_path / "lesson.pdf"
    pdf.write_text("current PDF", encoding="utf-8")
    sha = sha256_file(pdf)
    data_dir = tmp_path / "data" / "fontcensus"
    data_dir.mkdir(parents=True)
    pairs_path = data_dir / "lesson.pairs.json"
    census_path = data_dir / "lesson.census.json"
    pairs_path.write_text(json.dumps([["WWDOC01", "5", 3]]), encoding="utf-8")
    census_path.write_text(
        json.dumps({
            "pdf": str(pdf.resolve()),
            "source_sha256": "old-pdf-sha",
            "pairs": [{"font": "WWDOC01", "char": "5", "count": 3}],
        }),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        formulas,
        "load_profile",
        lambda _book: {"source_path": str(pdf), "source_sha256": sha},
    )
    monkeypatch.setattr(paths, "CONFIG_DIR", tmp_path / "configs")

    with pytest.raises(ProbeError, match="không thuộc PDF"):
        formulas.cmd_fontmap(
            None,
            SimpleNamespace(action="calibrate", book="lesson", pairs=str(pairs_path)),
        )
