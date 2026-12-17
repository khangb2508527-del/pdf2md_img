"""Catalog model OpenRouter: tải /models, cache TTL, lọc free + modality."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import httpx

from ..core.errors import ConfigError, ModelRejected
from ..core.logging import log_event
from ..core.paths import catalog_cache_path
from ..core.schema import read_json, utc_iso, write_json

DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MAX_OUTPUT = 8192


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True)
class ModelInfo:
    id: str
    name: str
    context_length: int
    max_completion_tokens: int
    input_modalities: tuple[str, ...]
    output_modalities: tuple[str, ...]
    pricing_prompt: float
    pricing_completion: float
    supported_parameters: tuple[str, ...] = ()
    is_free: bool = False
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @property
    def supports_vision(self) -> bool:
        return "image" in self.input_modalities and "text" in self.output_modalities

    @property
    def supports_text(self) -> bool:
        return "text" in self.input_modalities and "text" in self.output_modalities

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "context_length": self.context_length,
            "max_completion_tokens": self.max_completion_tokens,
            "input_modalities": list(self.input_modalities),
            "output_modalities": list(self.output_modalities),
            "pricing_prompt": self.pricing_prompt,
            "pricing_completion": self.pricing_completion,
            "supported_parameters": list(self.supported_parameters),
            "is_free": self.is_free,
            "supports_vision": self.supports_vision,
        }


def parse_model(raw: dict[str, Any]) -> ModelInfo:
    model_id = str(raw.get("id") or "")
    arch = raw.get("architecture") or {}
    pricing = raw.get("pricing") or {}
    prompt = _as_float(pricing.get("prompt"))
    completion = _as_float(pricing.get("completion"))
    top = raw.get("top_provider") or {}
    has_pricing = "prompt" in pricing and "completion" in pricing
    is_free = (
        model_id.endswith(":free")
        or model_id.endswith("-free")
        or (has_pricing and prompt == 0 and completion == 0)
    )
    return ModelInfo(
        id=model_id,
        name=str(raw.get("name") or model_id),
        context_length=int(raw.get("context_length") or 0),
        max_completion_tokens=int(top.get("max_completion_tokens") or DEFAULT_MAX_OUTPUT),
        input_modalities=tuple(arch.get("input_modalities") or []),
        output_modalities=tuple(arch.get("output_modalities") or []),
        pricing_prompt=prompt,
        pricing_completion=completion,
        supported_parameters=tuple(raw.get("supported_parameters") or []),
        is_free=bool(is_free),
        raw=raw,
    )


class ModelCatalog:
    def __init__(
        self,
        cfg: dict[str, Any],
        *,
        cache_path: str | Path | None = None,
        base_url: str | None = None,
        timeout: float = 60.0,
        http_client: Any | None = None,
    ) -> None:
        self.cfg = cfg or {}
        self.base_url = (base_url or self.cfg.get("base_url") or DEFAULT_BASE_URL).rstrip("/")
        self.ttl_hours = float(self.cfg.get("catalog_ttl_hours", 24))
        self.timeout = timeout
        self.http_client = http_client
        self.cache_path = Path(cache_path) if cache_path else catalog_cache_path()
        self.models: dict[str, ModelInfo] = {}
        self.fetched_at: float | None = None
        self.source: str = "none"

    # ------------------------------------------------------------- loading
    def load(self, *, force: bool = False, network: bool = True) -> "ModelCatalog":
        cached = self._read_cache()
        if cached is not None and not force:
            self._adopt(cached, source="cache")
            if self._fresh():
                return self
        if not network:
            if cached is not None:
                self._adopt(cached)
                self.source = "cache-stale"
                return self
            raise ConfigError(
                "Không có cache catalog và đang offline. Chạy `kb models --refresh` khi có mạng."
            )
        try:
            payload = self.fetch()
            self._adopt(payload, source="network")
            self._write_cache(payload)
            return self
        except Exception as exc:  # noqa: BLE001 - fallback to stale cache
            if cached is not None:
                self._adopt(cached)
                self.source = "cache-stale"
                log_event("catalog_stale", error=str(exc), path=str(self.cache_path))
                return self
            raise ConfigError(
                f"Không tải được catalog OpenRouter và không có cache: {exc}. "
                f"Chạy `kb models --refresh` khi có mạng."
            ) from exc

    def fetch(self) -> dict[str, Any]:
        url = f"{self.base_url}/models"
        if self.http_client is not None:
            resp = self.http_client.get(url)
        else:
            resp = httpx.get(url, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()
        if not isinstance(data, dict) or "data" not in data:
            raise ConfigError("Catalog OpenRouter trả về dữ liệu không hợp lệ")
        return {"fetched_at": time.time(), "base_url": self.base_url, "models": data["data"]}

    def _adopt(self, payload: dict[str, Any], source: str | None = None) -> None:
        raw_models = payload.get("models") or []
        self.models = {str(m.get("id")): parse_model(m) for m in raw_models if m.get("id")}
        self.fetched_at = float(payload.get("fetched_at") or 0) or None
        if source:
            self.source = source

    def _read_cache(self) -> dict[str, Any] | None:
        if not self.cache_path.exists():
            return None
        try:
            return read_json(self.cache_path)
        except Exception:
            return None

    def _write_cache(self, payload: dict[str, Any]) -> None:
        payload = {
            "fetched_at": payload.get("fetched_at") or time.time(),
            "base_url": self.base_url,
            "models": payload.get("models") or [],
        }
        write_json(self.cache_path, payload)

    def _fresh(self) -> bool:
        if not self.fetched_at:
            return False
        return (time.time() - self.fetched_at) <= self.ttl_hours * 3600

    @classmethod
    def from_payload(
        cls,
        payload: dict[str, Any],
        cfg: dict[str, Any] | None = None,
        *,
        cache_path: str | Path | None = None,
    ) -> "ModelCatalog":
        cat = cls(cfg or {}, cache_path=cache_path)
        cat._adopt(payload, source="fixture")
        return cat

    # ------------------------------------------------------------- queries
    def all(self) -> list[ModelInfo]:
        return list(self.models.values())

    def get(self, model_id: str) -> ModelInfo | None:
        return self.models.get(model_id)

    def free(self, task: str | None = None) -> list[ModelInfo]:
        items = [m for m in self.models.values() if m.is_free]
        if task == "vision":
            items = [m for m in items if m.supports_vision]
        elif task in ("text", "chat", "rerank"):
            items = [m for m in items if m.supports_text]
        return items

    def preferred_ids(self, task: str) -> list[str]:
        models_cfg = self.cfg.get("models") or {}
        key = "vision_preferred" if task == "vision" else "text_preferred"
        return [str(x) for x in (models_cfg.get(key) or [])]

    def ordered_free(self, task: str) -> list[ModelInfo]:
        items = self.free(task)
        by_id = {m.id: m for m in items}
        ordered: list[ModelInfo] = []
        for model_id in self.preferred_ids(task):
            if model_id in by_id:
                ordered.append(by_id.pop(model_id))
        ordered.extend(sorted(by_id.values(), key=lambda m: (m.context_length, m.id), reverse=True))
        return ordered

    def save(self) -> None:
        self._write_cache(
            {
                "fetched_at": self.fetched_at or time.time(),
                "base_url": self.base_url,
                "models": [m.raw for m in self.models.values()],
            }
        )

    def summary(self) -> dict[str, Any]:
        fetched = (
            utc_iso()
            if self.fetched_at is None
            else datetime.fromtimestamp(self.fetched_at, timezone.utc).isoformat()
        )
        return {
            "base_url": self.base_url,
            "source": self.source,
            "fetched_at": fetched,
            "count": len(self.models),
            "free": len(self.free()),
            "free_vision": len(self.free("vision")),
            "free_text": len(self.free("text")),
        }

    def require(self, model_id: str) -> ModelInfo:
        info = self.get(model_id)
        if info is None:
            raise ModelRejected(f"Model không có trong catalog: {model_id}")
        return info
