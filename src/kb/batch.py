"""M5: chạy lô nhiều tài liệu, có resume theo sha256 và báo cáo từng sách.

Mỗi file được xử lý độc lập: một sách lỗi không làm dừng cả lô. PDF đi qua
S0→S7 + OCR tùy chọn + C1/C4/S8; DOCX/PPTX/EPUB đi qua importer rồi C1/C4/S8.
"""
from __future__ import annotations

import json
import re
import traceback
from pathlib import Path
from typing import Any, Iterable

from .core.paths import DATA_DIR, LIBRARY_DIR, book_work_dir
from .core.schema import read_json, sha256_file, utc_iso, validate, write_json, write_jsonl
from .importers import SUPPORTED, import_document, write_import
from .pdf2md.fontcensus import census_for_book
from .pdf2md.merge import merge_book
from .pdf2md.ocr import available as ocr_available
from .pdf2md.ocr import ocr_blocks, run_ocr
from .pdf2md.probe import infer_source_id, probe_pdf, write_profile
from .pdf2md.release import load_pages, page_text_chars, release_book, write_release
from .pdf2md.structure import build_book, write_book
from .pdf2md.textmath import extract_document
from .pdf2md.fontmap import load_fontmap

SKIP_DIRS = {".git", "__pycache__", "node_modules", "data", "library", "tests", "tessdata"}
BATCH_SUFFIXES = set(SUPPORTED) | {".pdf"}


def _slug(value: str, limit: int = 50) -> str:
    value = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
    return (value or "book")[:limit].strip("-")


def discover(root: str | Path, *, recursive: bool = True) -> list[Path]:
    root = Path(root)
    files: list[Path] = []
    pattern = "**/*" if recursive else "*"
    for path in sorted(root.glob(pattern)):
        if not path.is_file() or path.suffix.lower() not in BATCH_SUFFIXES:
            continue
        # Chỉ xét thư mục con so với gốc: gốc có thể nằm trong "data" mà vẫn hợp lệ.
        try:
            parts = path.relative_to(root).parts
        except ValueError:
            parts = path.parts
        if any(part in SKIP_DIRS or part.startswith(".") for part in parts[:-1]):
            continue
        files.append(path)
    return files


def _batch_dir(root: Path) -> Path:
    d = DATA_DIR / "batch" / _slug(root.name or "batch")
    d.mkdir(parents=True, exist_ok=True)
    return d


def _load_state(path: Path) -> dict[str, Any]:
    if path.exists():
        data = read_json(path)
        if isinstance(data, dict):
            data.setdefault("files", {})
            return data
    return {"files": {}}


def _index_path(book: dict[str, Any]) -> Path:
    subject = str(book.get("subject") or "unknown")
    return LIBRARY_DIR / subject / str(book["book_id"]) / "index.sqlite"


def _unmapped(book_id: str) -> int | None:
    path = book_work_dir(book_id) / "s3.summary.json"
    if not path.exists():
        return None
    return int(read_json(path).get("fontmap", {}).get("unmapped_pairs") or 0)


