from __future__ import annotations

import json

import httpx
import pytest
from PIL import Image

from kb.core.cache import Cache
from kb.core.errors import FatalProviderError
from kb.core.ledger import Ledger
from kb.providers.catalog import ModelCatalog
from kb.providers.free_gate import FreeModelGate
from kb.providers.or_client import ORFreeClient, extract_json

MODELS = {
    "fetched_at": 1.0,
    "models": [
        {
            "id": "test/vision:free",
            "name": "Vision",
            "context_length": 100000,
            "architecture": {"input_modalities": ["text", "image"], "output_modalities": ["text"]},
            "pricing": {"prompt": "0", "completion": "0"},
            "top_provider": {"max_completion_tokens": 32000},
            "supported_parameters": ["response_format"],
        },
        {
            "id": "test/text:free",
            "name": "Text",
            "context_length": 50000,
            "architecture": {"input_modalities": ["text"], "output_modalities": ["text"]},
            "pricing": {"prompt": "0", "completion": "0"},
            "top_provider": {"max_completion_tokens": 16000},
            "supported_parameters": ["response_format"],
        },
    ],
}


def make_client(tmp_path, monkeypatch, handler):
    monkeypatch.setenv("TEST_OR_KEY", "sk-" + "test-12345678901234567890")
    cat = ModelCatalog.from_payload(MODELS, cfg={}, cache_path=tmp_path / "models.json")
    gate = FreeModelGate(cat, {"models": {"vision_preferred": ["test/vision:free"], "text_preferred": ["test/text:free"]}})
    ledger = Ledger(tmp_path / "work.sqlite", {"daily_limit": 100, "reserve": 0, "soft_stop": 90, "hard_stop": 95})
    cache = Cache(tmp_path / "cache.sqlite")
    cfg = {
        "base_url": "https://test.local/api/v1",
        "api_key_env": "TEST_OR_KEY",
        "api_key_file": "",
        "legacy_key_file": "",
        "timeout_sec": 5,
        "requests_per_minute": 1000000,
        "retry_transport": 2,
        "models": {"vision_preferred": ["test/vision:free"], "text_preferred": ["test/text:free"]},
    }
    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = ORFreeClient(cfg, gate, ledger, cache, http_client=http_client, sleep_fn=lambda _x: None)
    return client, ledger, cache


