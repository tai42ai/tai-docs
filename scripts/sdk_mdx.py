"""RST docstring normalisation for the Python SDK reference generator.

Docstrings carry reStructuredText habits that Markdown renders wrongly: role
prefixes (``:class:`Foo```), the Sphinx ``~`` shorthand and setext section
titles. These are rewritten to plain Markdown outside fenced blocks, and the
page frontmatter is built here; ``gen_sdk`` keeps the griffe object model.
"""

from __future__ import annotations

import re

from mdx_escape import CODE_FENCE

# RST cross-reference roles (``:class:`Foo```) that appear in docstrings; strip
# the role prefix so the backtick span renders as plain inline code.
_RST_ROLE = re.compile(r":(?:class|mod|func|meth|obj|attr|data|exc|ref|term):(`)")
# Sphinx ``~pkg.mod.Name`` shorthand inside a code span -> just ``Name``.
_RST_TILDE = re.compile(r"`~([A-Za-z0-9_.]+)`")

# Shortest run of underline characters an RST setext heading uses.
_SETEXT_MIN = 3


def _tilde_last(match: re.Match) -> str:
    return "`" + match.group(1).rsplit(".", 1)[-1] + "`"


def _is_setext_underline(line: str) -> bool:
    """True for a line of only ``-`` or only ``=`` (length >= 3), a setext rule."""
    stripped = line.rstrip()
    return len(stripped) >= _SETEXT_MIN and (set(stripped) == {"-"} or set(stripped) == {"="})


def _rst_setext_to_bold(text: str) -> str:
    """Turn an RST setext heading into a bold run-in paragraph.

    A non-blank text line immediately followed by a line of only ``-`` or ``=``
    is an RST section title; it becomes ``**Title**`` on its own paragraph and
    the underline line is dropped, so it renders as emphasised text rather than
    a Markdown setext heading that would enter the page's on-page table of
    contents beside the SDK symbols. A dash/equals line that follows a blank
    line is a thematic break, not a heading — the non-blank-title test leaves it
    untouched. Callers pass fence-free, table-free prose; fenced blocks are
    split out before this runs, and a table's rule row carries pipes so it is
    never all-dashes.
    """
    lines = text.split("\n")
    out: list[str] = []
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        nxt = lines[i + 1] if i + 1 < n else ""
        if line.strip() and _is_setext_underline(nxt):
            if out and out[-1].strip():
                out.append("")
            out.append(f"**{line.strip()}**")
            out.append("")
            i += 2
            # A blank line already following the underline would double the one
            # just added; skip it so exactly one blank separates the heading.
            if i < n and not lines[i].strip():
                i += 1
            continue
        out.append(line)
        i += 1
    return "\n".join(out)


def normalize_rst(text: str) -> str:
    """Return docstring ``text`` as Markdown: roles, ``~`` shorthand and setext titles rewritten.

    Fenced blocks (```...```) pass through verbatim, so a dash line or a role in
    an example is never rewritten.
    """
    out: list[str] = []
    last = 0
    for fence in CODE_FENCE.finditer(text):
        out.append(_normalize_rst_stretch(text[last : fence.start()]))
        out.append(fence.group(0))
        last = fence.end()
    out.append(_normalize_rst_stretch(text[last:]))
    return "".join(out)


def _normalize_rst_stretch(text: str) -> str:
    """Normalise one fence-free stretch."""
    text = _rst_setext_to_bold(text)
    text = _RST_ROLE.sub(r"\1", text)
    return _RST_TILDE.sub(_tilde_last, text)


def frontmatter(title: str, description: str, icon: str) -> str:
    """Return the MDX frontmatter block for a page (title, description, icon)."""
    # Quote to keep YAML happy regardless of punctuation in the values.
    return f'---\ntitle: "{title}"\ndescription: "{description}"\nicon: "{icon}"\n---\n'
