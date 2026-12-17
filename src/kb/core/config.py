"""Nạp và truy cập cấu hình YAML."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from .errors import ConfigError
from .paths import CONFIG_DIR, ROOT


def load_yaml(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    if not p.exists():
        raise ConfigError(f"Không thấy file cấu hình: {p}")
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"YAML lỗi ở {p}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"File cấu hình phải là mapping: {p}")
    return data


class Config:
    """Bọc 3 file cấu hình và truy cập kiểu dotted path."""

    def __init__(
        self,
        providers: dict[str, Any],
        pipeline: dict[str, Any],
        books: dict[str, Any],
        *,
        root: Path = ROOT,
        config_dir: Path = CONFIG_DIR,
    ) -> None:
        self.providers = providers
        self.pipeline = pipeline
        self.books = books
        self.root = Path(root)
        self.config_dir = Path(config_dir)

    def get(self, dotted: str, default: Any = None) -> Any:
        """Lấy giá trị trong pipeline trước, rồi providers. Ví dụ 'pack.max_pages_dense'."""
        parts = dotted.split(".")
        for base in (self.pipeline, self.providers):
            cur: Any = base
            ok = True
            for part in parts:
                if not isinstance(cur, dict) or part not in cur:
                    ok = False
                    break
                cur = cur[part]
            if ok:
                return cur
        return default

    def budget(self, provider: str = "openrouter") -> dict[str, Any]:
        return (
            self.providers.get("budget", {})
            .get(provider, {})
            or {"daily_limit": 1000, "reserve": 100, "soft_stop": 900, "hard_stop": 950}
        )

    def provider(self, name: str = "openrouter") -> dict[str, Any]:
        return self.providers.get("providers", {}).get(name, {})

    def roles(self) -> dict[str, list[str]]:
        raw = self.providers.get("roles", {}) or {}
        return {k: list(v or []) for k, v in raw.items()}

    def text_cfg(self, book_id: str | None = None) -> dict[str, Any]:
        """Cấu hình text chung, ghi đè bởi ``books.<key>.text`` của đúng book_id."""
        merged = dict(self.pipeline.get("text", {}) or {})
        if book_id:
            for info in (self.books.get("books", {}) or {}).values():
                if str((info or {}).get("book_id") or "") == str(book_id):
                    merged.update((info or {}).get("text", {}) or {})
                    break
        return merged

    def book_info(self, source_id: str) -> dict[str, Any]:
        return (self.books.get("books", {}) or {}).get(source_id, {}) or {}

    def book_id(self, source_id: str) -> str:
        return str(self.book_info(source_id).get("book_id") or source_id)

    def resolve_path(self, value: str | Path) -> Path:
        p = Path(value)
        return p if p.is_absolute() else (self.root / p)


def load_config(root: str | Path | None = None, config_dir: str | Path | None = None) -> Config:
    root_p = Path(root).resolve() if root else ROOT
    cfg_dir = Path(config_dir).resolve() if config_dir else (root_p / "configs")
    providers = load_yaml(cfg_dir / "providers.yaml")
    pipeline = load_yaml(cfg_dir / "pipeline.yaml")
    books = load_yaml(cfg_dir / "books.yaml")
    if "providers" not in providers:
        raise ConfigError("providers.yaml thiếu khóa 'providers'")
    if "budget" not in providers:
        raise ConfigError("providers.yaml thiếu khóa 'budget'")
    if "pack" not in pipeline:
        raise ConfigError("pipeline.yaml thiếu khóa 'pack'")
    return Config(providers, pipeline, books, root=root_p, config_dir=cfg_dir)
