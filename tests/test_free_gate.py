from __future__ import annotations

import copy

import pytest

from kb.core.errors import ModelRejected
from kb.providers.catalog import ModelCatalog
from kb.providers.free_gate import FreeModelGate


def payload():
    return {
        "fetched_at": 1.0,
        "models": [
            {
                "id": "test/vision:free",
                "name": "Vision Free",
                "context_length": 100000,
                "architecture": {"input_modalities": ["text", "image"], "output_modalities": ["text"]},
                "pricing": {"prompt": "0", "completion": "0"},
                "top_provider": {"max_completion_tokens": 32000},
                "supported_parameters": ["response_format"],
            },
            {
                "id": "test/text:free",
                "name": "Text Free",
                "context_length": 50000,
                "architecture": {"input_modalities": ["text"], "output_modalities": ["text"]},
                "pricing": {"prompt": "0", "completion": "0"},
                "top_provider": {"max_completion_tokens": 16000},
                "supported_parameters": ["response_format"],
            },
            {
                "id": "test/paid",
                "name": "Paid",
                "context_length": 100000,
                "architecture": {"input_modalities": ["text", "image"], "output_modalities": ["text"]},
                "pricing": {"prompt": "0.001", "completion": "0.002"},
                "top_provider": {"max_completion_tokens": 32000},
            },
        ],
    }


def catalog(tmp_path):
    return ModelCatalog.from_payload(payload(), cfg={}, cache_path=tmp_path / "models.json")


def test_free_vision_passes(tmp_path):
    gate = FreeModelGate(catalog(tmp_path))
    info = gate.validate("test/vision:free", "vision")
    assert info.supports_vision and info.is_free
    assert info.max_completion_tokens == 32000


def test_paid_rejected(tmp_path):
    gate = FreeModelGate(catalog(tmp_path))
    with pytest.raises(ModelRejected, match="không free"):
        gate.validate("test/paid", "vision")


def test_text_model_rejected_for_vision(tmp_path):
    gate = FreeModelGate(catalog(tmp_path))
    with pytest.raises(ModelRejected, match="không nhận ảnh"):
        gate.validate("test/text:free", "vision")


def test_missing_model_rejected(tmp_path):
    gate = FreeModelGate(catalog(tmp_path))
    with pytest.raises(ModelRejected, match="không có trong catalog"):
        gate.validate("test/nope", "text")


def test_allowlist_is_enforced(tmp_path):
    cat = catalog(tmp_path)
    gate = FreeModelGate(cat, {"models": {"vision_allowlist": ["test/text:free"]}})
    with pytest.raises(ModelRejected, match="ngoài allowlist"):
        gate.validate("test/vision:free", "vision")


def test_zero_cost_gate(tmp_path):
    gate = FreeModelGate(catalog(tmp_path))
    gate.assert_zero_cost(0)
    with pytest.raises(ModelRejected, match="cost"):
        gate.assert_zero_cost(0.01)


def test_allowed_vision_only(tmp_path):
    gate = FreeModelGate(catalog(tmp_path))
    ids = [m.id for m in gate.allowed("vision")]
    assert ids == ["test/vision:free"]
