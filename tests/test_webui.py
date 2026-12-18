"""Test web UI nhập PDF: validate, upload, job lifecycle, không chạy pipeline thật."""

import importlib.util
import json
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("webui", ROOT / "tools" / "webui.py")
webui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(webui)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(webui, "ROOT", tmp_path)
    monkeypatch.setattr(webui, "INBOX", tmp_path / "data" / "inbox")
    monkeypatch.setattr(webui, "JOB_ROOT", tmp_path / "data" / "webui" / "jobs")
    webui.JOBS.clear()
    webui.ACTIVE.update({"job_id": None, "proc": None})
    webui.WORKER["thread"] = None
    return tmp_path


@pytest.fixture
def server(env):
    handler = type("QuietHandler", (webui.Handler,), {"log_message": lambda *a, **k: None})
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    httpd.daemon_threads = True
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_port}"
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def call(base, path, method="GET", body=None, headers=None):
    req = urllib.request.Request(base + path, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=5) as res:
            return res.status, res.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def call_json(base, path, method="GET", payload=None):
    body = None
    headers = {}
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    status, raw = call(base, path, method, body, headers)
    return status, json.loads(raw.decode("utf-8"))


def test_slugify_and_safe_name():
    assert webui.slugify("Động học chất điểm.pdf") == "dong-hoc-chat-diem-pdf"
    assert webui.safe_pdf_name("../../Sách hay.PDF") == "S-ch-hay.pdf"
    with pytest.raises(ValueError):
        webui.safe_pdf_name("tailieu.docx")


def test_build_plan_theo_thu_tu(env):
    req = {
        "book_id": "ab", "pdf": "data/inbox/x.pdf", "title": "X",
        "subject": "physics", "lang": "vi", "stages": ["chunk", "probe", "text"],
    }
    plan = webui.build_plan(req)
    assert [s["name"] for s in plan] == ["probe", "text", "chunk"]
    assert all(s["status"] == "queued" for s in plan)
    assert plan[0]["argv"][:2] == ["probe", "data/inbox/x.pdf"]


def test_validate_run_cases(env):
    inbox = env / "data" / "inbox"
    inbox.mkdir(parents=True)
    (inbox / "a.pdf").write_bytes(b"%PDF-1.4")

    ok, err = webui.validate_run({"book_id": "ab", "stages": ["probe"], "pdf": "data/inbox/a.pdf"})
    assert err is None and ok["stages"] == ["probe"] and ok["pdf"] == "data/inbox/a.pdf"

    _, err = webui.validate_run({"book_id": "Bad_ID", "stages": ["probe"], "pdf": "data/inbox/a.pdf"})
    assert "book_id" in err

    _, err = webui.validate_run({"book_id": "ab", "stages": [], "pdf": "data/inbox/a.pdf"})
    assert "ít nhất" in err

    _, err = webui.validate_run({"book_id": "ab", "stages": ["launch"], "pdf": "data/inbox/a.pdf"})
    assert "không hợp lệ" in err

    _, err = webui.validate_run({"book_id": "ab", "stages": ["probe"], "pdf": "data/inbox/missing.pdf"})
    assert "Không tìm thấy" in err

    outside = env / "outside.pdf"
    outside.write_bytes(b"%PDF")
    _, err = webui.validate_run({"book_id": "ab", "stages": ["probe"], "pdf": "outside.pdf"})
    assert "data/inbox" in err

    (env / "data" / "work" / "ab").mkdir(parents=True)
    _, err = webui.validate_run({"book_id": "ab", "stages": ["probe"], "pdf": "data/inbox/a.pdf"})
    assert "tồn tại" in err
    ok, err = webui.validate_run({
        "book_id": "ab", "stages": ["probe"], "pdf": "data/inbox/a.pdf", "overwrite": True,
    })
    assert err is None and ok["overwrite"] is True

    _, err = webui.validate_run({"book_id": "cd", "stages": ["text"]})
    assert "Chạy probe trước" in err


