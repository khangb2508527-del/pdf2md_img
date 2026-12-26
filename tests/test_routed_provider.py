"""B3: router theo roles, fallback provider và ngân sách cho client tổng quát."""
import pytest

from kb.core.config import Config
from kb.core.errors import QuotaExhausted
from kb.core.ledger import Ledger
from kb.providers.openai_compat import OpenAICompatClient
from kb.providers.or_client import ChatResult
from kb.providers.routed import RoutedClient, build_routed_client


class FakeClient:
    def __init__(self, name="fake", *, fail=None, text="ok"):
        self.name = name
        self.fail = fail
        self.text = text
        self.calls = 0
        self.closed = False

    def chat(self, messages, **kwargs):
        self.calls += 1
        if self.fail:
            raise self.fail
        return ChatResult(text=self.text, model=self.name)

    def vision_json(self, images, prompt, **kwargs):
        self.calls += 1
        if self.fail:
            raise self.fail
        return {"from": self.name}

    def sync_runtime_limit(self):
        return 7

    def close(self):
        self.closed = True


def test_fallback_to_second_provider_on_budget_error():
    first = FakeClient("a", fail=QuotaExhausted("hết ngày"))
    second = FakeClient("b", text="from b")
    client = RoutedClient({"chat": [("a", first), ("b", second)]})
    result = client.chat([{"role": "user", "content": "hi"}], task="text")
    assert result.text == "from b"
    assert first.calls == 1 and second.calls == 1


def test_vision_uses_vision_role():
    chat = FakeClient("chat")
    vision = FakeClient("vision")
    client = RoutedClient({"chat": [("c", chat)], "vision": [("v", vision)]})
    assert client.vision_json(["x.jpg"], "mô tả") == {"from": "vision"}
    assert chat.calls == 0


def test_all_providers_fail_raises_provider_error():
    client = RoutedClient({"chat": [("a", FakeClient("a", fail=RuntimeError("x")))]})
    with pytest.raises(Exception):
        client.chat([{"role": "user", "content": "hi"}], task="text")


def test_close_deduplicates_clients():
    shared = FakeClient("shared")
    client = RoutedClient({"chat": [("a", shared)], "vision": [("a", shared)]})
    client.close()
    assert shared.closed is True


def _cfg(**providers):
    return Config(
        providers={"providers": providers, "roles": {"chat": list(providers)}},
        pipeline={},
        books={},
    )


def test_build_two_openai_compat_providers_in_order(tmp_path):
    cfg = _cfg(
        a={"kind": "openai_compat", "base_url": "https://a/v1", "api_key_env": "A_KEY", "models": ["m"]},
        b={"kind": "openai_compat", "base_url": "https://b/v1", "api_key_env": "B_KEY", "models": ["m"]},
    )
    ledger = Ledger(tmp_path / "l.sqlite", {"daily_limit": 10, "reserve": 0})
    client = build_routed_client(cfg, ledger, None)
    assert client.router.order("chat") == ["a", "b"]
    client.close()


class _Resp:
    def __init__(self, status=200, body=None):
        self.status_code = status
        self._body = body or {}
        self.text = str(self._body)

    def json(self):
        return self._body


class _Http:
    def __init__(self, resp):
        self.resp = resp
        self.calls = []

    def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return self.resp

    def close(self):
        pass


def _vendor_client(tmp_path, monkeypatch, http, limit=10, *, key=True):
    if key:
        monkeypatch.setenv("VENDOR_KEY", "sk-" + "test-12345678901234567890")
    cfg = {
        "base_url": "https://vendor/v1",
        "api_key_env": "VENDOR_KEY",
        "models": {"chat_preferred": ["vendor-model"]},
    }
    ledger = Ledger(tmp_path / "l.sqlite", {"daily_limit": limit, "reserve": 0})
    return OpenAICompatClient(cfg, ledger, None, name="vendor", http_client=http), ledger


def test_openai_compat_chat_records_budget(tmp_path, monkeypatch):
    http = _Http(_Resp(200, {"model": "m", "choices": [{"message": {"content": "hello"}}], "usage": {}}))
    client, ledger = _vendor_client(tmp_path, monkeypatch, http)
    result = client.chat([{"role": "user", "content": "hi"}])
    assert result.text == "hello"
    assert ledger.used_today("vendor") == 1
    assert http.calls[0][0].endswith("/chat/completions")


def test_missing_key_does_not_spend_budget(tmp_path, monkeypatch):
    monkeypatch.delenv("VENDOR_KEY", raising=False)
    http = _Http(_Resp(200, {}))
    client, ledger = _vendor_client(tmp_path, monkeypatch, http, key=False)
    with pytest.raises(Exception):
        client.chat([{"role": "user", "content": "hi"}])
    assert ledger.used_today("vendor") == 0
    assert http.calls == []


def test_budget_exhausted_makes_no_request(tmp_path, monkeypatch):
    http = _Http(_Resp(200, {}))
    client, _ledger = _vendor_client(tmp_path, monkeypatch, http, limit=0)
    with pytest.raises(QuotaExhausted):
        client.chat([{"role": "user", "content": "hi"}])
    assert http.calls == []


def test_vendor_retry_reserves_each_http_request(tmp_path, monkeypatch):
    http = _Http(_Resp(500, {}))
    client, ledger = _vendor_client(tmp_path, monkeypatch, http, limit=1)
    client.sleep_fn = lambda _: None
    with pytest.raises(QuotaExhausted):
        client.chat([{"role": "user", "content": "hi"}])
    assert len(http.calls) == ledger.used_today("vendor") == 1
