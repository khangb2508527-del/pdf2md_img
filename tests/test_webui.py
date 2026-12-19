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
    request_headers = dict(headers or {})
    if method.upper() == "POST" and "Origin" not in request_headers:
        request_headers["Origin"] = base
    req = urllib.request.Request(base + path, data=body, method=method, headers=request_headers)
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
    assert len(health["stages"]) == 15
    assert "vision" not in health["default_stages"]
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


def test_webui_rejects_dns_rebinding_and_cross_origin_posts(env, server):
    body = b"%PDF-1.4\\n% blocked\\n"

    status, raw = call(
        server, "/api/upload?name=blocked.pdf", method="POST", body=body,
        headers={"Content-Type": "application/pdf", "Host": "attacker.invalid"},
    )
    assert status == 403
    assert "Host" in json.loads(raw)["error"]

    status, raw = call(
        server, "/api/upload?name=blocked.pdf", method="POST", body=body,
        headers={"Content-Type": "application/pdf", "Origin": ""},
    )
    assert status == 403
    assert "Origin" in json.loads(raw)["error"]

    status, raw = call(
        server, "/api/upload?name=blocked.pdf", method="POST", body=body,
        headers={"Content-Type": "application/pdf", "Origin": "http://attacker.invalid"},
    )
    assert status == 403
    assert "Origin" in json.loads(raw)["error"]

    status, raw = call(server, "/api/health", headers={"Host": "attacker.invalid"})
    assert status == 403
    assert not (env / "data" / "inbox" / "blocked.pdf").exists()


def test_webui_only_accepts_loopback_bind_hosts():
    assert webui.is_loopback_host("127.0.0.1")
    assert webui.is_loopback_host("::1")
    assert webui.is_loopback_host("localhost")
    assert not webui.is_loopback_host("0.0.0.0")
    assert not webui.is_loopback_host("192.168.1.10")
    assert not webui.is_loopback_host("attacker.invalid")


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


def test_cancel_job_cannot_terminate_another_active_job(env):
    current = _mkjob("job-current", ["text"])
    current["status"] = "running"
    other = _mkjob("job-other", ["text"])
    other["status"] = "running"
    webui.JOBS[current["id"]] = current
    webui.JOBS[other["id"]] = other

    class FakeProcess:
        pid = 123

        def __init__(self):
            self.terminated = False

        def poll(self):
            return None

        def terminate(self):
            self.terminated = True

    process = FakeProcess()
    webui.ACTIVE.update({"job_id": current["id"], "proc": process})

    assert webui.cancel_job(other["id"]) is False
    assert other.get("cancel_requested") is None
    assert process.terminated is False


def test_execute_job_co_canh_bao_van_tiep_tuc(env, monkeypatch):
    job = _mkjob("job-warn", ["structure", "pages"])
    webui.job_dir(job["id"]).mkdir(parents=True, exist_ok=True)
    seen = []

    def fake(_job, stage):
        seen.append(stage["name"])
        return 4 if stage["name"] == "structure" else 0

    monkeypatch.setattr(webui, "_run_stage", fake)
    webui.execute_job(job)

    assert seen == ["structure", "pages"]
    assert job["status"] == "done"
    assert job["stages"][0]["status"] == "warned"
    assert job["stages"][1]["status"] == "done"
    assert job["warnings"] and "structure" in job["warnings"][0]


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


def _post_json(base, path, payload):
    return call(base, path, "POST", json.dumps(payload).encode(), {"Content-Type": "application/json"})


def test_subject_cannot_escape_library(env):
    (env / "data" / "work" / "bk").mkdir(parents=True)
    for bad in ("../../../../tmp/pwn", "a/b", "..", "x y"):
        req, err = webui.validate_run({"book_id": "bk", "stages": ["merge"], "subject": bad})
        assert req is None and "subject" in err
    req, err = webui.validate_run({"book_id": "bk", "stages": ["merge"], "subject": "vat-ly_10"})
    assert err is None and req["subject"] == "vat-ly_10"


def test_concurrent_runs_start_only_one_job(env, server, monkeypatch):
    import time

    (env / "data" / "work" / "bk").mkdir(parents=True)
    monkeypatch.setattr(webui, "execute_job", lambda job: time.sleep(0.6))
    original = webui.validate_run
    monkeypatch.setattr(webui, "validate_run", lambda p: (time.sleep(0.05), original(p))[1])
    codes = []

    def go():
        codes.append(_post_json(server, "/api/run", {"book_id": "bk", "stages": ["merge"]})[0])

    threads = [threading.Thread(target=go) for _ in range(5)]
    [th.start() for th in threads]
    [th.join() for th in threads]
    assert sorted(codes) == [200, 409, 409, 409, 409]


def test_orphaned_running_jobs_are_marked_interrupted(env):
    webui.write_json(webui.job_dir("job-20260101-000000-abcd") / "job.json", {
        "id": "job-20260101-000000-abcd", "status": "running", "created_at": "2026-01-01T00:00:00",
        "stages": [{"name": "text", "status": "running"}],
    })
    assert webui.mark_orphaned_jobs() == 1
    job = webui.read_json(webui.job_dir("job-20260101-000000-abcd") / "job.json")
    assert job["status"] == "interrupted" and job["stages"][0]["status"] == "cancelled"


def test_upload_rejects_non_pdf_content(server, env):
    status, _ = call(server, "/api/upload?name=x.pdf", "POST", b"<html>not a pdf</html>", {"Content-Type": "application/pdf"})
    assert status == 400 and not list((env / "data" / "inbox").glob("*.pdf"))


def test_bad_job_id_is_404(server):
    assert call(server, "/api/jobs/..")[0] == 404
    assert call(server, "/api/jobs/job-x/cancel", "POST", b"")[0] == 404
