"""Nhóm lệnh công thức/hình/vision/font/OCR."""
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


def cmd_vision(cfg: Config, args: argparse.Namespace) -> int:
    from ..core.paths import book_work_dir
    from ..pdf2md.vision import run_equations, run_pages

    profile = load_profile(args.book)
    pdf = str(profile.get("source_path") or "")
    if not pdf or not Path(pdf).exists():
        raise ProbeError(f"Không thấy PDF gốc của {args.book}: {pdf!r}")
    pages = _parse_pages(args.pages)
    if args.mode == "pages" and not pages:
        pages_file = book_work_dir(args.book) / "pages.jsonl"
        if pages_file.exists():
            rows = [json.loads(line) for line in pages_file.read_text(encoding="utf-8").splitlines() if line.strip()]
            pages = [int(r["page"]) for r in rows if r.get("class") in ("IMAGE_ONLY", "SCAN")]
        if not pages:
            print("Không có trang IMAGE_ONLY/SCAN để chạy vision.")
            return 0
    client = _make_client(cfg)
    try:
        if args.mode == "pages":
            result = run_pages(
                pdf,
                book_id=args.book,
                client=client,
                page_numbers=pages or [],
                max_requests=args.max_requests,
                progress=args.progress,
            )
        else:
            result = run_equations(
                pdf,
                book_id=args.book,
                client=client,
                page_numbers=pages,
                max_requests=args.max_requests,
                crops_per_request=args.crops_per_request,
                progress=args.progress,
            )
    finally:
        client.close()
    blocks = None
    if args.write_blocks and args.mode == "pages":
        from ..pdf2md.vision import write_page_blocks

        blocks = write_page_blocks(args.book)
    if args.json:
        _print_json({"result": result, "blocks": blocks})
    else:
        print(f"S6 {args.mode} {args.book}: {result.get('requests', 0)} request, 0 đồng.")
        for key in ("total_candidates", "done_before", "todo_before", "done_after", "failed", "empty", "fallback_local", "requested"):
            if key in result:
                print(f"  {key:16s} {result[key]}")
        if blocks:
            print(f"  -> {blocks['blocks']} block trang scan: {blocks['output']}")
        print(f"-> {result.get('output')}")
    return 0


