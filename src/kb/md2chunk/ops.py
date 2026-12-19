"""Báo cáo request theo sách/stage/ngày từ ledger (P2.5) — 0 request mạng."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..core.paths import book_work_dir, work_db_path
from ..core.schema import utc_iso, validate, write_json


def _rows(book_id: str | None) -> list[dict[str, Any]]:
    db = work_db_path("_global")
    if not Path(db).exists():
        return []
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as conn:
        conn.row_factory = sqlite3.Row
        if book_id:
            cur = conn.execute("SELECT * FROM api_calls WHERE book_id = ? ORDER BY id", (book_id,))
        else:
            cur = conn.execute("SELECT * FROM api_calls ORDER BY id")
        return [dict(r) for r in cur.fetchall()]


def build_run_summary(book_id: str | None = None, *, quota: dict[str, Any] | None = None) -> dict[str, Any]:
    """Tổng hợp api_calls: request thật (cache_hit=0, kể cả lỗi) + cache hit riêng."""
    rows = _rows(book_id)
    real = [r for r in rows if not int(r.get("cache_hit") or 0)]
    hits = [r for r in rows if int(r.get("cache_hit") or 0)]
    breakdown: dict[str, int] = {}
    by_day: dict[str, int] = {}
    by_role: dict[str, int] = {}
    by_stage_hits: dict[str, int] = {}
    models: dict[str, dict[str, Any]] = {}
    errors: dict[str, int] = {}
    tokens_in = tokens_out = 0
    cost = 0.0
    for r in real:
        stage = str(r.get("stage") or "unknown")
        breakdown[stage] = breakdown.get(stage, 0) + 1
        by_day[str(r.get("day") or "")] = by_day.get(str(r.get("day") or ""), 0) + 1
        role = str(r.get("role") or "unknown")
        by_role[role] = by_role.get(role, 0) + 1
        model = str(r.get("model") or "unknown")
        m = models.setdefault(model, {"model": model, "requests": 0, "errors": 0, "cache_hits": 0,
                                      "tokens_in": 0, "tokens_out": 0})
        m["requests"] += 1
        if not int(r.get("ok") or 0):
            m["errors"] += 1
            key = f"{r.get('error_code') or 'error'}:{r.get('http_status') or ''}:{stage}"
            errors[key] = errors.get(key, 0) + 1
        m["tokens_in"] += int(r.get("tokens_in") or 0)
        m["tokens_out"] += int(r.get("tokens_out") or 0)
        tokens_in += int(r.get("tokens_in") or 0)
        tokens_out += int(r.get("tokens_out") or 0)
        cost += float(r.get("cost") or 0.0)
    for r in hits:
        stage = str(r.get("stage") or "unknown")
        by_stage_hits[stage] = by_stage_hits.get(stage, 0) + 1
        model = str(r.get("model") or "unknown")
        m = models.setdefault(model, {"model": model, "requests": 0, "errors": 0, "cache_hits": 0,
                                      "tokens_in": 0, "tokens_out": 0})
        m["cache_hits"] += 1
    timings: dict[str, Any] = {}
    if real:
        ts = [float(r["ts"]) for r in real if r.get("ts") is not None]
        if ts:
            timings = {
                "first_ts": datetime.fromtimestamp(min(ts), timezone.utc).isoformat(timespec="seconds"),
                "last_ts": datetime.fromtimestamp(max(ts), timezone.utc).isoformat(timespec="seconds"),
                "wall_seconds": round(max(ts) - min(ts), 2),
            }
    payload: dict[str, Any] = {
        "schema_version": "run_summary.v1",
        "book_id": book_id or "_all",
        "generated_at": utc_iso(),
        "requests": len(real),
        "cache_hits": len(hits),
        "errors": len(real) - sum(1 for r in real if int(r.get("ok") or 0)),
        "breakdown": dict(sorted(breakdown.items())),
        "breakdown_cache_hits": dict(sorted(by_stage_hits.items())),
        "by_day": dict(sorted(by_day.items())),
        "by_role": dict(sorted(by_role.items())),
        "by_model": sorted(models.values(), key=lambda m: m["model"]),
        "error_counts": dict(sorted(errors.items())),
        "tokens": {"in": tokens_in, "out": tokens_out, "cost": round(cost, 6)},
        "timings": timings,
        "quota": quota or {},
        "notes": [
            "requests = mọi HTTP attempt thật (kể cả lỗi); cache hit đếm riêng, không tính vào requests.",
            "ledger không lưu thời lượng từng request; timings chỉ là khoảng tường.",
        ],
    }
    validate(payload, "run_summary.v1.json")
    return payload


def run_summary_markdown(summary: dict[str, Any]) -> str:
    q = summary.get("quota") or {}
    lines = [
        f"# Request — {summary['book_id']}",
        "",
        f"- Sinh lúc: {summary['generated_at']}",
        f"- **Request thật: {summary['requests']}** · cache hit: {summary['cache_hits']} · lỗi: {summary['errors']}",
        f"- Token vào/ra: {summary['tokens']['in']}/{summary['tokens']['out']} · cost: {summary['tokens']['cost']}",
    ]
    if q:
        lines.append(f"- Quota ledger: đã dùng {q.get('used')}/{q.get('limit')} (remaining={q.get('remaining')}, "
                     f"usable={q.get('usable')}, reset_local={q.get('reset_local')})")
    lines += ["", "## Theo ngày", "", "| Ngày UTC | Request |", "|---|---:|"]
    for day, n in summary["by_day"].items():
        lines.append(f"| {day} | {n} |")
    lines += ["", "## Theo stage", "", "| Stage | Request | Cache hit |", "|---|---:|---:|"]
    hits = summary["breakdown_cache_hits"]
    for stage in sorted(set(summary["breakdown"]) | set(hits)):
        lines.append(f"| {stage} | {summary['breakdown'].get(stage, 0)} | {hits.get(stage, 0)} |")
    lines += ["", "## Theo model", "", "| Model | Request | Lỗi | Cache hit | Token in/out |", "|---|---:|---:|---:|---|"]
    for m in summary["by_model"]:
        lines.append(f"| {m['model']} | {m['requests']} | {m['errors']} | {m['cache_hits']} | "
                     f"{m['tokens_in']}/{m['tokens_out']} |")
    if summary["error_counts"]:
        lines += ["", "## Lỗi", "", "| Khóa (error_code:http:stage) | Số lần |", "|---|---:|"]
        for k, n in summary["error_counts"].items():
            lines.append(f"| {k} | {n} |")
    if summary.get("timings"):
        lines += ["", f"Thời gian: {summary['timings']}"]
    lines += ["", "> " + " ".join(summary.get("notes") or [])] if summary.get("notes") else []
    return "\n".join(lines) + "\n"


def write_run_summary(book_id: str | None, *, quota: dict[str, Any] | None = None) -> dict[str, Any]:
    summary = build_run_summary(book_id, quota=quota)
    target_dir = book_work_dir(book_id or "_global")
    out_json = target_dir / "run_summary.v1.json"
    write_json(out_json, summary)
    qa_dir = target_dir / "_qa"
    qa_dir.mkdir(parents=True, exist_ok=True)
    (qa_dir / "requests.md").write_text(run_summary_markdown(summary), encoding="utf-8")
    return summary