def test_upload_health_and_books(env, server):
    status, raw = call(server, "/api/health")
    health = json.loads(raw)
    assert status == 200 and health["ok"] is True
    assert len(health["stages"]) == 14
    assert "probe" in health["default_stages"]

    status, raw = call(server, "/")
    assert status == 200 and "KB Ingest Studio" in raw.decode("utf-8")

    body = b"%PDF-1.4\n% smoke\n"
    status, raw = call(
        server, "/api/upload?name=" + urllib.parse.quote("Sách mới.pdf"),
        method="POST", body=body, headers={"Content-Type": "application/pdf"},
    )
    data = json.loads(raw)
    assert status == 200 and data["ok"] is True
    assert data["path"] == "data/inbox/S-ch-m-i.pdf"
    assert (env / data["path"]).read_bytes() == body

    work = env / "data" / "work" / "ab"
    work.mkdir(parents=True)
    (work / "book.v1.json").write_text(json.dumps({
        "title": "Sách A", "subject": "physics", "lang": "vi", "chapters": [{"n": 1}],
    }), encoding="utf-8")
    (work / "pages.jsonl").write_text('{"page":1}\n{"page":2}\n', encoding="utf-8")
    (work / "blocks.jsonl").write_text("{}\n{}\n{}\n", encoding="utf-8")
    (work / "qa.summary.json").write_text(json.dumps({"needs_review": 1, "unresolved_glyph": 2}), encoding="utf-8")
    (work / "chunks.summary.json").write_text(json.dumps({"chunks": 7}), encoding="utf-8")
    (work / "release.v2.json").write_text(json.dumps({"status": "flagged", "totals": {}}), encoding="utf-8")

    status, raw = call(server, "/api/books")
    books = json.loads(raw)["books"]
    assert status == 200 and len(books) == 1
    assert books[0]["book_id"] == "ab" and books[0]["chunks"] == 7
    assert books[0]["status"] == "flagged" and books[0]["needs_review"] == 1

    status, raw = call(server, "/api/summary?book=ab")
    assert status == 200 and json.loads(raw)["book"]["pages"] == 2


def test_run_rejections_and_not_found(env, server):
    status, data = call_json(server, "/api/run", "POST", {"book_id": "ab", "stages": []})
    assert status == 400 and "ít nhất" in data["error"]

    status, data = call_json(server, "/api/jobs/job-nope")
    assert status == 404 and data["ok"] is False

    webui.ACTIVE["job_id"] = "job-busy"
    try:
        status, data = call_json(server, "/api/run", "POST", {"book_id": "ab", "stages": ["qa"]})
        assert status == 409 and "job-busy" in data["error"]
    finally:
        webui.ACTIVE["job_id"] = None

    status, raw = call(server, "/khong-co")
    assert status == 404 and json.loads(raw)["ok"] is False


def test_execute_job_khong_treo_khi_stage_loi(env, monkeypatch):
    job = {
        "id": "job-test", "book_id": "ab", "pdf": None, "title": "A",
        "subject": "physics", "lang": "vi", "status": "starting",
        "created_at": webui.now_iso(), "started_at": None, "ended_at": None,
        "error": None, "result": None,
        "stages": [{"name": "probe", "code": "S0", "label": "Probe", "status": "queued",
                    "seconds": None, "returncode": None, "argv": ["probe", "x.pdf"]}],
    }
    webui.job_dir(job["id"]).mkdir(parents=True, exist_ok=True)

    def boom(_job, _stage):
        raise OSError("python không chạy được")

    monkeypatch.setattr(webui, "_run_stage", boom)
    webui.execute_job(job)

    assert job["status"] == "failed"
    assert "python không chạy được" in job["error"]
    assert job["stages"][0]["status"] == "failed"
    assert webui.ACTIVE["job_id"] is None and webui.ACTIVE["proc"] is None
    saved = json.loads((webui.job_dir(job["id"]) / "job.json").read_text(encoding="utf-8"))
    assert saved["status"] == "failed"


def _mkjob(job_id, stages):
    return {
        "id": job_id, "book_id": "ab", "pdf": None, "title": "A",
        "subject": "physics", "lang": "vi", "status": "starting",
        "created_at": webui.now_iso(), "started_at": None, "ended_at": None,
        "error": None, "result": None,
        "stages": [
            {"name": name, "code": "S1", "label": name, "status": "queued",
             "seconds": None, "returncode": None, "argv": [name, "ab"]}
            for name in stages
        ],
    }