def cmd_describe(cfg: Config, args: argparse.Namespace) -> int:
    from ..core.paths import book_work_dir
    from ..pdf2md.vision import describe_figure

    work = book_work_dir(args.book)
    figures_file = work / "figures.v1.jsonl"
    if not figures_file.exists():
        raise ProbeError(f"Chưa có figures.v1.jsonl cho {args.book}; chạy `kb figures` trước.")
    figures = [json.loads(line) for line in figures_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    target = str(args.figure or "").replace("fig-", "").replace("fig_", "")
    figure = next((f for f in figures if str(f.get("number")) == target or str(f.get("fig_id", "")).endswith(target)), None)
    if figure is None:
        raise ProbeError(f"Không thấy hình {args.figure!r} trong {figures_file}")
    image = work / str(figure["file"])
    client = _make_client(cfg)
    try:
        data = describe_figure(client, image, caption=str(figure.get("caption") or ""))
    finally:
        client.close()
    out_path = work / "descriptions.v1.jsonl"
    row = {
        "fig_id": figure.get("fig_id"),
        "page": figure.get("page"),
        "number": figure.get("number"),
        **data,
        "generated_at": utc_iso(),
    }
    with out_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    if args.json:
        _print_json(row)
    else:
        print(f"{figure.get('fig_id')}: {row.get('description', '')}")
    return 0


def cmd_formulas(cfg: Config, args: argparse.Namespace) -> int:
    from collections import Counter

    import pymupdf

    from ..core.paths import book_work_dir
    from ..core.schema import read_json, read_jsonl, write_json, write_jsonl
    from ..core.provenance import artifact_fingerprint, merge_page_scoped_rows
    from ..pdf2md.equations import extract_equations

    profile = load_profile(args.book)
    pdf = str(profile.get("source_path") or "")
    if not pdf or not Path(pdf).exists():
        raise ProbeError(f"Không thấy PDF gốc của {args.book}: {pdf!r}")
    source_sha256 = str(profile.get("source_sha256") or "")
    page_numbers = _parse_pages(args.pages)
    mapping, fontmap_meta = load_fontmap(args.book)
    stage_fingerprint = artifact_fingerprint(
        "formulas",
        config={"fontmap": mapping, "pymupdf_version": pymupdf.VersionBind},
        version="equation-extractor-v1",
    )
    result = extract_equations(
        pdf,
        book_id=args.book,
        page_numbers=page_numbers,
        fontmap=mapping,
    )
    result["fontmap"] = fontmap_meta
    work = book_work_dir(args.book)
    path = work / "equations.v1.jsonl"
    summary = work / "s4.summary.json"
    old_summary = read_json(summary) if summary.exists() else {}
    old_equations = read_jsonl(path) if path.exists() else []
    updated_equations = [
        {**row, "source_sha256": source_sha256, "stage_fingerprint": stage_fingerprint}
        for row in result["equations"]
    ]
    equations = merge_page_scoped_rows(
        old_equations,
        updated_equations,
        selected_pages=page_numbers,
        source_sha256=source_sha256,
        previous_source_sha256=old_summary.get("source_sha256"),
        stage_fingerprint=stage_fingerprint,
        previous_stage_fingerprint=old_summary.get("stage_fingerprint"),
    )
    result["equations"] = equations
    result["total"] = len(equations)
    result["by_kind"] = dict(Counter(str(row.get("kind")) for row in equations))
    result["by_priority"] = dict(Counter(str(row.get("priority")) for row in equations))
    result["source_sha256"] = source_sha256
    result["stage_fingerprint"] = stage_fingerprint
    result["partial_update"] = page_numbers is not None
    write_jsonl(path, equations)
    write_json(summary, {k: v for k, v in result.items() if k != "equations"})
    if args.json:
        _print_json({k: v for k, v in result.items() if k != "equations"})
    else:
        print(
            f"S4 {args.book}: {result['total']} công thức khó trên {len(result['selected_pages'])} trang, 0 request"
        )
        print(f"  kind: {result['by_kind']}")
        print(f"  priority: {result['by_priority']}")
        print(f"-> {path}")
        print(f"-> {summary}")
    return 0


def cmd_figures(cfg: Config, args: argparse.Namespace) -> int:
    from ..pdf2md.figures import extract_figures

    profile = load_profile(args.book)
    pdf = str(profile.get("source_path") or "")
    if not pdf or not Path(pdf).exists():
        raise ProbeError(f"Không thấy PDF gốc của {args.book}: {pdf!r}")
    result = extract_figures(
        pdf,
        book_id=args.book,
        page_numbers=_parse_pages(args.pages),
        dpi=int(args.dpi),
        write_files=not args.no_write,
    )
    if args.json:
        _print_json(result)
    else:
        print(
            f"S5 {args.book}: {result['figures']} hình có caption / {result['pages']} trang, "
            f"caption mồ côi={result['captions_orphan']}, hình không caption={result['figures_without_caption']}"
        )
    return 0


def cmd_merge(cfg: Config, args: argparse.Namespace) -> int:
    from ..core.paths import book_work_dir
    from ..pdf2md.merge import merge_book

    book = load_book(args.book)
    blocks_path = book_work_dir(args.book) / "blocks.jsonl"
    if not blocks_path.exists():
        raise ProbeError(f"Chưa có blocks.jsonl cho {args.book}; chạy `kb text` hoặc `kb run` trước.")
    blocks = _load_blocks(args.book)
    chapters = None
    if args.chapters:
        chapters = set()
        for part in args.chapters.split(","):
            part = part.strip()
            if "-" in part:
                a, b = part.split("-", 1)
                chapters.update(range(int(a), int(b) + 1))
            elif part:
                chapters.add(int(part))
    result = merge_book(book, blocks, chapters=chapters)
    if args.json:
        _print_json(result)
    else:
        print(f"S7 {args.book}: {result['chapters']} chương -> {result['directory']}")
        for path in result["files"][:10]:
            print(f"  {path}")
    return 0


def cmd_fontmap(cfg: Config, args: argparse.Namespace) -> int:
    from ..core.paths import CONFIG_DIR
    from ..pdf2md.fontcensus import census_for_book, suggested_yaml
    from ..pdf2md.fontmap import load_fontmap

    if args.action == "suggest":
        result = census_for_book(args.book, max_pages=args.max_pages)
        mapping, _meta = load_fontmap(args.book)
        text = suggested_yaml(args.book, census=result, mapping=mapping)
        out_dir = CONFIG_DIR / "fontmaps"
        out_dir.mkdir(parents=True, exist_ok=True)
        target = out_dir / f"{args.book}.suggested.yaml"
        target.write_text(text, encoding="utf-8")
        print(f"Đã ghi gợi ý font map: {target}")
        print(f"  {result['fontmap']['source']} | {len(result['unmapped'])} cặp chưa map")
        print("Chỉ các cặp đã kiểm chứng mới được chép sang file map chính thức.")
        return 0
    if args.action != "calibrate":
        print("Dùng: kb fontmap calibrate <book> [--pairs pairs.json]")
        print("      kb fontmap suggest <book> [--max-pages N]")
        return 2
    pairs_path = Path(args.pairs) if args.pairs else None
    if pairs_path is None:
        default = Path("data") / "fontcensus" / f"{args.book}.pairs.json"
        if default.exists():
            pairs_path = default
    if not pairs_path or not pairs_path.exists():
        raise ProbeError(
            "Cần --pairs trỏ tới file pairs.json của fontcensus "
            "(hoặc chạy `kb fontcensus <pdf> --suggest` trước)."
        )
    from ..core.schema import sha256_file

    profile = load_profile(args.book)
    source_path = str(profile.get("source_path") or "")
    expected_sha = str(profile.get("source_sha256") or "")
    if not source_path or not Path(source_path).is_file() or not expected_sha:
        raise ProbeError("Chưa có profile nguồn hợp lệ; chạy kb probe trước khi calibrate font map.")
    if sha256_file(source_path) != expected_sha:
        raise ProbeError("PDF nguồn đã thay đổi so với profile; chạy kb probe và fontcensus lại trước khi calibrate.")

    census_path = pairs_path.with_name(pairs_path.name.removesuffix(".pairs.json") + ".census.json")
    if not census_path.is_file():
        raise ProbeError(
            f"Không thấy census metadata đi kèm {pairs_path}; không thể xác minh nguồn. "
            "Chạy kb fontcensus <book> để tạo cặp .pairs.json + .census.json."
        )
    census = read_json(census_path)
    if (
        str(census.get("source_sha256") or "") != expected_sha
        or str(census.get("pdf") or "") != str(Path(source_path).resolve())
    ):
        raise ProbeError("Pairs/census không thuộc PDF đang active; chạy lại kb fontcensus cho sách hiện tại.")

    pairs = json.loads(pairs_path.read_text(encoding="utf-8"))
    expected_pairs = [
        [row["font"], row["char"], row["count"]]
        for row in census.get("pairs", [])
    ]
    if pairs != expected_pairs:
        raise ProbeError("Pairs JSON không khớp census metadata; không calibrate từ dữ liệu đã bị thay đổi.")
    if sha256_file(source_path) != expected_sha:
        raise ProbeError("PDF nguồn đã thay đổi trong lúc calibrate; chạy lại probe và fontcensus.")
    grouped: dict[str, list[tuple[str, int]]] = {}
    for item in pairs:
        font, ch, count = item[0], item[1], int(item[2])
        grouped.setdefault(str(font), []).append((str(ch), count))
    out_dir = CONFIG_DIR / "fontmaps"
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{args.book}.suggested.yaml"
    lines = [
        "# Gợi ý từ fontcensus; KHÔNG tự động xác nhận. Điền LaTeX vào 'map' sau khi duyệt.",
        f'schema_version: "2026-12-12.1"',
        f"book_id: {args.book}",
        f"source_sha256: {expected_sha}",
        "confidence: suggested",
        "map:",
    ]
    total = 0
    for font in sorted(grouped):
        chars = sorted(grouped[font], key=lambda kv: -kv[1])[:40]
        total += len(chars)
        lines.append(f"  {json.dumps(font)}:")
        for ch, count in chars:
            if not ch.strip():
                continue
            lines.append(f"    {json.dumps(ch)}: '?  # {count} ký tự'")
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Đã ghi gợi ý font map: {target} ({len(grouped)} font, {total} cặp)")
    print("Chỉ các cặp đã kiểm chứng mới được chép sang file map chính thức.")
    return 0


def cmd_fontcensus(cfg: Config, args: argparse.Namespace) -> int:
    from ..pdf2md.fontcensus import census_for_book, census_pdf, write_census

    target = str(args.target)
    if target.lower().endswith(".pdf"):
        result = census_pdf(
            target,
            pages=_parse_pages(args.pages),
            max_pages=args.max_pages,
            include_plain=args.include_plain,
        )
        paths = write_census(result, Path(target).stem)
        if args.suggest:
            from ..pdf2md.fontcensus import suggested_yaml
            from ..pdf2md.fontmap import load_fontmap

            name = args.book or Path(target).stem
            mapping, _ = load_fontmap(name)
            out = Path("configs") / "fontmaps" / f"{name}.suggested.yaml"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(suggested_yaml(name, census=result, mapping=mapping), encoding="utf-8")
            paths["suggested"] = str(out)
    else:
        result = census_for_book(target, max_pages=args.max_pages)
        paths = result.get("paths") or {}
        if args.suggest:
            from ..pdf2md.fontcensus import suggested_yaml

            out = Path("configs") / "fontmaps" / f"{target}.suggested.yaml"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(suggested_yaml(target, census=result, mapping={}), encoding="utf-8")
            paths["suggested"] = str(out)
    pairs = result.get("pairs") or []
    unmapped = result.get("unmapped")
    if args.json:
        _print_json({**{k: v for k, v in result.items() if k not in ("pairs", "contexts")}, "paths": paths})
    else:
        print(f"Font census: {result.get('pages_scanned')} trang, {len(pairs)} cặp font/ký tự")
        for row in pairs[:20]:
            print(f"  {row['font']:22s} {row['char']!r:8s} x{row['count']}")
        if unmapped is not None:
            print(f"  chưa map (font ký hiệu/đã có map): {len(unmapped)} cặp")
        for name, path in paths.items():
            print(f"-> {path}")
    return 0


def cmd_ocr(cfg: Config, args: argparse.Namespace) -> int:
    from ..pdf2md.ocr import run_ocr

    profile = load_profile(args.book)
    pdf = str(profile.get("source_path") or "")
    if not pdf or not Path(pdf).exists():
        raise ProbeError(f"Không thấy PDF gốc của {args.book}: {pdf!r}")
    summary = run_ocr(
        pdf,
        book_id=args.book,
        pages=_parse_pages(args.pages),
        langs=args.langs,
        dpi=args.dpi,
        psm=args.psm,
        max_pages=args.max_pages,
        progress=not args.quiet,
    )
    if args.json:
        _print_json(summary)
    else:
        print(
            f"OCR {args.book}: {summary.get('pages', 0)} trang, "
            f"{summary.get('blocks', 0)} block, 0 request"
        )
        for key in ("done_before", "todo_before", "done_after", "failed", "empty", "langs"):
            if key in summary:
                print(f"  {key:12s} {summary[key]}")
    return 0
