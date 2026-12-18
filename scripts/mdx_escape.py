"""Escaping Markdown text for the MDX pages the reference generators write.

MDX reads ``{`` as an expression and ``<`` as a tag everywhere except inside
code, where an entity would show as literal text. So fenced blocks and code
spans pass through verbatim, and only the text outside them is escaped.
"""

from __future__ import annotations

import re

CODE_FENCE = re.compile(r"^```.*?^```[ \t]*$", re.DOTALL | re.MULTILINE)
# CommonMark: a backtick run closes at the next run of the same length.
CODE_SPAN = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)", re.DOTALL)


def _escape_mdx_characters(text: str) -> str:
    return text.replace("{", "&#123;").replace("}", "&#125;").replace("<", "&lt;").replace(">", "&gt;")


def _escape_outside_code_spans(text: str) -> str:
    out: list[str] = []
    last = 0
    for span in CODE_SPAN.finditer(text):
        out.append(_escape_mdx_characters(text[last : span.start()]))
        out.append(span.group(0))
        last = span.end()
    out.append(_escape_mdx_characters(text[last:]))
    return "".join(out)


def escape_mdx_text(text: str) -> str:
    """Return Markdown ``text`` safe for MDX, its fenced blocks and code spans verbatim."""
    out: list[str] = []
    last = 0
    for fence in CODE_FENCE.finditer(text):
        out.append(_escape_outside_code_spans(text[last : fence.start()]))
        out.append(fence.group(0))
        last = fence.end()
    out.append(_escape_outside_code_spans(text[last:]))
    return "".join(out)


def mdx_table_cell(text: str) -> str:
    r"""Return Markdown ``text`` as one MDX table cell: one line, escaped, every ``|`` as ``\|``.

    GFM splits a row at a bare ``|`` even inside a code span, so the pipe is
    escaped there too.
    """
    return escape_mdx_text(" ".join(str(text).split())).replace("|", "\\|")


def mdx_code_cell(value: object) -> str:
    r"""Return ``value`` as one code span for an MDX table cell, its ``|`` as ``\|``."""
    return "`" + str(value).replace("|", "\\|") + "`"
