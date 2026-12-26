"""Nhóm lệnh đầu vào: probe, plan, status, structure, pages, text."""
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


def cmd_probe(cfg: Config, args: argparse.Namespace) -> int:
    source_id = args.source_id or infer_source_id(args.pdf)
    book_id = args.book or cfg.book_id(source_id)
    probe_cfg = dict(cfg.pipeline.get("probe", {}) or {})
    if args.sample:
        probe_cfg["sample"] = args.sample
    profile = probe_pdf(
        args.pdf,
        cfg=probe_cfg,
        source_id=source_id,
        book_id=book_id,
        sample=args.sample,
        skip_drawings=True if args.no_drawings else None,
        progress=not args.quiet,
    )
    path = None
    if not args.no_save:
        path = write_profile(profile, book_id)
        store = JobStore(work_db_path(book_id))
        store.upsert_pages(profile.get("pages", []))
        if args.out:
            write_json(args.out, profile)
    if args.json:
        _print_json(profile)
    else:
        print(summarize(profile))
        if path:
            print(f"-> {path}")
        if args.out:
            print(f"-> {args.out}")
    return 0


def cmd_plan(cfg: Config, args: argparse.Namespace) -> int:
    if args.profile:
        profile = read_json(args.profile)
    elif args.book:
        profile = load_profile(args.book)
    else:
        source_id = args.source_id or infer_source_id(args.pdf)
        book_id = args.book or cfg.book_id(source_id)
        profile = probe_pdf(
            args.pdf,
            cfg=cfg.pipeline.get("probe", {}) or {},
            source_id=source_id,
            book_id=book_id,
            sample=args.sample,
            progress=not args.quiet,
        )
    mode = args.mode or "hybrid"
    plan = estimate_profile(
        profile,
        cfg.pipeline,
        mode=mode,
        eager_figures=args.eager_figures,
        include_summaries=not args.no_summaries,
    )
    if args.chapters:
        plan.setdefault("notes", []).append(f"Chưa lọc theo chương ở M0 (yêu cầu: {args.chapters}); số liệu là toàn sách.")
    if args.json:
        _print_json(plan)
    else:
        print(format_plan(plan))
        print("Lưu ý: plan luôn là dry-run, 0 request. S6 vision chỉ mở sau bench + chốt allowlist.")
    return 0


def cmd_status(cfg: Config, args: argparse.Namespace) -> int:
    book = args.book
    db = work_db_path(book)
    if not db.exists():
        payload = {"book_id": book, "exists": False, "pages": 0, "jobs": {}}
        if args.json:
            _print_json(payload)
        else:
            print(f"Chưa có work.sqlite cho {book}: {db}")
        return 0
    store = JobStore(db)
    status = store.status()
    status["book_id"] = book
    status["exists"] = True
    status["db"] = str(db)
    status["quota"] = _make_ledger(cfg).status()
    if args.json:
        _print_json(status)
    else:
        print(f"Sách: {book} | pages: {status.get('pages', 0)}")
        for cls, count in (status.get("classes") or {}).items():
            print(f"  {cls:14s} {count}")
        print(f"Jobs: {status.get('jobs', {})}")
        print(f"Quota: {status['quota']['used']}/{status['quota']['limit']}")
    return 0


def cmd_structure(cfg: Config, args: argparse.Namespace) -> int:
    profile = load_profile(args.book)
    info = cfg.book_info(str(profile.get("source_id") or ""))
    book = build_book(
        profile,
        subject=str(info.get("subject") or args.subject or ""),
        title=str(info.get("title") or args.title or ""),
        lang=str(info.get("lang") or args.lang or ""),
    )
    path = write_book(book, args.book)
    if args.json:
        _print_json(book)
    else:
        stats = book["stats"]
        print(
            f"S1 {book['book_id']}: {stats['parts']} part, {stats['chapters']} chương, "
            f"{stats['sections']} mục, {stats['mapped_pages']} trang, "
            f"orphan={stats['orphan_pages']}, status={book['status']}"
        )
        print(f"-> {path}")
    return 0 if book["status"] != "flagged" else 4


