"""Bộ golden: chạy pipeline thật (``kb batch``) trên các case, chấm điểm theo nhóm lỗi.

Case nằm ở ``tests/golden/cases/*.json``. Nguồn PDF là:
- ``{"generator": "<tên>"}``: PDF tổng hợp sinh bằng code (chạy được ở CI, không cần file bản quyền);
- ``{"local": {"name": "...pdf", "sha256": "..."}}``: PDF thật ở máy người dùng, tìm trong ``--pdf-dir``;
  không tìm thấy thì case ở trạng thái *skipped* (không bao giờ tính là pass).

Một check có thể mang ``known_issue``: nó được kỳ vọng FAIL (lỗi đã biết, có ghi lý do). Nếu nó bắt đầu
pass thì kết quả là ``fixed`` và cổng báo lỗi, buộc gỡ dấu ``known_issue`` để không có kỳ vọng lỗi thời.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from . import synth

SCHEMA = "golden.report.v1"
CLEAN_RELEASE = ("auto_clean", "verified")
DEFAULT_CATEGORY = {
    "page_class": "class",
    "text_contains": "text",
    "text_absent": "text",
    "order": "order",
    "block_kind_not": "text",
    "figure_count": "figures",
    "figure_caption": "figures",
    "release_not_clean": "honesty",
    "release_total_min": "honesty",
    "batch_ok": "stability",
}


@dataclass
class Artifacts:
    """Dữ liệu một sách sau khi chạy pipeline."""

    book_id: str
    profile: dict[str, Any] = field(default_factory=dict)
    blocks: list[dict[str, Any]] = field(default_factory=list)
    figures: list[dict[str, Any]] = field(default_factory=list)
    release: dict[str, Any] = field(default_factory=dict)
    batch_row: dict[str, Any] = field(default_factory=dict)
    batch_errors: int = 0


def norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text or "").split())


def _page_text(art: Artifacts, page: int | None) -> str:
    rows = [b for b in art.blocks if page is None or int(b.get("page") or 0) == int(page)]
    return norm(" ".join(str(b.get("plain") or b.get("markdown") or "") for b in rows))


# ------------------------------------------------------------------ các loại check
def _page_class(art: Artifacts, c: dict[str, Any]) -> tuple[bool, str]:
    got = next((p.get("class") for p in art.profile.get("pages", []) if int(p.get("page", 0)) == int(c["page"])), None)
    return got == c["equals"], f"trang {c['page']}: class={got!r}, cần {c['equals']!r}"


def _text_contains(art: Artifacts, c: dict[str, Any]) -> tuple[bool, str]:
    ok = norm(c["text"]) in _page_text(art, c.get("page"))
    return ok, f"{'có' if ok else 'THIẾU'} {c['text']!r}" + (f" ở trang {c['page']}" if c.get("page") else "")


def _text_absent(art: Artifacts, c: dict[str, Any]) -> tuple[bool, str]:
    present = norm(c["text"]) in _page_text(art, c.get("page"))
    return not present, f"{'VẪN CÓ' if present else 'không có'} {c['text']!r}"


def _order(art: Artifacts, c: dict[str, Any]) -> tuple[bool, str]:
    text = _page_text(art, c.get("page"))
    pos = [text.find(norm(t)) for t in c["texts"]]
    if any(p < 0 for p in pos):
        missing = [t for t, p in zip(c["texts"], pos) if p < 0]
        return False, f"thiếu đoạn để xét thứ tự: {missing}"
    return pos == sorted(pos), f"vị trí các đoạn: {pos}"


def _block_kind_not(art: Artifacts, c: dict[str, Any]) -> tuple[bool, str]:
    needle = norm(c["contains"])
    rows = [
        b for b in art.blocks
        if (c.get("page") is None or int(b.get("page") or 0) == int(c["page"]))
        and needle in norm(str(b.get("plain") or ""))
    ]
    if not rows:
        return False, f"không thấy khối chứa {c['contains']!r}"
    kinds = sorted({str(b.get("kind")) for b in rows})
    return not (set(kinds) & set(c["kinds"])), f"kind={kinds}, cấm {c['kinds']}"


def _figure_count(art: Artifacts, c: dict[str, Any]) -> tuple[bool, str]:
    rows = [f for f in art.figures if c.get("page") is None or int(f.get("page") or 0) == int(c["page"])]
    n = len(rows)
    ok = c.get("min", 0) <= n <= c.get("max", 10**9)
    return ok, f"{n} hình (cần {c.get('min', 0)}..{c.get('max', 'inf')})"


def _figure_caption(art: Artifacts, c: dict[str, Any]) -> tuple[bool, str]:
    row = next((f for f in art.figures if str(f.get("number")) == str(c["number"])), None)
    if row is None:
        return False, f"không có hình số {c['number']}"
    caption = norm(str(row.get("caption") or ""))
    ok = bool(caption) and norm(c.get("contains", "")) in caption
    return ok, f"caption={caption!r}"


def _release_not_clean(art: Artifacts, c: dict[str, Any]) -> tuple[bool, str]:
    status = art.release.get("status")
    return status not in CLEAN_RELEASE, f"release={status!r}"


def _release_total_min(art: Artifacts, c: dict[str, Any]) -> tuple[bool, str]:
    totals = art.release.get("totals") or {}
    value = int(totals.get(c["field"], 0) or 0)
    return value >= int(c["min"]), f"{c['field']}={value} (cần >= {c['min']})"


def _batch_ok(art: Artifacts, c: dict[str, Any]) -> tuple[bool, str]:
    status = art.batch_row.get("status")
    return bool(art.batch_row) and status != "error" and not art.batch_errors, f"batch status={status!r}"


CHECKS: dict[str, Callable[[Artifacts, dict[str, Any]], tuple[bool, str]]] = {
    "page_class": _page_class,
    "text_contains": _text_contains,
    "text_absent": _text_absent,
    "order": _order,
    "block_kind_not": _block_kind_not,
    "figure_count": _figure_count,
    "figure_caption": _figure_caption,
    "release_not_clean": _release_not_clean,
    "release_total_min": _release_total_min,
    "batch_ok": _batch_ok,
}


def evaluate_check(art: Artifacts, check: dict[str, Any]) -> dict[str, Any]:
    fn = CHECKS.get(check["type"])
    if fn is None:
        raise ValueError(f"Loại check không biết: {check['type']!r}")
    try:
        ok, detail = fn(art, check)
    except (KeyError, TypeError, ValueError) as exc:
        ok, detail = False, f"check hỏng ({type(exc).__name__}: {exc})"
    known = check.get("known_issue")
    if known:
        status = "fixed" if ok else "known"
    else:
        status = "pass" if ok else "fail"
    return {
        "id": check["id"],
        "type": check["type"],
        "category": check.get("category") or DEFAULT_CATEGORY.get(check["type"], "other"),
        "status": status,
        "detail": detail,
        "known_issue": known,
    }


# ------------------------------------------------------------------ nạp case và nguồn PDF
def load_cases(cases_dir: Path, only: set[str] | None = None) -> list[dict[str, Any]]:
    cases = []
    for path in sorted(cases_dir.glob("*.json")):
        case = json.loads(path.read_text(encoding="utf-8"))
        case.setdefault("id", path.stem)
        if only and case["id"] not in only:
            continue
        for i, check in enumerate(case.get("checks", [])):
            check.setdefault("id", f"{case['id']}#{i + 1}")
        cases.append(case)
    ids = [c["id"] for c in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("Có case trùng id")
    return cases


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def find_local_pdf(spec: dict[str, Any], pdf_dir: Path | None) -> tuple[Path | None, str]:
    if pdf_dir is None or not pdf_dir.is_dir():
        return None, "chưa chỉ định --pdf-dir (hoặc KB_GOLDEN_PDFS)"
    want_sha = (spec.get("sha256") or "").lower()
    for path in sorted(pdf_dir.rglob("*.pdf")):
        if spec.get("name") and path.name != spec["name"] and not want_sha:
            continue
        if want_sha:
            if path.name != spec.get("name") and path.stat().st_size < 1024:
                continue
            if _sha256(path) != want_sha:
                continue
        return path, ""
    return None, f"không thấy {spec.get('name') or want_sha} trong {pdf_dir}"


def materialize(case: dict[str, Any], dest: Path, pdf_dir: Path | None) -> tuple[bool, str]:
    src = case.get("source") or {}
    if "generator" in src:
        try:
            synth.build(src["generator"], dest)
        except synth.GeneratorUnavailable as exc:
            return False, str(exc)
        return True, ""
    if "local" in src:
        path, why = find_local_pdf(src["local"], pdf_dir)
        if path is None:
            return False, why
        shutil.copyfile(path, dest)
        return True, ""
    return False, "case không có source"


# ------------------------------------------------------------------ chạy pipeline và đọc artifact
def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def run_pipeline(pdf_dir: Path, data_dir: Path, library_dir: Path, book_map: dict[str, str], *, timeout: int) -> dict[str, Any]:
    book_map_path = data_dir / "golden.book_map.json"
    data_dir.mkdir(parents=True, exist_ok=True)
    book_map_path.write_text(json.dumps(book_map), encoding="utf-8")
    env = dict(os.environ, KB_DATA=str(data_dir), KB_LIBRARY=str(library_dir), PYTHONIOENCODING="utf-8")
    cmd = [
        sys.executable, "-m", "kb", "batch", str(pdf_dir), "--subject", "golden", "--force",
        "--no-recursive", "--ocr", "off", "--book-map", str(book_map_path), "--json", "--quiet",
    ]
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    report: dict[str, Any] = {}
    try:
        report = json.loads(proc.stdout)
    except (json.JSONDecodeError, ValueError):
        pass
    return {"returncode": proc.returncode, "report": report, "stderr": proc.stderr[-800:]}


def collect(book_id: str, data_dir: Path, report: dict[str, Any]) -> Artifacts:
    work = data_dir / "work" / book_id
    row = next((b for b in report.get("books", []) if b.get("book_id") == book_id), {})
    release = _read_json(work / "release.v2.json")
    release.setdefault("totals", (row.get("release_totals") or release.get("totals") or {}))
    return Artifacts(
        book_id=book_id,
        profile=_read_json(work / "profile.v1.json"),
        blocks=_read_jsonl(work / "blocks.jsonl"),
        figures=_read_jsonl(work / "figures.v1.jsonl"),
        release=release,
        batch_row=row,
        batch_errors=int(report.get("errors") or 0) if row.get("status") == "error" else 0,
    )


# ------------------------------------------------------------------ tổng hợp
def run_golden(
    cases_dir: Path,
    *,
    pdf_dir: Path | None = None,
    only: set[str] | None = None,
    require_local: bool = False,
    timeout: int = 1800,
    keep_dir: Path | None = None,
) -> dict[str, Any]:
    cases = load_cases(cases_dir, only)
    tmp_ctx = tempfile.TemporaryDirectory(prefix="kb-golden-")
    root = Path(keep_dir) if keep_dir else Path(tmp_ctx.name)
    try:
        pdfs = root / "pdfs"
        pdfs.mkdir(parents=True, exist_ok=True)
        results: list[dict[str, Any]] = []
        runnable: dict[str, dict[str, Any]] = {}
        for case in cases:
            ok, why = materialize(case, pdfs / f"{case['id']}.pdf", pdf_dir)
            if ok:
                runnable[case["id"]] = case
            else:
                results.append({"id": case["id"], "status": "fail" if require_local and "local" in (case.get("source") or {}) else "skipped", "reason": why, "checks": []})
        run: dict[str, Any] = {"returncode": 0, "report": {}, "stderr": ""}
        if runnable:
            book_map = {f"{cid}.pdf": cid for cid in runnable}
            run = run_pipeline(pdfs, root / "data", root / "library", book_map, timeout=timeout)
        for cid, case in runnable.items():
            art = collect(cid, root / "data", run["report"])
            checks = [evaluate_check(art, c) for c in case.get("checks", [])]
            bad = [c for c in checks if c["status"] in ("fail", "fixed")]
            results.append({"id": cid, "status": "fail" if bad else "pass", "reason": "", "checks": checks})
        results.sort(key=lambda r: r["id"])
        return _summarize(results, run)
    finally:
        tmp_ctx.cleanup()


def _summarize(results: list[dict[str, Any]], run: dict[str, Any]) -> dict[str, Any]:
    cats: dict[str, dict[str, int]] = defaultdict(lambda: {"pass": 0, "fail": 0, "known": 0, "fixed": 0})
    for r in results:
        for c in r["checks"]:
            cats[c["category"]][c["status"]] += 1
    counts = {s: sum(1 for r in results if r["status"] == s) for s in ("pass", "fail", "skipped")}
    return {
        "schema": SCHEMA,
        "pipeline_returncode": run.get("returncode", 0),
        "cases": results,
        "categories": {k: dict(v) for k, v in sorted(cats.items())},
        "totals": counts,
        "ok": counts["fail"] == 0 and run.get("returncode", 0) == 0,
    }


def format_report(report: dict[str, Any]) -> str:
    lines = ["Bộ golden — kết quả theo nhóm lỗi", ""]
    lines.append(f"{'nhóm':<12}{'đạt':>6}{'hỏng':>6}{'đã biết':>9}{'đã sửa?':>9}   điểm")
    for name, c in report["categories"].items():
        scored = c["pass"] + c["fail"]
        score = f"{c['pass']}/{scored}" if scored else "-"
        lines.append(f"{name:<12}{c['pass']:>6}{c['fail']:>6}{c['known']:>9}{c['fixed']:>9}   {score}")
    lines.append("")
    for r in report["cases"]:
        mark = {"pass": "PASS", "fail": "FAIL", "skipped": "SKIP"}[r["status"]]
        lines.append(f"[{mark}] {r['id']}" + (f"  — {r['reason']}" if r.get("reason") else ""))
        for c in r["checks"]:
            if c["status"] == "pass":
                continue
            tag = {"fail": "FAIL", "known": "đã biết", "fixed": "ĐÃ SỬA, gỡ known_issue"}[c["status"]]
            extra = f" [{c['known_issue']}]" if c.get("known_issue") else ""
            lines.append(f"    {tag}: {c['id']} — {c['detail']}{extra}")
    t = report["totals"]
    lines += ["", f"Tổng: {t['pass']} case đạt, {t['fail']} hỏng, {t['skipped']} bỏ qua (thiếu PDF/phông)"]
    return "\n".join(lines)
