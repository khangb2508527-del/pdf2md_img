from __future__ import annotations

import pytest
import pymupdf

from kb.pdf2md.classify import FontRoles, page_features


@pytest.mark.parametrize(
    "caption",
    [
        "Figure 2.7 The velocity-time graph",
        "ACTIVE FIGURE 14-5 The force diagram",
        "Fig. 3 A plotted result",
        "Figure A.1 Appendix diagram",
        "Hình 3.2: Thí nghiệm",
        "Hình vẽ 2-3: Sơ đồ lực",
        "Sơ đồ 1: Bố trí thí nghiệm",
        "Đồ thị 2: Quan hệ vận tốc",
    ],
)
def test_page_features_counts_all_supported_caption_formats(caption):
    doc = pymupdf.open()
    try:
        page = doc.new_page()
        page.insert_text((50, 80), caption)
        features = page_features(page, FontRoles(mode="test", name_share=1.0))
        assert features["caps"] == 1
    finally:
        doc.close()
