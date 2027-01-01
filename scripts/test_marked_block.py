#!/usr/bin/env python3
"""Tests for the replacement of a page's generated block.

Runnable standalone::

    uv run pytest scripts/test_marked_block.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from marked_block import markers, replace_marked_block  # noqa: E402

START, END = markers("demo-table")
OTHER_START, OTHER_END = markers("other-table")


def test_only_the_named_block_is_replaced() -> None:
    """The text around the block, another block of the page included, stays byte for byte."""
    other = f"{OTHER_START}\n\nKEPT\n\n{OTHER_END}"
    page = f"intro\n\n{START}\n\nOLD\n\n{END}\n\nprose\n\n{other}\n"
    assert replace_marked_block(page, "demo-table", "NEW") == (
        f"intro\n\n{START}\n\nNEW\n\n{END}\n\nprose\n\n{other}\n"
    )


@pytest.mark.parametrize(
    "page",
    ["no markers", f"{START} only", f"{END} only", f"{END}\nreversed\n{START}"],
    ids=["none", "start-only", "end-only", "reversed"],
)
def test_a_page_without_the_pair_in_order_fails_loud(page: str, capsys) -> None:
    """The exit is non-zero and names both markers."""
    with pytest.raises(SystemExit) as excinfo:
        replace_marked_block(page, "demo-table", "NEW")
    assert excinfo.value.code != 0
    err = capsys.readouterr().err
    assert START in err
    assert END in err
