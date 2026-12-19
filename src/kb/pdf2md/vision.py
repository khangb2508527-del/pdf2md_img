"""S6: vision queue có ngân sách, cache và resume (free model only).

Chỉ gửi crop công thức/hình hoặc trang scan. Text local được dùng làm gợi ý và
để kiểm tra chéo chữ số/biến; lệch thì giữ bản local và gắn cờ.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Iterable

import pymupdf

from ..core.errors import FatalProviderError, QuotaExhausted
from ..core.paths import book_work_dir
from ..core.schema import read_json, sha256_file, utc_iso, write_json, write_jsonl
from ..core.provenance import (
    active_source_sha256,
    artifact_fingerprint,
    verify_source_for_book,
    vision_equation_input_fingerprint,
)
from ..providers.or_client import ORFreeClient

SYSTEM = (
    "Bạn là bộ chuyển ảnh công thức/khoa học sang LaTeX chính xác. "
    "Chỉ mô tả điều nhìn thấy. Không suy đoán ký tự bị che. "
    "Luôn trả JSON hợp lệ, không thêm lời giải thích ngoài JSON."
)

EQUATION_PROMPT = """Ảnh gồm các crop công thức, đánh số theo thứ tự từ 1.
Với mỗi crop, trả về LaTeX của toàn bộ công thức trong crop.
Dùng $...$ cho inline nếu crop chỉ là một phần nhỏ, nhưng mặc định trả LaTeX thuần.
Nếu không đọc được, đặt needs_review=true và latex rỗng, không bịa.

Trả đúng JSON:
{"items":[{"index":1,"latex":"...","confidence":0.0,"needs_review":false,"flags":[]}]}
"""

PAGE_PROMPT = """Chuyển toàn bộ nội dung trang scan sau thành Markdown.
Giữ thứ tự đọc, tiêu đề, danh sách, bảng đơn giản và công thức LaTeX.
Không thêm nội dung không có trong ảnh. Nếu chữ không đọc được, ghi [không đọc được].

