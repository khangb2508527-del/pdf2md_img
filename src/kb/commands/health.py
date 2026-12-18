"""Nhóm lệnh sức khỏe hệ thống: doctor, models, quota."""
from __future__ import annotations

import argparse
import importlib
import sys

from ..core.config import Config
from ..core.errors import ConfigError
from ..core.paths import ROOT, ensure_dirs
from ..providers.or_client import ORFreeClient, load_api_key


def _static_test_counts(root) -> dict[str, int]:
    """Đếm nhanh test/skip tĩnh; tránh chạy pytest lồng trong doctor."""
    import ast

    files = 0
    tests = 0
    skips = 0
    for path in sorted((root / "tests").glob("test_*.py")):
        files += 1
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                tests += 1
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for deco in node.decorator_list:
                    text = ast.unparse(deco) if hasattr(ast, "unparse") else ""
                    if "skip" in text.lower():
                        skips += 1
    return {"files": files, "test_functions": tests, "conditional_skips": skips}


def _library_counts(root) -> dict[str, int]:
    books = 0
    chunks = 0
    for chunks_file in (root / "library").glob("*/*/chunks.jsonl"):
        books += 1
        try:
            chunks += sum(1 for line in chunks_file.read_text(encoding="utf-8").splitlines() if line.strip())
        except OSError:
            continue
    return {"books": books, "chunks": chunks}



def cmd_doctor(cfg: Config, args: argparse.Namespace) -> int:
    from ..cli import VERSION, _catalog, _gate, _make_cache, _make_ledger, _print_json

    ensure_dirs()
    checks: list[tuple[str, str, bool]] = []

    py_ok = sys.version_info >= (3, 10)
    checks.append(("python", sys.version.split()[0], py_ok))
    for mod in ("pymupdf", "yaml", "httpx", "jsonschema"):
        ok = importlib.util.find_spec(mod) is not None
        checks.append((f"dep:{mod}", "ok" if ok else "missing", ok))

    # Import Office/EPUB dùng thư viện chuẩn: kiểm tra bằng chính module.
    try:
        import kb.importers  # noqa: F401

        checks.append(("importers", "docx/pptx/epub ready", True))
    except Exception as exc:  # noqa: BLE001
        checks.append(("importers", str(exc), False))

    from ..pdf2md.ocr import available as ocr_available
    from ..pdf2md.ocr import languages as ocr_languages

    if ocr_available():
        langs = ",".join(ocr_languages()) or "unknown"
        checks.append(("tesseract", langs, True))
    else:
        checks.append(("tesseract", "not installed (OCR optional)", False))

    import contextlib
    import sqlite3

    from ..core.sqlite import open_connection

    try:
        with contextlib.closing(open_connection(":memory:")) as conn:
            conn.execute("CREATE VIRTUAL TABLE t USING fts5(x)")
        checks.append(("sqlite_fts5", "ok", True))
    except sqlite3.OperationalError:
        checks.append(("sqlite_fts5", "missing", False))

    for name in ("providers.yaml", "pipeline.yaml", "books.yaml"):
        path = cfg.config_dir / name
        checks.append((f"config:{name}", str(path), path.exists()))

    key_ok = False
    key_source = "missing"
    try:
        _key, key_source = load_api_key(cfg.provider("openrouter"), cfg.root)
        key_ok = True
    except ConfigError:
        key_source = "missing"
    checks.append(("api_key", key_source, key_ok))

    catalog_error = None
    catalog = None
    try:
        catalog = _catalog(cfg, offline=args.offline, refresh=args.refresh)
        summary = catalog.summary()
        free_vision = summary.get("free_vision", 0)
        free_text = summary.get("free_text", 0)
        checks.append(("catalog", f"{summary.get('source')} / {summary.get('count')} model", True))
        checks.append(("free_vision", str(free_vision), free_vision > 0))
        checks.append(("free_text", str(free_text), free_text > 0))
    except Exception as exc:  # noqa: BLE001
        catalog_error = str(exc)
        checks.append(("catalog", "unavailable", False))

    # B6: khóa không được nằm trong cây dự án; quét bí mật trong file văn bản.
    from ..core.secrets import forbidden_key_files, scan_paths

    stray = forbidden_key_files(cfg.root)
    checks.append(("secrets:key_files", ", ".join(stray) if stray else "none", not stray))
    hits = scan_paths(
        [
            cfg.root / "src",
            cfg.root / "configs",
            cfg.root / "tests",
            cfg.root / "library",
            cfg.root / "data" / "logs",
            cfg.root / "data" / "work",
            cfg.root / "data" / "cache",
        ]
    )
    checks.append(
        (
            "secrets:scan",
            f"{len(hits)} hit" + (f" ({hits[0]['kind']})" if hits else ""),
            not hits,
        )
    )

    ledger = _make_ledger(cfg)
    status = ledger.status()
    checks.append(("ledger", f"{status['used']}/{status['limit']} used", True))

    tests = _static_test_counts(cfg.root)
    checks.append(
        (
            "tests",
            f"{tests['test_functions']} test trong {tests['files']} file, "
            f"{tests['conditional_skips']} skip có điều kiện",
            True,
        )
    )
    library = _library_counts(cfg.root)
    checks.append(("library", f"{library['books']} sách, {library['chunks']} chunk", True))

    runtime = None
    if args.online and catalog is not None:
        try:
            gate = _gate(cfg, catalog)
            client = ORFreeClient(cfg.provider("openrouter"), gate, ledger, _make_cache())
            runtime = client.sync_runtime_limit()
            client.close()
        except Exception as exc:  # noqa: BLE001
            checks.append(("online", str(exc), False))

    if args.json:
        _print_json(
            {
                "version": VERSION,
                "root": str(cfg.root),
                "checks": [{"name": n, "value": v, "ok": ok} for n, v, ok in checks],
                "catalog_error": catalog_error,
                "ledger": status,
                "runtime_limit": runtime,
                "tests": tests,
                "library": library,
            }
        )
    else:
        print(f"kb doctor v{VERSION} — root: {cfg.root}")
        for name, value, ok in checks:
            mark = "OK  " if ok else "FAIL"
            print(f"  [{mark}] {name:22s} {value}")
        if catalog_error:
            print(f"  catalog error: {catalog_error}")
        print(f"  quota: {status['used']}/{status['limit']} đã dùng, còn {status['remaining']}, "
              f"reset {status['reset_local']}")
        if runtime is not None:
            print(f"  runtime limit: {runtime}")

    core_ok = (
        py_ok
        and key_ok
        and all(
            ok
            for n, _v, ok in checks
            if n.startswith("dep:") or n.startswith("config:") or n.startswith("secrets:")
        )
    )
    return 0 if core_ok else 3


