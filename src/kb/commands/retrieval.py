"""Nhóm lệnh chunk, index, search, hỏi đáp và báo cáo chất lượng."""
from __future__ import annotations

# Tái dùng hằng số, helper và wrapper từ cli để không đổi hành vi.
from ..cli import (  # noqa: F401
    Any,
    Cache,
    Config,
    ConfigError,
    FatalProviderError,
    FreeModelGate,
    JobStore,
    KBError,
    Ledger,
    ModelCatalog,
    ModelRejected,
    ORFreeClient,
    Path,
    ProbeError,
    QuotaExhausted,
    SchemaError,
    VERSION,
    _catalog,
    _chapter_numbers,
    _ensure_profile,
    _gate,
    _index_db,
    _load_blocks,
    _load_book_any,
    _load_chunks,
    _make_cache,
    _make_client,
    _make_ledger,
    _pages_for_chapters,
    _parse_pages,
    _print_json,
    _resolve_index,
    annotations,
    argparse,
    build_book,
    build_pages,
    build_parser,
    cmd_audit,
    cmd_batch,
    cmd_bench,
    cmd_chunk,
    cmd_compose,
    cmd_describe,
    cmd_doctor,
    cmd_eval,
    cmd_figures,
    cmd_fontcensus,
    cmd_fontmap,
    cmd_formulas,
    cmd_import,
    cmd_index,
    cmd_merge,
    cmd_models,
    cmd_ocr,
    cmd_outline,
    cmd_pages,
    cmd_plan,
    cmd_probe,
    cmd_qa,
    cmd_quota,
    cmd_release,
    cmd_report,
    cmd_review,
    cmd_run,
    cmd_search,
    cmd_show,
    cmd_stats,
    cmd_status,
    cmd_structure,
    cmd_summarize,
    cmd_text,
    cmd_verify,
    cmd_vision,
    ensure_dirs,
    estimate_profile,
    extract_document,
    format_plan,
    global_cache_path,
    importlib,
    infer_source_id,
    json,
    load_api_key,
    load_book,
    load_config,
    load_fontmap,
    load_profile,
    main,
    probe_pdf,
    profile_path,
    read_json,
    summarize,
    sys,
    utc_iso,
    work_db_path,
    write_book,
    write_json,
    write_pages,
    write_profile,
)


def cmd_chunk(cfg: Config, args: argparse.Namespace) -> int:
    from ..core.paths import book_work_dir
    from ..core.schema import validate, write_jsonl
    from ..md2chunk.chunker import chunk_book, write_chunks

    book = load_book(args.book)
    blocks = _load_blocks(args.book)
    chunks = chunk_book(
        book,
        blocks,
        target_tokens=args.target_tokens,
        max_tokens=args.max_tokens,
        config_version=args.config_version,
    )
    if not args.no_validate:
        for chunk in chunks:
            validate(chunk, "chunk.v2.json")
    write_jsonl(book_work_dir(args.book) / "chunks.v2.jsonl", chunks)
    meta = write_chunks(chunks, args.book)
    if args.json:
        _print_json(meta)
    else:
        print(f"C1 {args.book}: {meta['chunks']} chunk, 0 request")
        print(f"  types: {meta['types']}")
        print(f"  needs_review: {meta['needs_review']} | avg_tokens: {meta['avg_tokens']}")
        print(f"-> {meta['library_file']}")
    return 0


def cmd_index(cfg: Config, args: argparse.Namespace) -> int:
    from ..md2chunk.index import build_index

    book = load_book(args.book)
    chunks = _load_chunks(args.book)
    db = _index_db(book)
    meta = build_index(chunks, db)
    meta["book_id"] = args.book
    if args.json:
        _print_json(meta)
    else:
        print(f"C4 {args.book}: {meta['chunks']} chunk -> {meta['db']} (fts5={meta['fts5']})")
        print("  embedding: off (BM25/FTS5, 0 request)")
    return 0


