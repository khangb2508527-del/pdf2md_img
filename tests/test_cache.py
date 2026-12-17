from __future__ import annotations

from kb.core.cache import Cache, cache_key


def test_roundtrip(tmp_path):
    cache = Cache(tmp_path / "cache.sqlite")
    key = cache_key("a", {"b": 1})
    assert cache.get(key) is None
    cache.put(key, {"value": [1, 2, 3]})
    assert cache.get(key) == {"value": [1, 2, 3]}
    assert cache.stats()["entries"] == 1


def test_key_is_stable_for_dict_order():
    a = cache_key("x", {"a": 1, "b": 2})
    b = cache_key("x", {"b": 2, "a": 1})
    assert a == b


def test_expiry(tmp_path):
    cache = Cache(tmp_path / "cache.sqlite")
    key = cache_key("exp")
    cache.put(key, "v", ttl=-1)
    assert cache.get(key) is None
    assert cache.stats()["entries"] == 0


def test_delete_and_clear(tmp_path):
    cache = Cache(tmp_path / "cache.sqlite")
    cache.put("a", 1)
    cache.put("b", 2)
    cache.delete("a")
    assert cache.get("a") is None
    assert cache.get("b") == 2
    assert cache.clear() == 1
    assert cache.stats()["entries"] == 0
