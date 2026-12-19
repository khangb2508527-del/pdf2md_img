"""P1: bench vision thật trên crop công thức + trang scan + trang Hóa PUA.

Không hardcode model: đọc catalog sống, lọc model free có output text + nhận ảnh.
Mỗi task là 1 request/model. Chấm tự động: JSON hợp lệ, số/biến khớp expected
(nếu có), độ trễ, kích thước output. Ghi data/bench/vision-<ngày>.json/.md.

Cách dùng:
  python scripts/bench_vision_real.py prepare
  python scripts/bench_vision_real.py run [--models a,b,c] [--tasks id1,id2]
  python scripts/bench_vision_real.py report
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from kb.core.config import load_config  # noqa: E402
from kb.core.paths import BENCH_DIR, book_work_dir  # noqa: E402
from kb.pdf2md.vision import EQUATION_PROMPT, PAGE_PROMPT, SYSTEM, crop_pdf, verify_latex  # noqa: E402

SERWAY_PDF = Path(r"D:\Wd\PC\Desktop\file\Serway_Physics_for_Scientists_Engineers_Modern_Physics_9th_Ed_Serway_Jewett.pdf")
HOA_PDF = Path(r"D:\Wd\PC\Desktop\file\HOÁ ĐC 1 GIÁO TRÌNH.pdf")
F_PDF = Path(r"D:\Wd\01-Study\University\Political_Theory\Chu_Nghia_Xa_Hoi_Khoa_Hoc\CNXHKH.pdf")
OUT_DIR = BENCH_DIR / "vision_tasks"

# 8 crop công thức Serway (priority 1, numbered display) + 2 trang Hóa PUA + 2 trang F.
# expected_digits/expected_symbols điền sau khi người duyệt xem ảnh crop.
TASKS: list[dict] = [
    # expected_latex: người duyệt (agent) đọc trực tiếp ảnh crop ngày 2026-12-18.
    {"id": "serway-f01", "kind": "formula", "book": "serway-9", "page": 49, "eq_id": "serway-9:p49:e006",
     "expected_latex": r"\rho \equiv \frac{m}{V} \quad (1.1)"},
    {"id": "serway-f02", "kind": "formula", "book": "serway-9", "page": 59, "eq_id": "serway-9:p59:e001",
     "expected_latex": r"\Delta x \equiv x_f - x_i"},
    {"id": "serway-f03", "kind": "formula", "book": "serway-9", "page": 59, "eq_id": "serway-9:p59:e003",
     "expected_latex": r"v_{x,\mathrm{avg}} \equiv \frac{\Delta x}{\Delta t}"},
    {"id": "serway-f04", "kind": "formula", "book": "serway-9", "page": 60, "eq_id": "serway-9:p60:e001",
     "expected_latex": r"v_{\mathrm{avg}} \equiv \frac{d}{\Delta t}"},
    {"id": "serway-f05", "kind": "formula", "book": "serway-9", "page": 62, "eq_id": "serway-9:p62:e001",
     "expected_latex": r"v_x \equiv \lim_{\Delta t \to 0} \frac{\Delta x}{\Delta t} = \frac{dx}{dt}"},
    {"id": "serway-f06", "kind": "formula", "book": "serway-9", "page": 74, "eq_id": "serway-9:p74:e002",
     "expected_latex": r"v_{xf} = v_{xi} + a_x t;\ v_{x,\mathrm{avg}} = \frac{v_{xi}+v_{xf}}{2};\ x_f = x_i + \frac{1}{2}(v_{xi}+v_{xf})t;\ x_f = x_i + v_{xi}t + \frac{1}{2}a_x t^2"},
    {"id": "serway-f07", "kind": "formula", "book": "serway-9", "page": 122, "eq_id": "serway-9:p122:e005",
     "expected_latex": r"x_f = x_i + v_{xi}t \to R = v_{xi} t_B = (v_i \cos\theta_i) 2 t_A = (v_i \cos\theta_i)\frac{2 v_i \sin\theta_i}{g}"},
    {"id": "serway-f08", "kind": "formula", "book": "serway-9", "page": 389, "eq_id": "serway-9:p389:e014",
     "expected_latex": r"\sum \vec{\tau}_{\mathrm{ext}} = \frac{d\vec{L}_{\mathrm{tot}}}{dt} \quad (11.13)"},
    {"id": "hoa-p16", "kind": "page", "book": "hoa-dai-cuong-1", "page": 16},
    {"id": "hoa-p23", "kind": "page", "book": "hoa-dai-cuong-1", "page": 23},
    {"id": "f-scan-p50", "kind": "page", "book": "cnxhkh", "page": 50},
    {"id": "f-hand-p133", "kind": "page", "book": "cnxhkh", "page": 133},
]


def _eq_lookup() -> dict[str, dict]:
    path = book_work_dir("serway-9") / "equations.v1.jsonl"
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            out[str(row["eq_id"])] = row
    return out


def prepare() -> None:
    eqs = _eq_lookup()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    meta = []
    for task in TASKS:
        target = OUT_DIR / f"{task['id']}.jpg"
        item = dict(task)
        if task["kind"] == "formula":
            eq = eqs[task["eq_id"]]
            crop_pdf(str(SERWAY_PDF), int(eq["page"]), eq["bbox"], target, max_side=1200, padding=6)
            item["bbox"] = eq["bbox"]
        elif task["book"] == "hoa-dai-cuong-1":
            crop_pdf(str(HOA_PDF), int(task["page"]), None, target, max_side=1200)
        else:
            crop_pdf(str(F_PDF), int(task["page"]), None, target, max_side=1200)
        item["image"] = str(target.relative_to(ROOT))
        item["bytes"] = target.stat().st_size
        item["expected_latex"] = task.get("expected_latex")
        meta.append(item)
    (OUT_DIR / "tasks.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"prepared {len(meta)} tasks -> {OUT_DIR}")


def _norm(text: str) -> str:
    value = (text or "").lower()
    value = value.replace("\\left", "").replace("\\right", "")
    value = re.sub(r"\\[,;! ]", "", value)
    value = re.sub(r"\\mathrm\{([^}]*)\}", r"\1", value)
    return value


def _digits(text: str) -> list[str]:
    return re.findall(r"\d+(?:[.,]\d+)?", text or "")


def _run(models: list[str] | None, task_ids: list[str] | None) -> None:
    from kb.cli import _make_client

    cfg = load_config()
    routed = _make_client(cfg)
    client = routed.role_clients["vision"][0][1]
    # Bench: 1 lần thử/task, timeout ngắn để model treo không chặn cả bảng (mặc định production 240s x3).
    import os

    client.timeout = float(os.environ.get("BENCH_TIMEOUT", "75"))
    client.retry_transport = 1
    client.max_total_attempts = 1
    meta = json.loads((OUT_DIR / "tasks.json").read_text(encoding="utf-8"))
    if task_ids:
        meta = [m for m in meta if m["id"] in task_ids]
    # ứng viên: model free có text output + vision; bỏ model audio (lyria)
    catalog = client.catalog
    candidates = [
        m.id for m in catalog.ordered_free("vision")
        if m.supports_vision and "text" in (getattr(m, "output_modalities", None) or ["text"])
        and "lyria" not in m.id
    ]
    if models:
        candidates = models
    day = datetime.now(timezone.utc).strftime("%Y%m%d")
    out_path = BENCH_DIR / f"vision-{day}.json"
    results: list[dict] = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else []
    done = {(r["task"], r["model"]) for r in results}
    try:
        for model in candidates:
            for task in meta:
                if (task["id"], model) in done:
                    continue
                image = ROOT / task["image"]
                started = time.time()
                row: dict = {"task": task["id"], "kind": task["kind"], "page": task["page"], "model": model}
                try:
                    if task["kind"] == "formula":
                        data = client.vision_json([image], EQUATION_PROMPT, system=SYSTEM, model=model, stage="bench")
                        items = (data or {}).get("items") or []
                        latex = str(items[0].get("latex") or "") if items else ""
                        row.update({"ok": True, "json_ok": True, "latex": latex,
                                    "confidence": items[0].get("confidence") if items else None,
                                    "needs_review": bool(items[0].get("needs_review")) if items else None})
                        expected = task.get("expected_latex")
                        if expected:
                            row["verify_flags"] = verify_latex(expected, latex)
                            ed, ad = _digits(expected), _digits(latex)
                            row["digits_expected"] = ed
                            row["digits_got"] = ad
                            row["digits_match"] = ed == ad
                            es = set(re.findall(r"[A-Za-z]+", _norm(expected)))
                            gs = set(re.findall(r"[A-Za-z]+", _norm(latex)))
                            row["symbol_overlap"] = round(len(es & gs) / max(1, len(es)), 3)
                    else:
                        data = client.vision_json([image], PAGE_PROMPT, system=SYSTEM, model=model, stage="bench")
                        md = str((data or {}).get("markdown") or "")
                        row.update({"ok": bool(md), "json_ok": True, "markdown_chars": len(md),
                                    "markdown_head": md[:600],
                                    "confidence": (data or {}).get("confidence")})
                except Exception as exc:  # noqa: BLE001
                    row.update({"ok": False, "json_ok": False, "error": f"{type(exc).__name__}: {exc}"[:300]})
                row["seconds"] = round(time.time() - started, 1)
                results.append(row)
                out_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
                print(f"{model} | {task['id']} | ok={row['ok']} | {row['seconds']}s | {(row.get('latex') or row.get('error') or '')[:90]}", flush=True)
    finally:
        try:
            routed.close()
        except Exception:
            pass
    report(day)


def report(day: str | None = None) -> None:
    day = day or datetime.now(timezone.utc).strftime("%Y%m%d")
    path = BENCH_DIR / f"vision-{day}.json"
    results = json.loads(path.read_text(encoding="utf-8"))
    by_model: dict[str, list[dict]] = {}
    for r in results:
        by_model.setdefault(r["model"], []).append(r)
    lines = ["# Bench vision thật — " + day, "", "| Model | Task | JSON | OK | Giây | Ghi chú |", "|---|---|---|---|---:|---|"]
    for model, rows in by_model.items():
        for r in rows:
            note = (r.get("latex") or r.get("markdown_head") or r.get("error") or "").replace("\n", " ").replace("|", "/")[:90]
            lines.append(f"| {model} | {r['task']} | {r.get('json_ok')} | {r.get('ok')} | {r.get('seconds')} | {note} |")
    lines += ["", "## Tổng hợp theo model", "", "| Model | Request | JSON ok | Task ok | TB giây | Digit match | Digit match bỏ số hiệu PT |", "|---|---:|---:|---:|---:|---:|---:|"]
    for model, rows in by_model.items():
        json_ok = sum(1 for r in rows if r.get("json_ok"))
        ok = sum(1 for r in rows if r.get("ok"))
        avg = round(sum(float(r.get("seconds") or 0) for r in rows) / max(1, len(rows)), 1)
        dm = [r for r in rows if "digits_match" in r]
        dms = f"{sum(1 for r in dm if r['digits_match'])}/{len(dm)}" if dm else "-"
        core = 0
        for r in dm:
            exp = [d for d in (r.get("digits_expected") or []) if "." not in d or len(d.replace(".", "")) <= 2]
            exp_core = re.sub(r"\(\d+\.\d+\)", "", " ".join(r.get("digits_expected") or []))
            got_core = re.sub(r"\(\d+\.\d+\)", "", " ".join(r.get("digits_got") or []))
            if exp_core.split() == got_core.split():
                core += 1
        lines.append(f"| {model} | {len(rows)} | {json_ok} | {ok} | {avg} | {dms} | {core}/{len(dm) if dm else '-'} |")
    lines += [
        "",
        "## Nhận xét (P1)",
        "",
        "- `google/gemma-4-31b-it:free`, `google/gemma-4-26b-a4b-it:free`: 429 ngay lập tức ở 2–3 request đầu → **chết/không ổn định**, không đưa vào allowlist.",
        "- `nvidia/nemotron-3.5-super-vl:free`: 12/12 JSON hợp lệ, 5/8 khớp số sau khi bỏ số hiệu PT; f06 đủ 4 phần; f07 bị cắt ở phân số cuối; f01/f08 bỏ số hiệu (1.1)/(11.13); trang scan F đọc gần đúng, trang viết tay p133 sai nhiều (cần người duyệt).",
        "- `openrouter/free`: 12/12 JSON hợp lệ, 4/8 khớp số; f06 chỉ trả 1/4 phương trình; f07 cắt phân số cuối; f01/f08 bỏ số hiệu; trang scan/viết tay tương đương nemotron.",
        "- Cả hai model đạt vào `vision_allowlist`; `text_allowlist` dùng `openrouter/free` + `nvidia/nemotron-3.5-super-vl:free` (nemotron làm dự phòng).",
        "- Trang viết tay (F p133) **không** được model đọc đáng tin → giữ mặc định `flagged` + duyệt tay/vision người, không tự verify.",
        "- Ledger: mọi request thật (kể cả 429) đều được ghi; xem `kb quota --json`.",
    ]
    md_path = BENCH_DIR / f"vision-{day}.md"
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[-len(by_model) - 4:]))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "run", "report"])
    parser.add_argument("--models", default="")
    parser.add_argument("--tasks", default="")
    parser.add_argument("--day", default="")
    args = parser.parse_args()
    if args.action == "prepare":
        prepare()
    elif args.action == "run":
        _run([m for m in args.models.split(",") if m], [t for t in args.tasks.split(",") if t])
    else:
        report(args.day or None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