def cmd_search(cfg: Config, args: argparse.Namespace) -> int:
    from ..core.paths import LIBRARY_DIR
    from ..md2chunk.index import search_index

    dbs: list[Path] = []
    if args.book:
        found = _resolve_index(args.book)
        if found is None:
            raise ProbeError(f"Chưa có index cho {args.book}; chạy `kb chunk` rồi `kb index`.")
        dbs = [found]
    else:
        dbs = sorted(LIBRARY_DIR.glob("*/**/index.sqlite"))
        if not dbs:
            raise ProbeError("Chưa có index nào trong library/; chạy `kb chunk` và `kb index`.")
    results: list[dict[str, Any]] = []
    for db in dbs:
        results.extend(
            search_index(
                args.query,
                db,
                k=args.k,
                subject=args.subject,
                book=args.book,
                chapter=args.chapter,
                type_=args.type,
            )
        )
    results.sort(key=lambda r: float(r.get("score", 0)))
    results = results[: args.k]
    if args.json:
        _print_json(results)
    else:
        print(f"{len(results)} kết quả cho {args.query!r} (BM25, 0 request)")
        for row in results:
            print(f"\n[{row.get('score')}] {row.get('chunk_id')}")
            print(f"  {row.get('citation')}")
            text = (row.get("text") or "").replace("\n", " ")
            print(f"  {text[:220]}")
    return 0


def cmd_show(cfg: Config, args: argparse.Namespace) -> int:
    from ..core.paths import LIBRARY_DIR
    from ..md2chunk.index import get_chunk

    chunk = None
    for db in sorted(LIBRARY_DIR.glob("*/**/index.sqlite")):
        chunk = get_chunk(db, args.chunk_id)
        if chunk:
            break
    if chunk is None:
        raise ProbeError(f"Không thấy chunk {args.chunk_id!r}. Kiểm tra `kb search`.")
    if args.json:
        _print_json(chunk)
    else:
        print(f"# {chunk.get('chunk_id')}")
        print(f"citation: {chunk.get('citation')}")
        print(f"type: {chunk.get('type')} | pages: {chunk.get('pages')} | conf: {chunk.get('confidence')}")
        print(f"flags: {chunk.get('qa_flags')}")
        print()
        print(chunk.get("text") or "")
    return 0


def cmd_outline(cfg: Config, args: argparse.Namespace) -> int:
    from ..core.paths import LIBRARY_DIR

    spec = args.target
    if "/" in spec or "\\" in spec:
        book_dir = Path(spec)
        if not book_dir.is_absolute():
            book_dir = Path.cwd() / spec
        book_file = book_dir / "book.v1.json"
        book_id = book_dir.name
    else:
        book_id = spec
        hits = sorted(LIBRARY_DIR.glob(f"*/{book_id}/book.v1.json"))
        book_file = hits[0] if hits else None
    if not book_file or not Path(book_file).exists():
        book = load_book(book_id)
    else:
        book = read_json(book_file)
    rows = []
    for chapter in book.get("chapters", []):
        number = chapter.get("number")
        if args.chapter is not None and number != args.chapter:
            continue
        rows.append(
            {
                "chapter_id": chapter.get("chapter_id"),
                "number": number,
                "title": chapter.get("title"),
                "pages": [chapter.get("page_start"), chapter.get("page_end")],
                "sections": [
                    {
                        "section_id": s.get("section_id"),
                        "title": s.get("title"),
                        "pages": [s.get("page_start"), s.get("page_end")],
                    }
                    for s in chapter.get("sections", [])
                ],
            }
        )
    if args.json:
        _print_json(rows)
    else:
        print(f"# {book.get('title') or book_id} ({book.get('book_id')})")
        for row in rows:
            label = f"Ch {row['number']}" if row["number"] else "Ch (không outline)"
            print(f"{label}: {row['title']} — tr. {row['pages'][0]}–{row['pages'][1]}")
            for s in row["sections"]:
                print(f"  {s['section_id']} {s['title']} — tr. {s['pages'][0]}–{s['pages'][1]}")
    return 0


