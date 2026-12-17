"""Chia pack theo ngân sách token/byte và ước tính request cho kb plan."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from .classify import is_cloud_page, is_figure_page, is_math_page


@dataclass
class PageCost:
    page: int
    image_tokens: int
    text_tokens: int
    output_tokens: int
    bytes: int
    sparse: bool = False

    @property
    def input_tokens(self) -> int:
        return self.image_tokens + self.text_tokens


@dataclass
class Pack:
    pages: list[int] = field(default_factory=list)
    image_tokens: int = 0
    text_tokens: int = 0
    output_tokens: int = 0
    bytes: int = 0

    @property
    def input_tokens(self) -> int:
        return self.image_tokens + self.text_tokens

    def as_dict(self) -> dict[str, Any]:
        return {
            "pages": self.pages,
            "count": len(self.pages),
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "bytes": self.bytes,
        }


def limits_from(cfg: dict[str, Any]) -> dict[str, int]:
    return {
        "max_pages_dense": int(cfg.get("max_pages_dense", 25)),
        "max_pages_sparse": int(cfg.get("max_pages_sparse", 8)),
        "max_input_tokens": int(cfg.get("max_input_tokens", 160_000)),
        "max_output_tokens": int(cfg.get("max_output_tokens", 60_000)),
        "max_payload_bytes": int(float(cfg.get("max_payload_mb", 12)) * 1024 * 1024),
    }


def plan_packs(costs: list[PageCost], cfg: dict[str, Any]) -> list[Pack]:
    lim = limits_from(cfg)
    packs: list[Pack] = []
    current = Pack()
    for cost in costs:
        max_pages = lim["max_pages_sparse"] if cost.sparse else lim["max_pages_dense"]
        would_exceed = (
            len(current.pages) >= max_pages
            or current.input_tokens + cost.input_tokens > lim["max_input_tokens"]
            or current.output_tokens + cost.output_tokens > lim["max_output_tokens"]
            or current.bytes + cost.bytes > lim["max_payload_bytes"]
        )
        if current.pages and would_exceed:
            packs.append(current)
            current = Pack()
        current.pages.append(cost.page)
        current.image_tokens += cost.image_tokens
        current.text_tokens += cost.text_tokens
        current.output_tokens += cost.output_tokens
        current.bytes += cost.bytes
    if current.pages:
        packs.append(current)
    return packs


def page_cost(page: int, page_class: str, cfg: dict[str, Any]) -> PageCost:
    sparse = is_cloud_page(page_class) or page_class == "BLANK"
    image_tokens = int(cfg.get("image_tokens_per_page_1536", 1300))
    output_tokens = int(
        cfg.get("scan_output_tokens_per_page", 1600)
        if sparse
        else cfg.get("output_tokens_per_page", 2600)
    )
    return PageCost(
        page=page,
        image_tokens=image_tokens,
        text_tokens=0,
        output_tokens=output_tokens,
        bytes=int(cfg.get("est_bytes_per_page", 260_000)),
        sparse=sparse,
    )


def _ceil(value: float) -> int:
    return int(math.ceil(max(0.0, value)))


def estimate_profile(
    profile: dict[str, Any],
    pipeline: dict[str, Any],
    *,
    mode: str = "hybrid",
    eager_figures: bool = False,
    include_summaries: bool = True,
) -> dict[str, Any]:
    pages = list(profile.get("pages") or [])
    page_count = int(profile.get("page_count") or len(pages))
    sampled = int(profile.get("sampled_pages") or len(pages) or 1)
    scale = page_count / max(1, sampled)
    pack_cfg = pipeline.get("pack", {}) or {}
    est_cfg = pipeline.get("estimate", {}) or {}
    outline = profile.get("outline", {}) or {}
    levels = outline.get("levels", {}) or {}

    if mode == "local-only":
        return {
            "mode": mode,
            "pages": page_count,
            "requests": 0,
            "breakdown": {},
            "packs": [],
            "notes": ["local-only: 0 request; cần OCR tesseract nếu trang scan."],
        }

    if mode == "cloud-all":
        costs = [page_cost(int(p["page"]), str(p.get("class")), pack_cfg) for p in pages]
        packs = plan_packs(costs, pack_cfg)
        n_packs = _ceil(len(packs) * scale)
        summary = _summary_requests(levels, est_cfg) if include_summaries else 0
        total = n_packs + summary
        return {
            "mode": mode,
            "pages": page_count,
            "requests": total,
            "breakdown": {"cloud_packs": n_packs, "summaries": summary},
            "packs": [p.as_dict() for p in packs],
            "notes": ["cloud-all: mỗi pack tối đa 25 trang dày / 8 trang scan."],
        }

    # hybrid: local text; chỉ scan + công thức khó + (tuỳ chọn) mô tả hình + tóm tắt
    cloud_rows = [p for p in pages if is_cloud_page(str(p.get("class")))]
    cloud_costs = [page_cost(int(p["page"]), str(p.get("class")), pack_cfg) for p in cloud_rows]
    scan_packs = plan_packs(cloud_costs, pack_cfg)

    math_pages = sum(1 for p in pages if is_math_page(str(p.get("class"))))
    formula_pages = math_pages * float(est_cfg.get("formula_page_fraction", 0.25))
    crops = formula_pages * float(est_cfg.get("formula_crops_per_page", 2))
    formula_requests = _ceil(crops / max(1, int(est_cfg.get("formula_crops_per_request", 6))) * scale)
    scan_requests = _ceil(len(scan_packs) * scale)

    big_images = sum(int(p.get("big", 0)) for p in pages)
    figure_requests = _ceil(big_images / max(1, int(est_cfg.get("figure_batch", 8))) * scale) if eager_figures else 0

    font_requests = int(est_cfg.get("fontmap_requests", 10)) if int(profile.get("fonts", {}).get("unique", 0)) else 0
    structure_requests = 0 if int(outline.get("count", 0)) else int(est_cfg.get("structure_requests_without_outline", 1))
    summary_requests = _summary_requests(levels, est_cfg) if include_summaries else 0
    qa_requests = _ceil(page_count / max(1, int(est_cfg.get("qa_pages_per_request", 200))))

    breakdown = {
        "scan_packs": scan_requests,
        "formula_requests": formula_requests,
        "figure_requests": figure_requests,
        "fontmap": font_requests,
        "structure": structure_requests,
        "summaries": summary_requests,
        "qa_sample": qa_requests,
    }
    total = sum(breakdown.values())
    return {
        "mode": mode,
        "pages": page_count,
        "requests": total,
        "breakdown": breakdown,
        "packs": [p.as_dict() for p in scan_packs],
        "notes": [
            "hybrid: text/math local 0 request; chỉ scan, công thức khó, hình (nếu eager) và tóm tắt lên cloud.",
            "Số công thức là giả định; đo thật ở M2 rồi cập nhật config.",
        ],
    }


def _summary_requests(levels: dict[str, Any], est_cfg: dict[str, Any]) -> int:
    chapters = int(levels.get("2", 0) or 0)
    sections = int(levels.get("3", 0) or 0)
    per_chapter = int(est_cfg.get("summary_requests_per_chapter", 1))
    per_batch = max(1, int(est_cfg.get("summary_sections_per_request", 10)))
    return chapters * per_chapter + _ceil(sections / per_batch)


def format_plan(plan: dict[str, Any]) -> str:
    lines = [
        f"Mode: {plan.get('mode')} | Trang: {plan.get('pages')} | Request ước tính: {plan.get('requests')}",
        "Phân rã:",
    ]
    for key, value in (plan.get("breakdown") or {}).items():
        lines.append(f"  {key:20s} {value}")
    packs = plan.get("packs") or []
    if packs:
        lines.append(f"Pack mẫu: {len(packs)} pack, tối đa {max(len(p['pages']) for p in packs)} trang/pack")
    for note in plan.get("notes") or []:
        lines.append(f"  - {note}")
    return "\n".join(lines)
