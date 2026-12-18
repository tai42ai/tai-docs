"""Escaping Markdown text for the MDX pages the reference generators write.

MDX reads ``{`` as an expression and ``<`` as a tag everywhere except inside
code, where an entity would show as literal text, and a top-level block opening
with ``import`` or ``export`` as ESM. A Markdown parser finds the blocks, table
cells, fences and code spans: block markup and fences pass through verbatim,
code spans keep their text, and only the inline text outside them is escaped.
MDX reads a line opening with ``<`` as a tag even inside a code span, so a span
that runs over line breaks is written on one line, each break a space, as it
renders.
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Callable, Sequence

from markdown_it import MarkdownIt
from markdown_it.rules_block.table import escapedSplit
from markdown_it.rules_inline import StateInline, backtick
from markdown_it.token import Token

# A backslash escape is kept as written; a bare MDX character becomes an entity.
_MDX_CHARACTER = re.compile(r"\\[\s\S]|[{}<>]")
_ENTITIES = {"{": "&#123;", "}": "&#125;", "<": "&lt;", ">": "&gt;"}
_ESM_KEYWORD = re.compile(r"(?:import|export) ")


def _backtick_with_source(state: StateInline, silent: bool) -> bool:
    """Parse backticks as CommonMark does; a code span's token carries its ``(start, end)`` in the inline source."""
    start = state.pos
    count = len(state.tokens)
    if not backtick(state, silent):
        return False
    if len(state.tokens) > count and state.tokens[-1].type == "code_inline":
        state.tokens[-1].meta["source"] = (start, state.pos)
    return True


# HTML and autolinks off: escaping makes every ``<`` outside code text. Indented
# code off: MDX has none. Tables on: MDX reads GFM tables. Images off: an
# image's alt text is parsed apart from its block's source, so a code span there
# would carry no position in it.
_MARKDOWN = MarkdownIt("commonmark", {"html": False}).enable("table").disable(["code", "autolink", "image"])
_MARKDOWN.inline.ruler.at("backticks", _backtick_with_source)


def map_outside_code_fences(text: str, transform: Callable[[str], str]) -> str:
    """Return ``text`` with ``transform`` applied to every stretch outside its fenced blocks."""
    starts = [0]
    for line in text.split("\n"):
        starts.append(starts[-1] + len(line) + 1)
    out: list[str] = []
    last = 0
    for token in _MARKDOWN.parse(text):
        if token.type == "fence":
            first, end = _token_lines(token)
            fence_start, fence_end = starts[first], min(starts[end], len(text))
            out.append(transform(text[last:fence_start]))
            out.append(text[fence_start:fence_end])
            last = fence_end
    out.append(transform(text[last:]))
    return "".join(out)


def _token_lines(token: Token) -> tuple[int, int]:
    if token.map is None:
        raise ValueError(f"the Markdown parser gave a {token.type} token no source lines")
    first, end = token.map
    return first, end


def _escape_mdx_characters(text: str) -> str:
    return _MDX_CHARACTER.sub(lambda match: _ENTITIES.get(match.group(0), match.group(0)), text)


def _escape_esm_keyword(line: str) -> str:
    return f"&#{ord(line[0])};{line[1:]}" if _ESM_KEYWORD.match(line) else line


def _code_spans(children: Sequence[Token]) -> list[tuple[int, int]]:
    return [child.meta["source"] for child in children if child.type == "code_inline"]


def _escape_inline(source: str, children: Sequence[Token]) -> str:
    """Return inline ``source`` escaped outside its code spans, each span on one line."""
    out: list[str] = []
    last = 0
    for start, end in _code_spans(children):
        out.append(_escape_mdx_characters(source[last:start]))
        out.append(source[start:end].replace("\n", " "))
        last = end
    out.append(_escape_mdx_characters(source[last:]))
    return "".join(out)


def _escape_cell(source: str, children: Sequence[Token]) -> str:
    r"""Return a table cell's inline ``source`` escaped, every ``|`` as ``\|``.

    GFM splits a row at a bare ``|`` even inside a code span, so the pipe is
    escaped there too.
    """
    return _escape_inline(source, children).replace("|", "\\|")


def _escape_cell_text(text: str) -> str:
    """Return one table cell's ``text``, its surrounding blanks kept, escaped as :func:`_escape_cell` does."""
    source = text.strip()
    [inline] = _MARKDOWN.parseInline(source)
    start = text.index(source)
    return text[:start] + _escape_cell(source, inline.children or []) + text[start + len(source) :]


