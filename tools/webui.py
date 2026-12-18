#!/usr/bin/env python3
"""Web UI cục bộ: nhập PDF và chạy pipeline pdf2md → md2chunk (0 request mạng).

Chạy: ``python tools/webui.py`` rồi mở ``http://127.0.0.1:8765``.

Server chỉ nghe loopback, chỉ chạy các tầng local (probe → qa). Không đọc
``API.txt``, ``.env`` hay ``data/.openrouter_key``; không gọi provider.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
import uuid
import webbrowser
import zipfile
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
TOOLS = Path(__file__).resolve().parent
UI_FILE = TOOLS / "webui.html"
INBOX = ROOT / "data" / "inbox"
JOB_ROOT = ROOT / "data" / "webui" / "jobs"
MAX_UPLOAD = 400 * 1024 * 1024
BOOK_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}$")
SECRET_NAMES = {"api.txt", ".env", ".openrouter_key"}

STAGE_ORDER = [
    "probe", "structure", "pages", "text", "figures", "formulas",
    "merge", "chunk", "index", "release", "qa", "verify", "eval", "stats",
]
STAGE_META = {
    "probe": ("S0", "Khám nghiệm PDF", "Đọc font, trang, phân loại; ghi profile.v1.json", True),
    "structure": ("S1", "Dựng cấu trúc", "Tạo book.v1.json từ profile (chương/mục)", True),
    "pages": ("S2", "Phân loại trang", "TEXT / MATH / FIGURE / INDEX / BLANK", True),
    "text": ("S3", "Văn bản + toán", "Trích block theo hình học, ghép span", True),
    "figures": ("S5", "Cắt hình", "Tách hình + caption, xuất PNG", False),
    "formulas": ("S4", "Công thức khó", "Phát hiện phân số/stacked/glyph lạ", False),
    "merge": ("S7", "Ghép Markdown", "Sinh ch*.md theo chương", False),
    "chunk": ("C1", "Chia chunk", "chunk.v2 bảo vệ code/math/bảng", True),
    "index": ("C4", "Dựng index", "SQLite FTS5 / BM25", True),
    "release": ("S8", "Chốt release", "auto_clean / flagged / errata", True),
    "qa": ("S8", "QA chunk", "Đếm glyph, review, token", True),
    "verify": ("S8", "Kiểm hash", "So hash nguồn và chunk", False),
    "eval": ("Đo", "Đo recall", "Recall@8 + cấu trúc công thức", False),
    "stats": ("C6", "Cập nhật catalog", "Quét library, ghi catalog.json", True),
}
DEFAULT_STAGES = [
    "probe", "structure", "pages", "text", "figures", "formulas",
    "merge", "chunk", "index", "release", "qa", "verify", "stats",
]
# Tên bước dễ hiểu cho người không rành kỹ thuật (giao diện hiển thị tên này).
FRIENDLY_LABELS = {
    "probe": "Đọc thông tin PDF",
    "structure": "Nhận diện chương",
    "pages": "Phân loại trang",
    "text": "Trích chữ và công thức",
    "figures": "Cắt hình minh họa",
    "formulas": "Nhận dạng công thức khó",
    "merge": "Ghép thành Markdown",
    "chunk": "Chia đoạn nội dung",
    "index": "Tạo chỉ mục tìm kiếm",
    "release": "Chốt bản phát hành",
    "qa": "Kiểm tra chất lượng",
    "verify": "Đối chiếu bản gốc",
    "eval": "Đo chất lượng",
    "stats": "Cập nhật thư viện",
}
# Chuẩn mã thoát CLI: 0 = xong (kể cả có cảnh báo QA/release — đọc JSON ok/warnings),
# 2 = hết ngân sách, 3 = lỗi cấu hình/provider, 4 = lỗi dữ liệu/schema fatal, 130 = Ctrl-C.
# WebUI KHÔNG suy luận cảnh báo từ mã thoát nữa: các tầng có cảnh báo chạy với --json
# và _run_stage đọc trường ok/warnings/status trong JSON.
JSON_WARNING_STAGES = {"structure", "text", "release", "qa", "verify"}
CLI_ERROR_PREFIXES = ("Lỗi dữ liệu:", "Lỗi:", "Lỗi cấu hình/provider:", "Hết ngân sách:", "Traceback (most recent call last):")

LOCK = threading.Lock()
ACTIVE: dict[str, object] = {"job_id": None, "proc": None}
JOBS: dict[str, dict] = {}


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return default


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def count_lines(path: Path) -> int:
    try:
        with path.open("rb") as fh:
            return sum(1 for line in fh if line.strip())
    except OSError:
        return 0


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.replace("đ", "d").replace("Đ", "D")
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return (text[:60].strip("-") or "book")


def safe_pdf_name(name: str) -> str:
    base = Path(str(name).replace("\\", "/")).name
    stem = Path(base).stem
    suffix = Path(base).suffix.lower()
    if suffix != ".pdf":
        raise ValueError("Chỉ nhận file .pdf")
    clean = re.sub(r"[^A-Za-z0-9._-]+", "-", stem).strip(".-") or "upload"
    return f"{clean[:80]}.pdf"


def unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    for i in range(2, 1000):
        candidate = path.with_name(f"{path.stem}-{i}{path.suffix}")
        if not candidate.exists():
            return candidate
    return path.with_name(f"{path.stem}-{uuid.uuid4().hex[:6]}{path.suffix}")


def job_dir(job_id: str) -> Path:
    return JOB_ROOT / job_id


def stage_argv(stage: str, req: dict) -> list[str]:
    book = req["book_id"]
    if stage == "probe":
        return ["probe", req["pdf"], "--book", book, "--source-id", book, "--quiet"]
    if stage == "structure":
        return ["structure", book, "--subject", req["subject"], "--title", req["title"], "--lang", req["lang"], "--json"]
    if stage in {"pages", "text", "figures", "formulas", "merge", "chunk", "index", "release", "qa", "verify", "eval"}:
        return [stage, book, "--json"] if stage in JSON_WARNING_STAGES else [stage, book]
    if stage == "stats":
        return ["stats"]
    raise ValueError(f"Tầng không hỗ trợ: {stage}")


def build_plan(req: dict) -> list[dict]:
    requested = set(req.get("stages") or [])
    plan = []
    for stage in STAGE_ORDER:
        if stage not in requested:
            continue
        code, label, desc, _ = STAGE_META[stage]
        plan.append({
            "name": stage,
            "code": code,
            "label": label,
            "status": "queued",
            "seconds": None,
            "returncode": None,
            "argv": stage_argv(stage, req),
        })
    return plan


def book_summary(book_id: str) -> dict:
    work = ROOT / "data" / "work" / book_id
    book = read_json(work / "book.v1.json", {}) or {}
    qa = read_json(work / "qa.summary.json", {}) or {}
    release = read_json(work / "release.v2.json", {}) or {}
    chunks = read_json(work / "chunks.summary.json", {}) or {}
    subject = book.get("subject") or "unknown"
    lib = ROOT / "library" / subject / book_id
    return {
        "book_id": book_id,
        "title": book.get("title") or book_id,
        "subject": subject,
        "lang": book.get("lang") or "",
        "pages": count_lines(work / "pages.jsonl"),
        "chapters": len(book.get("chapters") or []),
        "blocks": count_lines(work / "blocks.jsonl"),
        "chunks": chunks.get("chunks") or count_lines(work / "chunks.v2.jsonl"),
        "needs_review": qa.get("needs_review") or 0,
        "unresolved_glyph": qa.get("unresolved_glyph") or 0,
        "status": release.get("status") or "chưa release",
        "release": (release.get("totals") or {}),
        "library": str(lib.relative_to(ROOT)).replace("\\", "/") if lib.exists() else "",
        "updated_at": datetime.fromtimestamp(work.stat().st_mtime).isoformat(timespec="seconds") if work.exists() else "",
        "has_work": work.exists(),
    }


def list_books() -> list[dict]:
    root = ROOT / "data" / "work"
    if not root.exists():
        return []
    out = []
    for path in root.iterdir():
        if not path.is_dir() or path.name.startswith("_"):
            continue
        # Bỏ thư mục rỗng còn sót từ test/thử nghiệm, chỉ hiện sách có artifact.
        if not any((path / name).exists() for name in ("book.v1.json", "profile.v1.json", "pages.jsonl", "chunks.v2.jsonl")):
            continue
        out.append(book_summary(path.name))
    out.sort(key=lambda b: b["updated_at"], reverse=True)
    return out


def library_root() -> Path:
    return ROOT / "library"


def find_book_dir(book_id: str) -> Path | None:
    """Trả thư mục library/<môn>/<mã sách>/ đã resolve, hoặc None."""
    if not BOOK_RE.match(str(book_id or "")):
        return None
    root = library_root()
    try:
        if not root.is_dir():
            return None
    except OSError:
        return None
    work_book = read_json(ROOT / "data" / "work" / book_id / "book.v1.json", {}) or {}
    subject = str(work_book.get("subject") or "")
    candidates: list[Path] = []
    if subject and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,60}", subject):
        candidates.append(root / subject / book_id)
    try:
        for sub in root.iterdir():
            if sub.is_dir() and sub.name not in {"_global", subject}:
                candidates.append(sub / book_id)
    except OSError:
        return None
    root_real = root.resolve()
    for cand in candidates:
        try:
            if not cand.is_dir():
                continue
            real = cand.resolve(strict=True)
            real.relative_to(root_real)
            return real
        except (OSError, ValueError):
            continue
    return None


def _bad_relative(rel: str) -> bool:
    rel = str(rel or "").replace("\\", "/")
    if not rel or rel.startswith("/") or "\x00" in rel or rel.startswith("~"):
        return True
    if re.match(r"^[A-Za-z]:", rel):
        return True
    parts = rel.split("/")
    return any(p in {"", ".", ".."} for p in parts)


def safe_library_file(book_id: str, rel: str) -> tuple[Path | None, int, str]:
    """Đọc file bên trong library/<môn>/<mã sách>/; chặn .., tuyệt đối, symlink thoát ra."""
    if _bad_relative(rel):
        return None, 400, "Đường dẫn file không hợp lệ."
    base = find_book_dir(book_id)
    if base is None:
        return None, 404, "Không thấy sách trong library."
    try:
        target = (base / rel.replace("\\", "/")).resolve(strict=True)
        target.relative_to(base)
    except (OSError, ValueError):
        return None, 403, "File nằm ngoài thư mục sách hoặc không tồn tại."
    if not target.is_file():
        return None, 404, "Không tìm thấy file."
    return target, 200, ""


def library_manifest(book_id: str) -> tuple[dict | None, str | None]:
    base = find_book_dir(book_id)
    if base is None:
        return None, "Không thấy sách trong library."
    book = read_json(base / "book.v1.json", {}) or {}
    chapters: list[dict] = []
    seen: set[str] = set()
    for ch in book.get("chapters") or []:
        number = ch.get("number")
        cid = str(ch.get("chapter_id") or "")
        name = f"ch{int(number):02d}.md" if isinstance(number, int) else f"{cid or 'ch00'}.md"
        if not (base / name).is_file() and cid and (base / f"{cid}.md").is_file():
            name = f"{cid}.md"
        if not (base / name).is_file() or name in seen:
            continue
        seen.add(name)
        chapters.append({
            "chapter_id": cid,
            "number": number,
            "title": ch.get("title") or name,
            "file": name,
            "page_start": ch.get("page_start"),
            "page_end": ch.get("page_end"),
            "flags": _count_md_flags(base / name),
        })
    # File ch*.md còn lại (sách cũ chưa có book.v1.json trong library).
    try:
        for path in sorted(base.glob("ch*.md")):
            if path.name in seen or path.name == "index.md":
                continue
            seen.add(path.name)
            stem = path.stem
            num = int(stem[2:]) if stem[2:].isdigit() else None
            chapters.append({
                "chapter_id": stem, "number": num, "title": stem, "file": path.name,
                "page_start": None, "page_end": None, "flags": _count_md_flags(path),
            })
    except OSError:
        pass
    flags_total = sum(int(c.get("flags") or 0) for c in chapters)
    figures_dir = base / "figures"
    figures = 0
    if figures_dir.is_dir():
        figures = sum(1 for p in figures_dir.iterdir() if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"})
    info = book_summary(book_id)
    rel_dir = str(base.relative_to(ROOT.resolve())).replace("\\", "/") + "/"
    return {
        "book_id": book_id,
        "title": book.get("title") or info.get("title") or book_id,
        "subject": book.get("subject") or info.get("subject") or "unknown",
        "dir": rel_dir,
        "dir_abs": str(base),
        "chapters": chapters,
        "flags_total": flags_total,
        "figures": figures,
        "has_chunks": (base / "chunks.jsonl").is_file(),
        "has_index": (base / "index.md").is_file(),
        "summary": info,
    }, None


def _count_md_flags(path: Path) -> int:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return 0
    return len(re.findall(r"<!--\s*(?:trang \d+[^\n]*confidence thấp|trang \d+: mồ côi)", text))


def library_zip(book_id: str) -> tuple[bytes | None, str | None]:
    base = find_book_dir(book_id)
    if base is None:
        return None, "Không thấy sách trong library."
    buf = io.BytesIO()
    added = 0
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for name in ("index.md", "chunks.jsonl", "book.v1.json"):
            path = base / name
            if path.is_file():
                zf.write(path, name)
                added += 1
        for path in sorted(base.glob("ch*.md")):
            if path.is_file():
                zf.write(path, path.name)
                added += 1
        figures = base / "figures"
        if figures.is_dir():
            for path in sorted(figures.rglob("*")):
                if not path.is_file():
                    continue
                real = path.resolve()
                try:
                    real.relative_to(base)
                except ValueError:
                    continue
                zf.write(real, "figures/" + str(real.relative_to(figures)).replace("\\", "/"))
                added += 1
    if not added:
        return None, "Sách chưa có file để tải."
    return buf.getvalue(), None


def open_folder(path: Path) -> None:
    if os.name == "nt":
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


def tail_lines(path: Path, limit: int = 220) -> list[str]:
    try:
        if path.stat().st_size > 2 * 1024 * 1024:
            with path.open("rb") as fh:
                fh.seek(-1024 * 1024, os.SEEK_END)
                text = fh.read().decode("utf-8", errors="replace")
        else:
            text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return text.splitlines()[-limit:]


def load_job(job_id: str) -> dict | None:
    if job_id in JOBS:
        return JOBS[job_id]
    data = read_json(job_dir(job_id) / "job.json")
    if data:
        JOBS[job_id] = data
    return data


def save_job(job: dict) -> None:
    write_json(job_dir(job["id"]) / "job.json", job)


def recent_jobs(limit: int = 8) -> list[dict]:
    if not JOB_ROOT.exists():
        return []
    items = []
    for path in JOB_ROOT.glob("*/job.json"):
        data = read_json(path)
        if data:
            items.append({
                "id": data.get("id"),
                "book_id": data.get("book_id"),
                "status": data.get("status"),
                "created_at": data.get("created_at"),
                "ended_at": data.get("ended_at"),
            })
    items.sort(key=lambda x: x.get("created_at") or "", reverse=True)
    return items[:limit]


def _log_line(job: dict, line: str) -> None:
    with (job_dir(job["id"]) / "pipeline.log").open("a", encoding="utf-8") as fh:
        fh.write(line.rstrip("\n") + "\n")


def _run_stage(job: dict, stage: dict) -> int | None:
    """Chạy một tầng; trả returncode, hoặc None nếu bị huỷ."""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUNBUFFERED"] = "1"
    argv = [sys.executable, "-m", "kb", *stage["argv"]]
    _log_line(job, f"\n$ {' '.join(argv[1:])}\n")
    started = time.time()
    proc = subprocess.Popen(
        argv,
        cwd=ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
    with LOCK:
        ACTIVE["proc"] = proc
    assert proc.stdout is not None
    cli_error = ""
    captured: list[str] = []
    for line in proc.stdout:
        _log_line(job, line)
        captured.append(line)
        stripped = line.strip()
        if not cli_error and stripped.startswith(CLI_ERROR_PREFIXES):
            cli_error = stripped[:300]
    rc = proc.wait()
    stage["seconds"] = round(time.time() - started, 1)
    stage["returncode"] = rc
    if cli_error:
        stage["cli_error"] = cli_error
    if rc == 0 and stage["name"] in JSON_WARNING_STAGES and not cli_error:
        payload = None
        try:
            payload = json.loads("".join(captured))
        except (ValueError, TypeError):
            payload = None
        if isinstance(payload, dict):
            warnings = payload.get("warnings") if isinstance(payload.get("warnings"), list) else []
            flagged_status = payload.get("status") in ("flagged", "errata")
            if payload.get("ok") is False or warnings or flagged_status:
                detail = "; ".join(str(w) for w in warnings[:4]) or f"status={payload.get('status')}"
                stage["cli_warning"] = detail[:300]
                stage["warnings"] = warnings
                stage["warning_status"] = payload.get("status")
    with LOCK:
        ACTIVE["proc"] = None
    return None if job.get("cancel_requested") else rc


def execute_job(job: dict) -> None:
    job["status"] = "running"
    job["started_at"] = now_iso()
    save_job(job)
    ok = True
    try:
        for stage in job["stages"]:
            if job.get("cancel_requested"):
                stage["status"] = "cancelled"
                ok = False
                break
            stage["status"] = "running"
            stage["started_at"] = now_iso()
            save_job(job)
            try:
                rc = _run_stage(job, stage)
            except Exception as exc:  # noqa: BLE001 - job phải kết thúc, không treo "running"
                stage["status"] = "failed"
                stage["ended_at"] = now_iso()
                stage["error"] = str(exc)
                job["error"] = f"{stage['name']}: {exc}"
                ok = False
                break
            stage["ended_at"] = now_iso()
            if rc is None:
                stage["status"] = "cancelled"
                job["cancel_requested"] = True
                ok = False
                break
            if rc == 0 and stage.get("cli_warning") and not stage.get("cli_error"):
                stage["status"] = "warned"
                stage["note"] = f"xong kèm cảnh báo: {stage['cli_warning']}"
                job.setdefault("warnings", []).append(f"{stage['name']}: {stage['cli_warning']}")
                save_job(job)
                continue
            if rc != 0:
                stage["status"] = "failed"
                ok = False
                detail = f" — {stage['cli_error']}" if stage.get("cli_error") else ""
                job["error"] = f"{stage['name']} trả mã {rc}{detail}"
                break
            stage["status"] = "done"
            save_job(job)
    except Exception as exc:  # noqa: BLE001 - lỗi đọc/ghi job
        job["error"] = f"lỗi nội bộ: {exc}"
        ok = False
    finally:
        job["ended_at"] = now_iso()
        if job.get("cancel_requested"):
            job["status"] = "cancelled"
        elif ok:
            job["status"] = "done"
            try:
                job["result"] = book_summary(job["book_id"])
            except Exception as exc:  # noqa: BLE001 - job đã xong, không đổi trạng thái
                job["result"] = None
                job["warning"] = f"không đọc được summary: {exc}"
            try:
                subprocess.run(
                    [sys.executable, "-m", "kb", "stats"],
                    cwd=ROOT,
                    env={**os.environ, "PYTHONPATH": str(SRC), "PYTHONIOENCODING": "utf-8"},
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
            except (OSError, subprocess.SubprocessError):
                pass
        else:
            job["status"] = "failed"
        with LOCK:
            ACTIVE["job_id"] = None
            ACTIVE["proc"] = None
        save_job(job)


def start_job(req: dict) -> dict:
    job_id = f"job-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4]}"
    job = {
        "id": job_id,
        "book_id": req["book_id"],
        "pdf": req.get("pdf"),
        "title": req["title"],
        "subject": req["subject"],
        "lang": req["lang"],
        "stages": build_plan(req),
        "status": "starting",
        "created_at": now_iso(),
        "started_at": None,
        "ended_at": None,
        "error": None,
        "result": None,
    }
    job_dir(job_id).mkdir(parents=True, exist_ok=True)
    (job_dir(job_id) / "pipeline.log").write_text(
        f"# KB pipeline · {job_id}\n# sách: {req['book_id']} · {now_iso()}\n",
        encoding="utf-8",
    )
    save_job(job)
    JOBS[job_id] = job
    with LOCK:
        ACTIVE["job_id"] = job_id
    thread = threading.Thread(target=execute_job, args=(job,), daemon=True)
    thread.start()
    return job


def cancel_job(job_id: str) -> bool:
    job = load_job(job_id)
    if not job:
        return False
    job["cancel_requested"] = True
    save_job(job)
    with LOCK:
        proc = ACTIVE.get("proc")
    if proc is not None and getattr(proc, "poll", lambda: None)() is None:
        try:
            if os.name == "nt":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
            else:
                proc.terminate()
        except OSError:
            pass
    return True


def validate_run(payload: dict) -> tuple[dict | None, str | None]:
    book = str(payload.get("book_id") or "").strip()
    if not BOOK_RE.match(book):
        return None, "book_id chỉ gồm a-z, 0-9 và dấu gạch (2–63 ký tự)."
    stages = payload.get("stages")
    if not isinstance(stages, list) or not stages:
        return None, "Chọn ít nhất một tầng."
    unknown = [s for s in stages if s not in STAGE_META]
    if unknown:
        return None, f"Tầng không hợp lệ: {', '.join(unknown)}"
    subject = str(payload.get("subject") or "unknown").strip()[:40] or "unknown"
    title = str(payload.get("title") or book).strip()[:200] or book
    lang = str(payload.get("lang") or "vi").strip()[:8] or "vi"
    work = ROOT / "data" / "work" / book
    pdf = payload.get("pdf")
    if "probe" in stages:
        if not pdf:
            return None, "Chạy probe cần file PDF đã tải lên."
        path = (ROOT / str(pdf)).resolve()
        try:
            path.relative_to(INBOX.resolve())
        except ValueError:
            return None, "Đường dẫn PDF không nằm trong data/inbox."
        if not path.is_file() or path.suffix.lower() != ".pdf":
            return None, "Không tìm thấy PDF đã tải lên."
        if work.exists() and not payload.get("overwrite"):
            return None, f"Sách '{book}' đã tồn tại. Bật ghi đè để chạy lại từ probe."
        pdf = str(path.relative_to(ROOT)).replace("\\", "/")
    else:
        if not work.exists():
            return None, f"Chưa có dữ liệu cho '{book}'. Chạy probe trước."
        pdf = None
    return {
        "book_id": book,
        "pdf": pdf,
        "title": title,
        "subject": subject,
        "lang": lang,
        "stages": [s for s in STAGE_ORDER if s in set(stages)],
        "overwrite": bool(payload.get("overwrite")),
    }, None


TERMINAL_JOB = {"done", "failed", "cancelled"}
QUEUE_KEEP_FINISHED = 40
QLOCK = threading.RLock()
WORKER: dict[str, object] = {"thread": None}


def queue_path() -> Path:
    return ROOT / "data" / "webui" / "queue.json"


def load_queue() -> dict:
    data = read_json(queue_path(), None)
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        data = {"items": []}
    return data


def save_queue(data: dict) -> None:
    items = data.get("items", [])
    finished = [it for it in items if it.get("status") in {"done", "error", "cancelled"}]
    if len(finished) > QUEUE_KEEP_FINISHED:
        drop = {it["id"] for it in finished[: len(finished) - QUEUE_KEEP_FINISHED]}
        data["items"] = [it for it in items if it.get("id") not in drop]
    write_json(queue_path(), data)


def queue_add(payload: dict) -> tuple[dict | None, str | None, int]:
    """Đưa một yêu cầu vào hàng chờ server. Trả (item, lỗi, http_status)."""
    req, error = validate_run(payload)
    if error:
        return None, error, 409 if "tồn tại" in error else 400
    with QLOCK:
        data = load_queue()
        for it in data["items"]:
            if it.get("book_id") == req["book_id"] and it.get("status") in {"queued", "starting", "running"}:
                return None, f"Sách '{req['book_id']}' đang có trong hàng chờ.", 409
        pdf_bytes = 0
        if req.get("pdf"):
            try:
                pdf_bytes = (ROOT / req["pdf"]).stat().st_size
            except OSError:
                pdf_bytes = 0
        item = {
            "id": f"q-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}",
            "book_id": req["book_id"],
            "title": req["title"],
            "subject": req["subject"],
            "lang": req["lang"],
            "pdf": req["pdf"],
            "bytes": pdf_bytes,
            "stages": req["stages"],
            "overwrite": req["overwrite"],
            "status": "queued",
            "job_id": None,
            "error": None,
            "created_at": now_iso(),
            "started_at": None,
            "ended_at": None,
        }
        data["items"].append(item)
        save_queue(data)
    ensure_worker()
    return item, None, 200


def ensure_worker() -> None:
    with QLOCK:
        thread = WORKER.get("thread")
        if thread is not None and getattr(thread, "is_alive", lambda: False)():
            return
        thread = threading.Thread(target=_worker_loop, name="kb-webui-queue", daemon=True)
        WORKER["thread"] = thread
        thread.start()


def _worker_loop() -> None:
    while True:
        with QLOCK:
            items = load_queue().get("items", [])
            if not any(it.get("status") in {"queued", "starting", "running"} for it in items):
                WORKER["thread"] = None
                return
        try:
            queue_step()
        except Exception as exc:  # noqa: BLE001 - worker không được chết vì một item lỗi
            sys.stderr.write(f"queue worker: {exc}\n")
        time.sleep(0.35)


def queue_step() -> None:
    """Một nhịp của worker: theo dõi job đang chạy hoặc khởi động item kế tiếp."""
    with QLOCK:
        data = load_queue()
        items = data["items"]
        running = next((it for it in items if it.get("status") in {"running", "starting"}), None)
        if running is not None:
            job_id = running.get("job_id")
            if running.get("status") == "starting":
                return  # một nhịp khác đang khởi động
            job = load_job(job_id) if job_id else None
            if job is None:
                running["status"] = "error"
                running["error"] = "Không đọc được job của mục này."
                running["ended_at"] = now_iso()
                save_queue(data)
                return
            if job.get("status") in TERMINAL_JOB:
                running["status"] = {"done": "done", "failed": "error", "cancelled": "cancelled"}[job["status"]]
                running["error"] = job.get("error")
                running["ended_at"] = now_iso()
                save_queue(data)
            return
        if ACTIVE.get("job_id"):
            return  # có job chạy qua /api/run, chờ xong rồi mới lấy item kế tiếp
        nxt = next((it for it in items if it.get("status") == "queued"), None)
        if nxt is None:
            return
        nxt["status"] = "starting"
        save_queue(data)
        item_id = nxt["id"]

    req = {
        "book_id": nxt["book_id"], "pdf": nxt.get("pdf"), "title": nxt["title"],
        "subject": nxt["subject"], "lang": nxt["lang"], "stages": nxt["stages"],
        "overwrite": bool(nxt.get("overwrite")),
    }
    job = None
    err = None
    try:
        # Nếu sách đã xuất hiện từ lúc xếp hàng thì kiểm tra lại trước khi chạy.
        fresh, error = validate_run({**req, "stages": req["stages"], "pdf": req["pdf"]})
        if error:
            err = error
        else:
            job = start_job(fresh)
    except Exception as exc:  # noqa: BLE001
        err = str(exc)
    with QLOCK:
        data = load_queue()
        cur = next((it for it in data["items"] if it.get("id") == item_id), None)
        if cur is not None:
            if job is not None and cur.get("status") == "cancelled":
                # Người dùng bấm Huỷ đúng lúc job vừa được khởi động.
                cancel_job(job["id"])
            elif job is not None:
                cur["status"] = "running"
                cur["job_id"] = job["id"]
                cur["started_at"] = now_iso()
            elif cur.get("status") != "cancelled":
                cur["status"] = "error"
                cur["error"] = err or "Không khởi động được job."
                cur["ended_at"] = now_iso()
            save_queue(data)


def queue_cancel(item_id: str | None = None) -> list[str]:
    """Huỷ một item hoặc toàn bộ hàng chờ; trả danh sách item đã đổi trạng thái."""
    changed: list[str] = []
    cancel_active_job: str | None = None
    with QLOCK:
        data = load_queue()
        for it in data["items"]:
            if item_id and it.get("id") != item_id:
                continue
            if it.get("status") == "queued":
                it["status"] = "cancelled"
                it["ended_at"] = now_iso()
                changed.append(it["id"])
            elif it.get("status") in {"running", "starting"}:
                if item_id is None or it.get("id") == item_id:
                    if it.get("job_id"):
                        cancel_active_job = it["job_id"]
                        cancel_job(it["job_id"])
                        it["error"] = "Đã yêu cầu huỷ"
                        changed.append(it["id"])
                    elif it.get("status") == "starting":
                        it["status"] = "cancelled"
                        it["ended_at"] = now_iso()
                        changed.append(it["id"])
        if cancel_active_job is None and item_id is None:
            # Không có item nào đang chạy nhưng vẫn có thể có job từ /api/run.
            pass
        save_queue(data)
    if item_id is None and cancel_active_job is None:
        # Huỷ tất cả: nếu đang có job chạy ngoài hàng chờ (/api/run) thì huỷ luôn.
        with LOCK:
            busy = ACTIVE.get("job_id")
        if busy and busy != "pending":
            cancel_job(str(busy))
    return changed


def queue_clear_finished() -> int:
    with QLOCK:
        data = load_queue()
        before = len(data["items"])
        data["items"] = [it for it in data["items"] if it.get("status") not in {"done", "error", "cancelled"}]
        save_queue(data)
        return before - len(data["items"])


def queue_remove(item_id: str) -> tuple[bool, str | None, int]:
    """Xoá một mục đã kết thúc khỏi hàng chờ server."""
    with QLOCK:
        data = load_queue()
        cur = next((it for it in data["items"] if it.get("id") == item_id), None)
        if cur is None:
            return False, "Không thấy mục trong hàng chờ.", 404
        if cur.get("status") not in {"done", "error", "cancelled"}:
            return False, "Mục đang chờ/chạy — hãy Huỷ trước khi bỏ.", 409
        data["items"] = [it for it in data["items"] if it.get("id") != item_id]
        save_queue(data)
        return True, None, 200


def queue_recover() -> None:
    """Sau khi server khởi động lại: item 'running' của tiến trình cũ coi như bị gián đoạn."""
    with QLOCK:
        data = load_queue()
        changed = False
        for it in data["items"]:
            if it.get("status") in {"running", "starting"}:
                job_id = it.get("job_id")
                job = load_job(job_id) if job_id else None
                if job is not None and job.get("status") in TERMINAL_JOB:
                    it["status"] = {"done": "done", "failed": "error", "cancelled": "cancelled"}[job["status"]]
                    it["error"] = job.get("error")
                    it["ended_at"] = job.get("ended_at") or now_iso()
                    changed = True
                else:
                    it["status"] = "error"
                    it["error"] = "Bị gián đoạn khi máy chủ tắt. Bấm Thử lại để chạy lại sách này."
                    it["ended_at"] = now_iso()
                    if job is not None and job.get("status") in {"starting", "running"}:
                        job["status"] = "failed"
                        job["error"] = it["error"]
                        job["ended_at"] = now_iso()
                        save_job(job)
                    changed = True
        if changed:
            save_queue(data)


def queue_public() -> dict:
    with QLOCK:
        data = load_queue()
    items = []
    for it in data["items"]:
        items.append({k: it.get(k) for k in (
            "id", "book_id", "title", "subject", "lang", "pdf", "bytes", "stages", "overwrite",
            "status", "job_id", "error", "created_at", "started_at", "ended_at",
        )})
    return {"items": items, "running": ACTIVE.get("job_id")}


class Handler(BaseHTTPRequestHandler):
    server_version = "KBIngest/0.2"

    def log_message(self, fmt, *args):  # noqa: A003
        sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, data) -> None:
        self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _error(self, status: int, message: str) -> None:
        self._json(status, {"ok": False, "error": message})

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > 2 * 1024 * 1024:
            raise ValueError("Body JSON không hợp lệ.")
        raw = self.rfile.read(length)
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Body phải là object JSON.")
        return data

    def _local_request(self) -> bool:
        """Chặn DNS rebinding (Host lạ) và gọi chéo origin từ trang web khác."""
        bound, port = self.server.server_address[:2]
        host = self.headers.get("Host", "")
        if bound in {"127.0.0.1", "::1"} and host not in {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"}:
            return False
        origin = self.headers.get("Origin")
        return origin is None or origin == f"http://{host}"

    def do_GET(self):  # noqa: N802
        if not self._local_request():
            return self._error(403, "Chỉ nhận request từ giao diện cục bộ.")
        parsed = urlparse(self.path)
        path = parsed.path
        if path in {"/", "/index.html"}:
            return self._send_file(UI_FILE)
        if path in {"/dashboard", "/dashboard.html"}:
            return self._send_file(ROOT / "dashboard.html")
        if path in {"/review", "/source_review.html"}:
            return self._send_file(ROOT / "source_review.html")
        if path == "/api/health":
            return self._json(200, {
                "ok": True,
                "version": "0.1",
                "python": sys.version.split()[0],
                "root": str(ROOT),
                "running": ACTIVE.get("job_id"),
                "stages": [
                    {"name": s, "code": STAGE_META[s][0], "label": STAGE_META[s][1],
                     "friendly": FRIENDLY_LABELS.get(s, STAGE_META[s][1]),
                     "desc": STAGE_META[s][2], "default": s in DEFAULT_STAGES}
                    for s in STAGE_ORDER
                ],
                "default_stages": DEFAULT_STAGES,
            })
        if path == "/api/books":
            return self._json(200, {"ok": True, "books": list_books()})
        if path == "/api/jobs":
            return self._json(200, {"ok": True, "jobs": recent_jobs()})
        if path == "/api/queue":
            pub = queue_public()
            return self._json(200, {"ok": True, **pub})
        if path.startswith("/api/jobs/"):
            job_id = path.rsplit("/", 1)[-1]
            job = load_job(job_id)
            if not job:
                return self._error(404, "Không thấy job.")
            job = dict(job)
            job["log_tail"] = tail_lines(job_dir(job_id) / "pipeline.log")
            job["ok"] = True
            return self._json(200, job)
        if path == "/api/summary":
            book = parse_qs(parsed.query).get("book", [""])[0]
            if not BOOK_RE.match(book):
                return self._error(400, "book không hợp lệ.")
            if not (ROOT / "data" / "work" / book).exists():
                return self._error(404, "Không thấy sách.")
            return self._json(200, {"ok": True, "book": book_summary(book)})
        if path == "/api/library/book":
            book = parse_qs(parsed.query).get("book", [""])[0]
            if not BOOK_RE.match(book):
                return self._error(400, "book không hợp lệ.")
            manifest, err = library_manifest(book)
            if err:
                return self._error(404, err)
            return self._json(200, {"ok": True, "book": manifest})
        if path == "/api/library/file":
            qs = parse_qs(parsed.query)
            book = qs.get("book", [""])[0]
            rel = qs.get("path", [""])[0]
            if not BOOK_RE.match(book):
                return self._error(400, "book không hợp lệ.")
            target, status, err = safe_library_file(book, rel)
            if target is None:
                return self._error(status, err)
            return self._send_file(target)
        if path == "/api/library/zip":
            book = parse_qs(parsed.query).get("book", [""])[0]
            if not BOOK_RE.match(book):
                return self._error(400, "book không hợp lệ.")
            data, err = library_zip(book)
            if data is None:
                return self._error(404, err or "Không có file.")
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Content-Disposition", f'attachment; filename="{book}.zip"')
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)
            return
        if path.startswith("/vendor/"):
            rel = path[len("/vendor/"):]
            if _bad_relative(rel):
                return self._error(400, "Đường dẫn không hợp lệ.")
            vendor = TOOLS / "vendor"
            try:
                target = (vendor / rel).resolve(strict=True)
                target.relative_to(vendor.resolve())
            except (OSError, ValueError):
                return self._error(404, "Not found")
            if not target.is_file():
                return self._error(404, "Not found")
            return self._send_file(target)
        return self._error(404, "Not found")

    def do_POST(self):  # noqa: N802
        if not self._local_request():
            self.close_connection = True
            # Đọc nốt body (có giới hạn) để client không bị reset kết nối khi nhận 403.
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if 0 < length <= 2 * 1024 * 1024:
                    self.rfile.read(length)
            except (ValueError, OSError):
                pass
            return self._error(403, "Chỉ nhận request từ giao diện cục bộ.")
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/api/upload":
            return self._upload(parsed)
        if path == "/api/queue":
            try:
                payload = self._read_json()
            except (ValueError, json.JSONDecodeError) as exc:
                return self._error(400, f"JSON lỗi: {exc}")
            item, error, status = queue_add(payload)
            if error:
                return self._error(status, error)
            return self._json(200, {"ok": True, "item": item})
        if path == "/api/queue/cancel":
            try:
                payload = self._read_json()
            except (ValueError, json.JSONDecodeError):
                payload = {}
            item_id = payload.get("item_id") if isinstance(payload, dict) else None
            if item_id is not None and not str(item_id).startswith("q-"):
                return self._error(400, "item_id không hợp lệ.")
            changed = queue_cancel(str(item_id) if item_id else None)
            return self._json(200, {"ok": True, "changed": changed})
        if path == "/api/queue/clear":
            return self._json(200, {"ok": True, "removed": queue_clear_finished()})
        if path == "/api/queue/remove":
            try:
                payload = self._read_json()
            except (ValueError, json.JSONDecodeError) as exc:
                return self._error(400, f"JSON lỗi: {exc}")
            item_id = str(payload.get("item_id") or "")
            if not item_id.startswith("q-"):
                return self._error(400, "item_id không hợp lệ.")
            ok, error, status = queue_remove(item_id)
            if not ok:
                return self._error(status, error or "Không xoá được mục.")
            return self._json(200, {"ok": True, "item_id": item_id})
        if path == "/api/run":
            try:
                payload = self._read_json()
            except (ValueError, json.JSONDecodeError) as exc:
                return self._error(400, f"JSON lỗi: {exc}")
            with LOCK:
                if ACTIVE.get("job_id"):
                    return self._error(409, f"Đang chạy job {ACTIVE['job_id']}; chờ hoặc huỷ trước.")
                ACTIVE["job_id"] = "pending"  # giữ chỗ trong cùng lock, tránh chạy trùng
            job = None
            try:
                req, error = validate_run(payload)
                if error:
                    return self._error(409 if "tồn tại" in error else 400, error)
                job = start_job(req)
            finally:
                if job is None:
                    with LOCK:
                        ACTIVE["job_id"] = None
            return self._json(200, {"ok": True, "job": job})
        if path.startswith("/api/jobs/") and path.endswith("/cancel"):
            job_id = path.split("/")[-2]
            if not cancel_job(job_id):
                return self._error(404, "Không thấy job.")
            return self._json(200, {"ok": True, "job_id": job_id, "cancel_requested": True})
        if path == "/api/library/open-folder":
            try:
                payload = self._read_json()
            except (ValueError, json.JSONDecodeError) as exc:
                return self._error(400, f"JSON lỗi: {exc}")
            book = str(payload.get("book") or "")
            if not BOOK_RE.match(book):
                return self._error(400, "book không hợp lệ.")
            base = find_book_dir(book)
            if base is None:
                return self._error(404, "Không thấy sách trong library.")
            try:
                open_folder(base)
            except OSError as exc:
                return self._error(500, f"Không mở được thư mục: {exc}")
            return self._json(200, {"ok": True, "dir": str(base.relative_to(ROOT.resolve())).replace("\\", "/") + "/"})
        return self._error(404, "Not found")

    def _upload(self, parsed) -> None:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self._error(400, "Content-Length không hợp lệ.")
        if length <= 0:
            return self._error(400, "File rỗng.")
        if length > MAX_UPLOAD:
            return self._error(413, f"File quá lớn (tối đa {MAX_UPLOAD // (1024 * 1024)} MB).")
        name = parse_qs(parsed.query).get("name", ["upload.pdf"])[0]
        try:
            safe = safe_pdf_name(name)
        except ValueError as exc:
            return self._error(400, str(exc))
        INBOX.mkdir(parents=True, exist_ok=True)
        dest = unique_path(INBOX / safe)
        remaining = length
        try:
            with dest.open("wb") as fh:
                while remaining > 0:
                    chunk = self.rfile.read(min(1024 * 1024, remaining))
                    if not chunk:
                        break
                    fh.write(chunk)
                    remaining -= len(chunk)
        except OSError as exc:
            return self._error(500, f"Không ghi được file: {exc}")
        if remaining:
            dest.unlink(missing_ok=True)
            return self._error(400, "Tải lên không đủ dữ liệu.")
        with dest.open("rb") as fh:
            is_pdf = b"%PDF-" in fh.read(1024)
        if not is_pdf:
            dest.unlink(missing_ok=True)
            return self._error(400, "Nội dung không phải PDF.")
        return self._json(200, {
            "ok": True,
            "path": str(dest.relative_to(ROOT)).replace("\\", "/"),
            "name": dest.name,
            "bytes": dest.stat().st_size,
        })

    def _send_file(self, path: Path) -> None:
        if not path.is_file():
            return self._error(404, f"Chưa có {path.name}.")
        try:
            body = path.read_bytes()
        except OSError as exc:
            return self._error(500, f"Không đọc được file: {exc}")
        content_type = {
            ".html": "text/html; charset=utf-8",
            ".js": "text/javascript; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".json": "application/json; charset=utf-8",
            ".txt": "text/plain; charset=utf-8",
            ".md": "text/plain; charset=utf-8",
            ".jsonl": "application/x-ndjson; charset=utf-8",
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".gif": "image/gif",
            ".svg": "image/svg+xml",
            ".woff2": "font/woff2",
            ".woff": "font/woff",
            ".ttf": "font/ttf",
            ".ico": "image/x-icon",
        }.get(path.suffix.lower(), "application/octet-stream")
        return self._send(200, body, content_type)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Web UI nhập PDF và chạy pipeline local.")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--open", action="store_true", help="mở trình duyệt sau khi server chạy")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    if not UI_FILE.exists():
        print(f"Thiếu giao diện: {UI_FILE}", file=sys.stderr)
        return 2
    if not str(SRC) in sys.path:
        sys.path.insert(0, str(SRC))
    INBOX.mkdir(parents=True, exist_ok=True)
    JOB_ROOT.mkdir(parents=True, exist_ok=True)
    queue_recover()
    ensure_worker()

    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    httpd.daemon_threads = True
    url = f"http://{args.host}:{args.port}/"
    if not args.quiet:
        print(f"KB Ingest Studio: {url}")
        print(f"  dữ liệu tải lên: {INBOX}")
        print(f"  job log: {JOB_ROOT}")
        print("  Ctrl+C để dừng.")
    if args.open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