Trả đúng JSON:
{"markdown":"...","confidence":0.0,"flags":[]}
"""

DIGITS = re.compile(r"\d+(?:[.,]\d+)?")
VARS = re.compile(r"[A-Za-z]")
LATEX_COMMAND = re.compile(r"\\[A-Za-z]+")


def crop_pdf(
    pdf: str,
    page_number: int,
    bbox: Iterable[float] | None,
    target: Path,
    *,
    max_side: int = 1536,
    quality: int = 82,
    padding: float = 4,
    fmt: str = "jpeg",
) -> Path:
    """Cắt vùng ``bbox`` (tọa độ chưa xoay của get_text/get_drawings) hoặc cả trang.

    ``fmt="png"`` không mất chi tiết: dùng cho crop công thức (chỉ số, dấu phẩy, dấu mũ rất nhỏ
    dễ bị JPEG làm nhòe). Trang /Rotate được đổi tọa độ trước khi cắt.
    """
    doc = pymupdf.open(pdf)
    try:
        page = doc[page_number - 1]
        if bbox is None:
            clip = page.rect
        else:
            x0, y0, x1, y1 = [float(v) for v in bbox]
            bounds = (pymupdf.Rect(page.rect) * page.derotation_matrix).normalize()
            clip = pymupdf.Rect(
                max(bounds.x0, x0 - padding),
                max(bounds.y0, y0 - padding),
                min(bounds.x1, x1 + padding),
                min(bounds.y1, y1 + padding),
            )
            clip = (clip * page.rotation_matrix).normalize()
        zoom = min(4.0, max_side / max(1.0, clip.width, clip.height))
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=clip, alpha=False)
        target.parent.mkdir(parents=True, exist_ok=True)
        if fmt == "png":
            pix.save(str(target))
        else:
            pix.pil_save(str(target), format="JPEG", quality=quality)
    finally:
        doc.close()
    return target


SENTINEL = "⟦NEEDS_VISION⟧"
GREEK_CMD = re.compile(
    r"\\(?:var)?(alpha|beta|gamma|delta|epsilon|zeta|eta|theta|iota|kappa|lambda|mu|nu|xi|pi|rho|"
    r"sigma|tau|upsilon|phi|chi|psi|omega)\b",
    re.IGNORECASE,
)
REVIEW_FLAGS = {
    "vision_needs_review", "empty_latex", "operator_mismatch", "greek_mismatch",
    "latex_syntax", "unverified", "digit_mismatch", "variable_mismatch",
}


def _norm_number(token: str) -> str:
    return token.replace(",", ".")


def _is_real_local(text: str) -> bool:
    value = (text or "").strip()
    return bool(value) and SENTINEL not in value


def _tokens(text: str, *, strip_commands: bool = False) -> tuple[list[str], list[str]]:
    value = text or ""
    if strip_commands:
        # Chữ trong tên lệnh (\vec, \frac) không phải biến.
        value = LATEX_COMMAND.sub(" ", value)
    digits = [_norm_number(d) for d in DIGITS.findall(value)]
    variables = VARS.findall(value)
    return digits, variables


def _missing(local: list[str], cloud: list[str]) -> int:
    """Số phần tử (multiset) có ở local nhưng thiếu ở cloud."""
    remaining = list(cloud)
    missing = 0
    for item in local:
        if item in remaining:
            remaining.remove(item)
        else:
            missing += 1
    return missing


def _greek(text: str) -> list[str]:
    """Chữ Hy Lạp (unicode hoặc \\alpha...) về tên thường, varphi/phi coi như một."""
    import unicodedata

    names = [m.group(1).lower() for m in GREEK_CMD.finditer(text or "")]
    for ch in text or "":
        if "\u0370" <= ch <= "\u03ff" or "\u1f00" <= ch <= "\u1fff":
            try:
                name = unicodedata.name(ch)
            except ValueError:
                continue
            if "GREEK" in name and "LETTER" in name:
                names.append(name.split("LETTER ")[-1].split()[0].lower())
    return ["epsilon" if n == "lunate" else n for n in names]


def _operators(text: str) -> dict[str, int]:
    value = LATEX_COMMAND.sub(" ", text or "")
    counts = {
        "=": value.count("="),
        "+": value.count("+"),
        "-": sum(value.count(c) for c in "-−–"),
    }
    return counts


def latex_syntax_issues(latex: str) -> list[str]:
    """Kiểm tra cú pháp tối thiểu: ngoặc nhọn, \\left/\\right, \\begin/\\end."""
    value = re.sub(r"\\[{}]", "", latex or "")
    issues: list[str] = []
    depth = 0
    for ch in value:
        depth += (ch == "{") - (ch == "}")
        if depth < 0:
            break
    if depth != 0:
        issues.append("unbalanced_braces")
    if len(re.findall(r"\\left\b", value)) != len(re.findall(r"\\right\b", value)):
        issues.append("left_right")
    stack: list[str] = []
    for kind, env in re.findall(r"\\(begin|end)\{([^}]*)\}", value):
        if kind == "begin":
            stack.append(env)
        elif not stack or stack.pop() != env:
            issues.append("environment")
            break
    if stack and "environment" not in issues:
        issues.append("environment")
    return issues


def verify_latex(local_text: str, latex: str) -> list[str]:
    """So chữ số/biến (multiset) giữa text local và LaTeX cloud; trả cờ nếu lệch.

    Cờ gây fallback về local: ``digit_mismatch``, ``variable_mismatch``. Cờ chỉ để duyệt:
    ``operator_mismatch`` (số dấu =, +, - khác nhau), ``greek_mismatch``, ``latex_syntax``.
    Chuỗi giữ chỗ ``⟦NEEDS_VISION⟧`` không phải text thật nên không dùng để đối chiếu.
    """
    flags: list[str] = []
    if latex and latex_syntax_issues(latex):
        flags.append("latex_syntax")
    if not _is_real_local(local_text):
        return flags
    local_digits, local_vars = _tokens(local_text, strip_commands=True)
    cloud_digits, cloud_vars = _tokens(latex, strip_commands=True)
    if local_digits and cloud_digits:
        missing = _missing(local_digits, cloud_digits)
        threshold = 1 if len(local_digits) <= 3 else max(1, len(local_digits) // 3)
        if missing >= threshold:
            flags.append("digit_mismatch")
    if local_vars and cloud_vars:
        missing_vars = _missing(local_vars, cloud_vars)
        threshold = 1 if len(local_vars) <= 3 else max(1, len(local_vars) // 2)
        if missing_vars >= threshold:
            flags.append("variable_mismatch")
    local_greek, cloud_greek = _greek(local_text), _greek(latex)
    if local_greek and _missing(local_greek, cloud_greek):
        flags.append("greek_mismatch")
    if latex:
        lo, co = _operators(local_text), _operators(latex)
        if lo["="] != co["="] or lo["+"] != co["+"] or lo["-"] != co["-"]:
            flags.append("operator_mismatch")
    return flags


DEFAULT_MAX_ATTEMPTS = 2


def _load_history(
    path: Path,
    key: str = "eq_id",
    *,
    source_sha256: str,
    stage_fingerprint: str,
) -> dict[str, dict[str, Any]]:
    """Latest history rows only when both source and stage provenance match."""
    history: dict[str, dict[str, Any]] = {}
    if not path.exists():
        return history
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if (
            row.get(key) is not None
            and row.get("source_sha256") == source_sha256
            and row.get("stage_fingerprint") == stage_fingerprint
        ):
            history[str(row[key])] = row
    return history


def _load_done(
    path: Path,
    *,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    key: str = "eq_id",
    source_sha256: str,
    stage_fingerprint: str,
) -> dict[str, dict[str, Any]]:
    """Only complete rows from the exact source and stage fingerprint are reusable."""
    done: dict[str, dict[str, Any]] = {}
    for row_key, row in _load_history(
        path,
        key=key,
        source_sha256=source_sha256,
        stage_fingerprint=stage_fingerprint,
    ).items():
        status = str(row.get("status") or "")
        attempts = int(row.get("attempts") or 1)
        if status == "ok" or (status in ("error", "empty") and attempts >= max_attempts):
            done[row_key] = row
    return done


def _vision_model_candidates(client: Any) -> list[str]:
    try:
        return [str(item.id) for item in client.models_for("vision")]
    except Exception:
        return []


def _equation_stage_fingerprint(client: Any, *, crops_per_request: int) -> str:
    return artifact_fingerprint(
        "vision-equations",
        {
            "system_prompt": SYSTEM,
            "user_prompt": EQUATION_PROMPT,
            "models": _vision_model_candidates(client),
            "crops_per_request": int(crops_per_request),
            "crop": {"max_side": 1536, "padding": 4, "format": "png"},
            "verification": "verify-latex-v1",
        },
        version="vision-equations-v2",
    )


def _page_stage_fingerprint(client: Any) -> str:
    return artifact_fingerprint(
        "vision-pages",
        {
            "system_prompt": SYSTEM,
            "user_prompt": PAGE_PROMPT,
            "models": _vision_model_candidates(client),
            "crop": {"max_side": 1536, "quality": 82, "padding": 4, "format": "jpeg"},
        },
        version="vision-pages-v2",
    )


def _append_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def _pack(items: list[dict[str, Any]], size: int) -> list[list[dict[str, Any]]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def run_equations(
    pdf: str,
    *,
    book_id: str,
    client: ORFreeClient,
    page_numbers: list[int] | None = None,
    max_requests: int | None = None,
    crops_per_request: int = 4,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    progress: bool = False,
) -> dict[str, Any]:
    source_sha256 = verify_source_for_book(book_id, pdf)
    work = book_work_dir(book_id)
    eq_path = work / "equations.v1.jsonl"
    if not eq_path.exists():
        raise FileNotFoundError(f"Chưa có {eq_path}; chạy `kb formulas` trước.")
    equations = [json.loads(line) for line in eq_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    stale = [row for row in equations if row.get("source_sha256") != source_sha256]
    if stale:
        raise ValueError(
            f"{len(stale)} equation candidates are not bound to the current PDF; rerun `kb formulas` first."
        )
    if page_numbers:
        wanted = set(page_numbers)
        equations = [e for e in equations if int(e["page"]) in wanted]
    equations.sort(key=lambda e: (int(e["page"]), int(e.get("priority", 4)), e["bbox"][1]))

    stage_fingerprint = _equation_stage_fingerprint(client, crops_per_request=crops_per_request)
    for equation in equations:
        equation["input_fingerprint"] = vision_equation_input_fingerprint(
            equation,
            source_sha256=source_sha256,
            stage_fingerprint=stage_fingerprint,
        )

    out_path = work / "vision.v1.jsonl"
    history = _load_history(
        out_path,
        key="input_fingerprint",
        source_sha256=source_sha256,
        stage_fingerprint=stage_fingerprint,
    )
    done = _load_done(
        out_path,
        max_attempts=max_attempts,
        key="input_fingerprint",
        source_sha256=source_sha256,
        stage_fingerprint=stage_fingerprint,
    )
    todo = [e for e in equations if e["input_fingerprint"] not in done]
    crop_dir = work / "crops"
    requests = 0
    stopped: str | None = None
    results: list[dict[str, Any]] = []

    # Crop đã lỗi/empty ở lần trước được gửi RIÊNG từng cái: gửi lại đúng pack cũ thường lỗi
    # y hệt và kéo theo cả các crop tốt trong pack; tách ra thì chỉ crop hỏng bị loại.
    fresh = [e for e in todo if str(e["eq_id"]) not in history]
    retry = [e for e in todo if str(e["eq_id"]) in history]
    groups = _pack(fresh, crops_per_request) + _pack(retry, 1)

    for group in groups:
        if max_requests is not None and requests >= max_requests:
            break
        images: list[Path] = []
        hints = []
        for eq in group:
            name = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(eq["eq_id"])) + ".png"
            images.append(crop_pdf(pdf, int(eq["page"]), eq["bbox"], crop_dir / name, fmt="png"))
            hint = (eq.get("local_latex") or "").strip()
            hints.append(hint)
        prompt = EQUATION_PROMPT
        hint_lines = [f"{i+1}. local_hint={hints[i]!r}" for i in range(len(group)) if hints[i]]
        if hint_lines:
            prompt += "\nGợi ý text local (có thể sai, chỉ để tham khảo):\n" + "\n".join(hint_lines)
        try:
            data = client.vision_json(images, prompt, system=SYSTEM, stage="S6-equation", ttl=30 * 24 * 3600)
        except (QuotaExhausted, FatalProviderError) as exc:
            # Hết hạn mức/khóa sai: dừng ngay, KHÔNG ghi dòng lỗi, KHÔNG tính request.
            stopped = "quota" if isinstance(exc, QuotaExhausted) else "fatal"
            if progress:
                print(f"  dừng ({stopped}): {exc}")
            break
        except Exception as exc:  # noqa: BLE001 - lỗi theo pack: ghi error có attempts
            requests += 1
            rows = []
            for eq in group:
                prev = int((history.get(str(eq["input_fingerprint"])) or {}).get("attempts") or 0)
                rows.append(
                    {
                        "eq_id": eq["eq_id"],
                        "input_fingerprint": eq["input_fingerprint"],
                        "source_sha256": source_sha256,
                        "stage_fingerprint": stage_fingerprint,
                        "page": eq["page"],
                        "status": "error",
                        "attempts": prev + 1,
                        "error": f"{type(exc).__name__}: {exc}"[:300],
                        "generated_at": utc_iso(),
                    }
                )
                history[str(eq["input_fingerprint"])] = rows[-1]
            _append_jsonl(out_path, rows)
            results.extend(rows)
            if progress:
                print(f"  lỗi pack {images[0].name}: {exc}")
            continue
        requests += 1
        items = data.get("items") if isinstance(data, dict) else None
        by_index = {}
        if isinstance(items, list):
            for item in items:
                try:
                    by_index[int(item.get("index", 0))] = item
                except (TypeError, ValueError):
                    continue
        rows = []
        for i, eq in enumerate(group, start=1):
            item = by_index.get(i) or {}
            latex = str(item.get("latex") or "").strip()
            cloud_conf = _as_float(item.get("confidence"), 0.0)
            flags = [str(f) for f in (item.get("flags") or [])]
            if item.get("needs_review"):
                flags.append("vision_needs_review")
            verify_flags = verify_latex(str(eq.get("local_latex") or ""), latex)
            flags.extend(verify_flags)
            if not latex:
                flags.append("empty_latex")
            final_latex = latex
            source = "cloud"
            local_text = str(eq.get("local_latex") or "")
            if "digit_mismatch" in flags or "variable_mismatch" in flags or not latex:
                if _is_real_local(local_text):
                    final_latex = local_text
                    source = "local_fallback"
                elif latex:
                    # Không có text local đáng tin để thay: giữ LaTeX cloud nhưng đánh dấu chưa kiểm chứng,
                    # tuyệt đối không ghi chuỗi giữ chỗ vào kết quả.
                    flags.append("unverified")
                else:
                    final_latex = ""
            prev_attempts = int((history.get(str(eq["input_fingerprint"])) or {}).get("attempts") or 0)
            rows.append(
                {
                    "eq_id": eq["eq_id"],
                    "input_fingerprint": eq["input_fingerprint"],
                    "source_sha256": source_sha256,
                    "stage_fingerprint": stage_fingerprint,
                    "page": eq["page"],
                    "status": "ok" if latex else "empty",
                    "attempts": prev_attempts + 1,
                    "bbox": eq["bbox"],
                    "latex": final_latex,
                    "cloud_latex": latex,
                    "source": source,
                    "needs_review": bool(set(flags) & REVIEW_FLAGS) or not final_latex,
                    "confidence": round(min(1.0, max(0.0, cloud_conf)), 3),
                    "flags": sorted(set(flags)),
                    "generated_at": utc_iso(),
                }
            )
        _append_jsonl(out_path, rows)
        results.extend(rows)
        if progress:
            print(f"  {len(group)} công thức -> {sum(1 for r in rows if r['status']=='ok')} ok")

    summary = {
        "stage": "S6-equation",
        "book_id": book_id,
        "source_sha256": source_sha256,
        "stage_fingerprint": stage_fingerprint,
        "total_candidates": len(equations),
        "done_before": len(done),
        "todo_before": len(todo),
        "requests": requests,
        "done_after": len(
            _load_done(
                out_path,
                max_attempts=max_attempts,
                key="input_fingerprint",
                source_sha256=source_sha256,
                stage_fingerprint=stage_fingerprint,
            )
        ),
        "failed": sum(1 for r in results if r["status"] == "error"),
        "empty": sum(1 for r in results if r["status"] == "empty"),
        "fallback_local": sum(1 for r in results if r.get("source") == "local_fallback"),
        "stopped": stopped,
        "output": str(out_path),
    }
    write_json(work / "s6.summary.json", summary)
    return summary


def run_pages(
    pdf: str,
    *,
    book_id: str,
    client: ORFreeClient,
    page_numbers: list[int],
    max_requests: int | None = None,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    progress: bool = False,
) -> dict[str, Any]:
    source_sha256 = verify_source_for_book(book_id, pdf)
    stage_fingerprint = _page_stage_fingerprint(client)
    work = book_work_dir(book_id)
    out_path = work / "vision_pages.v1.jsonl"
    history = _load_history(
        out_path,
        key="page",
        source_sha256=source_sha256,
        stage_fingerprint=stage_fingerprint,
    )
    done = _load_done(
        out_path,
        max_attempts=max_attempts,
        key="page",
        source_sha256=source_sha256,
        stage_fingerprint=stage_fingerprint,
    )
    todo = [p for p in page_numbers if str(p) not in done]
    page_dir = work / "crops"
    requests = 0
    stopped: str | None = None
    results = []
    for pn in todo:
        if max_requests is not None and requests >= max_requests:
            break
        image = crop_pdf(pdf, pn, None, page_dir / f"page-{pn:04d}.jpg")
        try:
            data = client.vision_json([image], PAGE_PROMPT, system=SYSTEM, stage="S6-page", ttl=30 * 24 * 3600)
        except (QuotaExhausted, FatalProviderError) as exc:
            stopped = "quota" if isinstance(exc, QuotaExhausted) else "fatal"
            if progress:
                print(f"  dừng ({stopped}): {exc}")
            break
        except Exception as exc:  # noqa: BLE001
            requests += 1
            prev = int((history.get(str(pn)) or {}).get("attempts") or 0)
            row = {
                "page": pn,
                "source_sha256": source_sha256,
                "stage_fingerprint": stage_fingerprint,
                "status": "error",
                "attempts": prev + 1,
                "error": f"{type(exc).__name__}: {exc}"[:300],
                "generated_at": utc_iso(),
            }
            history[str(pn)] = row
            _append_jsonl(out_path, [row])
            results.append(row)
            continue
        requests += 1
        markdown = str(data.get("markdown") or "").strip() if isinstance(data, dict) else ""
        row = {
            "page": pn,
            "source_sha256": source_sha256,
            "stage_fingerprint": stage_fingerprint,
            "status": "ok" if markdown else "empty",
            "markdown": markdown,
            "confidence": round(_as_float((data or {}).get("confidence") if isinstance(data, dict) else 0, 0.0), 3),
            "flags": [str(f) for f in ((data or {}).get("flags") or [])] if isinstance(data, dict) else [],
            "generated_at": utc_iso(),
        }
        _append_jsonl(out_path, [row])
        results.append(row)
        if progress:
            print(f"  trang {pn}: {len(markdown)} ký tự")
    summary = {
        "stage": "S6-page",
        "book_id": book_id,
        "source_sha256": source_sha256,
        "stage_fingerprint": stage_fingerprint,
        "requested": len(page_numbers),
        "done_before": len(done),
        "requests": requests,
        "done_after": len(
            _load_done(
                out_path,
                max_attempts=max_attempts,
                key="page",
                source_sha256=source_sha256,
                stage_fingerprint=stage_fingerprint,
            )
        ),
        "stopped": stopped,
        "output": str(out_path),
    }
    write_json(work / "s6_pages.summary.json", summary)
    return summary


def describe_figure(
    client: ORFreeClient,
    image: str | Path,
    *,
    caption: str = "",
    prompt: str | None = None,
) -> dict[str, Any]:
    text = prompt or (
        "Mô tả hình khoa học bằng tiếng Việt ngắn gọn: loại hình, trục/đại lượng, "
        "xu hướng chính, ký hiệu. Không bịa số liệu không thấy. Trả JSON: "
        '{"description":"...","confidence":0.0,"flags":[]}'
    )
    if caption:
        text += f"\nCaption có sẵn: {caption}"
    data = client.vision_json([image], text, system=SYSTEM, stage="describe", ttl=30 * 24 * 3600)
    return data if isinstance(data, dict) else {"description": "", "confidence": 0.0, "flags": ["bad_response"]}


def write_page_blocks(book_id: str) -> dict[str, Any]:
    """Chuyển kết quả `vision --mode pages` thành block để C1 dùng chung.

    Ghi ``vision_blocks.jsonl``; ``ocr_blocks()`` sẽ đọc thêm file này nên
    `kb chunk`/`kb merge` nhận được cả OCR Tesseract lẫn vision.
    """
    work = book_work_dir(book_id)
    path = work / "vision_pages.v1.jsonl"
    if not path.exists():
        raise FileNotFoundError(f"Chưa có {path}; chạy `kb vision {book_id} --mode pages` trước.")
    source_sha256 = active_source_sha256(book_id)
    summary_path = work / "s6_pages.summary.json"
    if not source_sha256 or not summary_path.is_file():
        rows = []
        stage_fingerprint = ""
    else:
        stage_summary = read_json(summary_path)
        stage_fingerprint = str(stage_summary.get("stage_fingerprint") or "")
        if stage_summary.get("source_sha256") != source_sha256:
            stage_fingerprint = ""
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    seen: dict[int, dict[str, Any]] = {}
    for row in rows:
        if (
            row.get("source_sha256") == source_sha256
            and row.get("stage_fingerprint") == stage_fingerprint
            and row.get("status") == "ok"
            and str(row.get("markdown") or "").strip()
        ):
            seen[int(row["page"])] = row
    blocks = []
    for index, page in enumerate(sorted(seen)):
        row = seen[page]
        blocks.append(
            {
                "page": page,
                "block": 9500 + index,
                "kind": "text",
                "markdown": str(row["markdown"]).strip(),
                "confidence": float(row.get("confidence") or 0.0),
                "flags": ["vision_page"] + [str(f) for f in (row.get("flags") or [])],
                "source": "vision",
                "source_sha256": source_sha256,
                "stage_fingerprint": stage_fingerprint,
            }
        )
    out = work / "vision_blocks.jsonl"
    write_jsonl(out, blocks)
    summary = {
        "book_id": book_id,
        "source_sha256": source_sha256,
        "stage_fingerprint": stage_fingerprint,
        "pages": len(seen),
        "blocks": len(blocks),
        "output": str(out),
    }
    write_json(work / "vision_blocks.summary.json", summary)
    return summary


def _as_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default

