"""Client OpenRouter: không cache output hỏng, JSON cụt, Retry-After, Router giữ lỗi quota/fatal."""
from __future__ import annotations

import base64
import json

import pymupdf
import pytest

from kb.core.cache import Cache
from kb.core.errors import FatalProviderError, ProviderError, QuotaExhausted, RateLimited
from kb.core.ledger import Ledger
from kb.core.router import Router
from kb.pdf2md import vision
from kb.providers.catalog import ModelCatalog
from kb.providers.free_gate import FreeModelGate
from kb.providers.or_client import ORFreeClient, extract_json
from kb.providers.routed import RoutedClient

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")


class Resp:
    def __init__(self, content=None, status=200, finish="stop", headers=None, text=""):
        self.status_code = status
        self.headers = headers or {}
        self.text = text
        self._content = content
        self._finish = finish

    def json(self):
        return {"model": "m/vis:free", "usage": {}, "choices": [{"message": {"content": self._content}, "finish_reason": self._finish}]}


class Http:
    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = 0
        self.payloads = []

    def post(self, url, headers=None, json=None, timeout=None):  # noqa: A002
        self.payloads.append(json)
        self.calls += 1
        return self.answers[min(self.calls - 1, len(self.answers) - 1)]


@pytest.fixture
def make_client(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test-xxxxxxxxxxxxxxxx")
    catalog = ModelCatalog.from_payload(
        {"models": [{"id": "m/vis:free", "pricing": {"prompt": "0", "completion": "0"},
                     "architecture": {"input_modalities": ["text", "image"], "output_modalities": ["text"]},
                     "context_length": 1000, "supported_parameters": []}]}, {})
    gate = FreeModelGate(catalog, {})

    def build(answers, cfg=None):
        http = Http(answers)
        sleeps = []
        client = ORFreeClient({"requests_per_minute": 0, **(cfg or {})}, gate, Ledger(tmp_path / "l.db", {"daily_limit": 100, "reserve": 0}),
                              Cache(tmp_path / "c.db"), http_client=http, sleep_fn=sleeps.append)
        return client, http, sleeps

    return build


@pytest.fixture
def image(tmp_path):
    path = tmp_path / "a.png"
    path.write_bytes(PNG)
    return path


def test_truncated_json_is_not_salvaged():
    with pytest.raises(ValueError):
        extract_json('{"items":[{"index":1,"latex":"a"},{"index":2,"lat')
    assert extract_json('Kết quả: {"a": 1} hết') == {"a": 1}


def test_invalid_output_is_not_cached_and_can_recover(make_client, image):
    client, http, _ = make_client([Resp("xin lỗi, không đọc được"), Resp('{"items":[{"index":1,"latex":"x^2"}]}')])
    with pytest.raises(ProviderError):
        client.vision_json([image], "p", ttl=3600)
    assert client.vision_json([image], "p", ttl=3600)["items"][0]["latex"] == "x^2"
    assert http.calls == 2  # lần 2 phải gọi lại model, không đọc cache hỏng


def test_length_finish_reason_is_rejected(make_client, image):
    client, _http, _ = make_client([Resp('{"items": []}', finish="length")])
    with pytest.raises(ProviderError):
        client.vision_json([image], "p")


def test_huge_retry_after_does_not_sleep(make_client, image):
    client, http, sleeps = make_client([Resp(status=429, headers={"Retry-After": "3600"}, text="rate")])
    with pytest.raises(RateLimited):
        client.vision_json([image], "p")
    assert http.calls == 1 and sleeps == []


def test_provider_preferences_are_sent(make_client, image):
    client, http, _ = make_client([Resp('{"ok": 1}')], {"provider_preferences": {"data_collection": "deny"}})
    client.vision_json([image], "p")
    assert http.payloads[0]["provider"] == {"data_collection": "deny"}


class _Boom:
    def __init__(self, exc):
        self.exc = exc
        self.calls = 0

    def vision_json(self, *a, **k):
        self.calls += 1
        raise self.exc("x")

    def close(self):
        pass


@pytest.mark.parametrize("exc", [QuotaExhausted, FatalProviderError])
def test_router_preserves_quota_and_fatal(exc):
    router = Router({"vision": ["a"]}, {"a": _Boom(exc)})
    with pytest.raises(exc):
        router.call("vision", {}, lambda c: c.vision_json())


@pytest.mark.parametrize("exc,stopped", [(QuotaExhausted, "quota"), (FatalProviderError, "fatal")])
def test_run_equations_stops_cleanly_through_routed_client(tmp_path, monkeypatch, exc, stopped):
    monkeypatch.setattr(vision, "book_work_dir", lambda _b: tmp_path)
    doc = pymupdf.open()
    doc.new_page().insert_text((100, 100), "hello")
    pdf = tmp_path / "x.pdf"
    doc.save(str(pdf))
    from kb.core import provenance
    from kb.core.schema import sha256_file

    monkeypatch.setattr(provenance, "book_work_dir", lambda _b: tmp_path)
    (tmp_path / "profile.v1.json").write_text(
        json.dumps({"book_id": "b", "source_path": str(pdf), "source_sha256": sha256_file(pdf)}),
        encoding="utf-8",
    )
    eqs = [{"eq_id": f"b:p1:e00{i}", "source_sha256": sha256_file(pdf), "page": 1, "bbox": [90, 80, 150, 110], "priority": 4, "local_latex": "x"} for i in range(5)]
    (tmp_path / "equations.v1.jsonl").write_text("\n".join(json.dumps(e) for e in eqs), encoding="utf-8")
    boom = _Boom(exc)
    result = vision.run_equations(str(pdf), book_id="b", client=RoutedClient({"vision": [("openrouter", boom)]}), crops_per_request=1)
    assert result["stopped"] == stopped and boom.calls == 1
    assert not (tmp_path / "vision.v1.jsonl").exists() or not (tmp_path / "vision.v1.jsonl").read_text().strip()


def test_requests_per_minute_from_budget_reaches_client(tmp_path, monkeypatch):
    from kb.core.config import Config
    from kb.providers.routed import build_routed_client

    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test-xxxxxxxxxxxxxxxx")
    catalog = ModelCatalog.from_payload({"models": []}, {})
    cfg = Config({"budget": {"openrouter": {"requests_per_minute": 3}},
                  "providers": {"openrouter": {"kind": "openai_compat"}}, "roles": {"vision": ["openrouter"]}}, {"pack": {}}, {}, root=tmp_path)
    client = build_routed_client(cfg, Ledger(tmp_path / "l.db", {}), None, catalog=catalog, gate=FreeModelGate(catalog, {}))
    assert client.role_clients["vision"][0][1].rpm == 3