def _finish_pdf(
    cfg: Any,
    path: Path,
    *,
    sha: str,
    book_id: str,
    subject: str,
    title: str | None,
    do_figures: bool,
    ocr_mode: str,
    progress: bool,
) -> dict[str, Any]:
    source_id = f"batch-{_slug(path.stem, 40)}"
    profile = probe_pdf(
        str(path),
        cfg=cfg.pipeline.get("probe", {}) or {},
        source_id=source_id,
        book_id=book_id,
        progress=progress,
    )
    profile["source_path"] = str(path)
    profile["source_sha256"] = sha
    write_profile(profile, book_id)
    from .core.jobs import JobStore
    from .core.paths import work_db_path

    store = JobStore(work_db_path(book_id))
    store.upsert_pages(profile.get("pages", []))
    info = cfg.book_info(source_id)
    book = build_book(
        profile,
        subject=str(info.get("subject") or subject),
        title=str(info.get("title") or title or path.stem),
        lang=str(info.get("lang") or ""),
    )
    write_book(book, book_id)
    from .pdf2md.pages import build_pages, write_pages

    rows = build_pages(profile, book)
    write_pages(rows, book_id)

    mapping, fontmap_meta = load_fontmap(book_id)
    text_result = extract_document(
        str(path),
        fontmap=mapping,
        cfg=cfg.pipeline.get("text", {}) or {},
        progress=progress,
    )
    text_result["fontmap_config"] = fontmap_meta
    base_blocks = text_result["blocks"]
    write_jsonl(book_work_dir(book_id) / "blocks.jsonl", base_blocks)
    write_json(
        book_work_dir(book_id) / "s3.summary.json",
        {k: v for k, v in text_result.items() if k != "blocks"},
    )

    ocr_summary = None
    scan_pages = [int(r["page"]) for r in rows if r.get("class") in ("IMAGE_ONLY", "SCAN")]
    if ocr_mode != "off" and scan_pages:
        if ocr_available():
            ocr_summary = run_ocr(str(path), book_id=book_id, pages=scan_pages, progress=progress)
        else:
            ocr_summary = {
                "stage": "ocr",
                "book_id": book_id,
                "pages": len(scan_pages),
                "skipped": "tesseract_not_found",
                "requests": 0,
            }
            write_json(book_work_dir(book_id) / "ocr.summary.json", ocr_summary)
    extra = ocr_blocks(
        book_id,
        source_sha256=sha,
        include_ocr=(ocr_mode != "off" and bool(scan_pages)),
        ocr_pages=scan_pages,
    )
    blocks = base_blocks + extra

    if do_figures:
        from .pdf2md.figures import extract_figures

        extract_figures(str(path), book_id=book_id, write_files=True)
    from .pdf2md.equations import extract_equations

    formula_result = extract_equations(str(path), book_id=book_id, fontmap=mapping)
    formula_result["fontmap"] = fontmap_meta
    write_jsonl(book_work_dir(book_id) / "equations.v1.jsonl", formula_result["equations"])
    write_json(
        book_work_dir(book_id) / "s4.summary.json",
        {k: v for k, v in formula_result.items() if k != "equations"},
    )

    merge_book(book, blocks)

    from .md2chunk.chunker import chunk_book, write_chunks
    from .md2chunk.index import build_index
    from .md2chunk.qa import qa_chunks, verify_book

    chunks = chunk_book(book, blocks)
    for chunk in chunks:
        validate(chunk, "chunk.v2.json")
    write_chunks(chunks, book_id)
    build_index(chunks, _index_path(book))
    qa = qa_chunks(chunks)
    write_json(book_work_dir(book_id) / "qa.summary.json", qa)
    verify = verify_book(book, chunks, source_path=str(path))
    write_json(book_work_dir(book_id) / "verify.summary.json", verify)
    release = release_book(
        book,
        blocks,
        chunks,
        pages=load_pages(book_id),
        page_chars=page_text_chars(path, [p["page"] for p in load_pages(book_id) if p.get("page")]),
    )
    write_release(release, book)

    quality_ok = (
        bool(qa.get("ok"))
        and bool(verify.get("ok"))
        and release.get("status") in ("auto_clean", "verified")
        and book.get("status") != "flagged"
        and not book.get("flags")
    )
    return {
        "stages": ["S0", "S1", "S2", "S3", "S4", "S5", "OCR" if ocr_summary else "OCR-skip", "S7", "C1", "C4", "S8"],
        "pages": profile.get("page_count"),
        "chapters": len(book.get("chapters", [])),
        "blocks": len(blocks),
        "chunks": len(chunks),
        "figures": len(list((LIBRARY_DIR / str(book.get("subject")) / book_id / "figures").glob("*.png"))),
        "unmapped_font_pairs": text_result["fontmap"]["unmapped_pairs"],
        "fontmap_binding": fontmap_meta.get("source_binding", "not_applicable"),
        "fontmap_source_sha256": fontmap_meta.get("source_sha256"),
        "equations": formula_result["total"],
        "ocr": ocr_summary,
        "qa_flagged": qa.get("flagged_chunks"),
        "verify_problems": len(verify.get("problems") or []),
        "release": release.get("status"),
        "release_totals": release.get("totals"),
        "status": "ok" if quality_ok else "review",
    }


def _finish_office(
    path: Path,
    *,
    sha: str,
    book_id: str,
    subject: str,
    title: str | None,
    progress: bool,
) -> dict[str, Any]:
    doc = import_document(path, book_id=book_id, subject=subject, title=title)
    written = write_import(doc)
    book = written["book"]
    from .md2chunk.chunker import chunk_book, write_chunks
    from .md2chunk.index import build_index
    from .md2chunk.qa import qa_chunks, verify_book

    chunks = chunk_book(book, doc.blocks)
    for chunk in chunks:
        validate(chunk, "chunk.v2.json")
    write_chunks(chunks, book_id)
    build_index(chunks, _index_path(book))
    qa = qa_chunks(chunks)
    write_json(book_work_dir(book_id) / "qa.summary.json", qa)
    verify = verify_book(book, chunks, source_path=str(path))
    write_json(book_work_dir(book_id) / "verify.summary.json", verify)
    release = release_book(book, doc.blocks, chunks)
    write_release(release, book)
    quality_ok = (
        bool(qa.get("ok"))
        and bool(verify.get("ok"))
        and release.get("status") in ("auto_clean", "verified")
        and book.get("status") != "flagged"
        and not book.get("flags")
        and not doc.warnings
    )
    return {
        "stages": ["IMPORT", "C1", "C4", "S8"],
        "pages": doc.page_count,
        "chapters": len(doc.chapters),
        "blocks": len(doc.blocks),
        "chunks": len(chunks),
        "warnings": doc.warnings,
        "qa_flagged": qa.get("flagged_chunks"),
        "verify_problems": len(verify.get("problems") or []),
        "release": release.get("status"),
        "release_totals": release.get("totals"),
        "status": "ok" if quality_ok else "review",
    }


