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
from mdx_escape import escape_mdx_text, map_outside_code_fences, mdx_code_cell, mdx_table_cell  # noqa: E402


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


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("one `span\nover <x>` then <y>", "one `span over <x>` then &lt;y&gt;"),
        ("Call `a <b\n2. c>` now", "Call `a <b 2. c>` now"),
        ("Call `a\n<b` and {x}", "Call `a <b` and &#123;x&#125;"),
        ("> Call `a <b\n> c>` now", "> Call `a <b c>` now"),
        ("- item `a <b\n  c>` end", "- item `a <b c>` end"),
    ],
)
def test_code_span_over_line_breaks_put_on_one_line(text: str, expected: str) -> None:
    """A span that runs over line breaks is written on one line, each break a space, as it renders."""
    assert escape_mdx_text(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("> quoted <x>\n> more", "> quoted &lt;x&gt;\n> more"),
        ("Call `a <b\n  > c>` now", "Call `a &lt;b\n  > c&gt;` now"),
        ("# a <b> #", "# a &lt;b&gt; #"),
        ("Call `a <b\n-\nc>` now", "Call `a &lt;b\n-\nc&gt;` now"),
        ("Call `a <b\n==\nc>` now", "Call `a &lt;b\n==\nc&gt;` now"),
        ("Call `a <b\n    - c>` now", "Call `a &lt;b\n    - c&gt;` now"),
    ],
)
def test_block_markup_left_raw(text: str, expected: str) -> None:
    """Block quote markers, heading markers, setext underlines and a list MDX opens at any indent stay as written."""
    assert escape_mdx_text(text) == expected


def test_indented_line_escaped_as_prose() -> None:
    """MDX has no indented code block, so an indented line is prose and is escaped."""
    assert escape_mdx_text("x\n\n    a <b> {c}") == "x\n\n    a &lt;b&gt; &#123;c&#125;"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("~~~\n<x> {y}\n~~~\nafter <z>", "~~~\n<x> {y}\n~~~\nafter &lt;z&gt;"),
        ("````md\n```\n<x>\n```\n````\n<y>", "````md\n```\n<x>\n```\n````\n&lt;y&gt;"),
        ("- item <a>\n\n  ```\n  <x>\n  ```", "- item &lt;a&gt;\n\n  ```\n  <x>\n  ```"),
    ],
)
def test_every_fence_form_left_raw(text: str, expected: str) -> None:
    """A tilde fence, a longer backtick fence and a fence inside a list item pass through verbatim."""
    assert escape_mdx_text(text) == expected


def test_map_outside_code_fences_reads_every_fence_form() -> None:
    """The transform reaches the text around a tilde fence and never the fence."""
    assert map_outside_code_fences("a <x>\n~~~\nb\n~~~\nc", str.upper) == "A <X>\n~~~\nb\n~~~\nC"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "| a | b |\n| --- | --- |\n| `x <y | z>` | w |",
            "| a | b |\n| --- | --- |\n| `x &lt;y | z&gt;` | w |",
        ),
        (
            "  | `c <d>` | {e} \\| `f\\|g` |\n  |---|---|\n  | <h> | `i` |",
            "  | `c <d>` | &#123;e&#125; \\| `f\\|g` |\n  |---|---|\n  | &lt;h&gt; | `i` |",
        ),
        (
            "| a | b |\n| --- | --- |\n| x | `y|z <w>` {v} |",
            "| a | b |\n| --- | --- |\n| x | `y|z &lt;w&gt;` &#123;v&#125; |",
        ),
    ],
)
def test_table_cells_escaped_one_by_one(text: str, expected: str) -> None:
    """A GFM table splits its rows into cells first, so no code span runs from one cell into the next."""
    assert escape_mdx_text(text) == expected


