#!/usr/bin/env python3
"""Sinh dashboard HTML tự chứa để theo dõi pipeline và mô tả toàn bộ dự án.

Đọc artifact cục bộ (0 request mạng), ghi:
- ``dashboard.html`` ở gốc dự án (mở trực tiếp bằng trình duyệt),
- ``data/bench/dashboard_data.json`` (snapshot dữ liệu đã dùng).

Chạy: ``python tools/dashboard.py``
"""
from __future__ import annotations

import ast
import json
import os
import platform
import re
import sqlite3
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

TEMPLATE = ROOT / "tools" / "dashboard_template.html"
OUT_HTML = ROOT / "dashboard.html"
OUT_DATA = ROOT / "data" / "bench" / "dashboard_data.json"

SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".mypy_cache", "node_modules"}
SECRET_NAMES = {"api.txt", ".env", ".openrouter_key"}

WORK_STAGE = {
    "profile.v1.json": "S0 probe",
    "book.v1.json": "S1 structure",
    "pages.jsonl": "S2 pages",
    "blocks.jsonl": "S3 text",
    "equations.v1.jsonl": "S4 formulas",
    "figures.v1.jsonl": "S5 figures",
    "vision.v1.jsonl": "S6 vision",
    "qa.summary.json": "S8 QA",
    "verify.summary.json": "S8 verify",
    "audit.summary.json": "S8 audit",
    "release.v1.json": "S8 release v1",
    "release.v2.json": "S8 release",
    "chunks.v2.jsonl": "C1 chunk",
    "recall.summary.json": "Eval recall",
    "chunk_id_migration.json": "Migration id",
    "fontcensus.summary.json": "Font census",
    "summaries.summary.json": "M6 summarize",
    "s6.summary.json": "S6 vision",
    "run_ch1_2.json": "Run log",
}


def read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def read_lines(path: Path) -> list[dict]:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def count_lines(path: Path) -> int:
    try:
        with path.open("rb") as fh:
            return sum(1 for line in fh if line.strip())
    except FileNotFoundError:
        return 0


def size_of(path: Path) -> int:
    try:
        return path.stat().st_size
    except FileNotFoundError:
        return 0


def mtime(path: Path) -> str:
    try:
        return datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")
    except FileNotFoundError:
        return ""


