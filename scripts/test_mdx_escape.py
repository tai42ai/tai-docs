#!/usr/bin/env python3
"""Tests for the MDX text escaping the reference generators share.

Runnable from this project::

    uv run pytest scripts/test_mdx_escape.py
"""

from __future__ import annotations

import sys
from pathlib import Path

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


def test_table_cell_escapes_pipe_in_and_out_of_code_span() -> None:
    """A cell is one line, its prose escaped, and every ``|`` escaped, in a code span too."""
    assert mdx_table_cell("`a|b`\n  <c|d>") == "`a\\|b` &lt;c\\|d&gt;"


def test_code_cell_wraps_value_and_escapes_pipe() -> None:
    """A code cell is one backtick span with ``|`` escaped and ``<``/``{`` raw."""
    assert mdx_code_cell("list[str] | None <x> {y}") == "`list[str] \\| None <x> {y}`"
