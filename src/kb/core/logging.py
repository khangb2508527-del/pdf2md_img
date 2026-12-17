"""Log console + JSONL, có che key."""
from __future__ import annotations

import json
import logging
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .paths import LOG_DIR

_SECRET = re.compile(r"sk-or-[A-Za-z0-9_\-]+")
_configured = False


def redact(text: str) -> str:
    return _SECRET.sub("sk-or-***", text)


def configure(level: str = "INFO") -> None:
    global _configured
    if _configured:
        return
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )
    _configured = True


def get_logger(name: str = "kb") -> logging.Logger:
    configure()
    return logging.getLogger(name)


def log_event(event: str, **fields: Any) -> None:
    """Ghi một dòng JSONL vào data/logs/kb-YYYYMMDD.jsonl (không ghi key/ảnh)."""
    configure()
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    record = {"ts": now.isoformat(), "event": event, **fields}
    line = redact(json.dumps(record, ensure_ascii=False, default=str))
    path = LOG_DIR / f"kb-{now.strftime('%Y%m%d')}.jsonl"
    with path.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