def test_backslash_escape_left_as_written() -> None:
    """A backslash-escaped ``{`` or ``<`` already reads as the character; only a bare one is escaped."""
    assert escape_mdx_text("\\{x\\} and \\<y\\> \\\\{z}") == "\\{x\\} and \\<y\\> \\\\&#123;z&#125;"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Set it:\n\nexport FOO=bar\n\ndone", "Set it:\n\n&#101;xport FOO=bar\n\ndone"),
        ("import the file first", "&#105;mport the file first"),
        ("import y from 'z'", "&#105;mport y from 'z'"),
        ("x\nexport FOO=bar", "x\n&#101;xport FOO=bar"),
        ("| a |\n|---|\nimport x", "| a |\n|---|\n&#105;mport x"),
        ("| a |\n|---|\nimport | y", "| a |\n|---|\n&#105;mport | y"),
        ("| a |\n|---|\n| b |\nexport c {d}", "| a |\n|---|\n| b |\n&#101;xport c &#123;d&#125;"),
        ("- import a\n\n  export b", "- import a\n\n  export b"),
        ("> | a |\n> |---|\n> import x", "> | a |\n> |---|\n> import x"),
        ("| a |\n|---|\n  import x", "| a |\n|---|\n  import x"),
        ("```\nimport x\n```", "```\nimport x\n```"),
    ],
)
def test_import_or_export_opening_a_line_escaped(text: str, expected: str) -> None:
    """MDX reads a line opening with ``import`` or ``export`` and a space as ESM; indented or in code it is not."""
    assert escape_mdx_text(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("costs $5 and $x$", "costs &#36;5 and &#36;x&#36;"),
        ("$$\nx\n$$", "&#36;&#36;\nx\n&#36;&#36;"),
        ("`$x$` and $y$", "`$x$` and &#36;y&#36;"),
    ],
)
def test_dollar_escaped_outside_code(text: str, expected: str) -> None:
    """The site reads ``$`` as math, so a ``$`` outside code is a reference and one in a code span stays raw."""
    assert escape_mdx_text(text) == expected


def test_carriage_return_line_endings_read() -> None:
    """A CRLF line ending is a line ending: the prose escaped and a span over it put on one line."""
    assert escape_mdx_text("crlf <a>\r\nline `b\r\nc <d>` {e}") == "crlf &lt;a&gt;\r\nline `b c <d>` &#123;e&#125;"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("text http://h/{id} more", "text http://h/{id} more"),
        ("see https://h/x", "see https://h/x"),
        ("see www.x.com/{id}.", "see www.x.com/{id}."),
        ("a@b.com<x>", "a@b.com&lt;x&gt;"),
        ("[a] http://h/{x}", "[a] http://h/{x}"),
        ("<http://a`b> and `c <d>`", "&lt;http://a`b> and `c <d>`"),
        ("| a |\n|---|\n| [b | https://h/{id} <x> |", "| a |\n|---|\n| [b | https://h/{id} &lt;x&gt; |"),
    ],
)
def test_autolink_literal_the_escaped_text_reads_alike_left_as_written(text: str, expected: str) -> None:
    """GFM links a bare address with its characters undecoded, so one the escaped text reads alike stays raw."""
    assert escape_mdx_text(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "runs http://h/{id}/<s> {x}",
            "runs [http\\:\\/\\/h\\/\\{id\\}\\/](http\\:\\/\\/h\\/\\{id\\}\\/)&lt;s&gt; &#123;x&#125;",
        ),
        ("see www.x.com/a.<b>", "see [www\\.x\\.com\\/a](http\\:\\/\\/www\\.x\\.com\\/a).&lt;b&gt;"),
        ("_a http://h/x_<y>", "_a [http\\:\\/\\/h\\/x](http\\:\\/\\/h\\/x)_&lt;y&gt;"),
    ],
)
def test_autolink_literal_a_reference_extends_written_as_a_link(text: str, expected: str) -> None:
    """MDX reads a reference after an address as more of it, so the address is a link to the URL GFM gives it."""
    assert escape_mdx_text(text) == expected


def test_autolink_literal_link_keeps_code_spans_and_table_cells_as_they_were() -> None:
    """A backtick in the address is a reference, and a pipe stays bare in the text and leaves the URL."""
    assert (
        escape_mdx_text("see www.x.com/a`b|c.<d> e`")
        == "see [www\\.x\\.com\\/a&#96;b|c](http\\:\\/\\/www\\.x\\.com\\/a&#96;b&#124;c).&lt;d&gt; e`"
    )


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("!http://h/x<y>", "\\![http\\:\\/\\/h\\/x](http\\:\\/\\/h\\/x)&lt;y&gt;"),
        ("\\http://h/x<y>", "\\\\[http\\:\\/\\/h\\/x](http\\:\\/\\/h\\/x)&lt;y&gt;"),
        ("a ]http://h/x<y>", "a \\][http\\:\\/\\/h\\/x](http\\:\\/\\/h\\/x)&lt;y&gt;"),
    ],
)
def test_character_before_an_autolink_literal_link_escaped(text: str, expected: str) -> None:
    """Before the link's ``[``, a ``!`` would open an image, a backslash escape it and a ``]`` close a label."""
    assert escape_mdx_text(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("_a!_www.x.com/<z>", "_a!\\_[www\\.x\\.com\\/](http\\:\\/\\/www\\.x\\.com\\/)&lt;z&gt;"),
        ("a*http://h/y<w>*", "&#97;*[http\\:\\/\\/h\\/y](http\\:\\/\\/h\\/y)&lt;w&gt;*"),
        ("x~~http://h/u.<t>~~", "&#120;~~[http\\:\\/\\/h\\/u](http\\:\\/\\/h\\/u).&lt;t&gt;~~"),
        ("*http://h/x*<y>", "*[http\\:\\/\\/h\\/x](http\\:\\/\\/h\\/x)*&lt;y&gt;"),
    ],
)
def test_emphasis_next_to_an_autolink_literal_link_kept(text: str, expected: str) -> None:
    """A mark of the text next to the link stays text, and a letter before an opening mark is a reference."""
    assert escape_mdx_text(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("[a]: u\n\n[a]http://h/<x>", "[a]: u\n\n[a][][http\\:\\/\\/h\\/](http\\:\\/\\/h\\/)&lt;x&gt;"),
        ("[a]: u\n\n![a]http://h/<x>", "[a]: u\n\n![a][][http\\:\\/\\/h\\/](http\\:\\/\\/h\\/)&lt;x&gt;"),
    ],
)
def test_shortcut_reference_before_an_autolink_literal_link_collapsed(text: str, expected: str) -> None:
    """A shortcut reference the link follows would read the link's label as its own, so it is written collapsed."""
    assert escape_mdx_text(text) == expected


