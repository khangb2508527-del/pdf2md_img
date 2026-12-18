"""Chuẩn mã thoát CLI: 0 xong (cảnh báo trong JSON), 2 hết ngân sách, 3 cấu hình/provider,
4 dữ liệu/schema fatal, 64 dùng sai lệnh, 130 Ctrl-C."""
from __future__ import annotations

from pathlib import Path

import pytest

import kb.cli as cli
from kb.core.errors import ConfigError, FatalProviderError, ModelRejected, ProbeError, QuotaExhausted, SchemaError


def _run(monkeypatch, func):
    class _Args:
        pass

    args = _Args()
    args.func = func

    class _Parser:
        def parse_args(self, argv):
            return args

    monkeypatch.setattr(cli, "build_parser", lambda: _Parser())
    monkeypatch.setattr(cli, "load_config", lambda: object())
    return cli.main([])


@pytest.mark.parametrize(
    "exc,code",
    [
        (QuotaExhausted("hết"), 2),
        (ConfigError("cấu hình"), 3),
        (FatalProviderError("provider"), 3),
        (ModelRejected("model"), 3),
        (ProbeError("dữ liệu"), 4),
        (SchemaError("schema"), 4),
    ],
)
def test_exception_ma_thoat_chuan(monkeypatch, exc, code):
    def boom(_cfg, _args):
        raise exc

    assert _run(monkeypatch, boom) == code


def test_thanh_cong_va_canh_bao_deu_tra_0(monkeypatch):
    def warn(_cfg, _args):
        return 0

    assert _run(monkeypatch, warn) == 0


def test_lenh_khong_tra_ma_canh_bao_3_4():
    root = Path(__file__).resolve().parents[1] / "src" / "kb" / "commands"
    offenders = []
    for path in sorted(root.glob("*.py")):
        if path.name == "health.py":  # kb doctor: lõi lỗi là lỗi cấu hình/provider -> mã 3
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            if any(token in stripped for token in ("return 3", "return 4", "else 3", "else 4", ": 3", ": 4")):
                if "returncode" not in stripped and "exit_code" not in stripped:
                    offenders.append(f"{path.name}:{number}: {stripped}")
    assert offenders == []
