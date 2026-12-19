from __future__ import annotations

from kb.pdf2md.anchors import find_section_heading_block_index, heading_line_match


def test_numbered_heading_anchor_requires_exact_heading_line():
    section = {"number": "1.1", "title": "Position"}

    assert heading_line_match("## 1.1 Position", section)
    assert not heading_line_match("1.1 Position is defined as...", section)
    assert not heading_line_match("Position", section)
    assert find_section_heading_block_index(
        [{"plain": "1.1 Position", "markdown": "## 1.1 Position"}], section
    ) == 0
    assert find_section_heading_block_index(
        [{"plain": "1.1 Position is defined as...", "markdown": "1.1 Position is defined as..."}],
        section,
    ) is None
