"""Escaping Markdown text for the MDX pages the reference generators write.

MDX reads ``{`` as an expression and ``<`` as a tag everywhere except inside
code, where an entity would show as literal text. So fenced blocks and code
spans pass through verbatim, and only the text outside them is escaped.
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Callable

_CODE_FENCE = re.compile(r"^```.*?^```[ \t]*$", re.DOTALL | re.MULTILINE)
# A line that opens a block: blank, a list item, heading, block quote or rule.
_BLOCK_START = re.compile(r"[ \t]*(?:$|[-+*][ \t]|\d{1,9}[.)][ \t]|#{1,6}(?:[ \t]|$)|>|[-=*_]{3,}[ \t]*$)")
# A block that is one line: blank, a heading or a rule.
_ONE_LINE_BLOCK = re.compile(r"[ \t]*(?:$|#{1,6}(?:[ \t]|$)|[-=*_]{3,}[ \t]*$)")
# The backtick tokens of one block's inline Markdown, read left to right as
# CommonMark does: a backslash escape of a backslash or backtick; a code span, a
# backtick run closed by the next run of the same length; or a run no span
# closes. Only the code span holds text MDX escaping would change.
_BACKTICK_TOKEN = re.compile(r"\\[\\`]|(`+)(?!`).+?(?<!`)\1(?!`)|`+", re.DOTALL)


def _map_outside_matches(pattern: re.Pattern[str], text: str, transform: Callable[[str], str]) -> str:
    out: list[str] = []
    last = 0
    for match in pattern.finditer(text):
        out.append(transform(text[last : match.start()]))
        out.append(match.group(0))
        last = match.end()
    out.append(transform(text[last:]))
    return "".join(out)


def map_outside_code_fences(text: str, transform: Callable[[str], str]) -> str:
    """Return ``text`` with ``transform`` applied to every stretch outside its fenced blocks."""
    return _map_outside_matches(_CODE_FENCE, text, transform)


def _escape_mdx_characters(text: str) -> str:
    return text.replace("{", "&#123;").replace("}", "&#125;").replace("<", "&lt;").replace(">", "&gt;")


def _blocks(text: str) -> list[str]:
    """Split fence-free ``text`` into its blocks; no code span crosses from one to the next."""
    lines = text.split("\n")
    blocks = [[lines[0]]]
    for previous, line in itertools.pairwise(lines):
        if _ONE_LINE_BLOCK.match(previous) or _BLOCK_START.match(line):
            blocks.append([line])
        else:
            blocks[-1].append(line)
    return ["\n".join(block) for block in blocks]


def _escape_outside_code_spans(text: str) -> str:
    return "\n".join(_map_outside_matches(_BACKTICK_TOKEN, block, _escape_mdx_characters) for block in _blocks(text))


def escape_mdx_text(text: str) -> str:
    """Return Markdown ``text`` safe for MDX, its fenced blocks and code spans verbatim."""
    return map_outside_code_fences(text, _escape_outside_code_spans)


def mdx_table_cell(text: str) -> str:
    r"""Return Markdown ``text`` as one MDX table cell: one line, escaped, every ``|`` as ``\|``.

    GFM splits a row at a bare ``|`` even inside a code span, so the pipe is
    escaped there too.
    """
    return escape_mdx_text(" ".join(str(text).split())).replace("|", "\\|")


def mdx_code_cell(value: object) -> str:
    r"""Return ``value`` as one code span for an MDX table cell, its ``|`` as ``\|``."""
    return "`" + str(value).replace("|", "\\|") + "`"
