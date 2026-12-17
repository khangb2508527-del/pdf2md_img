#!/usr/bin/env python3
"""Sinh ``source_review.html``: bản đọc sâu mã nguồn, tự chứa, 0 request mạng.

Chỉ đọc mã/cấu hình trong cây dự án (``src``, ``tests``, ``tools``, ``scripts``,
``schemas``, ``configs``). Không mở ``API.txt``, ``.env`` hay
``data/.openrouter_key``. Toàn bộ nội dung được nhúng vào HTML dưới dạng JSON;
mọi ``<`` trong dữ liệu đổi thành ``\\u003c`` để không thể phá thẻ ``script``.

Chạy::

    python tools/source_review.py
    python tools/source_review.py --out source_review.html
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import io
import json
import re
import tokenize
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = Path(__file__).resolve().parent
TEMPLATE = TOOLS / "source_review_template.html"
OUT_HTML = ROOT / "source_review.html"
OUT_DATA = ROOT / "data" / "bench" / "source_review_data.json"

SECRET_NAMES = {"api.txt", ".env", ".openrouter_key"}
EXCLUDE_DIRS = {
    "__pycache__", ".pytest_cache", ".git", ".venv", "venv",
    "node_modules", "tesseract", "tessdata",
}
INCLUDE_DIRS = ("src", "tests", "tools", "scripts", "schemas", "configs")
INCLUDE_FILES = ("pyproject.toml", "kb.cmd", ".gitignore")
TEXT_SUFFIXES = {
    ".py", ".json", ".yaml", ".yml", ".toml", ".md", ".txt", ".cmd", ".cfg", ".ini",
}
MAX_BYTES = 2 * 1024 * 1024

GROUP_ORDER = [
    "kb/commands", "kb/core", "kb/providers", "kb/pdf2md", "kb/md2chunk",
    "kb/ingest", "kb/importers", "kb", "tests", "tools", "scripts",
    "schemas", "configs", "root",
]
GROUP_LABEL = {
    "kb/commands": "kb/commands — lớp CLI",
    "kb/core": "kb/core — hạ tầng",
    "kb/providers": "kb/providers — provider/model",
    "kb/pdf2md": "kb/pdf2md — S0–S8",
    "kb/md2chunk": "kb/md2chunk — C1/C4",
    "kb/ingest": "kb/ingest — nhập & batch",
    "kb/importers": "kb/importers — chuyển định dạng",
    "kb": "kb — điểm vào & cấu hình",
    "tests": "tests — kiểm thử",
    "tools": "tools — script đo/kiểm",
    "scripts": "scripts — tiện ích",
    "schemas": "schemas — JSON Schema",
    "configs": "configs — cấu hình",
    "root": "root — pyproject/cmd/gitignore",
}
GROUP_ROLE = {
    "kb/commands": "Parser argparse + từng nhóm lệnh; nơi nối CLI với pipeline.",
    "kb/core": "Config, ledger/quota, cache, store, đường dẫn — không phụ thuộc CLI.",
    "kb/providers": "Client HTTP, router model free, lỗi provider; tách khỏi tầng đọc PDF.",
    "kb/pdf2md": "Đọc PDF → profile → pages → text/math → figures → merge → release.",
    "kb/md2chunk": "Chia chunk.v2 và dựng SQLite FTS5/BM25.",
    "kb/ingest": "Nhập PDF, batch, job store; biên giới với hệ thống ngoài.",
    "kb/importers": "Chuyển DOCX/HTML/Markdown sang khối văn bản.",
    "kb": "CLI entry, build_parser, helper dùng chung.",
    "tests": "Test đơn vị/hồi quy; ưu tiên fixture tổng hợp.",
    "tools": "Script đo, migration, dashboard, web UI.",
    "scripts": "Tiện ích một lần: chọn golden, snapshot, triage.",
    "schemas": "Hợp đồng dữ liệu JSON cho artifact.",
    "configs": "Cấu hình sách/pipeline/provider/fontmap.",
    "root": "Metadata dự án.",
}

# (id, nhãn, mức, regex, ghi chú, phạm vi quét)
# "code" = bỏ chuỗi/comment trước khi quét; "literal" = chuỗi + comment;
# "comment" = chỉ comment; "" = kiểm tra bằng AST.
RISK_RULES = [
    ("bare_except", "except trần", "high", r"^\s*except\s*:", "Bắt cả KeyboardInterrupt/SystemExit; nên bắt lỗi cụ thể.", "code"),
    ("except_exception", "except Exception", "medium", r"except\s+Exception", "Kiểm tra có log/raise lại hay nuốt lỗi.", "code"),
    ("eval_exec", "eval/exec", "high", r"\b(?:eval|exec)\s*\(", "Thực thi chuỗi; chỉ dùng với dữ liệu tin cậy.", "code"),
    ("shell_true", "shell=True", "high", r"shell\s*=\s*True", "Nguy cơ injection nếu chuỗi có dữ liệu ngoài.", "code"),
    ("os_system", "os.system", "high", r"\bos\.system\s*\(", "Dùng subprocess với danh sách tham số.", "code"),
    ("pickle", "pickle.load", "medium", r"pickle\.(?:load|loads)\s*\(", "Không mở pickle từ nguồn không tin cậy.", "code"),
    ("verify_false", "verify=False", "high", r"verify\s*=\s*False", "Tắt kiểm tra TLS.", "code"),
    ("subprocess", "subprocess", "info", r"\bsubprocess\b", "Kiểm tra danh sách tham số, timeout và returncode.", "code"),
    ("network", "URL/HTTP", "info", r"https?://", "Chuỗi URL trong mã; xác nhận tầng local không gọi mạng.", "literal"),
    ("input", "input()", "low", r"\binput\s*\(", "Chặn tự động hoá nếu chạy không tương tác.", "code"),
    ("todo", "TODO/FIXME", "low", r"\b(?:TODO|FIXME|XXX|HACK)\b", "Việc còn treo trong mã.", "comment"),
    ("noqa", "# noqa", "info", r"#\s*noqa", "Đã bỏ qua cảnh báo lint; đọc lý do đi kèm.", "comment"),
    ("mutable_default", "Tham số mặc định mutable", "medium", "", "Dùng None rồi khởi tạo bên trong hàm.", ""),
]
SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2, "info": 3}


def rel_posix(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def group_of(rel: str) -> str:
    parts = rel.split("/")
    if parts[0] == "src" and len(parts) >= 3 and parts[1] == "kb":
        return f"kb/{parts[2]}" if len(parts) >= 4 else "kb"
    if parts[0] in {"tests", "tools", "scripts", "schemas", "configs"}:
        return parts[0]
    return "root"


def iter_files(warnings: list[str]):
    seen: set[Path] = set()
    for base_rel in INCLUDE_DIRS:
        base = ROOT / base_rel
        if not base.exists():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            if path.name.lower() in SECRET_NAMES:
                continue
            if any(part in EXCLUDE_DIRS for part in path.relative_to(ROOT).parts):
                continue
            if path.suffix.lower() not in TEXT_SUFFIXES:
                continue
            try:
                if path.stat().st_size > MAX_BYTES:
                    warnings.append(f"bỏ qua tệp lớn: {rel_posix(path)}")
                    continue
            except OSError:
                continue
            seen.add(path)
    for rel in INCLUDE_FILES:
        path = ROOT / rel
        if path.is_file() and path.name.lower() not in SECRET_NAMES:
            seen.add(path)
    for path in sorted(seen):
        yield path


def module_name(rel: str) -> str:
    if not rel.startswith("src/") or not rel.endswith(".py"):
        return ""
    parts = rel[4:-3].split("/")
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _doc_first(node) -> str:
    doc = ast.get_docstring(node, clean=True) or ""
    for line in doc.strip().splitlines():
        line = line.strip()
        if line:
            return line[:180]
    return ""


def _branches(node) -> int:
    kinds = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With,
             ast.AsyncWith, ast.IfExp, ast.BoolOp, ast.ExceptHandler)
    return sum(1 for n in ast.walk(node) if isinstance(n, kinds))


def collect_defs(tree: ast.AST) -> list[dict]:
    out: list[dict] = []

    def walk(node, prefix: str = "", depth: int = 0):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                qual = f"{prefix}{child.name}"
                is_class = isinstance(child, ast.ClassDef)
                end = getattr(child, "end_lineno", None) or child.lineno
                args = 0
                if not is_class:
                    a = child.args
                    args = len(a.posonlyargs) + len(a.args) + len(a.kwonlyargs) + (1 if a.vararg else 0) + (1 if a.kwarg else 0)
                out.append({
                    "kind": "class" if is_class else ("async" if isinstance(child, ast.AsyncFunctionDef) else "def"),
                    "name": child.name,
                    "qual": qual,
                    "line": child.lineno,
                    "end": end,
                    "loc": max(1, end - child.lineno + 1),
                    "depth": depth,
                    "args": args,
                    "branches": _branches(child),
                    "doc": _doc_first(child),
                })
                walk(child, qual + ".", depth + 1)
            else:
                walk(child, prefix, depth)

    walk(tree)
    return out


def mutable_defaults(tree: ast.AST) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for default in list(node.args.defaults) + [d for d in node.args.kw_defaults if d is not None]:
            bad = isinstance(default, (ast.List, ast.Dict, ast.Set))
            if isinstance(default, ast.Call) and isinstance(default.func, ast.Name):
                bad = bad or default.func.id in {"list", "dict", "set"}
            if bad:
                found.append((node.lineno, node.name))
    return found


def resolve_import_targets(imp: dict, modules: set[str]) -> list[str]:
    target = imp["module"]
    out: list[str] = []
    if target in modules:
        out.append(target)
    for name in imp.get("names") or []:
        sub = f"{target}.{name}" if target else name
        if sub in modules:
            out.append(sub)
    return list(dict.fromkeys(out))


def collect_file(path: Path, warnings: list[str]) -> dict | None:
    rel = rel_posix(path)
    try:
        raw = path.read_bytes()
    except OSError as exc:
        warnings.append(f"không đọc được {rel}: {exc}")
        return None
    text = raw.decode("utf-8-sig", errors="replace")
    lines = text.splitlines()
    suffix = path.suffix.lower()
    lang = {".py": "py", ".json": "json", ".yaml": "yaml", ".yml": "yaml",
            ".toml": "toml", ".md": "md", ".cmd": "bat"}.get(suffix, "txt")
    entry = {
        "path": rel,
        "group": group_of(rel),
        "lang": lang,
        "bytes": len(raw),
        "lines": len(lines),
        "sha": hashlib.sha256(raw).hexdigest()[:12],
        "mtime": datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds"),
        "doc": "",
        "imports": [],
        "defs": [],
        "flags": [],
        "tests": [],
        "module": module_name(rel),
        "text": text,
    }
    if suffix != ".py":
        return entry
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        warnings.append(f"lỗi cú pháp {rel}:{exc.lineno}: {exc.msg}")
        return entry
    entry["doc"] = (ast.get_docstring(tree, clean=True) or "").strip()
    entry["defs"] = collect_defs(tree)
    entry["imports"] = extract_imports(tree, entry["module"], path.name == "__init__.py")
    return entry


def extract_imports(tree: ast.AST, file_module: str, is_pkg: bool) -> list[dict]:
    package = file_module if is_pkg else (file_module.rsplit(".", 1)[0] if "." in file_module else "")
    out: list[dict] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                out.append({
                    "module": alias.name, "names": [], "alias": alias.asname,
                    "line": node.lineno, "kind": "import",
                })
        elif isinstance(node, ast.ImportFrom):
            target = node.module or ""
            if node.level:
                base = package
                for _ in range(node.level - 1):
                    base = base.rsplit(".", 1)[0] if "." in base else ""
                target = ".".join(part for part in (base, node.module or "") if part)
            if target:
                out.append({
                    "module": target,
                    "names": [a.name for a in node.names],
                    "alias": None,
                    "line": node.lineno,
                    "kind": "from",
                })
    return out


def split_literals(text: str) -> tuple[list[str], list[tuple[int, str]], list[tuple[int, str]]]:
    """Tách mã thành (dòng code đã che chuỗi/comment, comment, literal).

    Nhờ vậy quét ``shell=True`` không bắt nhầm chính chuỗi mô tả rule trong
    ``source_review.py``, còn TODO/noqa chỉ tính trong comment.
    """
    lines = text.splitlines()
    code = list(lines)
    comments: list[tuple[int, str]] = []
    literals: list[tuple[int, str]] = []

    def blank(start: tuple[int, int], end: tuple[int, int]) -> None:
        sr, sc = start
        er, ec = end
        for row in range(sr, er + 1):
            idx = row - 1
            if not (0 <= idx < len(code)):
                continue
            line = code[idx]
            a = sc if row == sr else 0
            b = ec if row == er else len(line)
            code[idx] = line[:a] + " " * max(0, b - a) + line[b:]

    try:
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type == tokenize.COMMENT:
                comments.append((tok.start[0], tok.string))
                literals.append((tok.start[0], tok.string))
                blank(tok.start, tok.end)
            elif tok.type == tokenize.STRING:
                literals.append((tok.start[0], tok.string))
                blank(tok.start, tok.end)
    except (tokenize.TokenError, IndentationError, SyntaxError):
        pass
    return code, comments, literals


def scan_risks(files: list[dict], warnings: list[str]) -> list[dict]:
    findings: list[dict] = []
    for entry in files:
        if entry["lang"] != "py":
            continue
        seen: set[tuple[str, int]] = set()
        code_lines, comments, literals = split_literals(entry["text"])
        scopes = {
            "code": [(i + 1, line) for i, line in enumerate(code_lines)],
            "literal": literals,
            "comment": comments,
        }
        for rule, _label, severity, pattern, note, scope in RISK_RULES:
            if not pattern:
                continue
            for lineno, line in scopes.get(scope, []):
                if not re.search(pattern, line):
                    continue
                key = (rule, lineno)
                if key in seen:
                    continue
                seen.add(key)
                raw = entry["text"].splitlines()
                text_line = raw[lineno - 1] if 0 <= lineno - 1 < len(raw) else line
                findings.append({
                    "rule": rule,
                    "severity": severity,
                    "path": entry["path"],
                    "line": lineno,
                    "text": text_line.strip()[:220] or line.strip()[:220],
                    "note": note,
                })
        try:
            tree = ast.parse(entry["text"])
        except SyntaxError:
            continue
        for lineno, func in mutable_defaults(tree):
            findings.append({
                "rule": "mutable_default",
                "severity": "medium",
                "path": entry["path"],
                "line": lineno,
                "text": f"def {func}(...)",
                "note": "Dùng None rồi khởi tạo bên trong hàm.",
            })
        entry["flags"] = [
            {"rule": f["rule"], "severity": f["severity"], "line": f["line"]}
            for f in findings if f["path"] == entry["path"]
        ]
    findings.sort(key=lambda f: (SEVERITY_ORDER.get(f["severity"], 9), f["path"], f["line"]))
    return findings


def collect_commands(warnings: list[str]) -> list[dict]:
    path = ROOT / "src" / "kb" / "commands" / "parser.py"
    if not path.is_file():
        warnings.append("không thấy src/kb/commands/parser.py")
        return []
    try:
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    except (OSError, SyntaxError) as exc:
        warnings.append(f"không đọc parser.py: {exc}")
        return []
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)]
    parsers: list[tuple[int, str, str]] = []
    for call in calls:
        func = call.func
        if not isinstance(func, ast.Attribute) or func.attr != "add_parser":
            continue
        if not call.args or not isinstance(call.args[0], ast.Constant) or not isinstance(call.args[0].value, str):
            continue
        help_text = ""
        for kw in call.keywords:
            if kw.arg == "help" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                help_text = kw.value.value
        parsers.append((call.lineno, call.args[0].value, help_text))
    parsers.sort()
    out: list[dict] = []
    for idx, (lineno, name, help_text) in enumerate(parsers):
        end = parsers[idx + 1][0] if idx + 1 < len(parsers) else 10**9
        arg_count = 0
        handler = ""
        for node in calls:
            if not (lineno <= node.lineno < end):
                continue
            fn = node.func
            if isinstance(fn, ast.Attribute) and fn.attr == "add_argument":
                arg_count += 1
            if isinstance(fn, ast.Attribute) and fn.attr == "set_defaults":
                for kw in node.keywords:
                    if kw.arg == "func" and isinstance(kw.value, ast.Name):
                        handler = kw.value.id
        out.append({
            "name": name,
            "help": help_text,
            "args": arg_count,
            "handler": handler,
            "line": lineno,
            "path": rel_posix(path),
        })
    return out


def build() -> dict:
    warnings: list[str] = []
    entries: list[dict] = []
    for path in iter_files(warnings):
        entry = collect_file(path, warnings)
        if entry:
            entries.append(entry)
    entries.sort(key=lambda e: (GROUP_ORDER.index(e["group"]) if e["group"] in GROUP_ORDER else 99, e["path"]))

    files_by_path = {e["path"]: e for e in entries}
    modules = {e["module"]: e["path"] for e in entries if e["module"]}
    module_set = set(modules)

    # Đồ thị import nội bộ + test liên quan.
    edges: dict[tuple[str, str], int] = {}
    for entry in entries:
        if not entry["module"]:
            continue
        entry["imports"] = [
            {
                **imp,
                "internal": imp["module"] in module_set or imp["module"] == "kb",
                "targets": resolve_import_targets(imp, module_set),
            }
            for imp in entry["imports"]
        ]
        for imp in entry["imports"]:
            for target in imp["targets"]:
                if target != entry["module"]:
                    edges[(entry["module"], target)] = edges.get((entry["module"], target), 0) + 1

    test_entries = [e for e in entries if e["path"].startswith("tests/") and e["path"].endswith(".py")]
    for test in test_entries:
        deps: set[str] = set()
        for imp in test["imports"]:
            target = imp["module"]
            if target in module_set:
                deps.add(target)
            for name in imp.get("names") or []:
                sub = f"{target}.{name}" if target else name
                if sub in module_set:
                    deps.add(sub)
        test["deps"] = sorted(deps)
        for dep in deps:
            path = modules.get(dep)
            if path:
                files_by_path[path]["tests"].append(test["path"])

    uncovered = sorted(
        e["path"] for e in entries
        if e["module"] and e["path"].startswith("src/") and not e["path"].endswith("__init__.py") and not e["tests"]
    )

    risks = scan_risks(entries, warnings)
    commands = collect_commands(warnings)

    defs_all = [(e["path"], d) for e in entries for d in e["defs"]]
    functions = [d for _p, d in defs_all if d["kind"] in {"def", "async"}]
    classes = [d for _p, d in defs_all if d["kind"] == "class"]
    longest = sorted(
        ({"path": p, **d} for p, d in defs_all if d["kind"] in {"def", "async"}),
        key=lambda d: d["loc"], reverse=True,
    )[:15]

    groups: list[dict] = []
    for gid in GROUP_ORDER:
        members = [e for e in entries if e["group"] == gid]
        if not members:
            continue
        groups.append({
            "id": gid,
            "label": GROUP_LABEL.get(gid, gid),
            "role": GROUP_ROLE.get(gid, ""),
            "files": [e["path"] for e in members],
            "lines": sum(e["lines"] for e in members),
            "bytes": sum(e["bytes"] for e in members),
        })

    schemas = [
        {"name": Path(e["path"]).stem, "path": e["path"]}
        for e in entries if e["group"] == "schemas"
    ]
    configs = [
        {"path": e["path"], "lines": e["lines"]}
        for e in entries if e["group"] in {"configs", "root"}
    ]

    graph_nodes = [
        {"module": e["module"], "path": e["path"], "lines": e["lines"], "group": e["group"]}
        for e in entries if e["module"]
    ]
    graph_edges = [
        {"from": a, "to": b, "count": n} for (a, b), n in sorted(edges.items())
    ]
    circular = sorted(
        {tuple(sorted((a, b))) for (a, b) in edges if (b, a) in edges}
    )

    rule_counts: dict[str, int] = {}
    severity_counts = {"high": 0, "medium": 0, "low": 0, "info": 0}
    for finding in risks:
        rule_counts[finding["rule"]] = rule_counts.get(finding["rule"], 0) + 1
        severity_counts[finding["severity"]] = severity_counts.get(finding["severity"], 0) + 1

    rules = [
        {
            "id": rid, "label": label, "severity": sev, "note": note,
            "count": rule_counts.get(rid, 0),
        }
        for rid, label, sev, _pattern, note, _scope in RISK_RULES
    ]

    test_files = [
        {
            "path": e["path"], "lines": e["lines"], "doc": e["doc"],
            "functions": [d["name"] for d in e["defs"] if d["kind"] in {"def", "async"} and d["depth"] == 0],
            "deps": e.get("deps", []),
        }
        for e in test_entries
    ]

    metrics = {
        "files": len(entries),
        "lines": sum(e["lines"] for e in entries),
        "bytes": sum(e["bytes"] for e in entries),
        "modules": len(graph_nodes),
        "functions": len(functions),
        "classes": len(classes),
        "tests": len(test_files),
        "test_functions": sum(1 for t in test_files for f in t["functions"] if f.startswith("test_")),
        "commands": len(commands),
        "schemas": len(schemas),
        "todos": rule_counts.get("todo", 0),
        "risks": len(risks),
        "high": severity_counts["high"],
        "medium": severity_counts["medium"],
        "low": severity_counts["low"],
        "info": severity_counts["info"],
        "uncovered": len(uncovered),
    }

    return {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "package": ROOT.name,
        "root": ROOT.as_posix(),
        "metrics": metrics,
        "groups": groups,
        "files": entries,
        "risks": risks,
        "rules": rules,
        "commands": commands,
        "schemas": schemas,
        "configs": configs,
        "test_files": test_files,
        "uncovered": uncovered,
        "longest": longest,
        "graph": {"nodes": graph_nodes, "edges": graph_edges, "circular": [list(p) for p in circular]},
        "warnings": warnings,
        "note": "Chỉ đọc mã/cấu hình; không mở API.txt, .env, data/.openrouter_key.",
    }


def render_html(data: dict, template: Path = TEMPLATE) -> str:
    tpl = template.read_text(encoding="utf-8")
    if "__KB_SOURCE__" not in tpl:
        raise SystemExit(f"Template thiếu marker __KB_SOURCE__: {template}")
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    payload = payload.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    return tpl.replace("__KB_SOURCE__", payload)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sinh source_review.html (tự chứa, 0 request).")
    parser.add_argument("--out", type=Path, default=OUT_HTML)
    parser.add_argument("--json-out", type=Path, default=OUT_DATA)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    data = build()
    html = render_html(data)
    args.out.write_text(html, encoding="utf-8")
    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if not args.quiet:
        m = data["metrics"]
        print(f"{args.out} ({len(html.encode('utf-8')) / 1024:.0f} KB)")
        print(f"{args.json_out} ({args.json_out.stat().st_size / 1024:.0f} KB)")
        print(
            f"tệp={m['files']} dòng={m['lines']} hàm={m['functions']} lớp={m['classes']} "
            f"test={m['tests']}/{m['test_functions']} lệnh={m['commands']} rủi ro={m['risks']}"
        )
        if data["warnings"]:
            print(f"cảnh báo={len(data['warnings'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
