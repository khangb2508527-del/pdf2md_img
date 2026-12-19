#!/usr/bin/env python3
"""Web UI cục bộ: nhập PDF và chạy pipeline pdf2md → md2chunk (0 request mạng).

Chạy: ``python tools/webui.py`` rồi mở ``http://127.0.0.1:8765``.

Server chỉ nghe loopback, chỉ chạy các tầng local (probe → qa). Không đọc
``API.txt``, ``.env`` hay ``data/.openrouter_key``; không gọi provider.
"""
from __future__ import annotations

import argparse
import ipaddress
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
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse, urlsplit

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
TOOLS = Path(__file__).resolve().parent
UI_FILE = TOOLS / "webui.html"
INBOX = ROOT / "data" / "inbox"
JOB_ROOT = ROOT / "data" / "webui" / "jobs"
MAX_UPLOAD = 400 * 1024 * 1024
BOOK_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}$")
# subject/lang đi vào đường dẫn library/<subject>/<book> nên phải là một đoạn tên an toàn.
SUBJECT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$")
LANG_RE = re.compile(r"^[A-Za-z]{2,8}$")
JOB_RE = re.compile(r"^job-\d{8}-\d{6}-[0-9a-f]{4}$")
SECRET_NAMES = {"api.txt", ".env", ".openrouter_key"}

