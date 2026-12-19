"""S5: cắt hình + neo caption, 0 request.

Ảnh thật và cụm vector được gom thành hình; chỉ lưu hình có caption để tránh rác.
Hình không caption vẫn được thống kê để duyệt, nhưng không ghi file.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Iterable

import pymupdf

from ..core.paths import book_work_dir
from ..core.schema import utc_iso, write_json, write_jsonl
from .classify import CAPTION

CAPTION_NUMBER = re.compile(r"^(?:Figure|Active\s+Figure|Hình)\s+(\d+[.\-]\d+)", re.IGNORECASE)
MIN_SIDE = 80
MAX_ASPECT = 12.0
PROXIMITY = 8.0


def caption_number(text: str) -> str | None:
    match = CAPTION_NUMBER.search((text or "").strip())
    return match.group(1).replace("-", ".") if match else None


def cluster_rects(rects: Iterable[pymupdf.Rect], proximity: float = PROXIMITY) -> list[pymupdf.Rect]:
    """Gom các hình chữ nhật gần nhau thành cụm bằng union-find."""
    boxes = [pymupdf.Rect(r) for r in rects if r.width > 1 or r.height > 1]
    parent = list(range(len(boxes)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i: int, j: int) -> None:
        a, b = find(i), find(j)
        if a != b:
            parent[b] = a

    expanded = [pymupdf.Rect(b.x0 - proximity, b.y0 - proximity, b.x1 + proximity, b.y1 + proximity) for b in boxes]
    for i, a in enumerate(expanded):
        for j in range(i + 1, len(expanded)):
            if a.intersects(expanded[j]):
                union(i, j)
    groups: dict[int, pymupdf.Rect] = {}
    for i, box in enumerate(boxes):
        root = find(i)
        groups[root] = box if root not in groups else (groups[root] | box)
    return [b for b in groups.values() if b.width >= MIN_SIDE and b.height >= MIN_SIDE]


def _acceptable(rect: pymupdf.Rect, page_rect: pymupdf.Rect) -> bool:
    if rect.width < MIN_SIDE or rect.height < MIN_SIDE:
        return False
    if rect.width * rect.height > 0.92 * page_rect.width * page_rect.height:
        return False
    aspect = max(rect.width / max(1.0, rect.height), rect.height / max(1.0, rect.width))
    return aspect <= MAX_ASPECT


def _image_boxes(page: pymupdf.Page) -> list[pymupdf.Rect]:
    try:
        infos = page.get_image_info()
    except Exception:
        return []
    out = []
    for info in infos:
        bbox = info.get("bbox")
        if not bbox:
            continue
        rect = pymupdf.Rect(bbox)
        if rect.width >= 60 and rect.height >= 60:
            out.append(rect)
    return out


def _vector_boxes(page: pymupdf.Page) -> list[pymupdf.Rect]:
    try:
        drawings = page.get_drawings()
    except Exception:
        return []
    rects = []
    for path in drawings:
        rect = path.get("rect")
        if rect is None:
            continue
        r = pymupdf.Rect(rect)
        if r.width < 2 and r.height < 2:
            continue
        rects.append(r)
    return cluster_rects(rects)


def _captions(page: pymupdf.Page) -> list[dict[str, Any]]:
    data = page.get_text("dict", flags=pymupdf.TEXTFLAGS_TEXT)
    out = []
    for block in data.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            text = "".join(s.get("text", "") for s in line.get("spans", [])).strip()
            number = caption_number(text)
            if number:
                after = text[text.lower().find(number) + len(number) :].lstrip(" \t\u200b\u2002\u2003")
                # Caption thật thường mở đầu bằng "(a)", ": ..." hoặc "— ...";
                # dòng chỉ nhắc "Figure 2.7 illustrates ..." bị xếp hạng thấp.
                real = after.startswith(("(", ":", "—", "–", "."))
                out.append(
                    {
                        "number": number,
                        "text": text,
                        "rect": pymupdf.Rect(line["bbox"]),
                        "rank": 0 if real else 1000,
                    }
                )
    return out


def match_captions(boxes: list[pymupdf.Rect], captions: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    used: set[int] = set()
    matches = []
    for box in boxes:
        best = None
        best_dist = 1e9
        for index, cap in enumerate(captions):
            if index in used:
                continue
            rect = cap["rect"]
            if rect.x1 < box.x0 - 5 or rect.x0 > box.x1 + 5:
                continue
            if rect.y0 >= box.y1 - 5:
                dist = rect.y0 - box.y1
            elif rect.y1 <= box.y0 + 5:
                dist = box.y0 - rect.y1
            else:
                dist = 0
            score = dist + int(cap.get("rank", 0))
            if dist <= 80 and score < best_dist:
                best, best_dist = index, score
        if best is not None:
            used.add(best)
            matches.append({"box": box, "caption": captions[best], "distance": round(best_dist, 1)})
    orphans = [cap for index, cap in enumerate(captions) if index not in used]
    return matches, orphans


def _render(page: pymupdf.Page, box: pymupdf.Rect, target: Path, dpi: int = 200) -> str:
    target.parent.mkdir(parents=True, exist_ok=True)
    clip = pymupdf.Rect(
        max(0, box.x0 - 2),
        max(0, box.y0 - 2),
        min(page.rect.width, box.x1 + 2),
        min(page.rect.height, box.y1 + 2),
    )
    pix = page.get_pixmap(clip=clip, dpi=dpi)
    pix.save(str(target))
    return hashlib.sha256(target.read_bytes()).hexdigest()


def chart_text_in_box(page: pymupdf.Page, box: pymupdf.Rect) -> str:
    """C4(e): chữ nằm trong khung hình (nhãn trục, số liệu, bảng trong ảnh) → sidecar.

    Chỉ lấy dòng có tâm nằm trong bbox hình; trả "" nếu không có.
    """
    try:
        data = page.get_text("dict", flags=pymupdf.TEXTFLAGS_TEXT)
    except Exception:
        return ""
    lines_out: list[str] = []
    for block in data.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            text = "".join(s.get("text", "") for s in line.get("spans", [])).strip()
            if not text:
                continue
            rect = pymupdf.Rect(line["bbox"])
            cx, cy = (rect.x0 + rect.x1) / 2, (rect.y0 + rect.y1) / 2
            if box.x0 <= cx <= box.x1 and box.y0 <= cy <= box.y1:
                lines_out.append(text)
    return "\n".join(lines_out).strip()


def extract_figures(
    pdf: str,
    *,
    book_id: str,
    page_numbers: list[int] | None = None,
    dpi: int = 200,
    write_files: bool = True,
) -> dict[str, Any]:
    doc = pymupdf.open(pdf)
    selected = sorted(set(page_numbers)) if page_numbers else list(range(1, doc.page_count + 1))
    work = book_work_dir(book_id)
    fig_dir = work / "figures"
    if write_files:
        fig_dir.mkdir(parents=True, exist_ok=True)
        if page_numbers is None:
            # Lần chạy toàn sách: bỏ ảnh cũ để không còn file mồ côi từ cách đặt tên trước.
            for stale in fig_dir.glob("fig-*.png"):
                stale.unlink()
    figures: list[dict[str, Any]] = []
    used_names: dict[str, int] = {}
    orphan_count = 0
    without_caption = 0
    for pn in selected:
        if pn < 1 or pn > doc.page_count:
            continue
        page = doc[pn - 1]
        boxes = _image_boxes(page) + _vector_boxes(page)
        boxes = [b for b in boxes if _acceptable(b, page.rect)]
        captions = _captions(page)
        matches, orphans = match_captions(boxes, captions)
        orphan_count += len(orphans)
        without_caption += len(boxes) - len(matches)
        for index, match in enumerate(matches, start=1):
            number = match["caption"]["number"]
            base = f"fig-{number.replace('.', '-')}"
            if base in used_names:
                name = f"{base}-p{pn}.png"
            else:
                name = f"{base}.png"
            used_names[base] = used_names.get(base, 0) + 1
            path = fig_dir / name
            sha = _render(page, match["box"], path, dpi=dpi) if write_files else ""
            chart_text = chart_text_in_box(page, match["box"])
            figures.append(
                {
                    "fig_id": f"{book_id}:fig-{number}-p{pn}" if base in used_names and used_names[base] > 1 else f"{book_id}:fig-{number}",
                    "book_id": book_id,
                    "page": pn,
                    "number": number,
                    "caption": match["caption"]["text"],
                    "bbox": [round(v, 2) for v in match["box"]],
                    "file": str(path.relative_to(work)) if write_files else None,
                    "sha256": sha,
                    "distance_pt": match["distance"],
                    "dpi": dpi,
                    "chart_text": chart_text or None,
                    "chart_text_source": "text_layer" if chart_text else None,
                    "has_text": bool(chart_text),
                    "generated_at": utc_iso(),
                }
            )
    if write_files:
        write_jsonl(work / "figures.v1.jsonl", figures)
        write_json(
            work / "s5.summary.json",
            {
                "book_id": book_id,
                "pages": len(selected),
                "figures": len(figures),
                "captions_orphan": orphan_count,
                "figures_without_caption": without_caption,
                "dpi": dpi,
            },
        )
    doc.close()
    return {
        "book_id": book_id,
        "pages": len(selected),
        "figures": len(figures),
        "captions_orphan": orphan_count,
        "figures_without_caption": without_caption,
        "files": [f["file"] for f in figures],
    }