def test_execute_job_co_canh_bao_van_tiep_tuc(env, monkeypatch):
    job = _mkjob("job-warn", ["structure", "pages"])
    webui.job_dir(job["id"]).mkdir(parents=True, exist_ok=True)
    seen = []

    def fake(_job, stage):
        seen.append(stage["name"])
        if stage["name"] == "structure":
            # Chuẩn mới: tầng xong trả 0 kèm cảnh báo trong JSON (cli_warning).
            stage["cli_warning"] = "synthetic_chapter"
            stage["warnings"] = ["synthetic_chapter"]
        return 0

    monkeypatch.setattr(webui, "_run_stage", fake)
    webui.execute_job(job)

    assert seen == ["structure", "pages"]
    assert job["status"] == "done"
    assert job["stages"][0]["status"] == "warned"
    assert job["stages"][1]["status"] == "done"
    assert job["warnings"] and "structure" in job["warnings"][0]


def test_execute_job_ma_khac_0_la_that_bai(env, monkeypatch):
    job = _mkjob("job-rc4", ["structure", "pages"])
    webui.job_dir(job["id"]).mkdir(parents=True, exist_ok=True)
    seen = []

    def fake(_job, stage):
        seen.append(stage["name"])
        return 4

    monkeypatch.setattr(webui, "_run_stage", fake)
    webui.execute_job(job)

    assert seen == ["structure"]
    assert job["status"] == "failed"
    assert job["stages"][0]["status"] == "failed"


def test_stage_argv_json_cho_tang_canh_bao():
    req = {"book_id": "ab", "pdf": None, "subject": "physics", "title": "A", "lang": "vi"}
    for name in ("structure", "text", "release", "qa", "verify"):
        assert "--json" in webui.stage_argv(name, req)
    assert "--json" not in webui.stage_argv("chunk", req)


def test_execute_job_loi_cli_khong_bi_coi_la_canh_bao(env, monkeypatch):
    job = _mkjob("job-clierr", ["structure", "pages"])
    webui.job_dir(job["id"]).mkdir(parents=True, exist_ok=True)
    seen = []

    def fake(_job, stage):
        seen.append(stage["name"])
        stage["cli_error"] = "Lỗi dữ liệu: hỏng"
        return 4

    monkeypatch.setattr(webui, "_run_stage", fake)
    webui.execute_job(job)

    assert seen == ["structure"]
    assert job["status"] == "failed"
    assert job["stages"][0]["status"] == "failed"
    assert "Lỗi dữ liệu" in job["error"]


def test_health_co_nhan_buoc_de_hieu(server):
    status, raw = call(server, "/api/health")
    health = json.loads(raw)
    assert status == 200
    stages = {s["name"]: s for s in health["stages"]}
    assert stages["probe"]["friendly"] == "Đọc thông tin PDF"
    assert stages["merge"]["friendly"] == "Ghép thành Markdown"
    assert all(s.get("friendly") for s in stages.values())
    # Các trường cũ vẫn giữ nguyên cho client cũ.
    assert stages["probe"]["label"] == "Khám nghiệm PDF"
    assert stages["chunk"]["default"] is True


