"""Escaping Markdown text for the MDX pages the reference generators write.

The text is read as Markdown and written back by the site's own Markdown writer
with its MDX, GFM and math extensions, one Node process per Python process, so
the page renders the text as the Markdown does.
"""

from __future__ import annotations

import atexit
import functools
import json
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

_ESCAPER_DIR = Path(__file__).resolve().parent / "mdx_escape_remark"


@functools.cache
def _escaper() -> subprocess.Popen[str]:
    node = shutil.which("node")
    if node is None:
        raise RuntimeError("the MDX escaper needs Node.js: no `node` on PATH")
    if not (_ESCAPER_DIR / "node_modules").is_dir():
        raise RuntimeError(
            f"the MDX escaper's Markdown packages are not installed: run `npm --prefix {_ESCAPER_DIR} ci`"
        )
    process = subprocess.Popen(  # noqa: S603 - the Node.js found above, on this repo's escaper
        [node, str(_ESCAPER_DIR / "mdx_escape.mjs")],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    atexit.register(_stop, process)
    return process


def _stop(process: subprocess.Popen[str]) -> None:
    if process.stdin is not None:
        process.stdin.close()
    process.wait()


def _ask(operation: str, text: str) -> Any:
    process = _escaper()
    if process.stdin is None or process.stdout is None:
        raise RuntimeError("the MDX escaper was started without pipes")
    process.stdin.write(json.dumps({"op": operation, "text": text}) + "\n")
    process.stdin.flush()
    line = process.stdout.readline()
    if not line:
        raise RuntimeError(f"the MDX escaper exited with code {process.wait()} before it replied")
    reply = json.loads(line)
    if "error" in reply:
        raise ValueError(f"the MDX escaper refused {text!r}: {reply['error']}")
    return reply["result"]


def map_outside_code_fences(text: str, transform: Callable[[str], str]) -> str:
    """Return ``text`` with ``transform`` applied to every stretch outside its fenced blocks."""
    parts = _ask("fences", text)
    return "".join(transform(part) if index % 2 == 0 else part for index, part in enumerate(parts))


def escape_mdx_text(text: str) -> str:
    """Return Markdown ``text`` safe for MDX, rendering as the Markdown does."""
    return _ask("text", text)


def mdx_table_cell(text: str) -> str:
    r"""Return Markdown ``text`` as one MDX table cell: one line, escaped, every ``|`` as ``\|``."""
    return _ask("cell", str(text))


def mdx_code_span(value: object) -> str:
    """Return ``value`` as one code span in MDX prose, one line.

    Raises ``ValueError`` for a value the site cannot read back as that code span.
    """
    return _ask("code", str(value))


def mdx_code_cell(value: object) -> str:
    r"""Return ``value`` as one code span for an MDX table cell: one line, its ``|`` as ``\|``.

    Raises ``ValueError`` for a value the site cannot read back as that code span.
    """
    return _ask("code_cell", str(value))
