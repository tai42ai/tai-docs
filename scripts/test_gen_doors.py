#!/usr/bin/env python3
"""Tests for the Doors page generator.

Runnable inside the tai42-skeleton virtualenv::

    cd tai42/core/skeleton && uv run pytest ../../../tai-docs/scripts/test_gen_doors.py

Guarantees: the page carries one table row per exported door in the registry's
order, each field in its column, and none for a door of the e2e suite's fake
items; an empty, malformed or incomplete registry is a
loud failure; a failed export leaves the page untouched.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import gen_doors  # noqa: E402


def _door(name: str, **fields: object) -> dict:
    door = {
        "name": name,
        "identity": "caller",
        "thread": "none",
        "may_start": [],
        "studio_page": None,
        "owner": "core.module",
    }
    door.update(fields)
    return door


def test_page_has_one_row_per_door_in_registry_order() -> None:
    doors = [
        _door("api:tools", thread="one-shot", may_start=["tool-run", "model-call"], studio_page="tools"),
        _door("schedule", identity="record", thread="session", owner="tai42/scheduling"),
    ]
    page = gen_doors.render_page(doors)

    assert page.startswith('---\ntitle: "Doors"')
    assert "## The identity rule" in page
    rows = [line for line in page.splitlines() if line.startswith(("| `api:tools`", "| `schedule`"))]
    assert rows == [
        "| `api:tools` | `caller` | `one-shot` | `tool-run`, `model-call` | `tools` | `core.module` |",
        "| `schedule` | `record` | `session` | — | — | `tai42/scheduling` |",
    ]


def test_page_leaves_out_the_doors_of_the_e2e_suites_fake_items(tmp_path, monkeypatch) -> None:
    page = tmp_path / "doors.mdx"
    monkeypatch.setattr(gen_doors, "PAGE", page)
    monkeypatch.setattr(gen_doors, "DOCS_ROOT", tmp_path)
    doors = [
        _door("api:tools"),
        _door("plugin:tai42/e2e-fake:public", owner="tai42/e2e-fake"),
        _door("schedule", owner="tai42/scheduling"),
    ]
    monkeypatch.setattr(
        gen_doors, "export_registry", lambda dest: dest.write_text(json.dumps({"doors": doors}), encoding="utf-8")
    )

    assert gen_doors.main() == 0
    written = page.read_text(encoding="utf-8")
    assert "tai42/e2e-fake" not in written
    assert "| `api:tools` |" in written
    assert "| `schedule` |" in written


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        json.dumps([]),
        json.dumps({"doors": []}),
        json.dumps({"doors": [{"name": "api:tools", "identity": "caller"}]}),
    ],
)
def test_bad_registry_fails_loud(text: str) -> None:
    with pytest.raises(gen_doors.GenerationError):
        gen_doors.validate_registry(text)


def test_failed_export_leaves_page_untouched(tmp_path, monkeypatch) -> None:
    page = tmp_path / "doors.mdx"
    page.write_text("kept\n", encoding="utf-8")
    monkeypatch.setattr(gen_doors, "PAGE", page)
    monkeypatch.setattr(gen_doors, "DOCS_ROOT", tmp_path)

    def _fail(dest: Path) -> None:
        raise gen_doors.GenerationError("export refused")

    monkeypatch.setattr(gen_doors, "export_registry", _fail)
    assert gen_doors.main() == 1
    assert page.read_text(encoding="utf-8") == "kept\n"
