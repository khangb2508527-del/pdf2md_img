"""CLI `kb` — probe/S1–S8 pdf2md, C1/C4/C6 md2chunk, quota và audit."""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

from .core.cache import Cache
from .core.config import Config, load_config
from .core.errors import (
    ConfigError,
    FatalProviderError,
    KBError,
    ModelRejected,
    ProbeError,
    QuotaExhausted,
    SchemaError,
)
from .core.jobs import JobStore
from .core.ledger import Ledger
from .core.paths import (
    ensure_dirs,
    global_cache_path,
    profile_path,
    work_db_path,
)
from .core.schema import read_json, utc_iso, write_json
from .pdf2md.fontmap import load_fontmap
from .pdf2md.pack_plan import estimate_profile, format_plan
from .pdf2md.pages import build_pages, write_pages
from .pdf2md.probe import infer_source_id, load_profile, probe_pdf, summarize, write_profile
from .pdf2md.structure import build_book, load_book, write_book
from .pdf2md.textmath import extract_document
from .providers.catalog import ModelCatalog
from .providers.free_gate import FreeModelGate
from .providers.or_client import ORFreeClient, load_api_key

VERSION = "0.1.0"


# --------------------------------------------------------------------- utils
def _print_json(value: Any) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def _make_ledger(cfg: Config) -> Ledger:
    budget = cfg.budget("openrouter")
    return Ledger(work_db_path("_global"), budget)


def _make_cache() -> Cache:
    return Cache(global_cache_path())


def _catalog(cfg: Config, *, offline: bool = False, refresh: bool = False) -> ModelCatalog:
    return ModelCatalog(cfg.provider("openrouter")).load(force=refresh, network=not offline)


def _gate(cfg: Config, catalog: ModelCatalog) -> FreeModelGate:
    return FreeModelGate(catalog, cfg.provider("openrouter"))


