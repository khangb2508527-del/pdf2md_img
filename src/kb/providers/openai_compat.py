"""Client tổng quát cho API kiểu OpenAI (chat/vision/embed), không khóa cứng OpenRouter.

Nhà cung cấp đổi bằng ``configs/providers.yaml``: ``base_url``, ``api_key_env``,
``models``; key chỉ đọc từ biến môi trường (hoặc file cấu hình tường minh).
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Callable

import httpx

from ..core.cache import Cache, cache_key
from ..core.errors import ConfigError, FatalProviderError, ProviderError, QuotaExhausted, RateLimited
from ..core.ledger import Ledger
from .or_client import ChatResult, _cache_messages, _is_valid, extract_json, image_data_url, json_validator


def _first_model(value: Any) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, list) and value:
        return str(value[0])
    if isinstance(value, dict):
        for key in ("chat_preferred", "text_preferred", "vision_preferred"):
            if value.get(key):
                return str(value[key][0])
    return None


class OpenAICompatClient:
    """Một provider ``kind: openai_compat`` bất kỳ, dùng chung ledger + cache."""

    def __init__(
        self,
        cfg: dict[str, Any],
        ledger: Ledger,
        cache: Cache | None = None,
        *,
        name: str = "openai_compat",
        http_client: Any | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        root: str | Path | None = None,
    ) -> None:
        self.cfg = cfg or {}
        self.name = name
        self.ledger = ledger
        self.cache = cache
        self.base_url = str(self.cfg.get("base_url") or "").rstrip("/")
        if not self.base_url:
            raise ConfigError(f"provider {name}: thiếu base_url")
        self.timeout = float(self.cfg.get("timeout_sec", 120))
        self.retry_transport = max(1, int(self.cfg.get("max_attempts_per_model", self.cfg.get("retry_transport", 2))))
        self.sleep_fn = sleep_fn
        self.root = Path(root) if root else Path(".")
        self.http_client = http_client or httpx.Client(timeout=self.timeout)
        self._own_http = http_client is None
        self.model = _first_model(self.cfg.get("models"))

    # ------------------------------------------------------------------ auth
    def _api_key(self) -> str:
        env_name = str(self.cfg.get("api_key_env") or "")
        key = os.environ.get(env_name, "").strip() if env_name else ""
        if not key and self.cfg.get("api_key_file"):
            path = Path(str(self.cfg["api_key_file"]))
            if path.exists():
                key = path.read_text(encoding="utf-8", errors="replace").strip()
        if not key:
            raise ConfigError(
                f"provider {self.name}: đặt biến môi trường {env_name or '<api_key_env>'} để dùng provider này"
            )
        return key

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key()}",
            "Content-Type": "application/json",
        }

    def close(self) -> None:
        if self._own_http:
            try:
                self.http_client.close()
            except Exception:  # noqa: BLE001
                pass

    def sync_runtime_limit(self) -> int | None:
        return None

    # ------------------------------------------------------------------ call
    def _models_for(self, task: str) -> list[str]:
        models = self.cfg.get("models") or {}
        if isinstance(models, list):
            return [str(m) for m in models]
        if isinstance(models, str):
            return [models]
        key = "vision_preferred" if task == "vision" else "chat_preferred"
        candidates = models.get(key) or models.get("text_preferred") or []
        return [str(m) for m in candidates]

    def _post(self, path: str, payload: dict[str, Any]) -> Any:
        return self.http_client.post(
            f"{self.base_url}{path}", headers=self._headers(), json=payload, timeout=self.timeout
        )

    def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        task: str = "text",
        model: str | None = None,
        json_mode: bool = False,
        temperature: float = 0.0,
        max_tokens: int | None = None,
        cache_extra: dict[str, Any] | None = None,
        stage: str | None = None,
        ttl: int | float | None = None,
        validator: Callable[[str], Any] | None = None,
    ) -> ChatResult:
        model_id = model or (_first_model(self.cfg.get("models")) if task != "vision" else None)
        if not model_id:
            candidates = self._models_for(task)
            if not candidates:
                raise ProviderError(f"provider {self.name}: không có model cho task {task}")
            model_id = candidates[0]
        ck = cache_key(
            "openai_compat",
            self.name,
            task,
            model_id,
            _cache_messages(messages),
            json_mode,
            temperature,
            max_tokens,
            cache_extra or {},
        )
        if self.cache is not None:
            hit = self.cache.get(ck)
            if hit is not None:
                cached = ChatResult.from_dict(hit)
                if validator is None or _is_valid(validator, cached.text):
                    self.ledger.record(
                        provider=self.name, model=model_id, role=task, cache_hit=True, stage=stage
                    )
                    return cached
                self.cache.delete(ck)
        payload: dict[str, Any] = {
            "model": model_id,
            "messages": messages,
            "temperature": temperature,
        }
        if max_tokens is not None:
            payload["max_tokens"] = int(max_tokens)
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        # Validate credentials before reserving an attempt. A reservation is
        # finalized once per real HTTP request, including every retry.
        self._api_key()
        for attempt in range(1, self.retry_transport + 1):
            slot = self.ledger.reserve_slot(provider=self.name, model=model_id, role=task, stage=stage)
            if slot is None:
                raise QuotaExhausted(f"provider {self.name}: hết hạn mức ngày")
            status = None
            try:
                resp = self._post("/chat/completions", payload)
                status = int(getattr(resp, "status_code", 200))
                if status >= 400:
                    self.ledger.finish_slot(slot, ok=False, http_status=status, error_code=f"http_{status}")
                    if status in (401, 402, 403):
                        raise FatalProviderError(f"provider {self.name}: HTTP {status}")
                    if status == 429 or status >= 500:
                        if attempt < self.retry_transport:
                            self.sleep_fn(min(2 ** attempt, 30))
                            continue
                        error = RateLimited if status == 429 else ProviderError
                        raise error(f"provider {self.name}: HTTP {status}")
                    raise FatalProviderError(f"provider {self.name}: HTTP {status}")
                body = resp.json()
                choices = body.get("choices") or []
                choice = choices[0] if choices else {}
                text = str((choice.get("message") or {}).get("content") or "")
                if (not choices or choice.get("finish_reason") == "length"
                        or (validator is not None and not _is_valid(validator, text))):
                    self.ledger.finish_slot(slot, ok=False, http_status=status, error_code="bad_output")
                    raise ProviderError(f"provider {self.name}: output không hợp lệ")
                usage = body.get("usage") or {}
                result = ChatResult(text=text, model=str(body.get("model") or model_id), usage=usage, raw=body)
                self.ledger.finish_slot(
                    slot, ok=True, http_status=status,
                    tokens_in=int(usage.get("prompt_tokens") or 0),
                    tokens_out=int(usage.get("completion_tokens") or 0),
                )
                if self.cache is not None:
                    self.cache.put(ck, result.to_dict(), ttl=ttl)
                return result
            except ConfigError:
                self.ledger.finish_slot(slot, sent=False)
                raise
            except httpx.HTTPError as exc:
                self.ledger.finish_slot(slot, ok=False, error_code=type(exc).__name__)
                if attempt < self.retry_transport:
                    self.sleep_fn(min(2 ** attempt, 30))
                    continue
                raise ProviderError(f"provider {self.name}: lỗi mạng {type(exc).__name__}") from exc
            finally:
                self.ledger.finish_slot(slot, ok=False, http_status=status, error_code="unexpected_error")

        raise ProviderError(f"provider {self.name}: không có phản hồi")

    def vision_json(
        self,
        images: list[str | Path],
        prompt: str,
        *,
        system: str | None = None,
        schema: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> Any:
        content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        for image in images:
            content.append({"type": "image_url", "image_url": {"url": image_data_url(image)}})
        messages: list[dict[str, Any]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": content})
        kwargs.setdefault("validator", json_validator(schema))
        result = self.chat(messages, task="vision", json_mode=True, **kwargs)
        return extract_json(result.text)

    def embed(self, texts: list[str], *, model: str | None = None) -> list[list[float]]:
        model_id = model or _first_model(self.cfg.get("models"))
        if not model_id:
            raise ProviderError(f"provider {self.name}: không có model embed")
        self._api_key()
        slot = self.ledger.reserve_slot(provider=self.name, model=model_id, role="embed")
        if slot is None:
            raise QuotaExhausted(f"provider {self.name}: hết hạn mức ngày")
        try:
            resp = self._post("/embeddings", {"model": model_id, "input": texts})
            if int(getattr(resp, "status_code", 200)) >= 400:
                raise ProviderError(f"provider {self.name}: HTTP {resp.status_code}")
            body = resp.json()
            rows = sorted(body.get("data") or [], key=lambda r: int(r.get("index") or 0))
            self.ledger.finish_slot(slot, ok=True, http_status=int(resp.status_code))
            return [list(row.get("embedding") or []) for row in rows]
        except ConfigError:
            self.ledger.finish_slot(slot, sent=False)
            raise
        finally:
            self.ledger.finish_slot(slot, ok=False, error_code="embedding_failed")


__all__ = ["OpenAICompatClient", "json"]
