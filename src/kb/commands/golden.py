"""``kb check-golden``: chạy bộ golden và chấm điểm theo nhóm lỗi."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from ..core.config import Config
from ..core.paths import GOLDEN_DIR
from ..golden.runner import format_report, run_golden


def cmd_check_golden(cfg: Config, args: argparse.Namespace) -> int:
    cases_dir = Path(args.cases) if args.cases else GOLDEN_DIR / "cases"
    pdf_dir_value = args.pdf_dir or os.environ.get("KB_GOLDEN_PDFS")
    only = {x.strip() for x in args.only.split(",") if x.strip()} if args.only else None
    report = run_golden(
        cases_dir,
        pdf_dir=Path(pdf_dir_value) if pdf_dir_value else None,
        only=only,
        require_local=args.require_local,
        timeout=args.timeout,
        keep_dir=Path(args.keep) if args.keep else None,
    )
    if args.out:
        Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else format_report(report))
    return 0 if report["ok"] else 1
