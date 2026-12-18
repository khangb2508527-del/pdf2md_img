"""Nhóm lệnh import/batch, phát hành và tổng hợp."""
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


def cmd_import(cfg: Config, args: argparse.Namespace) -> int:
    from ..core.schema import validate
    from ..importers import import_document, write_import
    from ..md2chunk.chunker import chunk_book, write_chunks
    from ..md2chunk.index import build_index
    from ..md2chunk.qa import qa_chunks

    doc = import_document(
        args.file,
        book_id=args.book,
        subject=args.subject,
        title=args.title,
        lang=args.lang,
    )
    written = write_import(doc)
    payload: dict[str, Any] = {**written, "chunks": None}
    if args.chunk:
        book = written["book"]
        chunks = chunk_book(book, doc.blocks)
        for chunk in chunks:
            validate(chunk, "chunk.v2.json")
        meta = write_chunks(chunks, doc.book_id)
        index = build_index(chunks, _index_db(book))
        qa = qa_chunks(chunks)
        payload.update({"chunks": {**meta, "index": index}, "qa": qa})
    if args.json:
        _print_json(payload)
    else:
        print(f"Import {doc.book_id}: {doc.kind}, {len(doc.blocks)} block, {doc.page_count} trang/mục")
        print(f"-> {written['markdown']}")
        print(f"-> {written['book']}")
        if payload.get("chunks"):
            print(f"-> {payload['chunks']['chunks']} chunk + index BM25")
        for warning in doc.warnings:
            print(f"  cảnh báo: {warning}")
    return 0


def cmd_batch(cfg: Config, args: argparse.Namespace) -> int:
    from ..batch import batch_run

    book_map = None
    if args.book_map:
        book_map = json.loads(Path(args.book_map).read_text(encoding="utf-8"))
    report = batch_run(
        cfg,
        args.folder,
        subject=args.subject,
        recursive=not args.no_recursive,
        limit=args.limit,
        dry_run=args.dry_run,
        force=args.force,
        do_figures=not args.no_figures,
        ocr_mode=args.ocr,
        progress=not args.quiet,
        book_map=book_map,
    )
    if args.json:
        _print_json(report)
    else:
        print(
            f"Batch {report['batch_id']}: {report['files']} tệp | ok={report['ok']} "
            f"review={report['review']} lỗi={report['errors']} dùng lại={report['reused']} | {report['chunks']} chunk"
        )
        for row in report["books"]:
            print(f"  {row.get('status'):7s} {row.get('book_id'):32s} {row.get('name')}")
        print(f"-> {Path('data') / 'batch' / report['batch_id'] / 'report.md'}")
    return 0


def cmd_release(cfg: Config, args: argparse.Namespace) -> int:
    from ..pdf2md.release import load_pages, page_text_chars, release_book, write_release

    book = _load_book_any(args.book)
    blocks = _load_blocks(args.book)
    chunks = _load_chunks(args.book)
    pages = load_pages(args.book)
    page_chars = None
    source_path = book.get("source_path")
    if source_path and str(source_path).lower().endswith(".pdf") and Path(source_path).exists():
        page_chars = page_text_chars(source_path, [int(p["page"]) for p in pages if p.get("page")])
    report = release_book(
        book,
        blocks,
        chunks,
        pages=pages,
        thresholds=cfg.get("release", {}),
        page_chars=page_chars,
    )
    report["ok"] = report["status"] in ("verified", "auto_clean")
    report["warnings"] = [
        f"chapter_{row['status']}:{row.get('chapter_id')}" for row in report["chapters"]
        if row["status"] not in ("verified", "auto_clean")
    ] + ([] if report["review"]["passed"] else [f"review_{p}" for p in report["review"]["problems"]])
    paths = write_release(report, book)
    if args.json:
        _print_json(report)
    else:
        totals = report["totals"]
        print(
            f"Release {args.book}: {report['status']} | verified={totals['verified']} "
            f"auto_clean={totals['auto_clean']} flagged={totals['flagged']} errata={totals['errata']} "
            f"(cảnh báo trong JSON; exit 0 trừ khi lỗi fatal)"
        )
        for row in report["chapters"]:
            if row["status"] not in ("verified", "auto_clean"):
                print(f"  {row['status']:8s} ch{row['number']}: {', '.join(row['reasons'])}")
        print(f"-> {paths['work']}")
    return 0


