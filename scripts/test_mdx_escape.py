#!/usr/bin/env python3
"""Tests for the MDX text escaping the reference generators share.

Runnable from this project::

    uv run pytest scripts/test_mdx_escape.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import mdx_escape  # noqa: E402
from mdx_escape import (  # noqa: E402
    escape_mdx_text,
    map_outside_code_fences,
    mdx_code_cell,
    mdx_code_span,
    mdx_table_cell,
)


def test_code_span_left_raw_and_prose_escaped() -> None:
    """A code span keeps ``<`` and ``{`` raw; in the prose around it they are escaped."""
    text = 'Stop it: `tai session stop <id>`, body `{"a":1}`, for <name> {x}'
    assert escape_mdx_text(text) == 'Stop it: `tai session stop <id>`, body `{"a":1}`, for \\<name> \\{x}'


def test_double_backtick_span_holding_a_backtick_left_raw() -> None:
    """A double-backtick span closes only at the next double-backtick run."""
    assert escape_mdx_text("a ``x`<y>`` b <c>") == "a ``x`<y>`` b \\<c>"


def test_fenced_block_left_raw() -> None:
    """A fenced block keeps its content; the prose around it is escaped."""
    text = 'Before <a>\n\n```json\n{"k": "<v>"}\n```\n\nAfter {b}'
    assert escape_mdx_text(text) == 'Before \\<a>\n\n```json\n{"k": "<v>"}\n```\n\nAfter \\{b}'


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("unmatched ` tick <x> {y}", "unmatched \\` tick \\<x> \\{y}"),
        (
            "Use a ` mark here.\n\nCall `f()` with <x> and `g`.",
            "Use a \\` mark here.\n\nCall `f()` with \\<x> and `g`.",
        ),
    ],
)
def test_backtick_opening_no_span_escaped(text: str, expected: str) -> None:
    """A backtick that no span closes inside its block is a character: it is escaped and pairs with nothing later."""
    assert escape_mdx_text(text) == expected


def test_code_span_line_ending_before_a_tag_written_as_a_space() -> None:
    """MDX reads a line opening with ``<`` as a tag even inside a code span, so that line ending is a space."""
    assert escape_mdx_text("Call `a\n<b` and {x}") == "Call `a <b` and \\{x}"


def test_indented_line_read_as_prose() -> None:
    """MDX has no indented code block, so an indented line is a paragraph and is escaped."""
    assert escape_mdx_text("x\n\n    a <b> {c}") == "x\n\na \\<b> \\{c}"


def test_table_cells_escaped_one_by_one() -> None:
    """A GFM table splits its rows into cells first, so no code span runs from one cell into the next."""
    text = "| a | b |\n| --- | --- |\n| x | `y|z <w>` {v} |"
    assert escape_mdx_text(text) == "| a | b   |\n| - | --- |\n| x | \\`y | z \\<w>\\` \\{v} |"


def test_backslash_escape_read_as_the_character() -> None:
    """A backslash-escaped ``{`` or ``<`` reads as the character, and an escaped backslash before one does not."""
    assert escape_mdx_text("\\{x\\} and \\<y\\> \\\\{z}") == "\\{x} and \\<y> \\\\\\{z}"


def test_dollar_escaped_outside_code() -> None:
    """The site reads ``$`` as math, so a ``$`` outside code is escaped and one in a code span stays raw."""
    assert escape_mdx_text("`$x$` and $y$") == "`$x$` and \\$y\\$"


def test_carriage_return_line_ending_read() -> None:
    """A CRLF line ending is a line ending, in the prose and in a code span."""
    assert escape_mdx_text("crlf <a>\r\nline `b\r\nc <d>` {e}") == "crlf \\<a>\r\nline `b\r\nc <d>` \\{e}"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("text http://h/{id} more", "text [http://h/\\{id}](http://h/\\{id}) more"),
        ("runs http://h/{id}/<s> {x}", "runs [http://h/\\{id}/](http://h/\\{id}/)\\<s> \\{x}"),
        ("a@b.com<x>", "[a@b.com](mailto:a@b.com)\\<x>"),
        ("!http://h/x<y>", "\\![http://h/x](http://h/x)\\<y>"),
    ],
)
def test_autolink_literal_written_as_a_link_to_its_url(text: str, expected: str) -> None:
    """GFM links a bare address; it is written as a link to the URL GFM gives it."""
    assert escape_mdx_text(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Ahttp://h/{x}", "Ahttp\\://h/\\{x}"),
        ("www._> and more", "www\\.\\_> and more"),
    ],
)
def test_address_gfm_does_not_link_kept_unlinked(text: str, expected: str) -> None:
    """After a letter or with no valid domain an address is prose, written so it stays unlinked."""
    assert escape_mdx_text(text) == expected


def test_fragment_written_without_a_line_ending() -> None:
    """The text is a fragment of a page: no line ending is added, and an empty text stays empty."""
    assert escape_mdx_text("a <b>") == "a \\<b>"
    assert escape_mdx_text("") == ""


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("import the file first", "&#x69;mport the file first"),
        ("Set it:\n\nexport FOO=bar\n\ndone", "Set it:\n\n&#x65;xport FOO=bar\n\ndone"),
        ("import y from 'z'", "&#x69;mport y from 'z'"),
    ],
)
def test_line_opening_with_an_esm_keyword_kept_prose(text: str, expected: str) -> None:
    """MDX reads a line opening with ``import`` or ``export`` and a space as ESM, so its first letter is escaped."""
    assert escape_mdx_text(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("[a]: http://z\n\n[a]http://h/<x>", "[a]: http://z\n\n[a][][http://h/](http://h/)\\<x>"),
        ("[a]: http://z\n\n[a]\\: b", "[a]: http://z\n\n[a][]: b"),
    ],
)
def test_shortcut_reference_kept_a_reference_whatever_follows(text: str, expected: str) -> None:
    """A shortcut reference is written collapsed: a link or a colon after it cannot join it into another construct."""
    assert escape_mdx_text(text) == expected


def test_map_outside_code_fences_reads_every_fence_form() -> None:
    """The transform reaches the text around a tilde fence and never the fence."""
    assert map_outside_code_fences("a <x>\n~~~\nb\n~~~\nc", str.upper) == "A <X>\n~~~\nb\n~~~\nC"


def test_table_cell_reads_its_text_as_inline_only() -> None:
    """A cell holds no block: text that would open a definition or a quote on its own line is phrasing."""
    assert mdx_table_cell("[a]: <b>") == "\\[a]: \\<b>"
    assert mdx_table_cell("> `c <d>` <e>") == "> `c <d>` \\<e>"


def test_table_cell_escapes_pipe_in_and_out_of_code_span() -> None:
    """A cell is one line, its prose escaped, and every ``|`` escaped, in a code span too."""
    assert mdx_table_cell("`a|b`\n  <c|d>") == "`a\\|b` \\<c\\|d>"


def test_table_cell_backslash_before_a_pipe_ends_the_cell() -> None:
    """A backslash before a pipe escapes the backslash, so the pipe after it ends the cell, as the table reads it."""
    assert mdx_table_cell("a \\| b <c>") == "a \\\\ | b \\<c>"
    assert mdx_table_cell("") == ""


def test_table_cell_address_link_keeps_its_escaped_pipe() -> None:
    """In a cell the pipe of an address is escaped, in the link's text and in its URL."""
    assert mdx_table_cell("http://h/a|b<c>") == "[http://h/a\\\\\\|b](http://h/a\\\\\\|b)\\<c>"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("list[str] | None <x> {y}", "`list[str] \\| None <x> {y}`"),
        ("a`b", "``a`b``"),
    ],
)
def test_code_cell_is_one_code_span_with_its_pipe_escaped(value: str, expected: str) -> None:
    """A code cell is one code span, ``<``/``{`` raw, ``|`` escaped, its fence longer than any backtick run in it."""
    assert mdx_code_cell(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("a\nb", "`a b`"),
        ("a\r\nb", "`a b`"),
        ("a\n# b", "`a # b`"),
        ("a  b", "`a  b`"),
    ],
)
def test_code_cell_is_one_line_each_line_ending_one_space(value: str, expected: str) -> None:
    """A code cell is one line: each line ending is one space, as a code span renders it; other spaces are kept."""
    assert mdx_code_cell(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("a|b", "`a|b`"),
        ("a`b", "``a`b``"),
        ("<x> {y}", "`<x> {y}`"),
    ],
)
def test_code_span_in_prose_keeps_its_pipe_and_raw_characters(value: str, expected: str) -> None:
    """A prose code span is one code span, ``|``, ``<`` and ``{`` raw, its fence longer than any backtick run in it."""
    assert mdx_code_span(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("a\n\nb", "`a  b`"),
        ("a\r\n\r\nb", "`a  b`"),
        ("a\nb", "`a b`"),
    ],
)
def test_code_span_in_prose_is_one_line_each_line_ending_one_space(value: str, expected: str) -> None:
    """A prose code span is one line: each line ending is one space, as a code span renders it; no blank line in it."""
    assert mdx_code_span(value) == expected


