#!/usr/bin/env python3
"""Tests for the Studio SDK reference generator.

Runnable directly (the pinned TypeDoc toolchain under
``scripts/studio_sdk_typedoc/`` and the tai-studio sources must be present)::

    python3 tai-docs/scripts/test_gen_studio_sdk.py

Also collectable by pytest.

Five guarantees are asserted:

1. Checklist coverage — every required public export renders as a heading with a
   signature, and the table-bearing ones (components, interfaces, functions with
   parameters) render a parameters/props table. A missing one is a loud failure,
   guarding against silent under-coverage.
2. Fail-loud — a no-public-exports input (and an empty TypeDoc project) makes the
   generator exit non-zero AND write no placeholder file, so a good reference is
   never overwritten with an empty one.
3. Entry-point order — modules follow the entry points' declared order, and a
   symbol exported by two entry points is documented under the first one.
4. Related types — a symbol's Related links include documented types from other
   packages it depends on.
5. Symlinked checkout — a tai-studio checkout reached through a symlink still
   yields one module per entry point.
"""

from __future__ import annotations

import functools
import tempfile
from pathlib import Path

import pytest

import gen_studio_sdk
from studio_sdk_ref import collect, config, pages
from studio_sdk_ref.errors import GenerationError
from studio_sdk_ref.typestr import collect_refs

# The tests share one rendering, and one of them writes a probe file into the Studio
# sources the others read: under pytest-xdist they run in one worker.
pytestmark = pytest.mark.xdist_group("typedoc")

# Required symbols whose section MUST carry a parameters/props table (functions
# with parameters, React components, and interfaces). Zero-argument functions and
# constants legitimately have no table, so they are left out of this stricter check.
REQUIRED_WITH_TABLE = [
    "SchemaForm",
    "ToolPicker",
    "ExtensionPicker",
    "ElicitationForm",
    "StructuredOutput",
    "PluginContext",
    "loadPlugin",
    "checkPluginApiVersion",
]


# Run and rendered once, shared across the coverage assertions (TypeDoc is slow-ish).
@functools.cache
def _project() -> dict:
    return collect.run_typedoc()


@functools.cache
def _render() -> tuple[dict[str, str], dict[str, list[str]], set[str]]:
    return pages.build_reference(_project())


def test_checklist_coverage() -> None:
    """Every required symbol appears as a heading; table-bearing ones get a table."""
    rendered_pages, _page_symbols, symbols = _render()

    missing = [s for s in config.REQUIRED_SYMBOLS if s not in symbols]
    assert not missing, f"required symbols absent from render: {missing}"

    all_text = "\n".join(rendered_pages.values())
    for sym in config.REQUIRED_SYMBOLS:
        assert f"## {sym}\n" in all_text, f"required symbol {sym!r} not rendered as a heading"
        # Every required symbol carries a signature code block, scoped to this
        # section (up to the next heading) so it can't match a later symbol's block.
        idx = all_text.index(f"## {sym}\n")
        rest = all_text[idx + 1 :]
        nxt = rest.find("\n## ")
        section = rest if nxt < 0 else rest[:nxt]
        assert "```ts" in section, f"required symbol {sym!r} has no signature code block"

    # The table-bearing required symbols render a parameters/props table.
    for sym in REQUIRED_WITH_TABLE:
        idx = all_text.index(f"## {sym}\n")
        # Slice up to the next symbol heading so the check is scoped to this section.
        rest = all_text[idx + 1 :]
        nxt = rest.find("\n## ")
        section = rest if nxt < 0 else rest[:nxt]
        assert "| Parameter |" in section or "| Prop |" in section or "| Property |" in section, (
            f"required symbol {sym!r} rendered without a params/props table"
        )

    required = len(config.REQUIRED_SYMBOLS)
    with_table = len(REQUIRED_WITH_TABLE)
    print(f"  checklist: all {required} required symbols present across {len(rendered_pages)} pages")
    print(f"            ({with_table} verified to carry a params/props table)")


def test_every_page_has_frontmatter() -> None:
    """Every generated page (index included) carries MDX frontmatter."""
    rendered_pages, _page_symbols, _symbols = _render()
    for slug, text in rendered_pages.items():
        assert text.startswith("---\n"), f"{slug}: missing frontmatter"
        head = text.split("---", 2)[1]
        for key in ("title:", "description:", "icon:"):
            assert key in head, f"{slug}: frontmatter missing {key}"
    assert "index" in rendered_pages, "index page not generated"
    print(f"  frontmatter: all {len(rendered_pages)} pages carry title/description/icon")


def test_fail_loud_empty_project() -> None:
    """An empty TypeDoc project -> GenerationError, nothing rendered."""
    empty = {"kind": config.KIND_PROJECT, "name": "@tai42/studio-sdk", "children": []}
    raised = False
    try:
        pages.build_reference(empty)
    except GenerationError:
        raised = True
    assert raised, "build_reference must raise on a project with no exports"
    print("  fail-loud (empty project): GenerationError raised, nothing rendered")


def test_fail_loud_no_public_exports(tmp_path: Path) -> None:
    """A real entry point with no public exports -> exit 1, no files written.

    Drives the FULL generator (TypeDoc + render + write guard) against a temp
    entry file that exports nothing, proving the fail-loud path never overwrites
    a good reference with an empty one."""
    probe = config.STUDIO_SDK_DIR / "src" / "__failloud_probe__.ts"
    probe.write_text("// A module with no public exports.\nexport {};\n", encoding="utf-8")

    original_ep = config.ENTRY_POINTS
    original_out = config.OUT_DIR
    config.ENTRY_POINTS = ["src/__failloud_probe__.ts"]
    config.OUT_DIR = tmp_path
    try:
        rc = gen_studio_sdk.main()
    finally:
        config.ENTRY_POINTS = original_ep
        config.OUT_DIR = original_out
        probe.unlink(missing_ok=True)

    assert rc == 1, "generator must exit non-zero when there are no public exports"
    written = list(tmp_path.glob("*.mdx"))
    assert not written, f"generator wrote placeholder files on failure: {written}"
    print("  fail-loud (no public exports): exit 1, no files written")