def rel(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        return str(path)


def dir_stats(path: Path) -> tuple[int, int]:
    files = 0
    total = 0
    if not path.exists():
        return 0, 0
    for base, dirs, names in os.walk(path):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in names:
            if name.lower() in SECRET_NAMES:
                continue
            fp = Path(base) / name
            try:
                total += fp.stat().st_size
                files += 1
            except OSError:
                continue
    return files, total


def pct(value: float, digits: int = 1) -> str:
    return f"{value * 100:.{digits}f}%".replace(".", ",")


def collect_books(catalog: dict, ledger: dict) -> list[dict]:
    before_metrics = {b["book_id"]: b for b in (read_json(ROOT / "data/bench/before/metrics.json", {}) or {}).get("books", [])}
    after_metrics = {b["book_id"]: b for b in (read_json(ROOT / "data/bench/after/metrics.json", {}) or {}).get("books", [])}

    books = []
    for entry in catalog.get("books", []):
        bid = entry["book_id"]
        subject = entry.get("subject") or "unknown"
        work = ROOT / "data" / "work" / bid
        lib = ROOT / "library" / subject / bid

        rows = read_lines(work / "chunks.v2.jsonl")
        glyph_chunks = 0
        clean = 0
        fonts = Counter()
        conf_sum = 0.0
        for row in rows:
            text = str(row.get("text") or "")
            has_glyph = "⟦" in text
            if has_glyph:
                glyph_chunks += 1
                for name in re.findall(r"⟦([^:⟧]+):", text):
                    fonts[name] += 1
            conf = float(row.get("confidence") or 0)
            conf_sum += conf
            if not has_glyph and not row.get("needs_review") and conf >= 0.7:
                clean += 1

        qa = read_json(work / "qa.summary.json", {}) or {}
        release = read_json(work / "release.v2.json", {}) or {}
        totals = release.get("totals", {}) or {}
        reasons = Counter()
        for chapter in release.get("chapters", []) or []:
            for reason in chapter.get("reasons", []) or []:
                code, _, num = str(reason).partition(":")
                try:
                    value = int(num)
                except ValueError:
                    value = 0
                if value:
                    reasons[code] += value

        recall_after = read_json(work / "recall.summary.json", {}) or {}
        recall_before = read_json(ROOT / "data/bench/before" / bid / "recall.json", {}) or {}
        eval_doc = read_json(ROOT / "data/bench" / bid / "eval.json", {}) or {}
        formulas = eval_doc.get("formulas", {}) or {}
        problems = Counter()
        for item in formulas.get("rows", []) or []:
            for code in item.get("problems", []) or []:
                problems[code] += 1

        migration = read_json(work / "chunk_id_migration.json", {}) or {}
        pairs = migration.get("pairs", {}) or {}
        changed = sum(1 for old, new in pairs.items() if old != new)

        before = before_metrics.get(bid, {}) or {}
        after = after_metrics.get(bid, {}) or {}

        artifacts = []
        for name in sorted(WORK_STAGE):
            path = work / name
            if path.exists():
                artifacts.append({
                    "name": name,
                    "stage": WORK_STAGE[name],
                    "bytes": size_of(path),
                    "mtime": mtime(path),
                })

        n_blocks = count_lines(work / "blocks.jsonl")
        n_equations = count_lines(work / "equations.v1.jsonl")
        n_figure_rows = count_lines(work / "figures.v1.jsonl")
        n_vision = count_lines(work / "vision.v1.jsonl")
        for name in ("chunks.jsonl", "index.sqlite"):
            path = lib / name
            if path.exists():
                artifacts.append({
                    "name": name,
                    "stage": "Library",
                    "bytes": size_of(path),
                    "mtime": mtime(path),
                })

        classes = Counter()
        for page in read_lines(work / "pages.jsonl"):
            classes[str(page.get("class") or "?")] += 1

        md_files = sorted(p.name for p in lib.glob("ch*.md"))
        lib_figures = lib / "figures"
        figure_files = len([p for p in lib_figures.iterdir()]) if lib_figures.is_dir() else 0

        profile = read_json(work / "profile.v1.json", {}) or {}
        pdf_name = ""
        for candidate in (read_json(work / "s3.summary.json", {}) or {}, profile):
            raw = candidate.get("pdf") or candidate.get("source_path") or ""
            if raw:
                pdf_name = Path(raw).name
                break

        books.append({
            "id": bid,
            "title": entry.get("title") or bid,
            "subject": subject,
            "lang": entry.get("lang") or "",
            "pages": entry.get("pages") or 0,
            "chapters": entry.get("chapters") or 0,
            "chunks": entry.get("chunks") or len(rows),
            "figures": entry.get("figures") or 0,
            "status": entry.get("status") or "",
            "classes": dict(classes.most_common()),
            "types": (read_json(work / "chunks.summary.json", {}) or {}).get("types", {}),
            "avg_tokens": (read_json(work / "chunks.summary.json", {}) or {}).get("avg_tokens", 0),
            "avg_confidence": round(conf_sum / len(rows), 4) if rows else 0,
            "needs_review": qa.get("needs_review") or 0,
            "clean": clean,
            "clean_pct": round(clean / len(rows), 4) if rows else 0,
            "glyph_chunks": glyph_chunks,
            "glyph_pct": round(glyph_chunks / len(rows), 4) if rows else 0,
            "placeholders": (after or {}).get("placeholders") or 0,
            "pua": (after or {}).get("pua_chars") or 0,
            "glued": (after or {}).get("glued_tokens") or 0,
            "fonts": [{"name": name, "count": n} for name, n in fonts.most_common(8)],
            "qa": qa,
            "release": {
                "verified": totals.get("verified", 0),
                "auto_clean": totals.get("auto_clean", 0),
                "flagged": totals.get("flagged", 0),
                "errata": totals.get("errata", 0),
                "review_present": bool((release.get("review") or {}).get("present")),
                "reasons": [{"code": c, "count": n} for c, n in reasons.most_common(6)],
            },
            "before": {
                "chunks": before.get("chunks"),
                "placeholder_chunks": before.get("placeholder_chunks"),
                "placeholders": before.get("placeholders"),
                "pua_chars": before.get("pua_chars"),
                "glued_tokens": before.get("glued_tokens"),
            },
            "after": {
                "chunks": after.get("chunks"),
                "placeholder_chunks": after.get("placeholder_chunks"),
                "placeholders": after.get("placeholders"),
                "pua_chars": after.get("pua_chars"),
                "glued_tokens": after.get("glued_tokens"),
            },
            "recall_before": {
                "recall": recall_before.get("recall_at_k"),
                "mrr": recall_before.get("mrr"),
                "hits": recall_before.get("hits"),
                "queries": recall_before.get("queries"),
            },
            "recall_after": {
                "recall": recall_after.get("recall_at_k"),
                "mrr": recall_after.get("mrr"),
                "hits": recall_after.get("hits"),
                "queries": recall_after.get("queries"),
            },
            "formulas": {
                "sample": formulas.get("sample") or len(formulas.get("rows", []) or []),
                "passed": formulas.get("passed"),
                "pass_rate": formulas.get("pass_rate"),
                "problems": [{"code": c, "count": n} for c, n in problems.most_common(5)],
            },
            "migration": {
                "matched": migration.get("matched") or len(pairs),
                "changed": changed,
                "old_chunks": migration.get("old_chunks"),
                "new_chunks": migration.get("new_chunks"),
                "unmatched_old": len(migration.get("unmatched_old") or []),
                "unmatched_new": len(migration.get("unmatched_new") or []),
            },
            "artifacts": artifacts,
            "blocks": n_blocks,
            "equations": n_equations,
            "figure_rows": n_figure_rows,
            "vision_rows": n_vision,
            "md_files": md_files,
            "figure_files": figure_files,
            "pdf_name": pdf_name,
            "library_dir": rel(lib),
        })
    return books


def collect_stages(books: list[dict]) -> list[dict]:
    stage_rows = [
        ("S0", "probe", "Khám nghiệm PDF: font, trang, phân loại sơ bộ; ghi profile.v1.json", "profile.v1.json", "0", "S0 probe"),
        ("S1", "structure", "Dựng cây chương/mục từ outline hoặc suy luận", "book.v1.json", "0", "S1 structure"),
        ("S2", "pages", "Phân loại từng trang (TEXT/MATH/FIGURE/INDEX/BLANK)", "pages.jsonl", "0", "S2 pages"),
        ("S3", "text/math", "Trích văn bản theo hình học, ghép span, chuẩn hóa công thức local", "blocks.jsonl", "0", "S3 text"),
        ("S4", "formulas", "Phát hiện công thức khó (phân số, stacked, glyph lạ) để xếp hàng vision", "equations.v1.jsonl", "0", "S4 formulas"),
        ("S5", "figures", "Cắt hình + ghép caption, xuất figures.v1.jsonl và PNG", "figures.v1.jsonl", "0", "S5 figures"),
        ("S6", "vision", "Gửi crop/trang scan lên model vision free (chỉ khi bật)", "vision.v1.jsonl", "có", "S6 vision"),
        ("S7", "merge", "Ghép block thành Markdown chương + chunks.jsonl vào library", "library/<môn>/<sách>/ch*.md", "0", "Library"),
        ("S8", "qa/verify/release", "QA chunk, kiểm hash, chốt release.v2", "qa.summary.json + release.v2.json", "0", "S8 QA"),
        ("C1", "chunk", "Chia chunk.v2 theo token, bảo vệ code/math/bảng", "chunks.v2.jsonl", "0", "C1 chunk"),
        ("C4", "index", "SQLite FTS5/BM25 cho tìm kiếm", "index.sqlite", "0", "Library"),
    ]
    rows = []
    for sid, name, desc, artifact, network, _stage in stage_rows:
        states = {}
        for book in books:
            if sid == "S0":
                states[book["id"]] = {"done": book["pages"] > 0, "text": f"{book['pages']} trang"}
            elif sid == "S1":
                states[book["id"]] = {"done": book["chapters"] > 0, "text": f"{book['chapters']} chương"}
            elif sid == "S2":
                states[book["id"]] = {"done": book["pages"] > 0, "text": f"{book['pages']} trang"}
            elif sid == "S3":
                states[book["id"]] = {"done": book["blocks"] > 0, "text": f"{book['blocks']} khối"}
            elif sid == "S4":
                states[book["id"]] = {"done": book["equations"] >= 0, "text": f"{book['equations']} CT"}
            elif sid == "S5":
                states[book["id"]] = {"done": book["figure_rows"] >= 0, "text": f"{book['figure_rows']} hình"}
            elif sid == "S6":
                states[book["id"]] = {"done": book["vision_rows"] > 0, "text": f"{book['vision_rows']} mục"}
            elif sid == "S7":
                n = len(book["md_files"])
                states[book["id"]] = {"done": n > 0, "text": f"{n} .md"}
            elif sid == "S8":
                has = {a["name"] for a in book["artifacts"]}
                ok = {"qa.summary.json", "release.v2.json"} <= has
                states[book["id"]] = {"done": ok, "text": "đủ" if ok else "thiếu"}
            elif sid == "C1":
                states[book["id"]] = {"done": book["chunks"] > 0, "text": f"{book['chunks']} chunk"}
            elif sid == "C4":
                has = any(a["name"] == "index.sqlite" for a in book["artifacts"])
                states[book["id"]] = {"done": has, "text": "FTS5" if has else "—"}
        rows.append({
            "id": sid, "name": name, "desc": desc, "artifact": artifact,
            "network": network, "states": states,
        })
    return rows


def collect_timeline(books: list[dict]) -> list[dict]:
    items = []
    for book in books:
        for art in book["artifacts"]:
            if art["stage"] in {"S8 release v1", "Run log", "M6 summarize"}:
                continue
            items.append({
                "ts": art["mtime"],
                "book": book["id"],
                "stage": art["stage"],
                "file": art["name"],
                "bytes": art["bytes"],
            })
    bench = ROOT / "data" / "bench"
    for path in bench.glob("*"):
        if not path.is_file() or path.name.lower() in SECRET_NAMES:
            continue
        if path.suffix.lower() not in {".json", ".md"} or path.name == "dashboard_data.json":
            continue
        items.append({
            "ts": mtime(path),
            "book": "—",
            "stage": "Bench",
            "file": rel(path),
            "bytes": size_of(path),
        })
    items = [x for x in items if x["ts"]]
    items.sort(key=lambda x: x["ts"], reverse=True)
    return items[:80]


def collect_logs() -> tuple[list[dict], str]:
    logs = sorted((ROOT / "data" / "logs").glob("kb-*.jsonl"))
    if not logs:
        return [], ""
    latest = logs[-1]
    rows = read_lines(latest)[-12:]
    out = []
    for row in rows:
        out.append({
            "ts": row.get("ts") or "",
            "event": row.get("event") or "",
            "task": row.get("task") or "",
            "model": row.get("model") or "",
            "detail": ", ".join(
                f"{k}={v}" for k, v in row.items()
                if k not in {"ts", "event", "task", "model"} and isinstance(v, (str, int, float))
            )[:160],
        })
    return out, latest.name


def collect_ledger() -> list[dict]:
    path = ROOT / "data" / "work" / "_global" / "work.sqlite"
    if not path.exists():
        return []
    rows = []
    try:
        con = sqlite3.connect(path)
        cols = [d[1] for d in con.execute("pragma table_info(api_calls)")]
        for row in con.execute("select * from api_calls order by id desc limit 10"):
            item = dict(zip(cols, row))
            ts = item.get("ts")
            if isinstance(ts, (int, float)):
                item["ts_iso"] = datetime.fromtimestamp(ts).isoformat(timespec="seconds")
            rows.append({k: item.get(k) for k in ("ts_iso", "day", "provider", "model", "role", "stage", "ok", "http_status", "request_sent")})
        con.close()
    except sqlite3.Error:
        return []
    return rows


def collect_modules() -> list[dict]:
    modules = []
    for path in sorted((ROOT / "src" / "kb").glob("**/*.py")):
        if "__pycache__" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        try:
            tree = ast.parse(text)
            doc = ast.get_docstring(tree) or ""
            funcs = sum(1 for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)))
            classes = sum(1 for node in ast.walk(tree) if isinstance(node, ast.ClassDef))
        except SyntaxError:
            doc, funcs, classes = "", 0, 0
        first = doc.strip().splitlines()[0].strip() if doc.strip() else ""
        relative = path.relative_to(ROOT / "src" / "kb")
        pkg = relative.parts[0] if len(relative.parts) > 1 else "(gốc)"
        modules.append({
            "pkg": pkg,
            "path": rel(path),
            "lines": len(text.splitlines()),
            "doc": first or "—",
            "funcs": funcs,
            "classes": classes,
        })
    return modules


