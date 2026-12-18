"""Shared caption-number grammar for page classification and figure extraction."""
from __future__ import annotations

import re


# Supports Figure/Fig./Active Figure, appendix numbers (A.1), Vietnamese
# labels, and both dotted and hyphenated numbering.
CAPTION_NUMBER = re.compile(
    r"^(?:Active\s+Figure|Figure|Fig\.?|Hình(?:\s+vẽ)?|Sơ\s+đồ|Đồ\s+thị)\s+"
    r"((?:[A-Z][.\-])?\d+(?:[.\-]\d+)*)",
    re.IGNORECASE | re.MULTILINE,
)