def _escape_table_row(line: str, cells: Sequence[Token]) -> str:
    """Return a table row's source ``line`` with each cell escaped and its pipes verbatim."""
    out: list[str] = []
    cursor = 0
    for cell in cells:
        # The parser reads a cell's ``\|`` as ``|``.
        source = cell.content.replace("|", "\\|")
        start = line.find(source, cursor)
        if start == -1:
            raise ValueError(
                f"the Markdown parser read a table cell {cell.content!r} that its row {line!r} does not hold"
            )
        out.append(line[cursor:start])
        out.append(_escape_cell(cell.content, cell.children or []))
        cursor = start + len(source)
    # The parser drops the cells past the header's count, which MDX still reads.
    gap, *extra = escapedSplit(line[cursor:])
    out.append(gap)
    out.extend("|" + _escape_cell_text(cell) for cell in extra)
    return "".join(out)


def _split_source_line(line: str, text: str, *, heading: bool) -> tuple[str, str]:
    """Return the block markup before and after ``text``, the inline text its source ``line`` holds."""
    body = text.lstrip(" \t")
    stripped = line.rstrip(" \t")
    ends = [len(line), len(stripped)]
    if heading:
        ends.append(len(stripped.rstrip("#").rstrip(" \t")))
    for end in ends:
        if line[:end].endswith(body):
            return line[: end - len(body)], line[end:]
    raise ValueError(f"the Markdown parser read inline text {text!r} that its source line {line!r} does not hold")


def _escape_inline_block(lines: Sequence[str], token: Token, *, heading: bool) -> list[str]:
    """Return the source ``lines`` an inline ``token`` covers, its text escaped and its block markup verbatim."""
    children = token.children or []
    spans = _code_spans(children)
    texts = token.content.split("\n")
    # A text line opens an output line unless the break before it lies inside a code span.
    opens = [0]
    offset = 0
    for index, text in enumerate(texts[:-1], start=1):
        offset += len(text)
        if not any(start < offset < end for start, end in spans):
            opens.append(index)
        offset += 1
    lasts = [index - 1 for index in opens[1:]] + [len(texts) - 1]
    out: list[str] = []
    for first, last, escaped in zip(opens, lasts, _escape_inline(token.content, children).split("\n"), strict=True):
        head, _ = _split_source_line(lines[first], texts[first], heading=heading)
        _, tail = _split_source_line(lines[last], texts[last], heading=heading)
        out.append(head + escaped.lstrip(" \t") + tail)
    return out


def escape_mdx_text(text: str) -> str:
    """Return Markdown ``text`` safe for MDX: block markup, fenced blocks and code spans verbatim."""
    lines = text.split("\n")
    tokens = _MARKDOWN.parse(text)
    top_level_starts = {_token_lines(token)[0] for token in tokens if token.level == 0 and token.nesting == 1}
    rows: dict[int, list[Token]] = {}
    edits: list[tuple[int, int, list[str]]] = []
    for opener, token in itertools.pairwise(tokens):
        if token.type != "inline":
            continue
        first, _ = _token_lines(token)
        if opener.type in {"th_open", "td_open"}:
            rows.setdefault(first, []).append(token)
            continue
        end = first + len(token.content.split("\n"))
        heading = opener.type == "heading_open" and opener.markup.startswith("#")
        edits.append((first, end, _escape_inline_block(lines[first:end], token, heading=heading)))
    edits += [(row, row + 1, [_escape_table_row(lines[row], cells)]) for row, cells in rows.items()]
    for first, end, replacement in sorted(edits, key=lambda edit: edit[0], reverse=True):
        if first in top_level_starts:
            replacement[0] = _escape_esm_keyword(replacement[0])
        lines[first:end] = replacement
    return "\n".join(lines)


def mdx_table_cell(text: str) -> str:
    r"""Return Markdown ``text`` as one MDX table cell: one line, escaped, every ``|`` as ``\|``."""
    return _escape_cell_text(" ".join(str(text).split()))


def mdx_code_cell(value: object) -> str:
    r"""Return ``value`` as one code span for an MDX table cell, its ``|`` as ``\|``."""
    return "`" + str(value).replace("|", "\\|") + "`"
