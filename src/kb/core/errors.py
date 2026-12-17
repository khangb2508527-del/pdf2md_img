"""Lỗi có ngữ nghĩa cho toàn package."""
from __future__ import annotations


class KBError(RuntimeError):
    """Lỗi gốc của package."""


class ConfigError(KBError):
    """Cấu hình thiếu/sai."""


class ProbeError(KBError):
    """Không đọc được PDF hoặc PDF hỏng/mã hóa."""


class SchemaError(KBError):
    """Dữ liệu không khớp JSON Schema."""


class ProviderError(KBError):
    """Lỗi provider nói chung."""


class ModelRejected(ProviderError):
    """Model không đạt free-gate hoặc không tồn tại."""


class RateLimited(ProviderError):
    """429/5xx tạm thời; có thể retry/fallback."""


class QuotaExhausted(ProviderError):
    """Hết ngân sách ngày; phải dừng sạch."""


class FatalProviderError(ProviderError):
    """401/402/403, cost > 0, cấu hình sai: không retry."""