# ------------------------------------------------------------------- doctor
def cmd_doctor(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.health import cmd_doctor as run

    return run(cfg, args)


# ------------------------------------------------------------- check-golden
def cmd_check_golden(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.golden import cmd_check_golden as run

    return run(cfg, args)


# ------------------------------------------------------------------- models
def cmd_models(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.health import cmd_models as run

    return run(cfg, args)


# -------------------------------------------------------------------- quota
def cmd_quota(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.health import cmd_quota as run

    return run(cfg, args)


# -------------------------------------------------------------------- probe
def cmd_probe(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.probe import cmd_probe as run

    return run(cfg, args)




# --------------------------------------------------------------------- plan
def cmd_plan(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.probe import cmd_plan as run

    return run(cfg, args)




# ------------------------------------------------------------------- status
def cmd_status(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.probe import cmd_status as run

    return run(cfg, args)




# ---------------------------------------------------------------------- run
def _ensure_profile(cfg: Config, pdf: str, source_id: str | None, book_id: str, *, refresh: bool = False) -> dict[str, Any]:
    if not refresh:
        try:
            profile = load_profile(book_id)
            if profile.get("pages"):
                return profile
        except ProbeError:
            pass
    profile = probe_pdf(
        pdf,
        cfg=cfg.pipeline.get("probe", {}) or {},
        source_id=source_id,
        book_id=book_id,
        progress=True,
    )
    write_profile(profile, book_id)
    return profile


def cmd_structure(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.probe import cmd_structure as run

    return run(cfg, args)




def cmd_pages(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.probe import cmd_pages as run

    return run(cfg, args)




def cmd_text(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.probe import cmd_text as run

    return run(cfg, args)




def _parse_pages(spec: str | None) -> list[int] | None:
    if not spec:
        return None
    pages: list[int] = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            pages.extend(range(int(a), int(b) + 1))
        else:
            pages.append(int(part))
    return pages


def _load_blocks(book_id: str) -> list[dict[str, Any]]:
    from .core.paths import book_work_dir
    from .pdf2md.ocr import ocr_blocks

    path = book_work_dir(book_id) / "blocks.jsonl"
    if not path.exists():
        raise ProbeError(f"Chưa có blocks.jsonl cho {book_id}; chạy `kb text` hoặc `kb run` trước.")
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    rows.extend(ocr_blocks(book_id))
    return rows


def _load_chunks(book_id: str) -> list[dict[str, Any]]:
    from .core.paths import book_work_dir

    path = book_work_dir(book_id) / "chunks.v2.jsonl"
    if not path.exists():
        raise ProbeError(f"Chưa có chunks.v2.jsonl cho {book_id}; chạy `kb chunk` trước.")
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _index_db(book: dict[str, Any]) -> Path:
    from .core.paths import LIBRARY_DIR

    subject = str(book.get("subject") or "unknown")
    book_id = str(book.get("book_id") or "book")
    return LIBRARY_DIR / subject / book_id / "index.sqlite"


def _resolve_index(book_id: str) -> Path | None:
    from .core.paths import LIBRARY_DIR

    hits = sorted(LIBRARY_DIR.glob(f"*/{book_id}/index.sqlite"))
    return hits[0] if hits else None


def cmd_chunk(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.retrieval import cmd_chunk as run

    return run(cfg, args)




def cmd_index(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.retrieval import cmd_index as run

    return run(cfg, args)




def cmd_search(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.retrieval import cmd_search as run

    return run(cfg, args)




def cmd_show(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.retrieval import cmd_show as run

    return run(cfg, args)




def cmd_outline(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.retrieval import cmd_outline as run

    return run(cfg, args)




def cmd_qa(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.retrieval import cmd_qa as run

    return run(cfg, args)




def cmd_verify(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.retrieval import cmd_verify as run

    return run(cfg, args)




def cmd_stats(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.retrieval import cmd_stats as run

    return run(cfg, args)




def cmd_report(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.retrieval import cmd_report as run

    return run(cfg, args)




def cmd_review(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.retrieval import cmd_review as run

    return run(cfg, args)




def cmd_audit(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.retrieval import cmd_audit as run

    return run(cfg, args)




def cmd_bench(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.retrieval import cmd_bench as run

    return run(cfg, args)




def _make_client(cfg: Config):
    from .providers.routed import build_routed_client

    catalog = _catalog(cfg, offline=False)
    gate = _gate(cfg, catalog)
    return build_routed_client(
        cfg, _make_ledger(cfg), _make_cache(), catalog=catalog, gate=gate
    )


def cmd_vision(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.formulas import cmd_vision as run

    return run(cfg, args)




def cmd_describe(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.formulas import cmd_describe as run

    return run(cfg, args)




def cmd_formulas(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.formulas import cmd_formulas as run

    return run(cfg, args)




def cmd_figures(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.formulas import cmd_figures as run

    return run(cfg, args)




def cmd_merge(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.formulas import cmd_merge as run

    return run(cfg, args)




def cmd_fontmap(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.formulas import cmd_fontmap as run

    return run(cfg, args)




def cmd_fontcensus(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.formulas import cmd_fontcensus as run

    return run(cfg, args)




def cmd_ocr(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.formulas import cmd_ocr as run

    return run(cfg, args)




def cmd_import(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.release_ops import cmd_import as run

    return run(cfg, args)




def cmd_batch(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.release_ops import cmd_batch as run

    return run(cfg, args)




def cmd_release(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.release_ops import cmd_release as run

    return run(cfg, args)




def cmd_eval(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.release_ops import cmd_eval as run

    return run(cfg, args)




def cmd_summarize(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.release_ops import cmd_summarize as run

    return run(cfg, args)




def cmd_compose(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.release_ops import cmd_compose as run

    return run(cfg, args)




def _load_book_any(book_id: str) -> dict[str, Any]:
    from .core.paths import LIBRARY_DIR

    for path in sorted(LIBRARY_DIR.glob(f"*/{book_id}/book.v1.json")):
        return read_json(path)
    return load_book(book_id)


def _chapter_numbers(spec: str | None) -> set[int] | None:
    if not spec:
        return None
    nums: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            nums.update(range(int(a), int(b) + 1))
        else:
            nums.add(int(part))
    return nums


def _pages_for_chapters(book: dict[str, Any], spec: str | None) -> list[int] | None:
    nums = _chapter_numbers(spec)
    if nums is None:
        return None
    pages: set[int] = set()
    for chapter in book.get("chapters", []):
        number = chapter.get("number")
        if number in nums:
            pages.update(range(int(chapter["page_start"]), int(chapter["page_end"]) + 1))
    return sorted(pages)


def cmd_run(cfg: Config, args: argparse.Namespace) -> int:
    from .commands.release_ops import cmd_run as run

    return run(cfg, args)




# ---------------------------------------------------------------- argparse
def build_parser() -> argparse.ArgumentParser:
    from .commands.parser import build_parser as _build_parser

    return _build_parser()


def main(argv: list[str] | None = None) -> int:
    # Windows console mặc định cp1252; ép UTF-8 để in tiếng Việt/JSON.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        cfg = load_config()
        return int(args.func(cfg, args) or 0)
    except QuotaExhausted as exc:
        print(f"Hết ngân sách: {exc}", file=sys.stderr)
        return 2
    except (ConfigError, FatalProviderError, ModelRejected) as exc:
        print(f"Lỗi cấu hình/provider: {exc}", file=sys.stderr)
        return 3
    except (ProbeError, SchemaError) as exc:
        print(f"Lỗi dữ liệu: {exc}", file=sys.stderr)
        return 4
    except KBError as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 4
    except KeyboardInterrupt:
        print("Dừng.", file=sys.stderr)
        return 130


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
