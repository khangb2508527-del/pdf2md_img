"""Router theo role: cache -> budget -> invoke -> ledger, fallback provider."""
from __future__ import annotations

import time
from typing import Any, Callable

from .cache import Cache, cache_key
from .errors import FatalProviderError, ProviderError, QuotaExhausted, RateLimited
from .ledger import Ledger


class BudgetExhausted(QuotaExhausted):
    """Giữ tên cũ để tương thích; bản chất là hết ngân sách."""


class Router:
    def __init__(
        self,
        roles: dict[str, list[str]],
        providers: dict[str, Any],
        ledger: Ledger | None = None,
        cache: Cache | None = None,
        *,
        max_attempts: int = 1,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.roles = roles
        self.providers = providers
        self.ledger = ledger
        self.cache = cache
        self.max_attempts = max_attempts
        self.sleep_fn = sleep_fn

    def order(self, role: str) -> list[str]:
        names = self.roles.get(role, [])
        return [n for n in names if n in self.providers]

    def call(
        self,
        role: str,
        payload: dict[str, Any],
        invoke: Callable[[Any], Any],
        *,
        ttl: int | float | None = None,
        stage: str | None = None,
    ) -> Any:
        names = self.order(role)
        if not names:
            raise ProviderError(f"Role '{role}' chưa có provider")
        skipped_for_budget = False
        last_error: Exception | None = None
        errors: list[Exception] = []
        for name in names:
            provider = self.providers[name]
            model = getattr(provider, "model", None)
            ck = cache_key(role=role, provider=name, model=model, payload=payload)
            if self.cache is not None:
                hit = self.cache.get(ck)
                if hit is not None:
                    if self.ledger is not None:
                        self.ledger.record(provider=name, role=role, model=model, cache_hit=True, stage=stage)
                    return hit
            if self.ledger is not None and not self.ledger.can_spend(name):
                skipped_for_budget = True
                continue
            for attempt in range(1, self.max_attempts + 1):
                try:
                    out = invoke(provider)
                    if self.cache is not None:
                        self.cache.put(ck, out, ttl=ttl)
                    if self.ledger is not None:
                        self.ledger.record(provider=name, role=role, model=model, ok=True, stage=stage)
                    return out
                except RateLimited as exc:
                    last_error = exc
                    errors.append(exc)
                    if self.ledger is not None:
                        self.ledger.record(
                            provider=name, role=role, model=model, ok=False,
                            error_code="rate_limited", stage=stage,
                        )
                    if attempt < self.max_attempts:
                        self.sleep_fn(2 ** (attempt - 1))
                        continue
                    break
                except Exception as exc:  # noqa: BLE001 - fallback provider
                    last_error = exc
                    errors.append(exc)
                    if self.ledger is not None:
                        self.ledger.record(
                            provider=name, role=role, model=model, ok=False,
                            error_code=type(exc).__name__, stage=stage,
                        )
                    break
        if skipped_for_budget:
            raise BudgetExhausted(f"role={role}: hết ngân sách")
        # Nếu MỌI provider đều dừng vì hết hạn mức/khóa sai thì giữ nguyên lớp lỗi để
        # caller (vision/summarize) dừng sạch thay vì coi là lỗi tạm và gọi tiếp.
        if errors and all(isinstance(e, (QuotaExhausted, FatalProviderError)) for e in errors):
            fatal = next((e for e in errors if isinstance(e, FatalProviderError)), None)
            raise (fatal or errors[-1])
        raise ProviderError(f"role={role}: tất cả provider lỗi ({last_error})")
