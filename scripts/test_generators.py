#!/usr/bin/env python3
"""Fail-loud tests for the reference generators.

Pins the "a broken generator FAILS, never writes a placeholder" contract:

  * gen_openapi rejects a spec that is not JSON, not OpenAPI 3.1, or has no
    paths, and never overwrites ``openapi.json`` when the emit fails.
  * gen_cli rejects an empty command tree, exits non-zero when extraction
    fails, and the real introspector exits non-zero when ``tai42-cli``
    cannot be imported (the "app can't be resolved" case).

Runs with plain ``python3 scripts/test_generators.py`` (no pytest needed); it is
also collectable by pytest.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gen_cli
import gen_openapi

SCRIPTS_DIR = Path(__file__).resolve().parent


def _raises(fn, exc=gen_openapi.GenerationError) -> bool:
    try:
        fn()
    except exc:
        return True
    return False


# --- gen_openapi -----------------------------------------------------------


def test_validate_spec_rejects_non_json():
    assert _raises(lambda: gen_openapi.validate_spec("not json {"))


def test_validate_spec_rejects_empty_object():
    assert _raises(lambda: gen_openapi.validate_spec("{}"))


def test_validate_spec_rejects_wrong_version():
    spec = json.dumps({"openapi": "3.0.0", "paths": {"/x": {}}})
    assert _raises(lambda: gen_openapi.validate_spec(spec))


def test_validate_spec_rejects_no_paths():
    spec = json.dumps({"openapi": "3.1.0", "paths": {}})
    assert _raises(lambda: gen_openapi.validate_spec(spec))


def test_validate_spec_accepts_valid():
    spec = json.dumps({"openapi": "3.1.0", "paths": {"/api/x": {"get": {}}}})
    parsed = gen_openapi.validate_spec(spec)
    assert parsed["openapi"] == "3.1.0"


def test_gen_openapi_leaves_output_untouched_on_failure():
    """A failed emit must not overwrite an existing openapi.json."""
    output = gen_openapi.OUTPUT
    before = output.read_bytes() if output.exists() else None
    original = gen_openapi.emit_spec

    def boom(_dest):
        raise gen_openapi.GenerationError("simulated emit failure")

    gen_openapi.emit_spec = boom
    try:
        assert gen_openapi.main() == 1
    finally:
        gen_openapi.emit_spec = original
    after = output.read_bytes() if output.exists() else None
    assert before == after


# --- gen_cli ---------------------------------------------------------------


def test_validate_tree_rejects_non_dict():
    assert _raises(lambda: gen_cli.validate_tree([]), gen_cli.GenerationError)


def test_validate_tree_rejects_missing_commands():
    assert _raises(lambda: gen_cli.validate_tree({"name": "tai"}), gen_cli.GenerationError)


def test_validate_tree_rejects_empty_commands():
    tree = {"name": "tai", "commands": []}
    assert _raises(lambda: gen_cli.validate_tree(tree), gen_cli.GenerationError)


def test_validate_tree_accepts_populated():
    tree = {"name": "tai", "commands": [{"name": "x"}]}
    assert gen_cli.validate_tree(tree) is tree


def test_params_tables_keep_code_span_cells_literal():
    """A metavar code-span cell keeps ``<str>`` literal; a description cell escapes it."""
    node = {
        "params": [
            {
                "kind": "argument",
                "name": "name",
                "metavar": "<name|id>",
                "required": True,
                "help": "The <name> to read.",
            },
            {
                "kind": "option",
                "opts": ["--data"],
                "secondary_opts": [],
                "metavar": "<str>",
                "required": False,
                "default": None,
                "help": "A {json} body.",
                "is_flag": False,
            },
        ]
    }
    lines = gen_cli._params_tables(node)
    assert "| `<name\\|id>` | The \\<name> to read. _(required)_ |" in lines
    assert "| `--data` `<str>` | A \\{json} body. |" in lines


def test_params_tables_write_an_empty_default_as_click_help_does():
    """An empty-string default is written ``""``, as click's help writes it; no code span holds the empty value."""
    node = {
        "params": [
            {
                "kind": "option",
                "opts": ["--description"],
                "secondary_opts": [],
                "metavar": "<str>",
                "required": False,
                "default": "",
                "help": "A description.",
                "is_flag": False,
            },
        ]
    }
    assert '| `--description` `<str>` | A description. _(default: `""`)_ |' in gen_cli._params_tables(node)


_HELP_WITH_CODE_SPANS = 'Stop it: ``tai session stop <id>``, body ``{"a":1}``, for <name>'
_HELP_ESCAPED = 'Stop it: `tai session stop <id>`, body `{"a":1}`, for \\<name>'