def test_code_cell_keeps_an_even_backslash_run_before_a_pipe() -> None:
    """Two backslashes before a pipe are written as three, which the table reads back as two and the pipe."""
    assert mdx_code_cell("a\\\\|b") == "`a\\\\\\|b`"


@pytest.mark.parametrize("value", ["a\\|b", "a\\\\\\|b", ""])
def test_code_cell_the_site_cannot_read_back_raises(value: str) -> None:
    """A value no table cell's code span reads back as raises: an odd backslash run before a pipe, the empty value."""
    with pytest.raises(ValueError, match="reads back"):
        mdx_code_cell(value)


def test_code_span_the_site_cannot_read_back_raises() -> None:
    """The empty value is no code span in prose: it raises."""
    with pytest.raises(ValueError, match="reads back"):
        mdx_code_span("")


def test_escaper_without_node_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    """With no ``node`` on the ``PATH`` the escaper is not started: the call raises."""
    monkeypatch.setattr(mdx_escape.shutil, "which", lambda _name: None)
    with pytest.raises(RuntimeError, match="no `node` on PATH"):
        mdx_escape._escaper.__wrapped__()


def test_escaper_without_its_markdown_packages_installed_raises(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """With its Markdown packages not installed the escaper is not started: the call raises."""
    monkeypatch.setattr(mdx_escape, "_ESCAPER_DIR", tmp_path)
    with pytest.raises(RuntimeError, match="Markdown packages are not installed"):
        mdx_escape._escaper.__wrapped__()


def test_escaper_exiting_before_its_reply_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    """An escaper process that exits without a reply fails the call with its exit code."""
    process = subprocess.Popen(
        [sys.executable, "-c", "import sys; sys.stdin.readline(); sys.exit(3)"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    monkeypatch.setattr(mdx_escape, "_escaper", lambda: process)
    try:
        with pytest.raises(RuntimeError, match="exited with code 3 before it replied"):
            escape_mdx_text("a <b>")
    finally:
        mdx_escape._stop(process)


def test_escaper_error_reply_raises() -> None:
    """A request the escaper refuses fails the call with the escaper's error, never returns the text."""
    with pytest.raises(ValueError, match="unknown operation"):
        mdx_escape._ask("no-such-operation", "a <b>")
