#!/usr/bin/env python3
"""Tests for the MDX text escaping the reference generators share.

Runnable from this project::

    uv run pytest scripts/test_mdx_escape.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from mdx_escape import escape_mdx_text, mdx_code_cell, mdx_table_cell  # noqa: E402


def test_code_span_left_raw_and_prose_escaped() -> None:
    """A code span keeps ``<`` and ``{`` raw; the prose around it is escaped."""
    text = 'Stop it: `tai session stop <id>`, body `{"a":1}`, for <name> {x}'
    assert escape_mdx_text(text) == 'Stop it: `tai session stop <id>`, body `{"a":1}`, for &lt;name&gt; &#123;x&#125;'


def test_double_backtick_span_holding_a_backtick_left_raw() -> None:
    """A double-backtick span closes only at the next double-backtick run."""
    assert escape_mdx_text("a ``x`<y>`` b <c>") == "a ``x`<y>`` b &lt;c&gt;"


def test_fenced_block_left_raw() -> None:
    """A fenced block passes through verbatim; the prose around it is escaped."""
    text = 'Before <a>\n\n```json\n{"k": "<v>"}\n```\n\nAfter {b}'
    assert escape_mdx_text(text) == 'Before &lt;a&gt;\n\n```json\n{"k": "<v>"}\n```\n\nAfter &#123;b&#125;'


def test_unmatched_backtick_escaped_as_prose() -> None:
    """A backtick that opens no span leaves the text after it escaped as prose."""
    assert escape_mdx_text("unmatched ` tick <x> {y}") == "unmatched ` tick &lt;x&gt; &#123;y&#125;"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Use a ` mark here.\n\nCall `f()` with <x> and `g`.",
            "Use a ` mark here.\n\nCall `f()` with &lt;x&gt; and `g`.",
        ),
        (
            "The ` key quotes a name.\n\nPass `x` as {count} then `y`.",
            "The ` key quotes a name.\n\nPass `x` as &#123;count&#125; then `y`.",
        ),
        (
            "- a ` b\n- c `x` <y> `z`",
            "- a ` b\n- c `x` &lt;y&gt; `z`",
        ),
        (
            "# Head ` x\nPass `x` as {count} then `y`.",
            "# Head ` x\nPass `x` as &#123;count&#125; then `y`.",
        ),
    ],
)
def test_code_span_never_crosses_a_block_boundary(text: str, expected: str) -> None:
    """A backtick that no span closes inside its block pairs with nothing in the next block."""
    assert escape_mdx_text(text) == expected


def test_code_span_runs_over_a_line_break_inside_a_paragraph() -> None:
    """A span continues over a single line break of one paragraph."""
    assert escape_mdx_text("one `span\nover <x>` then <y>") == "one `span\nover <x>` then &lt;y&gt;"


def test_backslash_escaped_backtick_opens_no_span() -> None:
    """A backslash-escaped backtick is prose; an escaped backslash before a backtick is not an escape."""
    assert escape_mdx_text("a \\` b <c> `d`") == "a \\` b &lt;c&gt; `d`"
    assert escape_mdx_text("a \\\\`x <y>` b <c>") == "a \\\\`x <y>` b &lt;c&gt;"


def test_table_cell_escapes_pipe_in_and_out_of_code_span() -> None:
    """A cell is one line, its prose escaped, and every ``|`` escaped, in a code span too."""
    assert mdx_table_cell("`a|b`\n  <c|d>") == "`a\\|b` &lt;c\\|d&gt;"


def test_code_cell_wraps_value_and_escapes_pipe() -> None:
    """A code cell is one backtick span with ``|`` escaped and ``<``/``{`` raw."""
    assert mdx_code_cell("list[str] | None <x> {y}") == "`list[str] \\| None <x> {y}`"
