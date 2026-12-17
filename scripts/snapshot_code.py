"""Tạo snapshot zip của code + tài liệu, loại secret và dữ liệu sinh rất lớn.

Chỉ đóng gói những gì cần để đọc/khôi phục mã nguồn và cấu hình:
src, tests, scripts, configs, schemas, tài liệu, mẫu nhỏ, metadata kho.
Không đóng API.txt, library/ đầy đủ, data/work, tools/tesseract, tessdata.
"""
from __future__ import annotations

import hashlib
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNAP_DIR = ROOT / "snapshots"

INCLUDE_DIRS = ["src", "tests", "configs", "schemas", "scripts"]
INCLUDE_FILES = [
    "README.md",
    "plan.md",
    "PLAN_pdf2md_md2chunk_v2.md",
    "pyproject.toml",
    "kb.cmd",
    ".env.example",
    ".gitignore",
]
INCLUDE_EXTRA = [
    "library/CLAUDE.md",
    "library/catalog.json",
    "tools/tesseract/README.txt",
    "data/samples",
    "data/batch_demo",
]
EXCLUDE_NAMES = {"API.txt", ".env", ".openrouter_key"}
EXCLUDE_DIRS = {"__pycache__", ".pytest_cache", ".git", ".venv", "venv"}
EXCLUDE_SUFFIXES = {".pyc", ".pyo"}


def _iter_extra(rel: str):
    path = ROOT / rel
    if path.is_file():
        yield path
    elif path.is_dir():
        yield from (p for p in sorted(path.rglob("*")) if p.is_file())


def iter_files():
    seen: set[Path] = set()
    for rel in INCLUDE_DIRS:
        base = ROOT / rel
        for path in sorted(base.rglob("*")):
            if path.is_file():
                seen.add(path)
    for rel in INCLUDE_FILES:
        path = ROOT / rel
        if path.is_file():
            seen.add(path)
    for rel in INCLUDE_EXTRA:
        for path in _iter_extra(rel):
            seen.add(path)
    for path in sorted(seen):
        if path.name in EXCLUDE_NAMES or path.suffix.lower() in EXCLUDE_SUFFIXES:
            continue
        if any(part in EXCLUDE_DIRS for part in path.relative_to(ROOT).parts):
            continue
        yield path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    SNAP_DIR.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M")
    zip_path = SNAP_DIR / f"kb_code_snapshot_{stamp}.zip"
    files = list(iter_files())
    total_bytes = sum(p.stat().st_size for p in files)

    manifest_lines = []
    for path in files:
        rel = path.relative_to(ROOT).as_posix()
        manifest_lines.append(f"{sha256_file(path)}  {path.stat().st_size:>10}  {rel}")

    snapshot_md = f"""# Snapshot code — pdf2md_kb_package

- Tạo lúc: {datetime.now(timezone.utc).isoformat(timespec="seconds")}
- Tệp: `{zip_path.name}`
- Số tệp: {len(files)} | dung lượng gốc: {total_bytes / 1024 / 1024:.2f} MB
- Mục đích: lưu mã nguồn, test, config, schema, tài liệu và mẫu nhỏ để đọc/khôi phục.

## Có trong snapshot

- `src/`, `tests/`, `scripts/`, `configs/`, `schemas/`
- `README.md`, `plan.md`, `PLAN_pdf2md_md2chunk_v2.md`, `pyproject.toml`, `kb.cmd`, `.env.example`, `.gitignore`
- `library/CLAUDE.md`, `library/catalog.json` (metadata kho, không có sách/hình)
- `data/samples/`, `data/batch_demo/` (mẫu nhỏ để thử import/batch)
- `tools/tesseract/README.txt` (chỉ ghi chú, không kèm binary)
- `MANIFEST.sha256` (sha256 + kích thước từng tệp)

## Không có trong snapshot (chủ động loại)

- `API.txt`, `.env`, `.openrouter_key`: chứa bí mật.
- `library/` đầy đủ (sách Markdown, 779 hình, index SQLite): dữ liệu sinh ~152 MB.
- `data/work/`, `data/batch/`, `data/bench/`, `data/cache/`, `data/ledger/`: dữ liệu tạm/sinh.
- `tools/tesseract/` (binary ~174 MB) và `tessdata/*.traineddata` (~15 MB): binary tải lại được.
- `.pytest_cache/`, `__pycache__/`, `*.pyc`.

## Trạng thái tại thời điểm snapshot

- `pytest`: 100 passed; `compileall`: sạch; `kb doctor`: 16/16 OK (gồm Tesseract eng,osd,vie).
- Kho thật: 4 sách, 2.435 chunk, 779 hình, 4 index FTS5; 0 errata, 0 trang mất.
- Đánh giá nghiệm thu: **~77%** theo trọng số plan (code/feature ~92%); xem `plan.md` mục `2026-12-14c`.
- Serway: 3/46 chương verified, 43 flagged (166 chunk glyph), 656/656 hình.
- Recall tự giám sát: 90–100%; cấu trúc công thức 0–90% (thấp do glyph PUA).

## Khôi phục

```powershell
Expand-Archive kb_code_snapshot_*.zip -DestinationPath pdf2md_kb_package
cd pdf2md_kb_package
python -m pip install -e .
python -m pytest -q
```

OCR cần chép lại `tools/tesseract/` + `tessdata/` từ package gốc hoặc cài Tesseract rồi đặt `KB_TESSERACT`.
Cloud cần đặt `OPENROUTER_API_KEY`; không dùng key cũ trong `API.txt`.
"""

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path in files:
            zf.write(path, path.relative_to(ROOT).as_posix())
        zf.writestr("SNAPSHOT.md", snapshot_md)
        zf.writestr("MANIFEST.sha256", "\n".join(manifest_lines) + "\n")

    digest = sha256_file(zip_path)
    sidecar = zip_path.with_suffix(zip_path.suffix + ".sha256")
    sidecar.write_text(f"{digest}  {zip_path.name}\n", encoding="utf-8")
    print(f"snapshot: {zip_path}")
    print(f"files: {len(files)} | source: {total_bytes/1024/1024:.2f} MB | zip: {zip_path.stat().st_size/1024/1024:.2f} MB")
    print(f"sha256: {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