def cmd_eval(cfg: Config, args: argparse.Namespace) -> int:
    from ..core.paths import BENCH_DIR
    from ..md2chunk.evaluate import evaluate_formulas, evaluate_recall, load_questions

    book = _load_book_any(args.book)
    chunks = _load_chunks(args.book)
    questions = load_questions(args.questions) if args.questions else None
    payload: dict[str, Any] = {"book_id": args.book}
    if args.only in ("all", "recall"):
        payload["recall"] = evaluate_recall(
            args.book,
            k=args.k,
            max_queries=args.max_queries,
            index_path=_index_db(book),
            questions=questions,
        )
    if args.only in ("all", "formulas"):
        payload["formulas"] = evaluate_formulas(chunks, sample=args.sample)
    out = BENCH_DIR / args.book / "eval.json"
    write_json(out, payload)
    if args.json:
        _print_json(payload)
    else:
        if "recall" in payload:
            recall = payload["recall"]
            print(
                f"Recall@{recall['k']} {args.book}: {recall['recall_at_k']:.1%} "
                f"({recall['hits']}/{recall['queries']}, mode={recall['mode']}), MRR={recall['mrr']}"
            )
        if "formulas" in payload:
            formulas = payload["formulas"]
            print(
                f"Formula structure {args.book}: {formulas['pass_rate']:.1%} "
                f"({formulas['passed']}/{formulas['sample']})"
            )
        print(f"-> {out}")
    return 0


def cmd_summarize(cfg: Config, args: argparse.Namespace) -> int:
    from ..md2chunk.summarize import summarize_book

    book = _load_book_any(args.book)
    chunks = _load_chunks(args.book)
    client = None
    try:
        if not args.offline:
            client = _make_client(cfg)
        result = summarize_book(
            book,
            chunks,
            client=client,
            offline=args.offline,
            level=args.level,
            max_requests=args.max_requests,
            progress=not args.quiet,
        )
    finally:
        if client is not None:
            client.close()
    if args.json:
        _print_json(result)
    else:
        print(
            f"Summarize {args.book}: {result['chapters']} chương, mode={result['mode']}, "
            f"{result['requests']} request"
        )
        if result.get("stopped"):
            print(f"  dừng: {result['stopped']}")
    return 0


def cmd_compose(cfg: Config, args: argparse.Namespace) -> int:
    from ..synth import compose_chapter

    sources = []
    for book_id in [s.strip() for s in args.sources.split(",") if s.strip()]:
        sources.append(_load_book_any(book_id))
    client = None
    try:
        if not args.offline:
            client = _make_client(cfg)
        audit = compose_chapter(
            sources,
            query=args.query,
            subject=args.subject,
            target_book_id=args.book,
            title=args.title,
            client=client,
            offline=args.offline,
            k=args.k,
            max_requests=args.max_requests,
        )
    finally:
        if client is not None:
            client.close()
    if args.json:
        _print_json(audit)
    else:
        print(
            f"Compose {args.book}: {audit['mode']}, {len(audit['used_chunks'])} chunk nguồn, "
            f"{len(audit['citations'])} trích dẫn, {audit['requests']} request"
        )
        if audit["invalid_citations"]:
            print(f"  trích dẫn không kiểm chứng được: {audit['invalid_citations']}")
        if audit.get("unverified_chapter_chunks"):
            print(
                "  cảnh báo: chunk từ chương chưa verified: "
                + ", ".join(audit["unverified_chapter_chunks"][:8])
            )
        print(f"-> {audit['file']}")
    return 0


