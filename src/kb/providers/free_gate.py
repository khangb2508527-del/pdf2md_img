"""Free-only gate: chặn model trả phí, sai modality, ngoài allowlist."""
from __future__ import annotations

from typing import Any

from ..core.errors import ModelRejected
from .catalog import ModelCatalog, ModelInfo

TASKS = ("vision", "text", "chat", "rerank")


class FreeModelGate:
    def __init__(self, catalog: ModelCatalog, cfg: dict[str, Any] | None = None) -> None:
        self.catalog = catalog
        self.cfg = cfg or {}
        self.models_cfg = self.cfg.get("models") or {}

    def _allowlist(self, task: str) -> list[str]:
        key = "vision_allowlist" if task == "vision" else "text_allowlist"
        return [str(x) for x in (self.models_cfg.get(key) or [])]

    def validate(self, model_id: str, task: str) -> ModelInfo:
        if task not in TASKS:
            raise ModelRejected(f"Task không hợp lệ: {task}")
        info = self.catalog.get(model_id)
        if info is None:
            raise ModelRejected(f"Model không có trong catalog: {model_id}")
        if not info.is_free:
            raise ModelRejected(f"Model không free: {model_id}")
        if info.pricing_prompt > 0 or info.pricing_completion > 0:
            raise ModelRejected(f"Model báo giá > 0: {model_id}")
        if task == "vision" and not info.supports_vision:
            raise ModelRejected(f"Model không nhận ảnh: {model_id}")
        if task in ("text", "chat", "rerank") and not info.supports_text:
            raise ModelRejected(f"Model không nhận text: {model_id}")
        allow = self._allowlist(task)
        if allow and model_id not in allow:
            raise ModelRejected(f"Model ngoài allowlist {task}: {model_id}")
        return info

    def assert_zero_cost(self, cost: Any, model_id: str = "") -> None:
        try:
            value = float(cost or 0)
        except (TypeError, ValueError):
            value = 0.0
        if value > 0:
            raise ModelRejected(f"Response báo cost={value} > 0 (model={model_id})")

    def allowed(self, task: str) -> list[ModelInfo]:
        allow = self._allowlist(task)
        items = self.catalog.ordered_free(task)
        if allow:
            allowed = set(allow)
            items = [m for m in items if m.id in allowed]
        return items
