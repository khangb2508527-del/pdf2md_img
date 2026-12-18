"""Hình học cắt ảnh: nét suy biến, panel, nhãn trục, caption nhiều dòng, trang xoay, hiệu năng."""
from __future__ import annotations

import io
import time

import pymupdf
import pytest
from PIL import Image

from kb.pdf2md import figures


def _page_with(draw):
    doc = pymupdf.open()
    page = doc.new_page()
    draw(page)
    return doc, page


def test_caption_number_new_formats():
    assert figures.caption_number("Fig. 3 Setup") == "3"
    assert figures.caption_number("Figure 3. Setup") == "3"
    assert figures.caption_number("Hình 3: Mô hình") == "3"
    assert figures.caption_number("Figure A.1 Layout") == "A.1"
    assert figures.caption_number("Sơ đồ 2.4 Khối") == "2.4"


def test_axes_only_figure_is_detected():
    def draw(p):
        p.draw_line((100, 300), (400, 300))
        p.draw_line((100, 300), (100, 150))
        for i in range(1, 6):
            p.draw_line((100 + i * 60, 300), (100 + i * 60, 306))
        p.insert_text((100, 330), "Figure 4.1: axes only", fontsize=10)

    _doc, page = _page_with(draw)
    boxes = figures.figure_boxes_for_page(page)
    assert boxes and boxes[0].width >= 290 and boxes[0].height >= 150


def test_axis_labels_outside_drawings_are_included():
    def draw(p):
        p.draw_rect(pymupdf.Rect(100, 100, 300, 250))
        p.draw_line((100, 250), (300, 100))
        p.insert_text((80, 180), "y", fontsize=12)
        p.insert_text((190, 270), "t (s)", fontsize=10)

    _doc, page = _page_with(draw)
    box = figures.figure_boxes_for_page(page)[0]
    assert box.x0 <= 82 and box.y1 >= 270


def test_multiline_caption_is_joined():
    def draw(p):
        p.insert_text((72, 240), "Figure 2.1 (a) First panel and", fontsize=10)
        p.insert_text((72, 252), "(b) second panel, continued.", fontsize=10)

    _doc, page = _page_with(draw)
    caps = figures._captions(page)
    assert len(caps) == 1 and "continued" in caps[0]["text"]


def test_reference_sentence_is_not_a_caption():
    def draw(p):
        p.draw_rect(pymupdf.Rect(72, 100, 200, 200))
        p.draw_circle((136, 150), 30)
        p.insert_text((72, 230), "Figure 2.7 illustrates the setup used in the next example.", fontsize=10)

    _doc, page = _page_with(draw)
    matches, _orphans = figures.match_captions(figures.figure_boxes_for_page(page), figures._captions(page))
    assert matches == []


def test_panels_are_merged_into_captioned_figure():
    def draw(p):
        p.draw_rect(pymupdf.Rect(72, 100, 200, 200))
        p.draw_circle((136, 150), 30)
        p.draw_rect(pymupdf.Rect(260, 100, 390, 200))
        p.draw_line((260, 100), (390, 200))
        p.insert_text((72, 240), "Figure 2.1 (a) left and (b) right", fontsize=10)

    _doc, page = _page_with(draw)
    boxes = figures.figure_boxes_for_page(page)
    matches, _ = figures.match_captions(boxes, figures._captions(page))
    used = {tuple(m["box"]) for m in matches}
    figures.absorb_panels(matches, [b for b in boxes if tuple(b) not in used])
    assert matches[0]["box"].x1 >= 389 and matches[0]["box"].x0 <= 73


def test_image_with_overlay_axes_is_one_box_including_overlay():
    def draw(p):
        pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 200, 150), False)
        pix.set_rect(pix.irect, (200, 200, 255))
        p.insert_image(pymupdf.Rect(72, 100, 272, 250), pixmap=pix)
        p.draw_line((60, 175), (290, 175))
        p.draw_line((172, 90), (172, 260))

    _doc, page = _page_with(draw)
    boxes = figures.figure_boxes_for_page(page)
    assert len(boxes) == 1 and boxes[0].x1 >= 289 and boxes[0].y0 <= 91


def test_small_captioned_figure_is_kept():
    def draw(p):
        p.draw_rect(pymupdf.Rect(72, 100, 140, 160))
        p.draw_circle((100, 130), 20)
        p.insert_text((72, 180), "Figure 1.1: small diagram", fontsize=10)

    _doc, page = _page_with(draw)
    boxes = [b for b in figures.figure_boxes_for_page(page) if figures._acceptable(b, page.rect, figures.MIN_SIDE_CAPTIONED)]
    matches, _ = figures.match_captions(boxes, figures._captions(page))
    assert len(matches) == 1


def test_rotated_page_crop_lands_on_content(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), "MARKER", fontsize=24)
    page.set_rotation(90)
    word = page.get_text("words")[0]
    target = tmp_path / "crop.png"
    figures._render(page, pymupdf.Rect(*word[:4]), target, dpi=100)
    img = Image.open(io.BytesIO(target.read_bytes())).convert("L")
    dark = sum(1 for v in img.tobytes() if v < 128)
    assert dark > 50


def test_cluster_rects_scales_to_many_primitives():
    rects = [pymupdf.Rect(i % 150 * 4, i // 150 * 4, i % 150 * 4 + 3, i // 150 * 4 + 3) for i in range(9000)]
    start = time.perf_counter()
    figures.cluster_rects(rects)
    # GitHub-hosted runners vary; 15s still rejects the previous O(n^2) path
    # (measured around 61s for this fixture) without flaking on slower runners.
    assert time.perf_counter() - start < 15


@pytest.mark.parametrize("number", ["2.2", "2.10"])
def test_merge_natural_order(number):
    from kb.pdf2md.merge import _natural_key

    assert _natural_key("2.2") < _natural_key("2.10")
    assert number
