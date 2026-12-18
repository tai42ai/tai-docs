"""Escaping for the values the reference generators write into MDX table cells."""

from __future__ import annotations


def mdx_cell(text: str) -> str:
    """Escape a value for safe inclusion in a plain-text MDX table cell."""
    return (
        str(text)
        .replace("|", "\\|")
        .replace("{", "&#123;")
        .replace("}", "&#125;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def code_cell(text: str) -> str:
    """Wrap a value in an inline code span for an MDX table cell.

    Inside a code span MDX leaves ``{``/``}``/``<``/``>`` literal, so only the
    table delimiter ``|`` needs escaping.
    """
    return "`" + str(text).replace("|", "\\|") + "`"