def cmd_qa(cfg: Config, args: argparse.Namespace) -> int:
    from ..core.paths import book_work_dir
    from ..core.schema import write_json
    from ..md2chunk.qa import qa_chunks

    chunks = _load_chunks(args.book)
    report = qa_chunks(chunks)
    report["warnings"] = [
        f"{key}:{report[key]}"
        for key in ("needs_review", "low_confidence", "unresolved_glyph", "empty_text", "over_max_tokens")
        if report.get(key)
    ]
    write_json(book_work_dir(args.book) / "qa.summary.json", report)
    if args.json:
        _print_json(report)
    else:
        print(f"S8 QA {args.book}: {report['chunks']} chunk, flagged={report['flagged_chunks']}, 0 request")
        for key in ("needs_review", "low_confidence", "unresolved_glyph", "empty_text", "over_max_tokens"):
            print(f"  {key:18s} {report[key]}")
        print(f"  ok: {report['ok']} (cảnh báo trong JSON warnings)")
    return 0


def _load_qa_inputs(book_id: str, book: dict) -> tuple[list[dict] | None, dict[str, str] | None]:
    """C4(c): đọc figures.v1.jsonl + tóm tắt trong library (nếu có) cho verify/audit."""
    from ..core.paths import LIBRARY_DIR, book_work_dir
    from ..core.schema import read_jsonl

    work = book_work_dir(book_id)
    figures = None
    fig_file = work / "figures.v1.jsonl"
    if fig_file.exists():
        figures = read_jsonl(fig_file)
    summaries: dict[str, str] = {}
    subject = str(book.get("subject") or "")
    if subject:
        sdir = LIBRARY_DIR / subject / book_id / "summaries"
        if sdir.is_dir():
            for md in sorted(sdir.glob("*.md")):
                summaries[md.stem] = md.read_text(encoding="utf-8")
    return figures, (summaries or None)


def cmd_verify(cfg: Config, args: argparse.Namespace) -> int:
    from ..core.paths import book_work_dir
    from ..core.schema import write_json
    from ..md2chunk.qa import verify_book

    book = load_book(args.book)
    chunks = _load_chunks(args.book)
    figures, summaries = _load_qa_inputs(args.book, book)
    report = verify_book(
        book,
        chunks,
        source_path=str(book.get("source_path") or ""),
        check_source=not args.no_source,
        figures=figures,
        summaries=summaries,
    )
    report["warnings"] = list(report.get("problems") or [])[:20] + list(report.get("warnings") or [])
    write_json(book_work_dir(args.book) / "verify.summary.json", report)
    if args.json:
        _print_json(report)
    else:
        print(f"S8 verify {args.book}: chunks={report['chunks']}, problems={len(report['problems'])}")
        print(f"  source: {report['source']}")
        for problem in report["problems"][:20]:
            print(f"  - {problem}")
    return 0


def cmd_stats(cfg: Config, args: argparse.Namespace) -> int:
    """C6/C7: quét library, ghi catalog.json và in thống kê kho tri thức."""
    from ..core.paths import LIBRARY_DIR
    from ..core.schema import write_json

    books = []
    for book_dir in sorted(p for p in LIBRARY_DIR.glob("*/*") if p.is_dir()):
        subject = book_dir.parent.name
        book_id = book_dir.name
        book = {}
        book_file = book_dir / "book.v1.json"
        if book_file.exists():
            book = read_json(book_file)
        chunk_file = book_dir / "chunks.jsonl"
        chunks = sum(1 for line in chunk_file.read_text(encoding="utf-8").splitlines() if line.strip()) if chunk_file.exists() else 0
        books.append(
            {
                "subject": subject,
                "book_id": book_id,
                "title": book.get("title") or "",
                "lang": book.get("lang") or "",
                "status": book.get("status") or ("indexed" if chunk_file.exists() else "partial"),
                "pages": book.get("page_count"),
                "chapters": len(list(book_dir.glob("ch*.md"))),
                "chunks": chunks,
                "figures": len(list((book_dir / "figures").glob("*.png"))) if (book_dir / "figures").exists() else 0,
                "has_index": (book_dir / "index.sqlite").exists(),
            }
        )
    catalog = {
        "generated_at": utc_iso(),
        "subjects": sorted({b["subject"] for b in books}),
        "books": books,
        "totals": {
            "books": len(books),
            "chunks": sum(b["chunks"] for b in books),
            "figures": sum(b["figures"] for b in books),
        },
    }
    write_json(LIBRARY_DIR / "catalog.json", catalog)
    if args.json:
        _print_json(catalog)
    else:
        print(f"Kho tri thức: {catalog['totals']['books']} sách, {catalog['totals']['chunks']} chunk")
        for b in books:
            print(
                f"  {b['subject']}/{b['book_id']}: {b['chapters']} chương, {b['chunks']} chunk, "
                f"{b['figures']} hình, index={'x' if b['has_index'] else ' '}"
            )
        print(f"-> {LIBRARY_DIR / 'catalog.json'}")
    return 0


