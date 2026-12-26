"""Hồi quy cho tối ưu số request API: lỗi quota/fatal qua Router, không cache output hỏng,
tái dùng kết nối, kiểm tra ngân sách mỗi lần retry."""
from __future__ import annotations

import json

import httpx
import pytest
from PIL import Image

from kb.core.errors import FatalProviderError, ProviderError, QuotaExhausted
from kb.providers.or_client import ORFreeClient
from kb.providers.routed import RoutedClient
from test_or_client import make_client, response


class _Raises:
    def __init__(self, exc):
        self.exc = exc

    def vision_json(self, *a, **k):
        raise self.exc

    def close(self):
        pass


@pytest.mark.parametrize("exc", [QuotaExhausted("daily"), FatalProviderError("HTTP 401")])
def test_router_keeps_quota_and_fatal_class(exc):
    client = RoutedClient({"vision": [("openrouter", _Raises(exc))]})
    with pytest.raises(type(exc)):
        client.vision_json([], "p")


def test_router_generic_error_stays_provider_error():
    client = RoutedClient({"vision": [("openrouter", _Raises(ProviderError("boom")))]})
    with pytest.raises(ProviderError) as info:
        client.vision_json([], "p")
    assert not isinstance(info.value, (QuotaExhausted, FatalProviderError))


def test_bad_json_is_not_cached(tmp_path, monkeypatch):
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return response("không phải json")

    img = tmp_path / "x.png"
    Image.new("RGB", (8, 8)).save(img)
    client, ledger, cache = make_client(tmp_path, monkeypatch, handler)
    with pytest.raises(ProviderError):
        client.vision_json([img], "describe")
    assert cache.stats()["entries"] == 0
    first = calls["n"]
    with pytest.raises(ProviderError):
        client.vision_json([img], "describe")
    assert calls["n"] > first  # lần 2 gọi lại thật, không đọc output hỏng từ cache
    client.close()


def test_poisoned_cache_entry_is_dropped(tmp_path, monkeypatch):
    def handler(request):
        return response('{"ok": true}')

    img = tmp_path / "x.png"
    Image.new("RGB", (8, 8)).save(img)
    client, ledger, cache = make_client(tmp_path, monkeypatch, handler)
    assert client.vision_json([img], "describe") == {"ok": True}
    # Giả lập cache cũ bị nhiễm output hỏng (lỗi của phiên bản trước).
    with cache._connect() as conn:
        conn.execute("UPDATE cache SET value_json=?", (json.dumps({"text": "junk", "model": "m", "usage": {}}),))
        conn.commit()
    assert client.vision_json([img], "describe") == {"ok": True}
    client.close()


def test_client_reuses_one_http_client(tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_OR_KEY", "sk-" + "test-12345678901234567890")
    client, _ledger, _cache = make_client(tmp_path, monkeypatch, lambda r: response("{}"))
    own = ORFreeClient(client.cfg, client.gate, client.ledger, client.cache)
    assert own._own_http and isinstance(own.http_client, httpx.Client)
    first = own.http_client
    assert own.http_client is first
    own.close()
    assert own.http_client.is_closed
    client.close()


def test_budget_rechecked_before_each_retry(tmp_path, monkeypatch):
    sent = {"n": 0}

    def handler(request):
        sent["n"] += 1
        return httpx.Response(500, text="err")

    client, ledger, _cache = make_client(tmp_path, monkeypatch, handler)
    ledger.budget["daily_limit"] = 1
    ledger.budget["reserve"] = 0
    with pytest.raises(QuotaExhausted):
        client.chat([{"role": "user", "content": "hi"}], task="text")
    assert sent["n"] == 1  # request đầu dùng hết ngân sách, không gửi retry thứ 2
    client.close()


def test_parallel_or_clients_cannot_overspend(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    in_request = Event()
    release = Event()
    calls = []

    def handler(request):
        calls.append(request)
        in_request.set()
        assert release.wait(5)
        return response("ok")

    one, ledger, _ = make_client(tmp_path, monkeypatch, handler)
    other, _other_ledger, _ = make_client(tmp_path, monkeypatch, handler)
    for led in (one.ledger, other.ledger):
        led.budget.update(daily_limit=1, reserve=0)
    message = [{"role": "user", "content": "hi"}]
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(one.chat, message)
        assert in_request.wait(5)
        second = pool.submit(other.chat, [{"role": "user", "content": "second"}])
        try:
            with pytest.raises(QuotaExhausted):
                second.result(timeout=3)
        finally:
            release.set()
        assert first.result(timeout=3).text == "ok"
    assert len(calls) == ledger.used_today() == 1
