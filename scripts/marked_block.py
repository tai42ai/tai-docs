"""The generated block of a hand-written page: what stands between its two markers.

A generator that owns one table of a page names it once; the START and END markers
follow from the name, and the rest of the page stays as it is written.
"""

from __future__ import annotations

import sys


def markers(name: str) -> tuple[str, str]:
    """The START and END markers of the block ``name``."""
    return f"{{/* GENERATED:{name} START */}}", f"{{/* GENERATED:{name} END */}}"


def replace_marked_block(page_text: str, name: str, content: str) -> str:
    """Return ``page_text`` with ``content`` between the markers of the block ``name``.

    Exits non-zero where a marker is missing or END stands before START.
    """
    start_marker, end_marker = markers(name)
    start = page_text.find(start_marker)
    end = page_text.find(end_marker)
    if start == -1 or end < start:
        print(f"marked_block: the page does not hold '{start_marker}' and then '{end_marker}'", file=sys.stderr)
        raise SystemExit(1)
    return f"{page_text[:start]}{start_marker}\n\n{content}\n\n{page_text[end:]}"