def response(content: str, *, cost: float = 0.0, headers: dict | None = None):
    return httpx.Response(
        200,
        json={
            "model": "test/text:free",
            "choices": [{"message": {"content": content}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": cost},
        },
        headers=headers or {},
    )


def test_chat_and_cache(tmp_path, monkeypatch):
    calls = []

    def handler(request):
        calls.append(json.loads(request.content))
        return response('{"ok": true}')

    client, ledger, _cache = make_client(tmp_path, monkeypatch, handler)
    first = client.chat([{"role": "user", "content": "hi"}], task="text", json_mode=True)
    assert first.text == '{"ok": true}'
    assert ledger.used_today() == 1
    second = client.chat([{"role": "user", "content": "hi"}], task="text", json_mode=True)
    assert second.text == first.text
    assert ledger.used_today() == 1
    assert ledger.cache_hits_today() == 1
    assert calls[0]["response_format"] == {"type": "json_object"}
    client.close()


def test_vision_json(tmp_path, monkeypatch):
    seen = []

    def handler(request):
        body = json.loads(request.content)
        seen.append(body)
        return response('{"caption": "a red square"}')

    img = tmp_path / "x.jpg"
    Image.new("RGB", (8, 8), (255, 0, 0)).save(img, "JPEG")
    client, ledger, _cache = make_client(tmp_path, monkeypatch, handler)
    result = client.vision_json([img], "describe")
    assert result == {"caption": "a red square"}
    assert ledger.used_today() == 1
    content = seen[0]["messages"][0]["content"]
    assert any(part.get("type") == "image_url" for part in content)
    client.close()


def test_nonzero_cost_fatal(tmp_path, monkeypatch):
    def handler(request):
        return response('{"ok": true}', cost=0.01)

    client, ledger, _cache = make_client(tmp_path, monkeypatch, handler)
    with pytest.raises(FatalProviderError, match="cost"):
        client.chat([{"role": "user", "content": "hi"}], task="text")
    assert ledger.used_today() == 1
    client.close()


def test_429_retry_then_ok(tmp_path, monkeypatch):
    state = {"n": 0}

    def handler(request):
        state["n"] += 1
        if state["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "0"}, text="rate limited")
        return response("ok")

    client, ledger, _cache = make_client(tmp_path, monkeypatch, handler)
    result = client.chat([{"role": "user", "content": "hi"}], task="text")
    assert result.text == "ok"
    assert state["n"] == 2
    assert ledger.used_today() == 2
    client.close()


def test_401_fatal(tmp_path, monkeypatch):
    def handler(request):
        return httpx.Response(401, text="bad key")

    client, _ledger, _cache = make_client(tmp_path, monkeypatch, handler)
    with pytest.raises(FatalProviderError, match="401"):
        client.chat([{"role": "user", "content": "hi"}], task="text")
    client.close()


def test_runtime_limit_from_headers_only_when_trusted_and_daily(tmp_path, monkeypatch):
    def handler(request):
        return response(
            "ok",
            headers={
                "X-RateLimit-Limit": "50",
                "X-RateLimit-Remaining": "40",
                "X-RateLimit-Reset": "7200",
            },
        )

    client, ledger, _cache = make_client(tmp_path, monkeypatch, handler)
    client.chat([{"role": "user", "content": "hi"}], task="text")
    # Mặc định trust_rate_headers=false: header phút không được hạ trần ngày.
    assert ledger.daily_limit() == 100

    client.trust_rate_headers = True
    client.chat([{"role": "user", "content": "hi2"}], task="text")
    assert ledger.daily_limit() == 41
    assert ledger.runtime_source == "header.X-RateLimit.day"
    client.close()


def test_429_daily_quota_stops_after_one_request(tmp_path, monkeypatch):
    from kb.core.errors import QuotaExhausted
    from pathlib import Path

    body = (Path(__file__).parent / "fixtures" / "openrouter_429_daily.json").read_text(encoding="utf-8")
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(429, text=body)

    client, ledger, _cache = make_client(tmp_path, monkeypatch, handler)
    before = ledger.used_today()
    with pytest.raises(QuotaExhausted):
        client.chat([{"role": "user", "content": "hi"}], task="text")
    assert len(calls) == 1
    assert ledger.runtime_limit == before
    assert ledger.used_today() == before
    client.close()


def test_429_per_minute_retry_capped_across_models(tmp_path, monkeypatch):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(429, headers={"Retry-After": "0"}, text="rate limited per minute")

    client, _ledger, _cache = make_client(tmp_path, monkeypatch, handler)
    client.retry_transport = 3
    with pytest.raises(Exception):
        client.chat([{"role": "user", "content": "hi"}], task="text")
    assert len(calls) <= 6
    client.close()


def test_extract_json_variants():
    assert extract_json("```json\n{\"a\": 1}\n```") == {"a": 1}
    assert extract_json("prefix {\"a\": 2} suffix") == {"a": 2}
    with pytest.raises(ValueError):
        extract_json("no json here")


def test_sync_runtime_limit_uses_free_daily_requests(tmp_path, monkeypatch):
    def handler(request):
        assert request.method == "GET"
        return httpx.Response(
            200,
            json={
                "data": {
                    "limit_remaining": 0,
                    "free_model_daily_requests": {"used": 0, "limit": 1000, "remaining": 1000},
                    "rate_limit": {"requests": -1},
                }
            },
        )

    client, ledger, _cache = make_client(tmp_path, monkeypatch, handler)
    assert client.sync_runtime_limit() == 1000
    assert ledger.runtime_limit == 1000
    assert ledger.daily_limit() == 100
    assert ledger.runtime_source == "key.free_model_daily_requests"
    client.close()


def test_sync_runtime_limit_ignores_credit_only(tmp_path, monkeypatch):
    def handler(request):
        return httpx.Response(200, json={"data": {"limit_remaining": 0, "rate_limit": {"requests": -1}}})

    client, ledger, _cache = make_client(tmp_path, monkeypatch, handler)
    assert client.sync_runtime_limit() is None
    assert ledger.daily_limit() == 100
    client.close()