def cmd_report(cfg: Config, args: argparse.Namespace) -> int:
    from ..core.paths import book_work_dir

    work = book_work_dir(args.book)
    files = {}
    for name in (
        "profile.v1.json",
        "book.v1.json",
        "s3.summary.json",
        "s4.summary.json",
        "s5.summary.json",
        "s6.summary.json",
        "s6_pages.summary.json",
        "chunks.summary.json",
        "qa.summary.json",
        "verify.summary.json",
    ):
        path = work / name
        files[name] = read_json(path) if path.exists() else None
    ledger = _make_ledger(cfg)
    report = {
        "book_id": args.book,
        "work_dir": str(work),
        "artifacts": {k: (v is not None) for k, v in files.items()},
        "s3": files["s3.summary.json"],
        "s4": files["s4.summary.json"],
        "s5": files["s5.summary.json"],
        "s6": files["s6.summary.json"],
        "chunks": files["chunks.summary.json"],
        "qa": files["qa.summary.json"],
        "verify": files["verify.summary.json"],
        "quota": ledger.status(),
    }
    if args.json:
        _print_json(report)
    else:
        print(f"Report {args.book} — {work}")
        for name, present in report["artifacts"].items():
            print(f"  [{'x' if present else ' '}] {name}")
        if report["chunks"]:
            print(f"  chunks: {report['chunks']['chunks']} | types: {report['chunks']['types']}")
        if report["s6"]:
            print(f"  S6 request: {report['s6'].get('requests')} | fallback local: {report['s6'].get('fallback_local')}")
        quota = report["quota"]
        print(f"  quota: {quota['used']}/{quota['limit']} (cache hits {quota['cache_hits']})")
    return 0


def cmd_review(cfg: Config, args: argparse.Namespace) -> int:
    chunks = _load_chunks(args.book)
    flagged = [c for c in chunks if c.get("needs_review") or c.get("qa_flags")]
    if args.chapter is not None:
        flagged = [c for c in flagged if int(c.get("chapter") or 0) == args.chapter]
    if args.json:
        _print_json(flagged)
    else:
        print(f"Review {args.book}: {len(flagged)} chunk cần duyệt")
        for chunk in flagged[: args.limit]:
            print(f"  {chunk.get('chunk_id')} | {chunk.get('citation')} | {chunk.get('qa_flags')}")
    return 0