def cmd_run(cfg: Config, args: argparse.Namespace) -> int:
    if args.dry_run:
        print("`kb run --dry-run` ở M0 chỉ in ước tính; dùng `kb plan` để xem chi tiết.")
        return cmd_plan(cfg, argparse.Namespace(
            profile=None, book=args.book, pdf=args.pdf, source_id=getattr(args, "source_id", None),
            sample=None, mode=args.mode, eager_figures=False, no_summaries=False,
            chapters=args.chapters, json=args.json, quiet=False,
        ))
    source_id = args.source_id or infer_source_id(args.pdf)
    book_id = args.book or cfg.book_id(source_id)
    profile = _ensure_profile(cfg, args.pdf, source_id, book_id, refresh=args.refresh)
    pdf_path = args.pdf
    if not Path(pdf_path).exists():
        pdf_path = str(profile.get("source_path") or pdf_path)
    if not args.source_id:
        source_id = str(profile.get("source_id") or source_id)
    info = cfg.book_info(source_id)
    book = build_book(
        profile,
        subject=str(info.get("subject") or args.subject or ""),
        title=str(info.get("title") or ""),
        lang=str(info.get("lang") or ""),
    )
    book_path = write_book(book, book_id)
    rows = build_pages(profile, book)
    pages_file = write_pages(rows, book_id)
    store = JobStore(work_db_path(book_id))
    store.upsert_pages(profile.get("pages", []))
    stats = book["stats"]

    blocks_path = None
    s3_summary = None
    unmapped_pairs = None
    if not args.no_text:
        from ..core.paths import book_work_dir
        from ..core.schema import write_json, write_jsonl

        mapping, _ = load_fontmap(book_id)
        text_pages = _pages_for_chapters(book, args.chapters)
        result = extract_document(
            pdf_path,
            page_numbers=text_pages,
            fontmap=mapping,
            cfg=cfg.pipeline.get("text", {}) or {},
            progress=args.progress,
        )
        result["book_id"] = book_id
        blocks_path = book_work_dir(book_id) / "blocks.jsonl"
        s3_summary = book_work_dir(book_id) / "s3.summary.json"
        write_jsonl(blocks_path, result["blocks"])
        write_json(s3_summary, {k: v for k, v in result.items() if k != "blocks"})
        unmapped_pairs = result["fontmap"]["unmapped_pairs"]
        from ..pdf2md.merge import merge_book
        from ..pdf2md.ocr import available as ocr_available
        from ..pdf2md.ocr import ocr_blocks, run_ocr

        ocr_summary = None
        scan_pages = [int(r["page"]) for r in rows if r.get("class") in ("IMAGE_ONLY", "SCAN")]
        if getattr(args, "ocr", "off") != "off" and scan_pages:
            if ocr_available():
                ocr_summary = run_ocr(
                    pdf_path, book_id=book_id, pages=scan_pages, langs=args.ocr_langs
                )
            else:
                ocr_summary = {
                    "stage": "ocr",
                    "book_id": book_id,
                    "pages": len(scan_pages),
                    "skipped": "tesseract_not_found",
                    "requests": 0,
                }
                write_json(book_work_dir(book_id) / "ocr.summary.json", ocr_summary)
                print("  OCR bỏ qua: chưa cài Tesseract (xem `kb doctor`).")
        blocks = result["blocks"] + ocr_blocks(book_id)

        merge_result = merge_book(book, blocks, chapters=_chapter_numbers(args.chapters))
        payload_merge = merge_result
        payload_chunks = None
        if getattr(args, "chunk", False):
            from ..core.schema import validate
            from ..md2chunk.chunker import chunk_book, write_chunks
            from ..md2chunk.index import build_index

            chunks = chunk_book(book, blocks)
            for chunk in chunks:
                validate(chunk, "chunk.v2.json")
            chunk_meta = write_chunks(chunks, book_id)
            index_meta = build_index(chunks, _index_db(book))
            payload_chunks = {**chunk_meta, "index": index_meta}
    else:
        payload_merge = None
        payload_chunks = None

    payload = {
        "book_id": book_id,
        "source_id": source_id,
        "pages": profile.get("page_count"),
        "chapters": stats["chapters"],
        "sections": stats["sections"],
        "orphan_pages": stats["orphan_pages"],
        "status": book["status"],
        "book": str(book_path),
        "pages_jsonl": str(pages_file),
        "blocks_jsonl": str(blocks_path) if blocks_path else None,
        "s3_summary": str(s3_summary) if s3_summary else None,
        "unmapped_font_pairs": unmapped_pairs,
        "ocr": ocr_summary if not args.no_text else None,
        "library": payload_merge,
        "chunks": payload_chunks,
        "next": "S4/S5 chạy riêng bằng `kb formulas` / `kb figures`; S6 vision cần bench + chốt allowlist.",
    }
    payload["ok"] = True
    payload["warnings"] = list(book.get("flags") or [])
    if args.json:
        _print_json(payload)
    else:
        print(
            f"Đã chạy S0→S2 cho {book_id}: {payload['pages']} trang, "
            f"{payload['chapters']} chương, orphan={payload['orphan_pages']}, status={payload['status']}"
        )
        print(f"-> {book_path}")
        print(f"-> {pages_file}")
        if blocks_path:
            print(f"-> {blocks_path} ({payload['unmapped_font_pairs']} cặp font chưa map)")
            if payload_merge:
                print(f"-> {payload_merge['directory']} ({payload_merge['chapters']} chương)")
            if payload_chunks:
                print(f"-> {payload_chunks['chunks']} chunk + index BM25 ({payload_chunks['index']['db']})")
        print(payload["next"])
    return 0
