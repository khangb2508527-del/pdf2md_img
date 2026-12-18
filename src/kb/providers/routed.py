"""Điều phối provider theo ``roles`` trong providers.yaml, có fallback và ngân sách.

``Router`` giữ thứ tự provider; mỗi client tự lo cache/ledger/free-gate của mình.
Thêm nhà cung cấp mới chỉ cần khai báo ``kind: openai_compat`` + ``base_url``,
``api_key_env``, ``models`` rồi thêm tên vào ``roles``.
"""
from __future__ import annotations

from typing import Any

from ..core.config import Config
from ..core.errors import ConfigError, ProviderError
from ..core.ledger import Ledger
from ..core.router import Router
from .openai_compat import OpenAICompatClient

TASK_ROLE = {"vision": "vision", "embed": "embed", "rerank": "rerank"}


class RoutedClient:
    """Client hợp nhất: gọi đúng role, fallback provider kế tiếp khi lỗi."""

    def __init__(self, role_clients: dict[str, list[tuple[str, Any]]]) -> None:
        self.role_clients = {role: list(items) for role, items in role_clients.items() if items}
        providers = {}
        roles = {}
        for role, items in self.role_clients.items():
            names = []
            for name, client in items:
                providers[name] = client
                names.append(name)
            roles[role] = names
        self.router = Router(roles, providers, ledger=None, cache=None, max_attempts=1)

    def _call(self, role: str, payload: dict[str, Any], invoke) -> Any:
        if not self.router.order(role):
            raise ProviderError(f"Role '{role}' chưa có provider trong configs/providers.yaml")
        return self.router.call(role, payload, invoke)

    def chat(self, messages: list[dict[str, Any]], *, task: str = "text", **kwargs: Any) -> Any:
        role = TASK_ROLE.get(task, "chat")
        return self._call(role, {"messages": messages, "task": task}, lambda c: c.chat(messages, task=task, **kwargs))

    def vision_json(self, images: list[Any], prompt: str, **kwargs: Any) -> Any:
        return self._call(
            "vision",
            {"prompt": prompt, "images": [str(i) for i in images]},
            lambda c: c.vision_json(images, prompt, **kwargs),
        )

    def embed(self, texts: list[str], **kwargs: Any) -> list[list[float]]:
        return self._call("embed", {"texts": texts}, lambda c: c.embed(texts, **kwargs))

    def sync_runtime_limit(self) -> int | None:
        for items in self.role_clients.values():
            for _name, client in items:
                if hasattr(client, "sync_runtime_limit"):
                    try:
                        return client.sync_runtime_limit()
                    except Exception:  # noqa: BLE001 - chỉ là thông tin phụ
                        continue
        return None

    def close(self) -> None:
        seen = set()
        for items in self.role_clients.values():
            for _name, client in items:
                if id(client) in seen:
                    continue
                seen.add(id(client))
                try:
                    client.close()
                except Exception:  # noqa: BLE001
                    pass


def build_routed_client(
    cfg: Config,
    ledger: Ledger,
    cache: Any,
    *,
    catalog: Any = None,
    gate: Any = None,
) -> RoutedClient:
    """Dựng client từ ``roles`` + ``providers``; OpenRouter giữ free-gate riêng."""
    roles = cfg.roles()
    if not any(roles.values()):
        raise ConfigError("providers.yaml: roles rỗng, không có provider nào để gọi")
    role_clients: dict[str, list[tuple[str, Any]]] = {}
    built: dict[str, Any] = {}
    for role, names in roles.items():
        for name in names:
            provider_cfg = cfg.provider(name)
            if not provider_cfg:
                raise ConfigError(f"roles.{role} trỏ tới provider chưa khai báo: {name}")
            if name not in built:
                kind = str(provider_cfg.get("kind") or "openai_compat")
                if name == "openrouter":
                    from .or_client import ORFreeClient

                    if gate is None or catalog is None:
                        raise ConfigError("OpenRouter cần catalog + free-gate để dựng client")
                    # requests_per_minute nằm ở budget.<provider> trong providers.yaml; client chỉ
                    # đọc cfg của provider nên phải gộp vào, nếu không giá trị trong YAML bị bỏ qua.
                    merged = {**{k: v for k, v in cfg.budget(name).items() if k == "requests_per_minute"}, **provider_cfg}
                    built[name] = ORFreeClient(merged, gate, ledger, cache)
                elif kind == "openai_compat":
                    built[name] = OpenAICompatClient(
                        provider_cfg, ledger, cache, name=name, root=cfg.root
                    )
                else:
                    raise ConfigError(f"provider {name}: kind chưa hỗ trợ: {kind}")
            role_clients.setdefault(role, []).append((name, built[name]))
    return RoutedClient(role_clients)


__all__ = ["RoutedClient", "build_routed_client"]
