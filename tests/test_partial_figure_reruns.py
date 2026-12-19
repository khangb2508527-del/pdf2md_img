from __future__ import annotations

import pymupdf

from kb.core import provenance
from kb.core.artifacts import artifact_fingerprint
from kb.core.schema import read_jsonl, sha256_file, write_json, write_jsonl
from kb.pdf2md import figures


def _three_page_pdf(path):
    doc = pymupdf.open()
    for _ in range(3):
        doc.new_page()
    doc.save(str(path))
    doc.close()
    return sha256_file(path)


def _bind_profile(work, pdf, source_sha, monkeypatch):
    """Active book profile that source provenance verification requires."""
    write_json(
        work / "profile.v1.json",
        {"book_id": "demo", "source_path": str(pdf), "source_sha256": source_sha},
    )
    monkeypatch.setattr(provenance, "book_work_dir", lambda _book_id: work)


def _seed_figure_artifacts(work, source_sha, dpi=200):
    fingerprint = artifact_fingerprint("figures", config={"dpi": dpi, "pymupdf_version": pymupdf.VersionBind}, version="figure-extractor-v2")
    image_dir = work / "figures"
    image_dir.mkdir(parents=True)
    rows = []
    for page in (1, 2, 3):
        name = f"fig-old-p{page}.png"
        (image_dir / name).write_bytes(b"old-image-" + str(page).encode())
        rows.append(
            {
                "fig_id": f"demo:p{page}:fig001",
                "book_id": "demo",
                "page": page,
                "number": "1.1",
                "file": f"figures/{name}",
                "sha256": f"image-{page}",
                "source_sha256": source_sha,
                "stage_fingerprint": fingerprint,
            }
        )
    write_jsonl(work / "figures.v1.jsonl", rows)
    write_json(
        work / "s5.summary.json",
        {"book_id": "demo", "source_sha256": source_sha, "stage_fingerprint": fingerprint, "dpi": dpi, "figures": 3},
    )
    return rows


def test_partial_figure_rerun_preserves_unselected_pages_for_same_source(tmp_path, monkeypatch):
    pdf = tmp_path / "source.pdf"
    source_sha = _three_page_pdf(pdf)
    work = tmp_path / "work"
    work.mkdir()
    old = _seed_figure_artifacts(work, source_sha)
    monkeypatch.setattr(figures, "book_work_dir", lambda _book_id: work)
    _bind_profile(work, pdf, source_sha, monkeypatch)

    result = figures.extract_figures(str(pdf), book_id="demo", page_numbers=[2])

    rows = read_jsonl(work / "figures.v1.jsonl")
    assert [row["page"] for row in rows] == [1, 3]
    assert result["total_figures"] == 2
    assert (work / old[0]["file"]).exists()
    assert not (work / old[1]["file"]).exists()
    assert (work / old[2]["file"]).exists()


def test_partial_figure_rerun_drops_old_source_artifacts(tmp_path, monkeypatch):
    pdf = tmp_path / "source.pdf"
    source_sha = _three_page_pdf(pdf)
    work = tmp_path / "work"
    work.mkdir()
    old = _seed_figure_artifacts(work, "different-source-sha")
    monkeypatch.setattr(figures, "book_work_dir", lambda _book_id: work)
    _bind_profile(work, pdf, source_sha, monkeypatch)

    result = figures.extract_figures(str(pdf), book_id="demo", page_numbers=[2])

    assert read_jsonl(work / "figures.v1.jsonl") == []
    assert result["total_figures"] == 0
    assert all(not (work / row["file"]).exists() for row in old)


def test_partial_figure_rerun_drops_unselected_pages_when_dpi_changes(tmp_path, monkeypatch):
    pdf = tmp_path / "source.pdf"
    source_sha = _three_page_pdf(pdf)
    work = tmp_path / "work"
    work.mkdir()
    old = _seed_figure_artifacts(work, source_sha, dpi=200)
    monkeypatch.setattr(figures, "book_work_dir", lambda _book_id: work)
    _bind_profile(work, pdf, source_sha, monkeypatch)

    result = figures.extract_figures(str(pdf), book_id="demo", page_numbers=[2], dpi=300)

    assert read_jsonl(work / "figures.v1.jsonl") == []
    assert result["total_figures"] == 0
    assert all(not (work / row["file"]).exists() for row in old)