STAGE_ORDER = [
    "probe", "structure", "pages", "text", "figures", "formulas", "vision",
    "merge", "chunk", "index", "release", "qa", "verify", "eval", "stats",
]
STAGE_META = {
    "probe": ("S0", "Khám nghiệm PDF", "Đọc font, trang, phân loại; ghi profile.v1.json", True),
    "structure": ("S1", "Dựng cấu trúc", "Tạo book.v1.json từ profile (chương/mục)", True),
    "pages": ("S2", "Phân loại trang", "TEXT / MATH / FIGURE / INDEX / BLANK", True),
    "text": ("S3", "Văn bản + toán", "Trích block theo hình học, ghép span", True),
    "figures": ("S5", "Cắt hình", "Tách hình + caption, xuất PNG", False),
    "formulas": ("S4", "Công thức khó", "Phát hiện phân số/stacked/glyph lạ", False),
    "vision": ("S6", "Vision công thức", "Gửi crop công thức khó lên model free (cần API key, có request mạng); merge sẽ dùng kết quả", False),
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
# Mã thoát CLI báo "xong nhưng có cờ" (S1 flagged, S3 font chưa map, S8 flagged/QA/verify).
# Chỉ coi là cảnh báo khi log không có dòng lỗi CLI; mã khác vẫn là thất bại.
WARN_CODES = {
    "structure": {4},
    "text": {4},
    "release": {3},
    "qa": {3},
    "verify": {3},
}
CLI_ERROR_PREFIXES = ("Lỗi dữ liệu:", "Lỗi:", "Lỗi cấu hình/provider:", "Hết ngân sách:", "Traceback (most recent call last):")

LOCK = threading.Lock()
ACTIVE: dict[str, object] = {"job_id": None, "proc": None}
JOBS: dict[str, dict] = {}


def is_loopback_host(host: str) -> bool:
    """Return True only for localhost names and IP addresses in the loopback range."""
    value = str(host or "").strip().strip("[]").rstrip(".").lower()
    if value == "localhost":
        return True
    try:
        return ipaddress.ip_address(value).is_loopback
    except ValueError:
        return False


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
        return ["structure", book, "--subject", req["subject"], "--title", req["title"], "--lang", req["lang"]]
    if stage == "vision":
        return ["vision", book, "--mode", "equations"]
    if stage in {"pages", "text", "figures", "formulas", "merge", "chunk", "index", "release", "qa", "verify", "eval"}:
        return [stage, book]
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
    for line in proc.stdout:
        _log_line(job, line)
        stripped = line.strip()
        if not cli_error and stripped.startswith(CLI_ERROR_PREFIXES):
            cli_error = stripped[:300]
    rc = proc.wait()
    stage["seconds"] = round(time.time() - started, 1)
    stage["returncode"] = rc
    if cli_error:
        stage["cli_error"] = cli_error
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
            if rc != 0 and rc in WARN_CODES.get(stage["name"], set()) and not stage.get("cli_error"):
                stage["status"] = "warned"
                stage["note"] = f"mã {rc} — xong kèm cờ cảnh báo"
                job.setdefault("warnings", []).append(f"{stage['name']}: mã {rc} (cờ cảnh báo)")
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
        run_stats = False
        if job.get("cancel_requested"):
            job["status"] = "cancelled"
        elif ok:
            job["status"] = "done"
            try:
                job["result"] = book_summary(job["book_id"])
            except Exception as exc:  # noqa: BLE001 - job đã xong, không đổi trạng thái
                job["result"] = None
                job["warning"] = f"không đọc được summary: {exc}"
            run_stats = not any(st.get("name") == "stats" for st in job["stages"])
        else:
            job["status"] = "failed"
        save_job(job)
        # Nhả khoá TRƯỚC khi chạy stats (tối đa 120 s) để không chặn job kế tiếp.
        with LOCK:
            ACTIVE["job_id"] = None
            ACTIVE["proc"] = None
        if run_stats:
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


def mark_orphaned_jobs() -> int:
    """Job còn 'starting/running' khi server khởi động lại thì tiến trình đã chết: đánh dấu interrupted
    (nếu không, giao diện sẽ thăm dò job đó mãi mãi)."""
    count = 0
    if not JOB_ROOT.exists():
        return 0
    for path in JOB_ROOT.glob("*/job.json"):
        data = read_json(path)
        if not data or data.get("status") not in {"starting", "running"}:
            continue
        data["status"] = "interrupted"
        data["ended_at"] = data.get("ended_at") or now_iso()
        data["error"] = data.get("error") or "Server khởi động lại trong lúc job đang chạy."
        for stage in data.get("stages") or []:
            if stage.get("status") in {"running", "queued"}:
                stage["status"] = "cancelled"
        write_json(path, data)
        count += 1
    return count


def try_reserve() -> bool:
    """Giữ chỗ nguyên tử cho job mới (kiểm tra + đặt cờ trong cùng một khoá)."""
    with LOCK:
        if ACTIVE.get("job_id"):
            return False
        ACTIVE["job_id"] = "reserving"
        return True


def release_reservation() -> None:
    with LOCK:
        if ACTIVE.get("job_id") == "reserving":
            ACTIVE["job_id"] = None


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
    # The UI has one active pipeline process. Never let a stale/finished job
    # request cancellation of whichever unrelated process happens to be active.
    with LOCK:
        if ACTIVE.get("job_id") != job_id:
            return False
        job = load_job(job_id)
        if not job or job.get("status") not in {"starting", "running"}:
            return False
        job["cancel_requested"] = True
        save_job(job)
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
    subject = str(payload.get("subject") or "unknown").strip() or "unknown"
    if not SUBJECT_RE.match(subject):
        return None, "subject chỉ gồm chữ, số, '-' hoặc '_' (tối đa 40 ký tự), không chứa '/' hay '..'."
    title = " ".join(str(payload.get("title") or book).split())[:200] or book
    lang = str(payload.get("lang") or "vi").strip() or "vi"
    if not LANG_RE.match(lang):
        return None, "lang không hợp lệ."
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


class Handler(BaseHTTPRequestHandler):
    server_version = "KBIngest/0.1"

    def log_message(self, fmt, *args):  # noqa: A003
        sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, data) -> None:
        self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _error(self, status: int, message: str) -> None:
        self._json(status, {"ok": False, "error": message})

    def _local_authority(self, authority: str) -> tuple[str, int] | None:
        """Parse an authority and accept only loopback hosts on this server's port."""
        try:
            parsed = urlsplit("//" + authority)
            host = parsed.hostname
            port = parsed.port if parsed.port is not None else 80
        except (AttributeError, ValueError):
            return None
        if (
            not host
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path
            or parsed.query
            or parsed.fragment
            or not is_loopback_host(host)
            or port != self.server.server_port
        ):
            return None
        return host.rstrip(".").lower(), port

    def _check_request(self, *, require_origin: bool = False) -> bool:
        """Reject DNS-rebinding Host headers and cross-origin state-changing requests."""
        host = self._local_authority(self.headers.get("Host", ""))
        if host is None:
            self._error(403, "Host không hợp lệ; Web UI chỉ chấp nhận kết nối loopback.")
            return False
        if require_origin:
            origin_value = self.headers.get("Origin", "")
            try:
                origin = urlsplit(origin_value)
            except ValueError:
                origin = None
            origin_host = (
                self._local_authority(origin.netloc)
                if origin is not None and origin.scheme == "http" and not origin.path
                and not origin.query and not origin.fragment
                and origin.username is None and origin.password is None
                else None
            )
            if origin_host is None or origin_host != host:
                self._error(403, "Origin không hợp lệ; yêu cầu phải cùng nguồn với Web UI.")
                return False
        return True

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > 2 * 1024 * 1024:
            raise ValueError("Body JSON không hợp lệ.")
        raw = self.rfile.read(length)
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Body phải là object JSON.")
        return data

    def _guarded(self, fn) -> None:
        try:
            return fn()
        except (BrokenPipeError, ConnectionResetError):
            return None
        except Exception as exc:  # noqa: BLE001 - luôn trả JSON thay vì cắt kết nối
            sys.stderr.write(f"lỗi xử lý {self.command} {self.path}: {exc!r}\n")
            return self._error(500, "Lỗi nội bộ server.")

    def do_GET(self):  # noqa: N802
        return self._guarded(self._get)

    def do_POST(self):  # noqa: N802
        return self._guarded(self._post)

    def _get(self) -> None:
        if not self._check_request():
            return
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
                     "desc": STAGE_META[s][2], "default": s in DEFAULT_STAGES}
                    for s in STAGE_ORDER
                ],
                "default_stages": DEFAULT_STAGES,
            })
        if path == "/api/books":
            return self._json(200, {"ok": True, "books": list_books()})
        if path == "/api/jobs":
            return self._json(200, {"ok": True, "jobs": recent_jobs()})
        if path.startswith("/api/jobs/"):
            job_id = path.rsplit("/", 1)[-1]
            if not JOB_RE.match(job_id):
                return self._error(404, "Không thấy job.")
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
        return self._error(404, "Not found")

    def _post(self) -> None:
        if not self._check_request(require_origin=True):
            return
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/api/upload":
            return self._upload(parsed)
        if path == "/api/run":
            try:
                payload = self._read_json()
            except (ValueError, json.JSONDecodeError) as exc:
                return self._error(400, f"JSON lỗi: {exc}")
            if not try_reserve():
                return self._error(409, f"Đang chạy job {ACTIVE.get('job_id')}; chờ hoặc huỷ trước.")
            try:
                req, error = validate_run(payload)
                if error:
                    return self._error(409 if "tồn tại" in error else 400, error)
                job = start_job(req)
            finally:
                release_reservation()
            return self._json(200, {"ok": True, "job": job})
        if path.startswith("/api/jobs/") and path.endswith("/cancel"):
            job_id = path.split("/")[-2]
            if not JOB_RE.match(job_id) or not cancel_job(job_id):
                return self._error(404, "Không thấy job.")
            return self._json(200, {"ok": True, "job_id": job_id, "cancel_requested": True})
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
                    if remaining == length and not chunk.startswith(b"%PDF-"):
                        fh.close()
                        dest.unlink(missing_ok=True)
                        return self._error(400, "File không phải PDF (thiếu dấu %PDF-).")
                    fh.write(chunk)
                    remaining -= len(chunk)
        except OSError as exc:
            return self._error(500, f"Không ghi được file: {exc}")
        if remaining:
            dest.unlink(missing_ok=True)
            return self._error(400, "Tải lên không đủ dữ liệu.")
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

    if not is_loopback_host(args.host):
        print(
            "Từ chối bind Web UI vào địa chỉ không phải loopback; "
            "server chỉ dành cho máy cục bộ.",
            file=sys.stderr,
        )
        return 2
    if not UI_FILE.exists():
        print(f"Thiếu giao diện: {UI_FILE}", file=sys.stderr)
        return 2
    if not str(SRC) in sys.path:
        sys.path.insert(0, str(SRC))
    INBOX.mkdir(parents=True, exist_ok=True)
    JOB_ROOT.mkdir(parents=True, exist_ok=True)
    mark_orphaned_jobs()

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
