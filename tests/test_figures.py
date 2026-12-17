from __future__ import annotations

import pymupdf

from kb.pdf2md.figures import caption_number, cluster_rects, match_captions


def test_caption_number_formats():
    assert caption_number("Figure 2.7  (a) The velocity–time graph") == "2.7"
    assert caption_number("Active Figure 14-5 (Example 14.4)") == "14.5"
    assert caption_number("Hình 3.2: Thí nghiệm") == "3.2"
    assert caption_number("Figure 2.7 illustrates how") == "2.7"
    assert caption_number("Không phải caption") is None


def test_cluster_rects_merges_nearby_and_drops_small():
    near = [pymupdf.Rect(10, 10, 60, 120), pymupdf.Rect(65, 12, 120, 118)]
    far = [pymupdf.Rect(300, 300, 420, 420)]
    tiny = [pymupdf.Rect(0, 0, 2, 2)]
    clusters = cluster_rects(near + far + tiny)
    assert len(clusters) == 2
    assert max(c.width for c in clusters) >= 100


def test_match_prefers_real_caption_over_reference():
    box = pymupdf.Rect(40, 300, 200, 500)
    captions = [
        {"number": "2.7", "text": "Figure 2.7 illustrates how acceleration works", "rect": pymupdf.Rect(40, 520, 250, 540), "rank": 1000},
        {"number": "2.7", "text": "Figure 2.7 (a) The velocity–time graph", "rect": pymupdf.Rect(40, 510, 250, 540), "rank": 0},
    ]
    matches, orphans = match_captions([box], captions)
    assert len(matches) == 1
    assert "velocity–time" in matches[0]["caption"]["text"]
    assert len(orphans) == 1