def test_address_the_escaped_text_alone_reads_has_its_first_letter_referenced() -> None:
    """An address GFM reads only once a ``>`` is a reference is no link: its first letter is a reference too."""
    assert escape_mdx_text("www._> and more") == "&#119;ww._&gt; and more"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("[a http://h/{x}](u)", "[a http://h/&#123;x&#125;](u)"),
        ("[a http://h/{x} b", "[a http://h/&#123;x&#125; b"),
        ("Ahttp://h/{x}", "Ahttp://h/&#123;x&#125;"),
        ("http://_a/{x}", "http://_a/&#123;x&#125;"),
        ("http://a_.b_<c>", "http://a_.b_&lt;c&gt;"),
    ],
)
def test_no_autolink_literal_where_gfm_reads_none(text: str, expected: str) -> None:
    """Inside a link label, after a letter or with no valid domain an address is prose and is escaped."""
    assert escape_mdx_text(text) == expected


def test_table_cell_reads_its_text_as_inline_only() -> None:
    """A cell holds no block: text that would open a definition or a quote on its own line is escaped."""
    assert mdx_table_cell("[a]: <b>") == "[a]: &lt;b&gt;"
    assert mdx_table_cell("> `c <d>` <e>") == "&gt; `c <d>` &lt;e&gt;"


def test_backslash_escaped_backtick_opens_no_span() -> None:
    """A backslash-escaped backtick is prose; an escaped backslash before a backtick is not an escape."""
    assert escape_mdx_text("a \\` b <c> `d`") == "a \\` b &lt;c&gt; `d`"
    assert escape_mdx_text("a \\\\`x <y>` b <c>") == "a \\\\`x <y>` b &lt;c&gt;"


def test_table_cell_escapes_pipe_in_and_out_of_code_span() -> None:
    """A cell is one line, its prose escaped, and every ``|`` escaped, in a code span too."""
    assert mdx_table_cell("`a|b`\n  <c|d>") == "`a\\|b` &lt;c\\|d&gt;"


def test_table_cell_address_link_keeps_its_escaped_pipe() -> None:
    """In a cell the pipe of an address is escaped, and the link written for it keeps it so."""
    assert mdx_table_cell("http://h/a|b<c>") == "[http\\:\\/\\/h\\/a\\\\\\|b](http\\:\\/\\/h\\/a\\\\&#124;b)&lt;c&gt;"


def test_code_cell_wraps_value_and_escapes_pipe() -> None:
    """A code cell is one backtick span with ``|`` escaped and ``<``/``{`` raw."""
    assert mdx_code_cell("list[str] | None <x> {y}") == "`list[str] \\| None <x> {y}`"


def test_escaper_without_node_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    """With no ``node`` on the ``PATH`` the escaper is not started: the call raises."""
    monkeypatch.setattr(mdx_escape.shutil, "which", lambda _name: None)
    with pytest.raises(RuntimeError, match="no `node` on PATH"):
        mdx_escape._escaper.__wrapped__()


def test_escaper_without_its_parser_installed_raises(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """With the parser's packages not installed the escaper is not started: the call raises."""
    monkeypatch.setattr(mdx_escape, "_ESCAPER_DIR", tmp_path)
    with pytest.raises(RuntimeError, match="parser is not installed"):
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
