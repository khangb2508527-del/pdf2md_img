from __future__ import annotations

from kb.core.schema import validate
from kb.pdf2md.classify import FontRoles
from kb.pdf2md.equations import _priority, _stacked_scripts
from kb.pdf2md.textmath import Line, Span

ROLES = FontRoles(mode="name", name_share=0.99, char_counts={"Times-Roman": 10}, roles=None)


def line_with(spans):
    return Line(
        spans=[
            Span(text, "Times-Roman", size, origin, (origin[0], origin[1] - size, origin[0] + 6, origin[1]))
            for text, size, origin in spans
        ],
        bbox=(0, 0, 300, 20),
        block=0,
        index=0,
    )


def test_stacked_scripts_detected():
    line = line_with([("x", 10.0, (0, 100)), ("2", 6.5, (8, 96)), ("i", 6.5, (12, 103))])
    assert _stacked_scripts(line, ROLES) == ["stacked_scripts"]


def test_single_script_is_not_stacked():
    line = line_with([("x", 10.0, (0, 100)), ("2", 6.5, (8, 96))])
    assert _stacked_scripts(line, ROLES) == []


def test_priority_order():
    assert _priority("Example 2.1", True, "fraction") == 1
    assert _priority("Example 2.1", False, "fraction") == 2
    assert _priority("What If?", False, "hard_glyph") == 3
    assert _priority("plain", False, "fraction") == 4


def test_equation_schema_accepts_candidate():
    candidate = {
        "eq_id": "demo:p1:e001",
        "page": 1,
        "bbox": [10.0, 20.0, 30.0, 40.0],
        "kind": "fraction",
        "reasons": ["fraction_bar"],
        "block": 0,
        "local_latex": "",
        "needs_vision": True,
        "priority": 1,
        "equation_number": "2.10",
    }
    validate(candidate, "equation.v1.json")
