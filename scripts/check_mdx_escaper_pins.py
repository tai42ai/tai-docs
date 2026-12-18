#!/usr/bin/env python3
"""Fail when the MDX escaper's parser is not the one the installed Mintlify CLI reads pages with.

Every copy of a package the escaper declares in mint's installed tree, and every
package such a copy resolves by Node's lookup, must be at the version the
escaper's lockfile resolves along the same dependency path::

    python3 scripts/check_mdx_escaper_pins.py <directory mint is installed in>

The directory is the one holding the ``node_modules`` mint's packages live in:
the ``--prefix`` of a local install, or the ``mint`` package of a global one.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterator
from pathlib import Path

ESCAPER_LOCK = Path(__file__).resolve().parent / "mdx_escape_micromark" / "package-lock.json"


def _package_dirs(node_modules: Path) -> Iterator[Path]:
    """Every package directory under ``node_modules``, nested installs included."""
    for entry in sorted(node_modules.iterdir()):
        if entry.name.startswith(".") or not entry.is_dir():
            continue
        packages = sorted(entry.iterdir()) if entry.name.startswith("@") else [entry]
        for package in packages:
            if (package / "package.json").is_file():
                yield package
            if (package / "node_modules").is_dir():
                yield from _package_dirs(package / "node_modules")


def _manifest(package: Path) -> dict:
    return json.loads((package / "package.json").read_text(encoding="utf-8"))


def _resolve_installed(name: str, start: Path, root: Path) -> Path | None:
    """The copy of ``name`` Node loads for a package at ``start``, looking no higher than ``root``."""
    for directory in (start, *start.parents):
        if directory.name != "node_modules":
            candidate = directory / "node_modules" / name
            if (candidate / "package.json").is_file():
                return candidate
        if directory == root:
            return None
    return None


def _resolve_locked(name: str, start: str, packages: dict) -> str:
    """The lockfile key of the copy of ``name`` Node loads for the package at key ``start``."""
    prefix = start
    while True:
        key = f"{prefix}/node_modules/{name}" if prefix else f"node_modules/{name}"
        if key in packages:
            return key
        if not prefix:
            raise ValueError(f"the escaper's lockfile resolves no copy of {name} for {start or 'its root'}")
        prefix = prefix.rsplit("/node_modules/", 1)[0] if "/node_modules/" in prefix else ""


def _installed_copies(root: Path) -> dict[str, list[Path]]:
    """Every installed copy under ``root``, by the package name Node looks it up by."""
    copies: dict[str, list[Path]] = {}
    for package in _package_dirs(root / "node_modules"):
        scope = package.parent.name
        name = f"{scope}/{package.name}" if scope.startswith("@") else package.name
        copies.setdefault(name, []).append(package)
    return copies


def _chain_mismatches(installed: Path, key: str, root: Path, packages: dict, seen: set[tuple[Path, str]]) -> list[str]:
    """The packages from the copy at ``installed`` down whose version differs from the lockfile's from ``key`` down."""
    if (installed, key) in seen:
        return []
    seen.add((installed, key))
    where = installed.relative_to(root).as_posix()
    locked = packages[key]["version"]
    version = _manifest(installed).get("version")
    if version != locked:
        return [f"{key.rsplit('node_modules/', 1)[1]}: the escaper locks {locked}, mint installs {version} at {where}"]
    mismatches: list[str] = []
    for dependency in packages[key].get("dependencies", {}):
        dependency_key = _resolve_locked(dependency, key, packages)
        dependency_dir = _resolve_installed(dependency, installed, root)
        if dependency_dir is None:
            locked_dependency = packages[dependency_key]["version"]
            mismatches.append(
                f"{dependency}: the escaper locks {locked_dependency}, mint does not install it for {where}"
            )
        else:
            mismatches += _chain_mismatches(dependency_dir, dependency_key, root, packages, seen)
    return mismatches


def pin_mismatches(lock: dict, root: Path) -> list[str]:
    """Each package of mint's tree under ``root`` the escaper's parsing chain reaches at another version."""
    packages = lock["packages"]
    copies = _installed_copies(root)
    seen: set[tuple[Path, str]] = set()
    mismatches: list[str] = []
    for name in packages[""].get("dependencies", {}):
        key = _resolve_locked(name, "", packages)
        found = copies.get(name, [])
        if not found:
            mismatches.append(f"{name}: the escaper locks {packages[key]['version']}, mint's tree holds no copy")
        for package in found:
            mismatches += _chain_mismatches(package, key, root, packages, seen)
    return mismatches


def main(argv: list[str] | None = None) -> int:
    """Compare the escaper's lockfile with mint's installed tree; exit 1 on any difference."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("mint_dir", type=Path, help="the directory holding mint's node_modules")
    root = parser.parse_args(argv).mint_dir.resolve()
    if not (root / "node_modules").is_dir():
        raise SystemExit(f"{root}: no node_modules, so no mint install to compare with")
    lock = json.loads(ESCAPER_LOCK.read_text(encoding="utf-8"))
    mismatches = pin_mismatches(lock, root)
    for mismatch in mismatches:
        print(mismatch, file=sys.stderr)
    if mismatches:
        return 1
    print(f"the MDX escaper's {len(lock['packages']) - 1} packages match mint's tree")
    return 0


if __name__ == "__main__":
    sys.exit(main())