def cmd_pages(cfg: Config, args: argparse.Namespace) -> int:
    profile = load_profile(args.book)
    book = None
    if not args.no_book:
        book = load_book(args.book)
    rows = build_pages(profile, book)
    path = write_pages(rows, args.book)
    store = JobStore(work_db_path(args.book))
    store.upsert_pages(profile.get("pages", []))
    if args.json:
        _print_json(rows)
    else:
        from collections import Counter

        counts = Counter(r["class"] for r in rows)
        flagged = sum(1 for r in rows if r["flags"])
        print(f"S2 {args.book}: {len(rows)} trang | flagged={flagged}")
        for cls, count in counts.most_common():
            print(f"  {cls:14s} {count:5d}")
        print(f"-> {path}")
    return 0


def cmd_text(cfg: Config, args: argparse.Namespace) -> int:
    import pymupdf

    from ..core.paths import book_work_dir
    from ..core.schema import read_json, read_jsonl, write_json, write_jsonl
    from ..core.provenance import artifact_fingerprint, merge_page_scoped_rows

    profile = load_profile(args.book)
    pdf = str(profile.get("source_path") or "")
    if not pdf or not Path(pdf).exists():
        raise ProbeError(f"Không thấy PDF gốc của {args.book}: {pdf!r}")
    source_sha256 = str(profile.get("source_sha256") or "")
    mapping, map_meta = load_fontmap(args.book)
    text_config = cfg.text_cfg(args.book)
    stage_fingerprint = artifact_fingerprint(
        "text",
        config={"text": text_config, "fontmap": mapping, "pymupdf_version": pymupdf.VersionBind},
        version="text-extractor-v1",
    )
    page_numbers = None
    if args.pages:
        page_numbers = []
        for part in args.pages.split(","):
            part = part.strip()
            if "-" in part:
                a, b = part.split("-", 1)
                page_numbers.extend(range(int(a), int(b) + 1))
            elif part:
                page_numbers.append(int(part))
    result = extract_document(
        pdf,
        page_numbers=page_numbers,
        fontmap=mapping,
        cfg=text_config,
        progress=args.progress,
    )
    result["book_id"] = args.book
    result["fontmap_meta"] = map_meta
    result["source_sha256"] = source_sha256
    result["stage_fingerprint"] = stage_fingerprint
    work = book_work_dir(args.book)
    blocks_path = work / "blocks.jsonl"
    summary_path = work / "s3.summary.json"
    old_summary = read_json(summary_path) if summary_path.exists() else {}
    old_blocks = read_jsonl(blocks_path) if blocks_path.exists() else []
    result["blocks"] = merge_page_scoped_rows(
        old_blocks,
        result["blocks"],
        selected_pages=page_numbers,
        source_sha256=source_sha256,
        previous_source_sha256=old_summary.get("source_sha256"),
        stage_fingerprint=stage_fingerprint,
        previous_stage_fingerprint=old_summary.get("stage_fingerprint"),
    )
    write_jsonl(blocks_path, result["blocks"])
    write_json(summary_path, {k: v for k, v in result.items() if k != "blocks"})
    if args.json:
        _print_json({k: v for k, v in result.items() if k != "blocks"})
    else:
        kinds: dict[str, int] = {}
        for block in result["blocks"]:
            kinds[block["kind"]] = kinds.get(block["kind"], 0) + 1
        print(
            f"S3 {args.book}: {len(result['blocks'])} khối từ {len(result['selected_pages'])} trang, "
            f"header/footer lặp={result['headers_footers']['count']}"
        )
        print("  " + ", ".join(f"{k}={v}" for k, v in sorted(kinds.items())))
        print(
            f"  Font map: {map_meta.get('source')} ({map_meta.get('confidence')}); "
            f"cặp chưa map={result['fontmap']['unmapped_pairs']}"
        )
        for page, flags in list(result["page_flags"].items())[:10]:
            print(f"  cờ trang {page}: {', '.join(flags)}")
        print(f"-> {blocks_path}")
        print(f"-> {summary_path}")
    return 0 if result["fontmap"]["unmapped_pairs"] == 0 else 4