def test_params_tables_keep_code_spans_raw_in_description_cells():
    """A parameter help's code spans stay raw in its cell; its prose is escaped."""
    node = {
        "params": [
            {
                "kind": "argument",
                "name": "id",
                "metavar": "<id>",
                "required": True,
                "help": _HELP_WITH_CODE_SPANS,
            },
        ]
    }
    lines = gen_cli._params_tables(node)
    assert f"| `<id>` | {_HELP_ESCAPED} _(required)_ |" in lines


def test_render_node_keeps_code_spans_raw_in_help_paragraphs():
    """A command help's code spans stay raw in its paragraph; its prose is escaped."""
    node = {
        "path": ["tai", "session", "stop"],
        "usage": ["<id>"],
        "help": f"Stop a session.\n\n{_HELP_WITH_CODE_SPANS}",
        "params": [],
        "commands": [],
    }
    lines = gen_cli._render_node(node, 1)
    assert _HELP_ESCAPED in lines


_HELP_WITH_LINE_BREAKS = "Example: ``tai note add \\\n--text 'a\\d' \\\n--pinned``"
_HELP_ON_ONE_LINE = "Example: `tai note add --text 'a\\d' --pinned`"


def test_render_node_joins_an_example_at_the_shells_line_breaks():
    """An example a command's help breaks over lines is one command on one line; its other backslashes stay."""
    node = {
        "path": ["tai", "note", "add"],
        "usage": [],
        "help": f"Add a note.\n\n{_HELP_WITH_LINE_BREAKS}",
        "params": [],
        "commands": [],
    }
    assert _HELP_ON_ONE_LINE in gen_cli._render_node(node, 1)


def test_params_tables_join_an_example_at_the_shells_line_breaks():
    """An example a parameter's help breaks over lines is one command on one line; its other backslashes stay."""
    node = {
        "params": [
            {
                "kind": "argument",
                "name": "text",
                "metavar": "<text>",
                "required": True,
                "help": _HELP_WITH_LINE_BREAKS,
            },
        ]
    }
    assert f"| `<text>` | {_HELP_ON_ONE_LINE} _(required)_ |" in gen_cli._params_tables(node)


def test_page_description_carries_no_mdx_entities():
    """The frontmatter description is YAML, so ``<`` and ``{`` stay as written."""
    node = {
        "name": "stop",
        "short_help": "",
        "path": ["tai", "stop"],
        "usage": [],
        "help": 'Stop ``<id>`` with {json} and "quotes".',
        "params": [],
        "commands": [],
    }
    page = gen_cli.render_page(node)
    assert 'description: "Stop `<id>` with {json} and \\"quotes\\"."' in page


def test_gen_cli_returns_nonzero_when_extraction_fails():
    """When extraction raises, main() exits 1 and writes no pages / nav."""
    docs_before = gen_cli.DOCS_JSON.read_bytes()
    original = gen_cli.extract_tree

    def boom():
        raise gen_cli.GenerationError("simulated extraction failure")

    gen_cli.extract_tree = boom
    try:
        assert gen_cli.main() == 1
    finally:
        gen_cli.extract_tree = original
    assert gen_cli.DOCS_JSON.read_bytes() == docs_before


def test_introspector_fails_loud_without_tai42_cli():
    """The introspector exits non-zero when ``tai42-cli`` cannot be imported.

    Deterministic across environments: rather than relying on the ambient
    interpreter *not* having ``tai42-cli`` installed (false when the suite runs
    inside the skeleton venv), a finder reports ``tai42_cli`` as missing -- reproducing
    the real "app can't be resolved" failure mode regardless of what is installed.
    """
    introspect = SCRIPTS_DIR / "_cli_introspect.py"
    bootstrap = (
        "import runpy, sys\n"
        "class _Absent:\n"
        "    def find_spec(self, name, path=None, target=None):\n"
        "        if name == 'tai42_cli':\n"
        "            raise ModuleNotFoundError(f'No module named {name!r}', name=name)\n"
        "sys.meta_path.insert(0, _Absent())\n"
        "runpy.run_path(sys.argv[1], run_name='__main__')"
    )
    proc = subprocess.run(  # noqa: S603 - fixed argv, no shell, no untrusted input
        [sys.executable, "-c", bootstrap, str(introspect)],
        cwd=str(SCRIPTS_DIR),
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0, f"introspector must fail when tai42-cli is absent; stderr={proc.stderr}"
    assert proc.stdout.strip() == ""  # no placeholder tree emitted
    # Pin the *reason*: the missing-package contract fired, not an earlier
    # crash that would also be non-zero + empty stdout.
    assert "tai42-cli is not installed" in proc.stderr, f"expected the missing-package message; stderr={proc.stderr}"


def _run() -> int:
    tests = sorted((name, obj) for name, obj in globals().items() if name.startswith("test_") and callable(obj))
    failures = 0
    for name, fn in tests:
        try:
            fn()
        except Exception as exc:
            failures += 1
            print(f"FAIL {name}: {exc}")
        else:
            print(f"pass {name}")
    print(f"\n{len(tests) - failures}/{len(tests)} passed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(_run())
