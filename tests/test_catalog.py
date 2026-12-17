from __future__ import annotations

import time

import httpx
import pytest

from kb.core.errors import ConfigError
from kb.core.schema import write_json
from kb.providers.catalog import ModelCatalog

MODEL = {
    "id": "test/vision:free",
    "name": "Vision",
    "context_length": 100000,
    "architecture": {"input_modalities": ["text", "image"], "output_modalities": ["text"]},
    "pricing": {"prompt": "0", "completion": "0"},
    "top_provider": {"max_completion_tokens": 32000},
}


def cache_file(tmp_path, fetched_at):
    path = tmp_path / "models.json"
    write_json(path, {"fetched_at": fetched_at, "base_url": "https://test.local", "models": [MODEL]})
    return path


def test_fresh_cache_is_used_offline(tmp_path):
    path = cache_file(tmp_path, time.time())
    cat = ModelCatalog({}, cache_path=path).load(network=False)
    assert cat.source == "cache"
    assert len(cat.all()) == 1
    assert cat.free("vision")[0].id == "test/vision:free"


def test_stale_cache_is_used_offline(tmp_path):
    path = cache_file(tmp_path, time.time() - 48 * 3600)
    cat = ModelCatalog({"catalog_ttl_hours": 24}, cache_path=path).load(network=False)
    assert cat.source == "cache-stale"
    assert len(cat.all()) == 1


def test_missing_cache_offline_fails(tmp_path):
    with pytest.raises(ConfigError, match="cache"):
        ModelCatalog({}, cache_path=tmp_path / "none.json").load(network=False)


def test_network_fetch_and_cache(tmp_path):
    def handler(request):
        assert request.url.path.endswith("/models")
        return httpx.Response(200, json={"data": [MODEL]})

    path = tmp_path / "models.json"
    client = httpx.Client(transport=httpx.MockTransport(handler))
    cat = ModelCatalog({}, cache_path=path, http_client=client).load(force=True, network=True)
    assert cat.source == "network"
    assert path.exists()
    client.close()
