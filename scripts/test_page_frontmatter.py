#!/usr/bin/env python3
"""Tests for the page frontmatter the reference generators write.

Runnable from this project::

    uv run pytest scripts/test_page_frontmatter.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from page_frontmatter import frontmatter  # noqa: E402


def test_frontmatter_values_read_back_exactly() -> None:
    """Quotes, backslashes and MDX characters in a value read back from the YAML as written."""
    title = 'The "stop" command'
    description = 'Stop `<id>` with {json}, a \\ path and "quotes".'
    block = frontmatter(title, description, "terminal")
    assert block.startswith("---\n")
    assert block.endswith("\n---\n")
    values = yaml.safe_load(block.removeprefix("---\n").removesuffix("---\n"))
    assert values == {"title": title, "description": description, "icon": "terminal"}