def collect_commands() -> list[dict]:
    path = ROOT / "src" / "kb" / "commands" / "parser.py"
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    found = []
    pattern = re.compile(r"add_parser\(\s*[\"']([^\"']+)[\"']\s*,\s*help=[\"']([^\"']*)[\"']")
    for name, help_text in pattern.findall(text):
        found.append({"name": name, "help": help_text})
    return found


def collect_inventory() -> tuple[list[dict], list[dict]]:
    purposes = {
        "src/kb": "Mã nguồn package: CLI, pipeline pdf2md → md2chunk, hạ tầng core.",
        "tests": "Test pytest (đơn vị + hồi quy + golden). Không gọi mạng.",
        "configs": "Cấu hình pipeline, provider, sách và fontmap đã xác nhận.",
        "schemas": "JSON Schema cho artifact (profile, book, page, chunk, equation).",
        "data/work": "Artifact trung gian từng sách: profile → blocks → chunks → release.",
        "data/bench": "Đo trước/sau: metrics, recall, repro, báo cáo agent_report.md.",
        "data/cache": "Cache model OpenRouter và cache vision theo sha256.",
        "data/logs": "Log JSONL theo ngày + header rate-limit quan sát được.",
        "data/profile": "Profile PDF thô từ S0 cho các lần khám nghiệm.",
        "data/fontcensus": "Kết quả đếm cặp font/ký tự cho fontmap.",
        "data/ocr": "Kết quả OCR Tesseract cho trang scan.",
        "data/decode": "Dữ liệu giải mã font legacy (VNI/TCVN3).",
        "data/equations": "Artifact công thức tách riêng khi cần.",
        "data/samples": "Mẫu nhỏ dùng cho test/bench.",
        "data/batch": "Trạng thái batch import hàng loạt.",
        "data/batch_demo": "Bản demo batch.",
        "library": "Kho cuối: Markdown chương, chunks.jsonl, index.sqlite, figures, catalog.",
        "tools": "Script đo/kiểm + tesseract OCR (không commit): repro, metrics, migration, eval, dashboard.",
        "scripts": "Tiện ích một lần: triage, vnmath, pick_golden, snapshot_code.",
        "snapshots": "Ảnh chụp mã nguồn (.zip + sha256).",
        "tessdata": "Dữ liệu ngôn ngữ Tesseract (eng, vie, osd) — không commit.",
    }
    inventory = []
    for name, purpose in purposes.items():
        path = ROOT / name
        if not path.exists():
            continue
        files, total = dir_stats(path)
        inventory.append({
            "path": name + "/",
            "kind": "thư mục",
            "bytes": total,
            "files": files,
            "purpose": purpose,
        })

    root_files = {
        "README.md": "Hướng dẫn cài đặt, luồng chạy, quy ước an toàn.",
        "plan.md": "Nhật ký quyết định và tiến độ theo ngày.",
        "PLAN_pdf2md_md2chunk_v2.md": "Kế hoạch gốc (đã đánh dấu historical).",
        "pyproject.toml": "Metadata package, dependency, entrypoint `kb`.",
        "kb.cmd": "Wrapper chạy CLI trên Windows.",
        ".env.example": "Mẫu biến môi trường (không chứa key thật).",
        ".gitignore": "Chặn commit data/library/PDF/key/tesseract.",
        "API.txt": "Khóa legacy còn sót — KHÔNG đọc; doctor FAIL tới khi xóa.",
    }
    files = []
    for name, purpose in root_files.items():
        path = ROOT / name
        if path.exists():
            files.append({
                "path": name,
                "kind": "tệp",
                "bytes": size_of(path),
                "files": 1,
                "purpose": purpose,
            })
    return inventory, files