def _make_library(env):
    lib = env / "library" / "physics" / "ab"
    (lib / "figures").mkdir(parents=True)
    (lib / "ch01.md").write_text(
        "---\nbook_id: ab\n---\n\n# Ch 1: Mở đầu\n\n<!-- trang 2, khối 3: confidence thấp; has_math -->\n\n"
        "Nội dung **đậm** và $x^2$.\n",
        encoding="utf-8",
    )
    (lib / "ch02.md").write_text("# Ch 2: Tiếp\n\nNội dung 2.\n", encoding="utf-8")
    (lib / "index.md").write_text("# Mục lục\n", encoding="utf-8")
    (lib / "chunks.jsonl").write_text('{"chunk_id":"ab:1"}\n', encoding="utf-8")
    (lib / "index.sqlite").write_bytes(b"SQLite" + b"x" * 1000)
    (lib / "book.v1.json").write_text(json.dumps({
        "book_id": "ab", "subject": "physics", "title": "Sách A",
        "chapters": [
            {"chapter_id": "ch01", "number": 1, "title": "Mở đầu", "page_start": 1, "page_end": 2},
            {"chapter_id": "ch02", "number": 2, "title": "Tiếp", "page_start": 3, "page_end": 4},
        ],
    }, ensure_ascii=False), encoding="utf-8")
    (lib / "figures" / "f1.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 20)
    work = env / "data" / "work" / "ab"
    work.mkdir(parents=True)
    (work / "book.v1.json").write_text(json.dumps({"title": "Sách A", "subject": "physics", "chapters": [{}, {}]}), encoding="utf-8")
    (work / "chunks.summary.json").write_text(json.dumps({"chunks": 3}), encoding="utf-8")
    return lib


def test_library_book_manifest_va_file(env, server):
    _make_library(env)
    status, raw = call(server, "/api/library/book?book=ab")
    data = json.loads(raw)
    assert status == 200 and data["ok"] is True
    book = data["book"]
    assert book["title"] == "Sách A" and book["subject"] == "physics"
    assert book["dir"] == "library/physics/ab/"
    assert book["dir_abs"] == str((env / "library" / "physics" / "ab").resolve())
    assert [c["file"] for c in book["chapters"]] == ["ch01.md", "ch02.md"]
    assert book["chapters"][0]["flags"] == 1 and book["chapters"][1]["flags"] == 0
    assert book["flags_total"] == 1 and book["figures"] == 1 and book["has_chunks"] is True

    status, raw = call(server, "/api/library/file?book=ab&path=ch01.md")
    assert status == 200 and "Ch 1: Mở đầu" in raw.decode("utf-8")
    status, raw = call(server, "/api/library/file?book=ab&path=figures/f1.png")
    assert status == 200 and raw.startswith(b"\x89PNG")

    status, data = call_json(server, "/api/library/book?book=Bad_ID")
    assert status == 400
    status, data = call_json(server, "/api/library/book?book=zz")
    assert status == 404


def test_library_file_chan_traversal_va_tuyet_doi(env, server):
    lib = _make_library(env)
    (env / "secret.txt").write_text("TOPSECRET", encoding="utf-8")
    (env / "library" / "other.txt").write_text("OTHER", encoding="utf-8")
    for bad in ["../other.txt", "../../secret.txt", "..\\..\\secret.txt", "/etc/passwd", "C:/Windows/win.ini",
                "figures/../../secret.txt", "ch01.md/../../ch01.md", "", "~/secret.txt"]:
        status, raw = call(server, "/api/library/file?book=ab&path=" + urllib.parse.quote(bad, safe=""))
        assert status in (400, 403, 404), (bad, status)
        assert b"TOPSECRET" not in raw and b"OTHER" not in raw
    status, data = call_json(server, "/api/library/file?book=ab&path=missing.md")
    assert status == 403


def test_library_file_chan_symlink_ra_ngoai(env, server):
    lib = _make_library(env)
    outside = env / "outside.txt"
    outside.write_text("TOPSECRET", encoding="utf-8")
    link = lib / "leak.md"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("môi trường không tạo được symlink")
    status, raw = call(server, "/api/library/file?book=ab&path=leak.md")
    assert status == 403 and b"TOPSECRET" not in raw


def test_library_zip_du_noi_dung_can_thiet(env, server):
    import io
    import zipfile

    _make_library(env)
    status, raw = call(server, "/api/library/zip?book=ab")
    assert status == 200
    zf = zipfile.ZipFile(io.BytesIO(raw))
    names = set(zf.namelist())
    assert {"ch01.md", "ch02.md", "index.md", "chunks.jsonl", "book.v1.json", "figures/f1.png"} <= names
    assert "index.sqlite" not in names
    assert "Ch 2: Tiếp" in zf.read("ch02.md").decode("utf-8")

    status, data = call_json(server, "/api/library/zip?book=zz")
    assert status == 404


def test_open_folder_chi_goi_ham_va_chan_origin(env, server, monkeypatch):
    lib = _make_library(env)
    called = []
    monkeypatch.setattr(webui, "open_folder", lambda p: called.append(Path(p)))
    status, data = call_json(server, "/api/library/open-folder", "POST", {"book": "ab"})
    assert status == 200 and data["ok"] is True
    assert called == [lib.resolve()]

    called.clear()
    status, raw = call(server, "/api/library/open-folder", "POST", json.dumps({"book": "ab"}).encode(),
                       {"Content-Type": "application/json", "Origin": "https://evil.example"})
    assert status == 403 and not called

    status, data = call_json(server, "/api/library/open-folder", "POST", {"book": "../x"})
    assert status == 400 and not called


def test_vendor_katex_offline_va_chan_traversal(server):
    status, raw = call(server, "/vendor/katex/katex.min.js")
    assert status == 200 and len(raw) > 10000
    status, raw = call(server, "/vendor/katex/katex.min.css")
    assert status == 200 and b"fonts/KaTeX" in raw
    status, raw = call(server, "/vendor/katex/fonts/KaTeX_Main-Regular.woff2")
    assert status == 200
    for bad in ["/vendor/../webui.py", "/vendor/katex/../../webui.html", "/vendor/..%2fwebui.py"]:
        status, raw = call(server, bad)
        assert status in (400, 404), (bad, status)


def _make_work(env, book="ab", title="Sách A"):
    work = env / "data" / "work" / book
    work.mkdir(parents=True, exist_ok=True)
    (work / "book.v1.json").write_text(
        json.dumps({"title": title, "subject": "physics", "lang": "vi", "chapters": [{}]}), encoding="utf-8",
    )
    (work / "pages.jsonl").write_text('{"page":1}\n', encoding="utf-8")
    return work


def test_queue_add_validate_trung_va_luu_file(env, server, monkeypatch):
    monkeypatch.setattr(webui, "ensure_worker", lambda: None)
    _make_work(env)

    status, data = call_json(server, "/api/queue", "POST", {"book_id": "Bad_ID", "stages": ["qa"]})
    assert status == 400
    status, data = call_json(server, "/api/queue", "POST", {"book_id": "zz", "stages": ["qa"]})
    assert status == 400 and "Chưa có dữ liệu" in data["error"]

    payload = {"book_id": "ab", "title": "Sách A", "subject": "physics", "lang": "vi", "stages": ["verify", "qa"]}
    status, data = call_json(server, "/api/queue", "POST", payload)
    assert status == 200 and data["ok"] is True
    item = data["item"]
    assert item["status"] == "queued" and item["job_id"] is None
    assert item["stages"] == ["qa", "verify"]  # xếp theo thứ tự pipeline
    assert item["id"].startswith("q-")

    saved = json.loads((env / "data" / "webui" / "queue.json").read_text(encoding="utf-8"))
    assert [it["id"] for it in saved["items"]] == [item["id"]]

    status, raw = call(server, "/api/queue")
    pub = json.loads(raw)
    assert status == 200 and [it["id"] for it in pub["items"]] == [item["id"]]

    status, data = call_json(server, "/api/queue", "POST", payload)
    assert status == 409 and "đang có trong hàng chờ" in data["error"]

    # Request chéo origin bị chặn, không thêm mục.
    status, _ = call(server, "/api/queue", "POST", json.dumps(payload).encode(),
                     {"Content-Type": "application/json", "Origin": "https://evil.example"})
    assert status == 403
    assert len(json.loads((env / "data" / "webui" / "queue.json").read_text(encoding="utf-8"))["items"]) == 1

    status, data = call_json(server, "/api/queue/cancel", "POST", {"item_id": item["id"]})
    assert status == 200 and data["changed"] == [item["id"]]
    status, raw = call(server, "/api/queue")
    assert json.loads(raw)["items"][0]["status"] == "cancelled"

    status, data = call_json(server, "/api/queue/remove", "POST", {"item_id": "bad-id"})
    assert status == 400
    status, data = call_json(server, "/api/queue/remove", "POST", {"item_id": "q-khong-co"})
    assert status == 404
    status, data = call_json(server, "/api/queue/remove", "POST", {"item_id": item["id"]})
    assert status == 200 and data["ok"] is True
    status, raw = call(server, "/api/queue")
    assert json.loads(raw)["items"] == []


def test_queue_step_chay_lan_luot_va_cap_nhat(env, monkeypatch):
    monkeypatch.setattr(webui, "ensure_worker", lambda: None)
    _make_work(env, "ab", "Sách A")
    _make_work(env, "cd", "Sách B")
    first, err, _ = webui.queue_add({"book_id": "ab", "stages": ["qa"], "title": "Sách A", "subject": "physics"})
    assert err is None
    second, err, _ = webui.queue_add({"book_id": "cd", "stages": ["verify"], "title": "Sách B", "subject": "physics"})
    assert err is None

    started = []

    def fake_start(req):
        job = {"id": f"job-{req['book_id']}", "book_id": req["book_id"], "status": "running", "stages": []}
        started.append(req["book_id"])
        webui.JOBS[job["id"]] = job
        webui.ACTIVE["job_id"] = job["id"]
        return job

    monkeypatch.setattr(webui, "start_job", fake_start)

    webui.queue_step()
    items = {it["id"]: it for it in webui.load_queue()["items"]}
    assert started == ["ab"]
    assert items[first["id"]]["status"] == "running" and items[first["id"]]["job_id"] == "job-ab"
    assert items[second["id"]]["status"] == "queued"

    webui.queue_step()  # job đầu còn chạy → không khởi động job thứ hai
    assert started == ["ab"]

    webui.JOBS["job-ab"]["status"] = "done"
    webui.ACTIVE["job_id"] = None
    webui.queue_step()
    items = {it["id"]: it for it in webui.load_queue()["items"]}
    assert items[first["id"]]["status"] == "done" and items[first["id"]]["ended_at"]
    assert items[second["id"]]["status"] == "queued"
    assert started == ["ab"]

    webui.queue_step()
    items = {it["id"]: it for it in webui.load_queue()["items"]}
    assert started == ["ab", "cd"]
    assert items[second["id"]]["status"] == "running" and items[second["id"]]["job_id"] == "job-cd"

    webui.JOBS["job-cd"]["status"] = "failed"
    webui.JOBS["job-cd"]["error"] = "verify trả mã 2"
    webui.ACTIVE["job_id"] = None
    webui.queue_step()
    items = {it["id"]: it for it in webui.load_queue()["items"]}
    assert items[second["id"]]["status"] == "error" and "mã 2" in items[second["id"]]["error"]


def test_queue_step_khong_ghi_de_khi_bi_huy_luc_khoi_dong(env, monkeypatch):
    monkeypatch.setattr(webui, "ensure_worker", lambda: None)
    _make_work(env)
    item, err, _ = webui.queue_add({"book_id": "ab", "stages": ["qa"], "title": "Sách A", "subject": "physics"})
    assert err is None
    cancelled = []

    def fake_start(req):
        # Người dùng bấm Huỷ đúng lúc job đang được khởi động.
        webui.queue_cancel(item["id"])
        return {"id": "job-vua-khoi-dong", "book_id": "ab", "status": "starting", "stages": []}

    monkeypatch.setattr(webui, "start_job", fake_start)
    monkeypatch.setattr(webui, "cancel_job", lambda job_id: cancelled.append(job_id) or True)

    webui.queue_step()
    saved = webui.load_queue()["items"][0]
    assert saved["status"] == "cancelled" and saved["job_id"] is None
    assert cancelled == ["job-vua-khoi-dong"]


def test_queue_recover_sau_khi_server_tat(env, monkeypatch):
    monkeypatch.setattr(webui, "ensure_worker", lambda: None)
    running_job = {"id": "job-dang-chay", "book_id": "ab", "status": "running"}
    webui.save_job(running_job)
    done_job = {"id": "job-da-xong", "book_id": "cd", "status": "done", "error": None, "ended_at": "2026-01-01T00:00:00"}
    webui.save_job(done_job)
    webui.save_queue({"items": [
        {"id": "q-1", "book_id": "ab", "status": "queued"},
        {"id": "q-2", "book_id": "ab", "status": "running", "job_id": "job-dang-chay", "error": None},
        {"id": "q-3", "book_id": "cd", "status": "running", "job_id": "job-da-xong", "error": None},
        {"id": "q-4", "book_id": "ef", "status": "starting", "job_id": None, "error": None},
    ]})

    webui.queue_recover()
    items = {it["id"]: it for it in webui.load_queue()["items"]}
    assert items["q-1"]["status"] == "queued"
    assert items["q-2"]["status"] == "error" and "gián đoạn" in items["q-2"]["error"]
    assert items["q-3"]["status"] == "done"
    assert items["q-4"]["status"] == "error"
    saved_job = json.loads((webui.job_dir("job-dang-chay") / "job.json").read_text(encoding="utf-8"))
    assert saved_job["status"] == "failed" and "gián đoạn" in saved_job["error"]


def test_chan_origin_la_va_file_khong_phai_pdf(server):
    status, _ = call(server, "/api/upload?name=a.pdf", "POST", b"%PDF-1.4", {"Origin": "https://evil.example"})
    assert status == 403
    status, _ = call(server, "/api/upload?name=a.pdf", "POST", b"abc")
    assert status == 400
