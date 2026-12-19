"""C2: cli.py đã tách module, giữ nguyên danh sách lệnh và điểm vào."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "src" / "kb" / "cli.py"
COMMANDS = ROOT / "src" / "kb" / "commands"


def test_cli_is_small_and_commands_are_split():
    lines = len(CLI.read_text(encoding="utf-8").splitlines())
    assert lines < 700, f"cli.py còn {lines} dòng, chưa tách đủ"
    for name in ("probe", "formulas", "retrieval", "release_ops", "health", "parser"):
        assert (COMMANDS / f"{name}.py").exists(), name


def test_command_names_still_exported_from_cli():
    import kb.cli as cli

    for name in (
        "cmd_probe",
        "cmd_text",
        "cmd_vision",
        "cmd_fontmap",
        "cmd_chunk",
        "cmd_search",
        "cmd_release",
        "cmd_compose",
        "cmd_run",
    ):
        assert callable(getattr(cli, name))


def test_commands_have_no_single_dot_relative_imports():
    """Sau khi tách, import trong commands phải trỏ về package kb (..), không phải commands."""
    import re

    bad = []
    for path in COMMANDS.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        for match in re.finditer(r"from \.(core|pdf2md|md2chunk|importers|batch|synth|providers)\b", text):
            bad.append(f"{path.name}:{match.group(0)}")
    assert bad == []


def test_parser_keeps_all_commands_and_entrypoint():
    import argparse

    import kb.cli as cli

    parser = cli.build_parser()
    sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    expected = {
        "doctor", "models", "quota", "probe", "plan", "status", "structure", "pages",
        "text", "vision", "describe", "formulas", "figures", "merge", "fontmap",
        "fontcensus", "ocr", "import", "batch", "release", "eval", "summarize",
        "compose", "run", "chunk", "index", "search", "show", "outline", "qa",
        "verify", "stats", "report", "review", "audit", "bench", "check-golden",
    }
    assert set(sub.choices) == expected
    assert cli.main is not None
