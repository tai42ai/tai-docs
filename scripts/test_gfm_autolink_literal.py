#!/usr/bin/env python3
"""Tests for the markdown-it rule reading GFM autolink literals.

Runnable from this project::

    uv run pytest scripts/test_gfm_autolink_literal.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from markdown_it import MarkdownIt

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from gfm_autolink_literal import AUTOLINK_LITERAL, UNLINKED_ADDRESS_PREFIX, gfm_autolink_literal_plugin  # noqa: E402

_MARKDOWN = MarkdownIt("commonmark", {"html": False}).disable("autolink").use(gfm_autolink_literal_plugin)


def _literals(text: str) -> list[tuple[str, str]]:
    [inline] = _MARKDOWN.parseInline(text)
    return [
        (child.content, text[child.meta["source"][1] : child.meta["trail_end"]])
        for child in inline.children or []
        if child.type == AUTOLINK_LITERAL
    ]


@pytest.mark.parametrize(
    ("text", "literals"),
    [
        ("a http://h/{id} b", [("http://h/{id}", "")]),
        ("HTTPS://h.com/x.", [("HTTPS://h.com/x", ".")]),
        ("(www.h.com/{x})", [("www.h.com/{x}", ")")]),
        ("http://h/a(b)c), d", [("http://h/a(b)c", "),")]),
        ("http://h/x&amp;y", [("http://h/x&amp;y", "")]),
        ("http://h/x&amp; y", [("http://h/x", "&amp;")]),
        ("http://h/[x](u)", [("http://h/[x", "]")]),
        ("http://h/a`b ` c", [("http://h/a`b", "")]),
        ("1http://h/x _www.h.com", [("http://h/x", ""), ("www.h.com", "")]),
        ("\\_www.a@b.com/x", [("www.a@b.com/x", "")]),
        ("\\http://h/x \\a@b_www.c.com", [("http://h/x", "")]),
    ],
)
def test_address_literal_read_as_gfm_reads_it(text: str, literals: list[tuple[str, str]]) -> None:
    """An address runs to white space or ``<``, its trailing punctuation and an unopened ``)`` left out."""
    assert _literals(text) == literals


@pytest.mark.parametrize(
    ("text", "literals"),
    [
        ("http://h/<id>", [("http://h/", "")]),
        ("http://h/x.)<id>", [("http://h/x", ".)")]),
        ("http://h/x. <id>", [("http://h/x", ".")]),
    ],
)
def test_address_literal_records_where_its_trail_ends(text: str, literals: list[tuple[str, str]]) -> None:
    """The trailing punctuation runs to the ``<`` or white space that ends the address."""
    assert _literals(text) == literals


@pytest.mark.parametrize(
    "text",
    [
        "ahttp://h/x",
        "xwww.h.com",
        "http://",
        "http:///x",
        "http://_a_.b_",
        "www.",
        "ftp://h/x",
        "[a http://h/x",
        "[x [a](u) http://h/x",
        "www.a@b.com/x",
        "a@b_www.c.com/x",
        "a@x.http://h/x",
        "_www.a@b.com/x",
        "`c`www.a@b.com/x",
    ],
)
def test_no_address_literal_where_gfm_reads_none(text: str) -> None:
    """No address after a letter, without a host, inside an open label or inside an email address."""
    assert _literals(text) == []


@pytest.mark.parametrize(
    ("text", "prefixes"),
    [
        ("www._>", [((0, 4), "www.")]),
        ("see http://a_.b_ and https://x_.y_.z", [((4, 11), "http://"), ((21, 29), "https://")]),
        ("www.x.com http://{x}", []),
    ],
)
def test_unlinked_address_prefix_read(text: str, prefixes: list[tuple[tuple[int, int], str]]) -> None:
    """An address whose host GFM does not link has its prefix read apart; one with no host has none."""
    [inline] = _MARKDOWN.parseInline(text)
    children = inline.children or []
    assert [(child.meta["source"], child.content) for child in children if child.type == UNLINKED_ADDRESS_PREFIX] == (
        prefixes
    )


def test_link_label_ends_at_a_bracket_an_address_would_hold() -> None:
    """A label holds no literal, so its first ``]`` ends it even where an address would run past it."""
    [inline] = _MARKDOWN.parseInline("[a http://h/x]y](u)")
    assert [child.type for child in inline.children or []] == ["text"]


def test_address_literal_source_span_indexes_the_inline_source() -> None:
    """The ``source`` span is the literal's place in the inline text."""
    [inline] = _MARKDOWN.parseInline("see `c` www.h.com/x and http://h/y")
    spans = [child.meta["source"] for child in inline.children or [] if child.type == AUTOLINK_LITERAL]
    assert spans == [(8, 19), (24, 34)]