def batch_run(
    cfg: Any,
    root: str | Path,
    *,
    subject: str = "unknown",
    recursive: bool = True,
    limit: int | None = None,
    dry_run: bool = False,
    force: bool = False,
    do_figures: bool = True,
    ocr_mode: str = "auto",
    progress: bool = True,
    book_map: dict[str, str] | None = None,
) -> dict[str, Any]:
    root = Path(root)
    if not root.exists():
        raise FileNotFoundError(f"Không thấy thư mục: {root}")
    batch_dir = _batch_dir(root)
    state_path = batch_dir / "state.json"
    state = _load_state(state_path)
    files = discover(root, recursive=recursive)
    if limit:
        files = files[:limit]
    rows: list[dict[str, Any]] = []
    seen_books: set[str] = set()
    for path in files:
        started = utc_iso()
        sha = sha256_file(path)
        mapped = (book_map or {}).get(path.name) or (book_map or {}).get(str(path))
        book_id = mapped or _slug(path.stem)
        if book_id in seen_books:
            book_id = f"{book_id}-{sha[:6]}"
        seen_books.add(book_id)
        prior = state["files"].get(sha) or {}
        row: dict[str, Any] = {
            "file": str(path),
            "name": path.name,
            "sha256": sha,
            "book_id": book_id,
            "subject": subject,
            "kind": path.suffix.lower().lstrip("."),
            "started_at": started,
        }
        if dry_run:
            row.update({"status": "planned", "reused": bool(prior)})
            rows.append(row)
            continue
        if prior.get("status") in ("ok", "review") and not force and prior.get("book_id") == book_id:
            row.update({"status": prior["status"], "reused": True, "chunks": prior.get("chunks"),
                        "release": prior.get("release"), "finished_at": prior.get("finished_at")})
            rows.append(row)
            if progress:
                print(f"  bỏ qua (đã xong): {path.name} -> {book_id}")
            continue
        if progress:
            print(f"  xử lý: {path.name} -> {book_id}")
        try:
            if path.suffix.lower() == ".pdf":
                info = _finish_pdf(
                    cfg, path, sha=sha, book_id=book_id, subject=subject,
                    title=None, do_figures=do_figures, ocr_mode=ocr_mode, progress=progress,
                )
            else:
                info = _finish_office(
                    path, sha=sha, book_id=book_id, subject=subject, title=None, progress=progress,
                )
            row.update(info)
        except Exception as exc:  # noqa: BLE001 - lô phải tiếp tục
            row.update(
                {
                    "status": "error",
                    "error": f"{type(exc).__name__}: {exc}"[:400],
                    "traceback": traceback.format_exc(limit=6)[-1200:],
                }
            )
        row["finished_at"] = utc_iso()
        state["files"][sha] = row
        write_json(state_path, {**state, "updated_at": utc_iso()})
        rows.append(row)
        if progress:
            print(f"    -> {row.get('status')} | {row.get('chunks', 0)} chunk")
    completed = [r for r in rows if r.get("status") in ("ok", "review", "reused")]
    report = {
        "schema_version": "batch.v1",
        "batch_id": batch_dir.name,
        "root": str(root),
        "dry_run": dry_run,
        "files": len(rows),
        "ok": sum(1 for r in rows if r.get("status") == "ok"),
        "review": sum(1 for r in rows if r.get("status") == "review"),
        "errors": sum(1 for r in rows if r.get("status") == "error"),
        "reused": sum(1 for r in rows if r.get("reused")),
        "chunks": sum(int(r.get("chunks") or 0) for r in completed),
        "books": rows,
        "completed_at": utc_iso(),
    }
    write_json(batch_dir / "report.json", report)
    (batch_dir / "report.md").write_text(_report_md(report), encoding="utf-8")
    write_json(state_path, {**state, "last_report": str(batch_dir / "report.json"), "updated_at": utc_iso()})
    return report


def _report_md(report: dict[str, Any]) -> str:
    lines = [
        f"# Batch {report['batch_id']}",
        "",
        f"- Gốc: `{report['root']}`",
        f"- Tệp: {report['files']} | ok: {report['ok']} | review: {report['review']} | lỗi: {report['errors']} | dùng lại: {report['reused']}",
        f"- Tổng chunk: {report['chunks']}",
        "",
        "| Tệp | Sách | Loại | Trạng thái | Chunk | Release |",
        "|---|---|---|---|---:|---|",
    ]
    for row in report["books"]:
        lines.append(
            f"| {row.get('name')} | `{row.get('book_id')}` | {row.get('kind')} | "
            f"{row.get('status')} | {row.get('chunks') or 0} | {row.get('release') or ''} |"
        )
    errors = [r for r in report["books"] if r.get("status") == "error"]
    if errors:
        lines.extend(["", "## Lỗi", ""])
        for row in errors:
            lines.append(f"- `{row.get('name')}`: {row.get('error')}")
    return "\n".join(lines) + "\n"
