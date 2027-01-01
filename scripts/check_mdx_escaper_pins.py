#!/usr/bin/env python3
"""Fail when the MDX escaper's Markdown packages are not the ones the installed Mintlify CLI reads pages with.

Each package the escaper declares, as Node resolves it for mint's page parser
``@mintlify/common``, and every package such a copy resolves in turn, must be
at the version the escaper's lockfile resolves along the same dependency path::

    python3 scripts/check_mdx_escaper_pins.py <directory mint is installed in>

The directory is the one holding the ``node_modules`` mint's packages live in:
the ``--prefix`` of a local install, or the ``mint`` package of a global one.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ESCAPER_LOCK = Path(__file__).resolve().parent / "mdx_escape_remark" / "package-lock.json"
PAGE_PARSER = "@mintlify/common"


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


def compare_pins(lock: dict, root: Path) -> tuple[list[str], int]:
    """Compare the escaper's chain with the packages mint's page parser under ``root`` loads.

    Returns each package found at another version, and how many of the lockfile's packages were compared.
    """
    packages = lock["packages"]
    parser = root / "node_modules" / PAGE_PARSER
    if not (parser / "package.json").is_file():
        raise ValueError(f"{root}: no {PAGE_PARSER}, so no page parser of mint to compare with")
    seen: set[tuple[Path, str]] = set()
    mismatches: list[str] = []
    for name in packages[""].get("dependencies", {}):
        key = _resolve_locked(name, "", packages)
        installed = _resolve_installed(name, parser, root)
        if installed is None:
            mismatches.append(f"{name}: the escaper locks {packages[key]['version']}, {PAGE_PARSER} resolves no copy")
        else:
            mismatches += _chain_mismatches(installed, key, root, packages, seen)
    return mismatches, len({key for _, key in seen})


def main(argv: list[str] | None = None) -> int:
    """Compare the escaper's lockfile with mint's installed tree; exit 1 on any difference."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    parser.add_argument("mint_dir", type=Path, help="the directory holding mint's node_modules")
    root = parser.parse_args(argv).mint_dir.resolve()
    if not (root / "node_modules").is_dir():
        raise SystemExit(f"{root}: no node_modules, so no mint install to compare with")
    lock = json.loads(ESCAPER_LOCK.read_text(encoding="utf-8"))
    mismatches, compared = compare_pins(lock, root)
    for mismatch in mismatches:
        print(mismatch, file=sys.stderr)
    if mismatches:
        return 1
    print(f"the MDX escaper's {compared} packages match what {PAGE_PARSER} loads")
    return 0


if __name__ == "__main__":
    sys.exit(main())
