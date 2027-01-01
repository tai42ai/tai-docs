#!/usr/bin/env python3
"""Tests for the check that the MDX escaper's Markdown packages are the ones the pinned Mintlify CLI installs::

uv run pytest scripts/test_check_mdx_escaper_pins.py
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import check_mdx_escaper_pins

LOCK = {
    "lockfileVersion": 3,
    "packages": {
        "": {"name": "escaper", "dependencies": {"micromark": "4.0.3", "micromark-extension-gfm": "3.0.0"}},
        "node_modules/micromark": {"version": "4.0.3", "dependencies": {"debug": "^4.0.0", "@types/debug": "^4.0.0"}},
        "node_modules/micromark-extension-gfm": {"version": "3.0.0", "dependencies": {"micromark": "^4.0.0"}},
        "node_modules/debug": {"version": "4.4.3", "dependencies": {"ms": "^2.1.3"}},
        "node_modules/ms": {"version": "2.1.3"},
        "node_modules/@types/debug": {"version": "4.1.13"},
    },
}


def _install(node_modules: Path, name: str, version: str, dependencies: dict[str, str] | None = None) -> Path:
    package = node_modules / name
    package.mkdir(parents=True)
    manifest = {"name": name, "version": version, "dependencies": dependencies or {}}
    (package / "package.json").write_text(json.dumps(manifest), encoding="utf-8")
    return package


def _mint_tree(root: Path) -> Path:
    """A hoisted install holding every package of ``LOCK`` at its locked version, beside mint and its page parser."""
    modules = root / "node_modules"
    _install(modules, "mint", "4.2.889", {"micromark": "^4.0.0"})
    _install(modules, "@mintlify/common", "1.0.1142", {"micromark": "^4.0.0"})
    for key, entry in LOCK["packages"].items():
        if key:
            _install(modules, key.removeprefix("node_modules/"), entry["version"], entry.get("dependencies"))
    return root


def test_tree_at_the_locked_versions_matches(tmp_path: Path) -> None:
    assert check_mdx_escaper_pins.compare_pins(LOCK, _mint_tree(tmp_path)) == ([], 5)


def test_declared_package_at_another_version_is_named(tmp_path: Path) -> None:
    root = _mint_tree(tmp_path)
    manifest = root / "node_modules" / "micromark-extension-gfm" / "package.json"
    manifest.write_text(json.dumps({"name": "micromark-extension-gfm", "version": "3.1.0"}), encoding="utf-8")
    mismatches, _ = check_mdx_escaper_pins.compare_pins(LOCK, root)
    assert mismatches == [
        "micromark-extension-gfm: the escaper locks 3.0.0, mint installs 3.1.0 at node_modules/micromark-extension-gfm"
    ]


def test_dependency_resolved_nearer_at_another_version_is_named(tmp_path: Path) -> None:
    root = _mint_tree(tmp_path)
    _install(root / "node_modules" / "micromark" / "node_modules", "debug", "4.3.0", {"ms": "^2.1.3"})
    mismatches, _ = check_mdx_escaper_pins.compare_pins(LOCK, root)
    assert mismatches == [
        "debug: the escaper locks 4.4.3, mint installs 4.3.0 at node_modules/micromark/node_modules/debug"
    ]


def test_copy_the_page_parser_resolves_nearer_is_the_one_compared(tmp_path: Path) -> None:
    root = _mint_tree(tmp_path)
    parser_modules = root / "node_modules" / "@mintlify" / "common" / "node_modules"
    _install(parser_modules, "micromark", "4.0.4", {"debug": "^4.0.0"})
    mismatches, _ = check_mdx_escaper_pins.compare_pins(LOCK, root)
    nested = "node_modules/@mintlify/common/node_modules/micromark"
    assert mismatches == [f"micromark: the escaper locks 4.0.3, mint installs 4.0.4 at {nested}"]


def test_copy_of_a_declared_package_the_page_parser_does_not_resolve_is_ignored(tmp_path: Path) -> None:
    root = _mint_tree(tmp_path)
    _install(root / "node_modules" / "mint" / "node_modules", "micromark", "4.0.4", {"debug": "^4.0.0"})
    assert check_mdx_escaper_pins.compare_pins(LOCK, root) == ([], 5)


def test_copy_of_a_dependency_the_chain_does_not_resolve_is_ignored(tmp_path: Path) -> None:
    root = _mint_tree(tmp_path)
    _install(root / "node_modules" / "mint" / "node_modules", "debug", "2.6.9")
    assert check_mdx_escaper_pins.compare_pins(LOCK, root) == ([], 5)


def test_declared_package_missing_from_the_tree_is_named(tmp_path: Path) -> None:
    root = _mint_tree(tmp_path)
    (root / "node_modules" / "micromark-extension-gfm" / "package.json").unlink()
    (root / "node_modules" / "micromark-extension-gfm").rmdir()
    mismatches, _ = check_mdx_escaper_pins.compare_pins(LOCK, root)
    assert mismatches == ["micromark-extension-gfm: the escaper locks 3.0.0, @mintlify/common resolves no copy"]


def test_dependency_missing_from_the_tree_is_named(tmp_path: Path) -> None:
    root = _mint_tree(tmp_path)
    (root / "node_modules" / "ms" / "package.json").unlink()
    mismatches, _ = check_mdx_escaper_pins.compare_pins(LOCK, root)
    assert mismatches == ["ms: the escaper locks 2.1.3, mint does not install it for node_modules/debug"]


def test_tree_without_the_page_parser_raises(tmp_path: Path) -> None:
    root = _mint_tree(tmp_path)
    (root / "node_modules" / "@mintlify" / "common" / "package.json").unlink()
    with pytest.raises(ValueError, match="no @mintlify/common"):
        check_mdx_escaper_pins.compare_pins(LOCK, root)


def test_main_fails_and_names_each_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lock = tmp_path / "package-lock.json"
    lock.write_text(json.dumps(LOCK), encoding="utf-8")
    monkeypatch.setattr(check_mdx_escaper_pins, "ESCAPER_LOCK", lock)
    root = _mint_tree(tmp_path / "mint")
    (root / "node_modules" / "ms" / "package.json").write_text(json.dumps({"version": "2.1.2"}), encoding="utf-8")
    assert check_mdx_escaper_pins.main([str(root)]) == 1
    assert "ms: the escaper locks 2.1.3, mint installs 2.1.2 at node_modules/ms" in capsys.readouterr().err


def test_main_passes_on_a_matching_tree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lock = tmp_path / "package-lock.json"
    unloaded = {"node_modules/lint-tool": {"version": "1.0.0", "dev": True}}
    lock.write_text(json.dumps({**LOCK, "packages": {**LOCK["packages"], **unloaded}}), encoding="utf-8")
    monkeypatch.setattr(check_mdx_escaper_pins, "ESCAPER_LOCK", lock)
    assert check_mdx_escaper_pins.main([str(_mint_tree(tmp_path / "mint"))]) == 0
    assert "escaper's 5 packages match what @mintlify/common loads" in capsys.readouterr().out


def test_main_fails_on_a_directory_holding_no_install(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="no node_modules"):
        check_mdx_escaper_pins.main([str(tmp_path)])


def test_lockfile_missing_a_dependency_it_names_raises(tmp_path: Path) -> None:
    lock = json.loads(json.dumps(LOCK))
    del lock["packages"]["node_modules/ms"]
    with pytest.raises(ValueError, match="resolves no copy of ms for node_modules/debug"):
        check_mdx_escaper_pins.compare_pins(lock, _mint_tree(tmp_path))
