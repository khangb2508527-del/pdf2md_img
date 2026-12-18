from __future__ import annotations

from kb.pdf2md.classify import FontRoles, page_features
from kb.pdf2md.legacy_vn import decode_legacy, legacy_evidence_count


class _FakePage:
    number = 0
    body = (
        "This is ordinary Unicode body text with enough characters to avoid "
        "the short-page blank threshold."
    )

    def get_text(self, mode: str, flags=None):
        if mode == "dict":
            return {
                "blocks": [
                    {
                        "type": 0,
                        "lines": [
                            {
                                "spans": [
                                    {"font": "Times New Roman", "text": self.body},
                                    {"font": ".VnTime", "text": "  123  "},
                                ]
                            }
                        ],
                    }
                ]
            }
        if mode == "text":
            return self.body + "\\n  123  "
        raise AssertionError(f"unexpected text mode: {mode}")

    def get_image_info(self):
        return []

    def get_drawings(self):
        return []


def test_whitespace_and_page_number_vntime_span_is_not_legacy_evidence():
    assert legacy_evidence_count(" \\n  123  \\t") == 0
    assert decode_legacy(".VnTime", " \\n  123  \\t") is None

    roles = FontRoles(
        mode="name",
        name_share=0.99,
        char_counts={"Times New Roman": 100, ".VnTime": 6},
        roles=None,
    )
    features = page_features(_FakePage(), roles)

    assert features["legacy"] == 0
    assert features["class"] == "TEXT"


def test_real_vni_and_tcvn3_text_still_count_and_decode():
    assert legacy_evidence_count("aø") == 2
    assert legacy_evidence_count("Ê") == 1
    assert legacy_evidence_count("¹") == 1
    assert decode_legacy("VNI-Times", "aø") == ("à", "vni")
    assert decode_legacy(".VnTime", "Ê") == ("ấ", "tcvn3")
    assert decode_legacy(".VnTime", "¹") == ("ạ", "tcvn3")