def cmd_audit(cfg: Config, args: argparse.Namespace) -> int:
    from ..core.paths import book_work_dir
    from ..core.schema import write_json
    from ..md2chunk.qa import qa_chunks, verify_book

    book = load_book(args.book)
    chunks = _load_chunks(args.book)
    qa = qa_chunks(chunks)
    figures, summaries = _load_qa_inputs(args.book, book)
    verify = verify_book(
        book, chunks, source_path=str(book.get("source_path") or ""),
        figures=figures, summaries=summaries,
    )
    work = book_work_dir(args.book)
    release_file = work / "release.v2.json"
    release = read_json(release_file) if release_file.exists() else None
    release_rows = []
    if isinstance(release, dict):
        for row in release.get("chapters", []):
            ev = ((row.get("review") or {}).get("evidence") or {}).get("v7") or {}
            release_rows.append(
                {
                    "chapter_id": row.get("chapter_id"),
                    "number": row.get("number"),
                    "status": row.get("status"),
                    "reasons": row.get("reasons") or [],
                    "v7_ok": bool((row.get("review") or {}).get("passed")),
                    "upper_bound_95": {
                        k: (ev.get(k) or {}).get("upper_bound_95") for k in ("formulas", "figures", "paragraphs")
                    },
                }
            )
    report = {
        "book_id": args.book,
        "doc_class": ((release or {}).get("review") or {}).get("doc_class"),
        "qa": qa,
        "verify": verify,
        "release": {
            "present": release is not None,
            "status": (release or {}).get("status"),
            "totals": (release or {}).get("totals"),
            "review_passed": ((release or {}).get("review") or {}).get("passed"),
            "chapters": release_rows,
        },
        "quota": _make_ledger(cfg).status(),
        "ok": qa["ok"] and verify["ok"],
        "warnings": list(verify.get("warnings") or []),
    }
    if not release:
        report["warnings"].append("release_missing")
    elif report["release"]["status"] not in ("verified", "auto_clean"):
        report["warnings"].append(f"release_{report['release']['status']}")
    write_json(work / "audit.summary.json", report)
    if args.json:
        _print_json(report)
    else:
        print(f"Audit {args.book}: ok={report['ok']} | release={report['release']['status']} ({report['doc_class']})")
        print(f"  QA flagged={qa['flagged_chunks']} | verify problems={len(verify['problems'])}")
        for row in release_rows:
            ub = row["upper_bound_95"]
            extra = f" | cận trên 95%: công thức {ub['formulas']}, hình {ub['figures']}, đoạn {ub['paragraphs']}" if row["v7_ok"] else ""
            print(f"  {row['status']:9s} {row['chapter_id']}: {', '.join(row['reasons'][:4])}{extra}")
        quota = report["quota"]
        print(f"  quota: {quota['used']}/{quota['limit']}")
    return 0


def cmd_bench(cfg: Config, args: argparse.Namespace) -> int:
    """Smoke bench vision: 1 request/trang trên crop nhỏ, ghi latency + JSON hợp lệ."""
    import time as _time

    from ..core.paths import BENCH_DIR
    from ..core.schema import write_json as _write
    from ..pdf2md.vision import crop_pdf

    profile = load_profile(args.book)
    pdf = str(profile.get("source_path") or "")
    if not pdf or not Path(pdf).exists():
        raise ProbeError(f"Không thấy PDF gốc của {args.book}: {pdf!r}")
    pages = _parse_pages(args.pages) or [int(profile.get("page_count") or 1)]
    pages = pages[: args.max_requests]
    client = _make_client(cfg)
    bench_dir = BENCH_DIR / args.book
    rows = []
    try:
        for page in pages:
            image = crop_pdf(pdf, page, None, bench_dir / f"page-{page:04d}.jpg", max_side=1024)
            started = _time.time()
            try:
                data = client.vision_json(
                    [image],
                    "Mô tả ngắn gọn nội dung trang này bằng tiếng Việt. Trả JSON "
                    '{"summary":"...","confidence":0.0,"flags":[]}',
                    stage="bench",
                )
                rows.append(
                    {
                        "page": page,
                        "ok": True,
                        "seconds": round(_time.time() - started, 2),
                        "keys": sorted(data.keys()) if isinstance(data, dict) else [],
                    }
                )
            except Exception as exc:  # noqa: BLE001
                rows.append(
                    {
                        "page": page,
                        "ok": False,
                        "seconds": round(_time.time() - started, 2),
                        "error": f"{type(exc).__name__}: {exc}"[:300],
                    }
                )
    finally:
        client.close()
    summary = {
        "book_id": args.book,
        "requests": len(rows),
        "ok": sum(1 for r in rows if r["ok"]),
        "median_seconds": sorted(r["seconds"] for r in rows)[len(rows) // 2] if rows else None,
        "rows": rows,
        "quota": _make_ledger(cfg).status(),
    }
    summary["warnings"] = [] if summary["ok"] == summary["requests"] else ["bench_requests_failed"]
    _write(bench_dir / "bench.summary.json", summary)
    if args.json:
        _print_json(summary)
    else:
        print(f"Bench {args.book}: {summary['ok']}/{summary['requests']} request ok")
        for row in rows:
            print(f"  trang {row['page']}: {row.get('seconds')}s ok={row['ok']}")
    return 0