def cmd_models(cfg: Config, args: argparse.Namespace) -> int:
    from ..cli import _catalog, _print_json

    catalog = _catalog(cfg, offline=args.offline, refresh=args.refresh)
    items = catalog.all()
    if args.free:
        items = [m for m in items if m.is_free]
    if args.vision:
        items = [m for m in items if m.supports_vision]
    if args.text:
        items = [m for m in items if m.supports_text]
    items = sorted(items, key=lambda m: (not m.is_free, m.id))
    if args.json:
        _print_json([m.to_dict() for m in items])
        return 0
    print(f"Catalog: {catalog.source} | {len(items)} model khớp | free={sum(m.is_free for m in items)}")
    print(f"{'free':5s} {'ctx':>10s} {'max_out':>8s}  id")
    for m in items:
        modalities = ",".join(m.input_modalities) or "-"
        print(f"{'yes' if m.is_free else 'no':5s} {m.context_length:10d} {m.max_completion_tokens:8d}  {m.id}  [{modalities}]")
    return 0


def cmd_quota(cfg: Config, args: argparse.Namespace) -> int:
    from ..cli import _catalog, _gate, _make_cache, _make_ledger, _print_json

    ledger = _make_ledger(cfg)
    runtime = None
    if args.online:
        try:
            catalog = _catalog(cfg, offline=False)
            gate = _gate(cfg, catalog)
            client = ORFreeClient(cfg.provider("openrouter"), gate, ledger, _make_cache())
            runtime = client.sync_runtime_limit()
            client.close()
        except Exception as exc:  # noqa: BLE001
            print(f"Không đọc được hạn mức online: {exc}", file=sys.stderr)
    status = ledger.status()
    status["runtime_limit_online"] = runtime
    if args.json:
        _print_json(status)
    else:
        print(f"Ngày UTC: {status['day_utc']} | reset: {status['reset_local']}")
        print(f"Đã dùng: {status['used']} / {status['limit']} (reserve {status['reserve']})")
        print(f"Còn lại: {status['remaining']} | cache hits: {status['cache_hits']}")
        print(f"Soft stop: {status['soft_stop']} | hard stop: {status['hard_stop']}")
        if status.get("runtime_limit"):
            print(f"Runtime limit: {status['runtime_limit']} ({status.get('runtime_source')})")
        for row in status.get("by_model", []):
            print(f"  {row['model']} [{row['role']}]: {row['requests']}")
    return 0
