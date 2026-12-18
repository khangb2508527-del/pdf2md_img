"""OCR trang scan bằng Tesseract CLI, 0 request cloud.

Tesseract là tùy chọn: nếu chưa cài, pipeline vẫn chạy và báo rõ trong
``kb doctor``. Kết quả OCR được ghi có resume, kèm confidence từng trang và
cờ ``ocr`` để QA không che mất phần chưa chắc chắn.
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Iterable

import pymupdf

from ..core.errors import ProbeError
from ..core.paths import ROOT, book_work_dir
from ..core.schema import read_json, read_jsonl, sha256_file, utc_iso, write_json, write_jsonl
from ..core.provenance import active_source_sha256, artifact_fingerprint, verify_source_for_book

DEFAULT_LANGS = "vie+eng"
DEFAULT_PSM = 6


def tesseract_exe() -> str | None:
    env = os.environ.get("KB_TESSERACT")
    if env and Path(env).exists():
        return env
    found = shutil.which("tesseract")
    if found:
        return found
    for candidate in (
        ROOT / "tools" / "tesseract" / "tesseract.exe",
        ROOT / "tesseract" / "tesseract.exe",
        Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
    ):
        if candidate.exists():
            return str(candidate)
    return None


def available() -> bool:
    return tesseract_exe() is not None


def _env() -> dict[str, str]:
    env = dict(os.environ)
    tessdata = ROOT / "tessdata"
    if tessdata.exists() and any(tessdata.glob("*.traineddata")):
        # Luôn ưu tiên dữ liệu trong package (vie/eng/osd/configs) để chạy được
        # trên máy khác mà không phụ thuộc biến môi trường của hệ thống.
        env["TESSDATA_PREFIX"] = str(tessdata)
    return env


def languages(exe: str | None = None) -> list[str]:
    exe = exe or tesseract_exe()
    if not exe:
        return []
    try:
        proc = subprocess.run(
            [exe, "--list-langs"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=_env(),
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    return [line.strip() for line in proc.stdout.splitlines()[1:] if line.strip()]


def resolve_langs(requested: str = DEFAULT_LANGS, exe: str | None = None) -> str:
    """Chỉ dùng ngôn ngữ đã cài; thiếu thì bỏ và ghi cảnh báo qua summary."""
    have = set(languages(exe))
    parts = [p for p in re.split(r"[+,]", requested or "") if p]
    keep = [p for p in parts if p in have]
    if not keep and "eng" in have:
        keep = ["eng"]
    if not keep:
        raise ProbeError(
            "Tesseract chưa có ngôn ngữ nào dùng được. Cài vie/eng hoặc đặt "
            "TESSDATA_PREFIX trỏ tới thư mục tessdata có .traineddata."
        )
    return "+".join(keep)


def render_page(pdf: str | Path, page_number: int, target: str | Path, *, dpi: int = 300) -> Path:
    doc = pymupdf.open(str(pdf))
    try:
        page = doc[page_number - 1]
        pix = page.get_pixmap(dpi=dpi, alpha=False)
        target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        pix.save(str(target))
    finally:
        doc.close()
    return target


def _parse_tsv(tsv: str) -> tuple[str, float, list[dict[str, Any]]]:
    reader = csv.DictReader(io.StringIO(tsv), delimiter="\t")
    lines: dict[tuple[str, str, str], list[str]] = {}
    confs: list[float] = []
    words: list[dict[str, Any]] = []
    for row in reader:
        text = str(row.get("text") or "").strip()
        if not text:
            continue
        try:
            conf = float(row.get("conf") or -1)
        except ValueError:
            conf = -1
        key = (row.get("block_num") or "0", row.get("par_num") or "0", row.get("line_num") or "0")
        lines.setdefault(key, []).append(text)
        if conf >= 0:
            confs.append(conf)
        words.append({"text": text, "conf": conf})
    ordered = [
        " ".join(lines[key])
        for key in sorted(lines, key=lambda k: tuple(int(x) if str(x).isdigit() else 0 for x in k))
    ]
    text = "\n".join(ordered).strip()
    mean_conf = round(sum(confs) / len(confs) / 100.0, 3) if confs else 0.0
    return text, mean_conf, words


def ocr_image(image: str | Path, *, langs: str = DEFAULT_LANGS, psm: int = DEFAULT_PSM, exe: str | None = None) -> dict[str, Any]:
    exe = exe or tesseract_exe()
    if not exe:
        raise ProbeError("Không thấy tesseract. Cài Tesseract hoặc đặt KB_TESSERACT.")
    try:
        proc = subprocess.run(
            [exe, str(image), "stdout", "-l", langs, "--psm", str(psm), "tsv"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=_env(),
            timeout=180,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ProbeError(f"Tesseract lỗi: {exc}") from exc
    if proc.returncode != 0:
        raise ProbeError(f"Tesseract trả mã {proc.returncode}: {proc.stderr[:300]}")
    text, confidence, words = _parse_tsv(proc.stdout)
    return {"text": text, "confidence": confidence, "words": len(words), "langs": langs}


def _page_rows(
    path: Path, *, source_sha256: str, stage_fingerprint: str
) -> dict[int, dict[str, Any]]:
    if not path.exists():
        return {}
    valid: dict[int, dict[str, Any]] = {}
    for row in read_jsonl(path):
        if (
            row.get("page")
            and row.get("source_sha256") == source_sha256
            and row.get("stage_fingerprint") == stage_fingerprint
            and row.get("status") in ("ok", "empty")
        ):
            valid[int(row["page"])] = row
    return valid


def _tesseract_identity(exe: str, langs: str) -> dict[str, Any]:
    try:
        proc = subprocess.run(
            [exe, "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=_env(),
            timeout=15,
        )
        version = (proc.stdout or proc.stderr).splitlines()[0].strip()
    except (OSError, subprocess.SubprocessError, IndexError):
        version = "unknown"

    env = _env()
    roots = []
    if env.get("TESSDATA_PREFIX"):
        roots.append(Path(env["TESSDATA_PREFIX"]))
    roots.extend([ROOT / "tessdata", Path(exe).resolve().parent / "tessdata"])
    traineddata: dict[str, str] = {}
    for lang in sorted(set(langs.split("+"))):
        for root in roots:
            candidate = root / f"{lang}.traineddata"
            if candidate.is_file():
                traineddata[lang] = sha256_file(candidate)
                break
    return {"version": version, "traineddata_sha256": traineddata}


def run_ocr(
    pdf: str | Path,
    *,
    book_id: str,
    pages: Iterable[int] | None = None,
    langs: str = DEFAULT_LANGS,
    dpi: int = 300,
    psm: int = DEFAULT_PSM,
    max_pages: int | None = None,
    progress: bool = False,
) -> dict[str, Any]:
    source_sha256 = verify_source_for_book(book_id, pdf)
    work = book_work_dir(book_id)
    if pages is None:
        pages_file = work / "pages.jsonl"
        if not pages_file.exists():
            raise ProbeError(f"Chưa có pages.jsonl cho {book_id}; chạy `kb pages` trước.")
        rows = read_jsonl(pages_file)
        pages = [int(r["page"]) for r in rows if r.get("class") in ("IMAGE_ONLY", "SCAN")]
    wanted = sorted({int(p) for p in pages})
    if max_pages:
        wanted = wanted[:max_pages]
    if not wanted:
        summary = {"stage": "ocr", "book_id": book_id, "pages": 0, "requests": 0, "output": None}
        write_json(work / "ocr.summary.json", summary)
        return summary

    exe = tesseract_exe()
    if not exe:
        raise ProbeError(
            "Chưa cài Tesseract nên không OCR được. Cài Tesseract-OCR (vie/eng), "
            "thêm vào PATH hoặc đặt KB_TESSERACT. Sau đó chạy lại `kb ocr <book>`."
        )
    used_langs = resolve_langs(langs, exe)
    engine = _tesseract_identity(exe, used_langs)
    stage_fingerprint = artifact_fingerprint(
        "ocr",
        {
            "langs": used_langs,
            "dpi": int(dpi),
            "psm": int(psm),
            "tesseract": engine,
        },
        version="ocr-v2",
    )
    out_path = work / "ocr.v1.jsonl"
    done = _page_rows(
        out_path, source_sha256=source_sha256, stage_fingerprint=stage_fingerprint
    )
    todo = [p for p in wanted if p not in done]
    page_dir = work / "ocr_pages"
    results: list[dict[str, Any]] = []
    for pn in todo:
        image = render_page(pdf, pn, page_dir / f"page-{pn:04d}.png", dpi=dpi)
        try:
            result = ocr_image(image, langs=used_langs, psm=psm, exe=exe)
        except ProbeError as exc:
            row = {
                "page": pn,
                "status": "error",
                "source_sha256": source_sha256,
                "stage_fingerprint": stage_fingerprint,
                "error": str(exc)[:300],
                "generated_at": utc_iso(),
            }
            results.append(row)
            if progress:
                print(f"  trang {pn}: lỗi {exc}")
            continue
        row = {
            "page": pn,
            "source_sha256": source_sha256,
            "stage_fingerprint": stage_fingerprint,
            "status": "ok" if result["text"] else "empty",
            "markdown": result["text"],
            "confidence": result["confidence"],
            "words": result["words"],
            "langs": used_langs,
            "engine": "tesseract",
            "flags": ["ocr"] + (["ocr_low_confidence"] if result["confidence"] < 0.7 else []),
            "generated_at": utc_iso(),
        }
        results.append(row)
        if progress:
            print(f"  trang {pn}: {len(result['text'])} ký tự, conf={result['confidence']}")
    merged = dict(done)
    for row in results:
        if row.get("status") in ("ok", "empty"):
            merged[int(row["page"])] = row
    write_jsonl(out_path, [merged[p] for p in sorted(merged)])

    blocks: list[dict[str, Any]] = []
    for index, pn in enumerate(sorted(merged)):
        row = merged[pn]
        text = str(row.get("markdown") or "").strip()
        if not text:
            continue
        conf = float(row.get("confidence") or 0.0)
        blocks.append(
            {
                "page": pn,
                "block": 9000 + index,
                "kind": "text",
                "markdown": text,
                "confidence": conf,
                "flags": list(row.get("flags") or ["ocr"]),
                "source": "ocr",
                "source_sha256": source_sha256,
                "stage_fingerprint": stage_fingerprint,
            }
        )
    write_jsonl(work / "ocr_blocks.jsonl", blocks)
    summary = {
        "stage": "ocr",
        "book_id": book_id,
        "source_sha256": source_sha256,
        "stage_fingerprint": stage_fingerprint,
        "engine_identity": engine,
        "pages": len(wanted),
        "done_before": len(done),
        "todo_before": len(todo),
        "done_after": len(merged),
        "failed": sum(1 for r in results if r.get("status") == "error"),
        "empty": sum(1 for r in results if r.get("status") == "empty"),
        "blocks": len(blocks),
        "langs": used_langs,
        "engine": "tesseract",
        "requests": 0,
        "output": str(out_path),
        "blocks_output": str(work / "ocr_blocks.jsonl"),
        "generated_at": utc_iso(),
    }
    write_json(work / "ocr.summary.json", summary)
    return summary


def ocr_blocks(
    book_id: str,
    *,
    source_sha256: str | None = None,
    include_ocr: bool = True,
    ocr_pages: Iterable[int] | None = None,
) -> list[dict[str, Any]]:
    """Load only OCR/Vision blocks bound to the current book source.

    Legacy sidecars without source hashes or stage fingerprints are ignored.
    When OCR is disabled for the current run, historical OCR blocks are not
    silently reintroduced; page-Vision blocks remain separately source-checked.
    """
    work = book_work_dir(book_id)
    active_sha = active_source_sha256(book_id)
    # Never trust a caller-supplied hash without checking it against the
    # current profile and re-hashing the profile's source file.
    if not active_sha or (source_sha256 is not None and source_sha256 != active_sha):
        return []
    current_sha = active_sha

    rows: list[dict[str, Any]] = []
    sources = []
    if include_ocr:
        sources.append(("ocr_blocks.jsonl", "ocr.summary.json", None if ocr_pages is None else {int(p) for p in ocr_pages}))
    sources.append(("vision_blocks.jsonl", "vision_blocks.summary.json", None))

    for rows_name, summary_name, allowed_pages in sources:
        path = work / rows_name
        summary_path = work / summary_name
        if not path.is_file() or not summary_path.is_file():
            continue
        summary = read_json(summary_path)
        fingerprint = str(summary.get("stage_fingerprint") or "")
        if summary.get("source_sha256") != current_sha or not fingerprint:
            continue
        for row in read_jsonl(path):
            if row.get("source_sha256") != current_sha:
                continue
            if row.get("stage_fingerprint") != fingerprint:
                continue
            if allowed_pages is not None and int(row.get("page") or 0) not in allowed_pages:
                continue
            rows.append(row)
    return rows