def test_fail_loud_missing_typedoc(tmp_path: Path) -> None:
    """A missing TypeDoc binary -> exit 1 before any write, no files written."""
    original_bin = config.TYPEDOC_BIN
    original_out = config.OUT_DIR
    config.TYPEDOC_BIN = tmp_path / "does-not-exist" / "typedoc"
    config.OUT_DIR = tmp_path
    try:
        rc = gen_studio_sdk.main()
    finally:
        config.TYPEDOC_BIN = original_bin
        config.OUT_DIR = original_out

    assert rc == 1, "generator must exit non-zero when the typedoc binary is missing"
    assert not list(tmp_path.glob("*.mdx")), "no files should be written when typedoc is absent"
    print("  fail-loud (missing typedoc): exit 1, no files written")


def test_modules_follow_entry_point_order() -> None:
    """TypeDoc hands back one module per entry point, in ``config.ENTRY_POINTS`` order."""
    modules = [m for m in _project().get("children", []) if m.get("kind") == config.KIND_MODULE]
    module_files = [m["sources"][0]["fileName"] for m in modules]
    assert len(module_files) == len(config.ENTRY_POINTS), module_files
    for module_file, entry_point in zip(module_files, config.ENTRY_POINTS, strict=True):
        assert module_file.endswith(entry_point), f"module order {module_files} != entry points {config.ENTRY_POINTS}"
    print(f"  module order: {module_files}")


def test_typedoc_runs_through_a_symlinked_studio_checkout(tmp_path: Path) -> None:
    """A tai-studio checkout reached through a symlink still yields one module per entry point."""
    real_sdk = tmp_path / "studio-checkout" / "packages" / "studio-sdk"
    (real_sdk / "src").mkdir(parents=True)
    config.studio_sdk_tsconfig(real_sdk).write_text(
        '{"compilerOptions": {"strict": true, "skipLibCheck": true}, "include": ["src"]}\n', encoding="utf-8"
    )
    for entry_point in config.ENTRY_POINTS:
        stem = Path(entry_point).stem
        (real_sdk / entry_point).parent.mkdir(exist_ok=True)
        (real_sdk / entry_point).write_text(f"export const {stem}Marker = 1;\n", encoding="utf-8")
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "tai-studio").symlink_to(tmp_path / "studio-checkout", target_is_directory=True)

    original_dir = config.STUDIO_SDK_DIR
    original_tsconfig = config.TSCONFIG
    config.STUDIO_SDK_DIR = config.studio_sdk_dir(workspace)
    config.TSCONFIG = config.studio_sdk_tsconfig(config.STUDIO_SDK_DIR)
    try:
        project = collect.run_typedoc()
    finally:
        config.STUDIO_SDK_DIR = original_dir
        config.TSCONFIG = original_tsconfig

    modules = [m for m in project.get("children", []) if m.get("kind") == config.KIND_MODULE]
    assert len(modules) == len(config.ENTRY_POINTS), [m.get("name") for m in modules]
    print("  symlinked checkout: one module per entry point")


def _module(name: str, *export_names: str) -> dict:
    return {
        "kind": config.KIND_MODULE,
        "name": name,
        "children": [{"id": i, "kind": config.KIND_INTERFACE, "name": n} for i, n in enumerate(export_names)],
    }


def test_symbol_exported_twice_documents_under_first_entry_point() -> None:
    """A symbol two entry points export is documented under the earlier entry point."""
    project = {
        "kind": config.KIND_PROJECT,
        "children": [_module("index", "Shared", "OnlyMain"), _module("host", "Shared", "OnlyHost")],
    }
    placed = {refl["name"]: module_name for refl, module_name in collect.enumerate_exports(project)}
    assert placed == {"Shared": "index", "OnlyMain": "index", "OnlyHost": "host"}, placed
    print("  shared export: documented under the first entry point")


def test_related_types_include_documented_dependency_types() -> None:
    """A reference to a type the SDK re-exports from a dependency is collected for its Related link."""
    refs: set[str] = set()
    collect_refs(
        {
            "type": "union",
            "types": [
                {"type": "reference", "name": "ReferenceHolder", "package": "@tai42/api-client"},
                {"type": "reference", "name": "PageProps", "package": "@tai42/studio-sdk"},
                {"type": "reference", "name": "T", "refersToTypeParameter": True},
            ],
        },
        refs,
    )
    assert refs == {"ReferenceHolder", "PageProps"}, refs
    print("  related types: dependency re-exports collected, type parameters skipped")


def main() -> int:
    print("test_gen_studio_sdk:")
    test_checklist_coverage()
    test_every_page_has_frontmatter()
    test_modules_follow_entry_point_order()
    with tempfile.TemporaryDirectory() as d:
        test_typedoc_runs_through_a_symlinked_studio_checkout(Path(d))
    test_symbol_exported_twice_documents_under_first_entry_point()
    test_related_types_include_documented_dependency_types()
    test_fail_loud_empty_project()
    with tempfile.TemporaryDirectory() as d:
        test_fail_loud_no_public_exports(Path(d))
    with tempfile.TemporaryDirectory() as d:
        test_fail_loud_missing_typedoc(Path(d))
    print("test_gen_studio_sdk: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