def collect_tests() -> tuple[list[dict], list[dict]]:
    areas = {
        "pdf2md (S0–S6)": ("fontmap", "textmath", "equations", "figures", "omml", "ocr", "probe", "structure", "pack_plan", "pdf_resource", "vision"),
        "md2chunk (C1, S8)": ("chunker", "evaluate", "golden", "quality", "merge"),
        "core (hạ tầng)": ("ledger", "cache", "schema", "sqlite", "secret", "or_client", "routed", "free_gate"),
        "vận hành (batch/CLI)": ("batch", "importers", "catalog", "cli_split", "resume", "dashboard"),
    }
    rows = []
    for path in sorted((ROOT / "tests").glob("test_*.py")):
        text = path.read_text(encoding="utf-8", errors="replace")
        try:
            tree = ast.parse(text)
            funcs = sum(1 for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"))
        except SyntaxError:
            funcs = 0
        area = "khác"
        for label, prefixes in areas.items():
            if path.stem.removeprefix("test_").startswith(prefixes):
                area = label
                break
        rows.append({
            "name": path.name,
            "area": area,
            "funcs": funcs,
            "lines": len(text.splitlines()),
        })
    grouped = Counter()
    grouped_funcs = Counter()
    for row in rows:
        grouped[row["area"]] += 1
        grouped_funcs[row["area"]] += row["funcs"]
    summary = [{"area": area, "files": n, "funcs": grouped_funcs[area]} for area, n in grouped.most_common()]
    return rows, summary


def collect_schemas() -> list[dict]:
    out = []
    for path in sorted((ROOT / "schemas").glob("*.json")):
        doc = read_json(path, {}) or {}
        out.append({
            "name": path.name,
            "title": doc.get("title") or doc.get("$id") or "—",
            "bytes": size_of(path),
        })
    return out


def collect_bench() -> list[dict]:
    rows = []
    for path in sorted((ROOT / "data" / "bench").glob("**/*")):
        if not path.is_file():
            continue
        rows.append({
            "path": rel(path),
            "bytes": size_of(path),
            "mtime": mtime(path),
        })
    rows.sort(key=lambda x: x["mtime"], reverse=True)
    return rows[:24]


def main() -> int:
    catalog = read_json(ROOT / "library" / "catalog.json", {}) or {}
    doctor = read_json(ROOT / "data" / "bench" / "doctor_after.json", {}) or {}
    repro = read_json(ROOT / "data" / "bench" / "after_repro.json", []) or []
    ledger = doctor.get("ledger", {}) or {}

    books = collect_books(catalog, ledger)
    timeline = collect_timeline(books)
    logs, log_name = collect_logs()
    modules = collect_modules()
    commands = collect_commands()
    inventory, root_files = collect_inventory()
    tests, tests_by_area = collect_tests()
    schemas = collect_schemas()

    clean_total = sum(b["clean"] for b in books)
    chunk_total = sum(b["chunks"] for b in books)
    glyph_total = sum(b["glyph_chunks"] for b in books)
    pass_count = sum(1 for row in repro if str(row.get("status")).upper() == "PASS")

    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8") if (ROOT / "pyproject.toml").exists() else ""
    version_match = re.search(r'^version\s*=\s*"([^"]+)"', pyproject, re.MULTILINE)

    data = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "project": {
            "root": str(ROOT),
            "version": version_match.group(1) if version_match else "—",
            "python": platform.python_version(),
            "log_file": log_name,
        },
        "kpi": {
            "books": len(books),
            "pages": sum(b["pages"] for b in books),
            "chunks": chunk_total,
            "figures": sum(b["figures"] for b in books),
            "tests": (doctor.get("tests") or {}).get("test_functions") or 0,
            "test_files": (doctor.get("tests") or {}).get("files") or 0,
            "repro_pass": pass_count,
            "repro_total": len(repro),
            "quota_used": ledger.get("used", 0),
            "quota_limit": ledger.get("limit", 0),
            "clean_chunks": clean_total,
            "clean_pct": round(clean_total / chunk_total, 4) if chunk_total else 0,
            "glyph_chunks": glyph_total,
            "api_txt": (ROOT / "API.txt").exists(),
            "doctor_checks": len(doctor.get("checks", []) or []),
            "doctor_failed": sum(1 for c in doctor.get("checks", []) or [] if not c.get("ok")),
        },
        "books": books,
        "stages": collect_stages(books),
        "timeline": timeline,
        "logs": logs,
        "ledger": collect_ledger(),
        "bench": collect_bench(),
        "modules": modules,
        "commands": commands,
        "inventory": inventory,
        "root_files": root_files,
        "tests": tests,
        "tests_by_area": tests_by_area,
        "schemas": schemas,
        "guardrails": [
            "Chạy lại cục bộ 0 request mạng; ledger ngày hiện tại = 0.",
            "Không đọc/không in API.txt, .env, data/.openrouter_key. doctor FAIL <code>secrets:key_files</code> tới khi xóa API.txt.",
            "Không đoán glyph: ký tự lạ thành placeholder <code>font:F0XX</code> và bị gắn cờ.",
            "<code>verified</code> chỉ khi có <code>review.v1.json</code> đạt ngưỡng; mặc định là <code>auto_clean</code> hoặc <code>flagged</code>.",
            "Sửa văn bản làm đổi <code>chunk_id</code> → phải lưu <code>data/work/&lt;sách&gt;/chunk_id_migration.json</code>.",
            "Không commit PDF gốc, library/, data/work/, key, tools/tesseract/.",
        ],
        "blockers": [
            {"title": "Glyph chưa xác nhận", "detail": "Serway 166 chunk / Hóa 92 chunk còn placeholder font do font CID/chưa có bảng xác nhận. Không đoán; cần fontcensus + fontmap calibrate có người duyệt.", "severity": "cao"},
            {"title": "Chưa đo CER/WER", "detail": "Không có bản đối chiếu tay toàn văn. Mọi tỉ lệ hiện tại là theo chunk/artifact, không phải độ chính xác ký tự.", "severity": "cao"},
            {"title": "A7/B8 mới kiểm bằng fixture", "detail": "429/ngày kiểm bằng fixture; ảnh kiểm bằng PNG/JPEG tổng hợp, chưa đo ảnh scan thật.", "severity": "vừa"},
            {"title": "Chưa có golden set thật", "detail": "Recall hiện là tự giám sát (câu sinh từ corpus); bộ vàng người viết mới có demo.", "severity": "vừa"},
            {"title": "doctor FAIL vì API.txt", "detail": "Cần thu hồi khóa cũ, tạo khóa mới qua biến môi trường, rồi xóa API.txt.", "severity": "cao"},
        ],
        "timings": [
            {"stage": "text (S3)", "book": "serway-9", "seconds": 147},
            {"stage": "figures (S5)", "book": "serway-9", "seconds": 403},
            {"stage": "formulas (S4)", "book": "serway-9", "seconds": 216},
            {"stage": "chunk (C1)", "book": "serway-9", "seconds": 41},
            {"stage": "release (S8)", "book": "serway-9", "seconds": 13},
            {"stage": "text (S3)", "book": "hoa-dai-cuong-1", "seconds": 10},
            {"stage": "figures (S5)", "book": "hoa-dai-cuong-1", "seconds": 8},
            {"stage": "formulas (S4)", "book": "hoa-dai-cuong-1", "seconds": 7},
        ],
    }

    payload = json.dumps(data, ensure_ascii=False, indent=2)
    OUT_DATA.parent.mkdir(parents=True, exist_ok=True)
    OUT_DATA.write_text(payload + "\n", encoding="utf-8")

    template = TEMPLATE.read_text(encoding="utf-8")
    inline = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    html = template.replace("__KB_DATA__", inline)
    OUT_HTML.write_text(html, encoding="utf-8")

    print(f"{OUT_HTML} ({OUT_HTML.stat().st_size / 1024:.0f} KB)")
    print(f"{OUT_DATA} ({OUT_DATA.stat().st_size / 1024:.0f} KB)")
    print(f"sách={len(books)} chunk={chunk_total} module={len(modules)} test={len(tests)} lệnh={len(commands)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
