#!/usr/bin/env python3
"""Generate the tables of the platform's reply texts in ``reference/conversation-bridge.mdx``.

Every sentence the platform itself says to a person is declared once in
``tai42_skeleton.conversations.reply_codes``: its code, when a person reads it, its
built-in text and the values it may carry. This script imports those declarations
offline and rewrites ONLY the tables between their markers in the page, one table per
group of codes, leaving the hand-written headings and prose between them untouched.

Run it where ``tai42_skeleton`` resolves (the tai42-skeleton virtualenv)::

    cd tai42/core/skeleton && uv run python ../../../tai-docs/scripts/gen_reply_texts.py

Fail-loud contract: if the groups do not hold exactly the platform's codes, or the page
is missing a marker, this exits non-zero and writes nothing.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path

try:
    from tai42_contract.conversations import PluralForms, ReplyTextDeclaration
    from tai42_skeleton.conversations import reply_codes
except ImportError as exc:  # pragma: no cover - environment guard
    print(
        f"gen_reply_texts: the tai42_skeleton package is not importable ({exc}); "
        f"run inside the tai42-skeleton virtualenv.",
        file=sys.stderr,
    )
    raise SystemExit(1) from exc


SCRIPT_DIR = Path(__file__).resolve().parent
DOCS_ROOT = SCRIPT_DIR.parent
PAGE = DOCS_ROOT / "reference" / "conversation-bridge.mdx"

# The page's tables, each by the name of its marked block.
GROUPS: dict[str, Sequence[ReplyTextDeclaration]] = {
    "reply-texts-turn-table": reply_codes._TURN_REPLIES,
    "reply-texts-pairing-table": reply_codes._PAIRING_REPLIES,
    "reply-texts-question-table": reply_codes._QUESTION_REPLIES,
    "reply-texts-reason-table": reply_codes._REASON_REPLIES,
    "reply-texts-field-table": reply_codes._FIELD_REPLIES,
}

sys.path.insert(0, str(SCRIPT_DIR))

from marked_block import replace_marked_block  # noqa: E402
from mdx_escape import mdx_code_cell, mdx_table_cell  # noqa: E402


def built_in_text(declaration: ReplyTextDeclaration) -> str:
    """The table cell of a reply's built-in text: its plural forms, and the values it may carry but does not."""
    default = declaration.default
    texts = list(default.root.values()) if isinstance(default, PluralForms) else [default]
    cell = " / ".join(mdx_code_cell(text) for text in texts)
    unused = [f"{{{token}}}" for token in declaration.tokens if f"{{{token}}}" not in "".join(texts)]
    if unused:
        cell += f" (may carry {', '.join(mdx_code_cell(token) for token in unused)})"
    return cell


def render_table(declarations: Sequence[ReplyTextDeclaration]) -> str:
    """The table of one group, one row per code in the order it is declared."""
    lines = ["| Code | When a person reads it | Built-in text |", "| --- | --- | --- |"]
    lines.extend(
        f"| {mdx_code_cell(declaration.code)} | {mdx_table_cell(declaration.description)} "
        f"| {built_in_text(declaration)} |"
        for declaration in declarations
    )
    return "\n".join(lines)


def render_tables() -> dict[str, str]:
    """Every group's table by its block; exits non-zero where the groups do not hold exactly the platform's codes."""
    grouped = [declaration.code for declarations in GROUPS.values() for declaration in declarations]
    if not grouped or sorted(grouped) != sorted(reply_codes.PLATFORM_REPLY_TEXTS):
        print(
            "gen_reply_texts: the groups do not hold exactly the platform's codes: "
            f"{sorted(set(grouped) ^ set(reply_codes.PLATFORM_REPLY_TEXTS))}",
            file=sys.stderr,
        )
        raise SystemExit(1)
    return {block: render_table(declarations) for block, declarations in GROUPS.items()}


def main() -> int:
    """Refresh the reply-text tables in their page; return 0 on success, 1 on failure."""
    if not PAGE.is_file():
        print(f"gen_reply_texts: page not found at {PAGE}", file=sys.stderr)
        return 1

    page_text = PAGE.read_text(encoding="utf-8")
    for block, table in render_tables().items():
        page_text = replace_marked_block(page_text, block, table)
    PAGE.write_text(page_text, encoding="utf-8")

    print(f"gen_reply_texts: wrote {len(reply_codes.PLATFORM_REPLY_TEXTS)} reply texts into {PAGE.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
