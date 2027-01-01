#!/usr/bin/env python3
"""Tests for the reply-text table generator.

Runnable inside the tai42-skeleton virtualenv, where the declarations the generator
imports resolve::

    cd tai42/core/skeleton && uv run pytest ../../../tai-docs/scripts/test_gen_reply_texts.py

The committed page holds one row per platform code, a row shows the built-in text with
its plural forms and the values it may carry, and a page or a grouping the generator
cannot serve makes it exit non-zero and write nothing.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from tai42_contract.conversations import PluralForms, ReplyTextDeclaration

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import gen_reply_texts  # noqa: E402
from marked_block import markers, replace_marked_block  # noqa: E402


def _page(*groups: str) -> str:
    blocks = [
        f"**{group}**\n\nprose\n\n{start}\n\nOLD\n\n{end}\n"
        for group, (start, end) in ((g, markers(g)) for g in groups)
    ]
    return "intro\n\n" + "\n".join(blocks) + "\noutro\n"


def test_every_platform_code_has_one_row_in_the_page(tmp_path: Path, monkeypatch) -> None:
    """main() over the committed page writes each platform code once and leaves the prose as it is."""
    page = tmp_path / "conversation-bridge.mdx"
    page.write_text(gen_reply_texts.PAGE.read_text(encoding="utf-8"), encoding="utf-8")
    before = page.read_text(encoding="utf-8")
    monkeypatch.setattr(gen_reply_texts, "PAGE", page)

    assert gen_reply_texts.main() == 0

    after = page.read_text(encoding="utf-8")
    pairs = [markers(group) for group in gen_reply_texts.GROUPS]
    tables = "".join(after.partition(start)[2].partition(end)[0] for start, end in pairs)
    for code in gen_reply_texts.reply_codes.PLATFORM_REPLY_TEXTS:
        assert tables.count(f"\n| `{code}` | ") == 1
    for group in gen_reply_texts.GROUPS:
        before = replace_marked_block(before, group, "TABLE")
        after = replace_marked_block(after, group, "TABLE")
    assert after == before


def test_only_the_marked_blocks_are_replaced(tmp_path: Path, monkeypatch) -> None:
    """Headings and prose around the blocks stay; the old tables go."""
    page = tmp_path / "page.mdx"
    page.write_text(_page(*gen_reply_texts.GROUPS), encoding="utf-8")
    monkeypatch.setattr(gen_reply_texts, "PAGE", page)

    assert gen_reply_texts.main() == 0

    text = page.read_text(encoding="utf-8")
    assert "OLD" not in text
    assert text.startswith("intro\n\n**reply-texts-turn-table**\n\nprose\n\n")
    assert text.endswith("\noutro\n")


def test_a_row_shows_the_plural_forms() -> None:
    """The singular and the plural form stand in one cell."""
    declaration = ReplyTextDeclaration(
        code="few",
        description="Too few are chosen.",
        default=PluralForms({"one": "Choose {min} item", "other": "Choose {min} items"}),
        tokens=("min",),
        plural_token="min",  # noqa: S106 - a placeholder name, no secret
    )
    assert gen_reply_texts.render_table([declaration]).splitlines()[-1] == (
        "| `few` | Too few are chosen. | `Choose {min} item` / `Choose {min} items` |"
    )


def test_a_row_names_the_values_the_text_leaves_out() -> None:
    """A value the reply may carry and its built-in text does not hold is named after the text."""
    declaration = ReplyTextDeclaration(
        code="failed",
        description="It failed.",
        default="Try {when}.",
        tokens=("when", "reason"),
    )
    assert gen_reply_texts.render_table([declaration]).splitlines()[-1] == (
        "| `failed` | It failed. | `Try {when}.` (may carry `{reason}`) |"
    )


@pytest.mark.parametrize("broken", ["missing", "reversed"])
def test_a_page_without_a_groups_markers_is_left_untouched(broken: str, tmp_path: Path, monkeypatch) -> None:
    """A missing or reversed pair of markers, even the last one, exits non-zero and writes nothing."""
    *groups, last = gen_reply_texts.GROUPS
    original = _page(*groups)
    if broken == "reversed":
        original += "\n".join(reversed(markers(last)))
    page = tmp_path / "page.mdx"
    page.write_text(original, encoding="utf-8")
    monkeypatch.setattr(gen_reply_texts, "PAGE", page)

    with pytest.raises(SystemExit) as excinfo:
        gen_reply_texts.main()
    assert excinfo.value.code != 0
    assert page.read_text(encoding="utf-8") == original


def test_a_code_of_no_group_fails_loud(monkeypatch, capsys) -> None:
    """A platform code no table would show is refused by name."""
    groups = dict(gen_reply_texts.GROUPS)
    dropped = groups.pop("reply-texts-turn-table")
    monkeypatch.setattr(gen_reply_texts, "GROUPS", groups)

    with pytest.raises(SystemExit) as excinfo:
        gen_reply_texts.render_tables()
    assert excinfo.value.code != 0
    assert dropped[0].code in capsys.readouterr().err
