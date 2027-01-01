#!/usr/bin/env python3
"""Tests for the hand-written-reference drift-check.

Runnable from this project offline -- the valid-distribution set is read from the
committed ``plugins/_registry.json`` snapshot::

    uv run pytest scripts/test_check_docs_refs.py

Guarantees asserted:

1. A doc naming a real distribution, an installed ``tai42-*`` console script or a
   real repo passes.
2. A fabricated ``tai42-bogus`` distribution fails, naming its ``file:line``.
3. A bundled-plugin-env value that differs from the dist preset fails, and the
   block must name exactly the tracked bundled-plugin variables; a variable the
   bundle leaves for the operator to set (empty or required) ships no value and
   has no row.
4. The current committed tree passes (no reference drift).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import check_docs_refs  # noqa: E402
from _plugin_settings import BundledEnvNamespaces  # noqa: E402


def _dist_map() -> dict[str, str]:
    return check_docs_refs.load_distribution_map()


# --- distribution names ----------------------------------------------------


def test_real_distribution_passes() -> None:
    """A doc naming real distributions produces no problems."""
    dist_map = _dist_map()
    docs = [("fake/install.mdx", "Run `pip install tai42-skeleton` and `uv sync --extra toolbox` for tai42-toolbox.")]
    problems = check_docs_refs.check_distribution_names(docs, set(dist_map))
    assert problems == [], problems
    print("  real distribution names: no problems")


def test_console_script_name_passes() -> None:
    """A doc naming an installed tai42-* console script produces no problems."""
    scripts = check_docs_refs._console_script_names()
    assert "tai42-contract-schemas" in scripts, sorted(scripts)
    docs = [("fake/api.mdx", "The bundle is regenerated with `tai42-contract-schemas --out`.")]
    problems = check_docs_refs.check_distribution_names(docs, set(_dist_map()) | scripts)
    assert problems == [], problems
    print("  console script name: no problems")


def test_non_package_repository_name_passes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A page naming a tai42-* repository that ships no distribution produces no name problem."""
    dist_map = _dist_map()
    monkeypatch.setattr(check_docs_refs, "load_distribution_map", lambda _root: dist_map)
    (tmp_path / "page.mdx").write_text("Run `/plugin configure tai42@tai42-claude-plugin`.\n", encoding="utf-8")
    problems, _notes = check_docs_refs.evaluate(tmp_path, tmp_path)
    assert not [p for p in problems if "tai42-claude-plugin" in p], problems
    print("  non-package repository name: no problems")


def test_bogus_distribution_fails() -> None:
    """A fabricated tai42-bogus is flagged with its file:line."""
    dist_map = _dist_map()
    docs = [("fake/install.mdx", "line one\nRun `pip install tai42-bogus` here.\n")]
    problems = check_docs_refs.check_distribution_names(docs, set(dist_map))
    assert len(problems) == 1, problems
    assert problems[0].startswith("fake/install.mdx:2:"), problems[0]
    assert "tai42-bogus" in problems[0]
    print("  bogus distribution: flagged at file:line")


def test_logo_asset_not_mistaken_for_distribution() -> None:
    """The `/tai42-logo-icon.png` asset path is not read as a distribution name."""
    dist_map = _dist_map()
    docs = [("fake/deploy.mdx", 'PREFIXES=\'["/tai42-logo-icon.png", "/"]\'')]
    problems = check_docs_refs.check_distribution_names(docs, set(dist_map))
    assert problems == [], problems
    print("  logo asset path: not mistaken for a distribution")


def test_json_file_name_not_mistaken_for_distribution() -> None:
    """A `tai42-build.json` file name is not read as a distribution name."""
    dist_map = _dist_map()
    docs = [("fake/upgrades.mdx", "Every build carries its record, `<build>/tai42-build.json`.")]
    problems = check_docs_refs.check_distribution_names(docs, set(dist_map))
    assert problems == [], problems
    print("  json file name: not mistaken for a distribution")


def test_dot_file_name_not_mistaken_for_distribution() -> None:
    """A `.tai42-session` dot-file name is not read as a distribution name."""
    dist_map = _dist_map()
    docs = [("fake/sandbox.mdx", "SESSION_MARKER_NAME = '.tai42-session'")]
    problems = check_docs_refs.check_distribution_names(docs, set(dist_map))
    assert problems == [], problems
    print("  dot-file name: not mistaken for a distribution")


def test_vendor_annotation_not_mistaken_for_distribution() -> None:
    """`x-tai42-expression` is a JSON-Schema vendor annotation, not a distribution.

    The token is anchored at the start of its hyphenated word, so a longer
    identifier that merely ENDS in a distribution-shaped suffix never matches."""
    dist_map = _dist_map()
    docs = [("fake/api.mdx", "The field carries an `x-tai42-expression` annotation.")]
    problems = check_docs_refs.check_distribution_names(docs, set(dist_map))
    assert problems == [], problems
    print("  x-tai42-expression annotation: not mistaken for a distribution")


def test_slash_prefixed_bogus_distribution_flagged() -> None:
    """A slash-prefixed distribution token (e.g. inside a URL) is still detected —
    the exclusion is scoped to image assets, not to any leading slash."""
    dist_map = _dist_map()
    docs = [("fake/install.mdx", "See https://pypi.org/project/tai42-bogus for the package.")]
    problems = check_docs_refs.check_distribution_names(docs, set(dist_map))
    assert len(problems) == 1, problems
    assert "tai42-bogus" in problems[0], problems[0]
    print("  slash-prefixed bogus distribution: flagged")


# --- repo URLs -------------------------------------------------------------


def test_monorepo_url_passes() -> None:
    """The bare monorepo URL is genuinely recognized as the real repo."""
    docs = [("fake/x.mdx", "git clone https://github.com/tai42ai/tai42")]
    problems, notes = check_docs_refs.check_repo_urls(docs, workspace_root=Path("/nonexistent"))
    assert problems == [], problems
    assert notes == [], notes
    print("  monorepo root URL: recognized, no problems")


def test_monorepo_member_path_validated(tmp_path: Path) -> None:
    """With the monorepo checkout present, a member path is checked: a real one
    passes and a typo fails CLOSED with its file:line."""
    (tmp_path / "tai42" / "plugins" / "toolbox").mkdir(parents=True)

    good = [("fake/x.mdx", "See https://github.com/tai42ai/tai42/tree/main/plugins/toolbox")]
    problems, notes = check_docs_refs.check_repo_urls(good, workspace_root=tmp_path)
    assert problems == [], problems
    assert notes == [], notes

    bad = [("fake/x.mdx", "line one\nSee https://github.com/tai42ai/tai42/tree/main/plugins/toolbx\n")]
    problems, _ = check_docs_refs.check_repo_urls(bad, workspace_root=tmp_path)
    assert len(problems) == 1, problems
    assert problems[0].startswith("fake/x.mdx:2:"), problems[0]
    assert "plugins/toolbx" in problems[0]
    print("  monorepo member path: verified against checkout, typo flagged")


def test_monorepo_member_path_offline_notes() -> None:
    """Offline (no monorepo checkout) a member path notes, never fails —
    the checkout-present run verifies it."""
    docs = [("fake/x.mdx", "https://github.com/tai42ai/tai42/tree/main/core/skeleton")]
    problems, notes = check_docs_refs.check_repo_urls(docs, workspace_root=Path("/nonexistent"))
    assert problems == [], problems
    assert len(notes) == 1, notes
    assert "not present offline" in notes[0], notes
    print("  monorepo member path offline: noted, no failure")


def test_infra_repo_url_passes() -> None:
    """A known non-package repo (tai-distribution) resolves via the infra allowlist."""
    docs = [("fake/x.mdx", "See https://github.com/tai42ai/tai-distribution for the compose bundle.")]
    problems, notes = check_docs_refs.check_repo_urls(docs, workspace_root=Path("/nonexistent"))
    assert problems == [], problems
    assert notes == [], notes
    print("  infra repo URL: recognized via allowlist")


def test_bogus_repo_url_fails() -> None:
    """A typo'd/renamed standalone repo URL fails CLOSED with its file:line —
    neither a package repo, a known non-package repo, nor a present sibling."""
    docs = [("fake/x.mdx", "line one\ngit clone https://github.com/tai42ai/tai-skeltn\n")]
    problems, _ = check_docs_refs.check_repo_urls(docs, workspace_root=Path("/nonexistent"))
    assert len(problems) == 1, problems
    assert problems[0].startswith("fake/x.mdx:2:"), problems[0]
    assert "tai-skeltn" in problems[0]
    print("  bogus repo URL: flagged at file:line")


# --- core roster -----------------------------------------------------------


def _roster_doc(tokens: str) -> str:
    start = check_docs_refs.ROSTER_MARKER_START
    end = check_docs_refs.ROSTER_MARKER_END
    return f"line one\n{{/* {start} */}}\n{tokens}\n{{/* {end} */}}\n"


def test_requirement_names_strips_extras_and_pins() -> None:
    """Package names parse out of a requirements file, dropping extras and versions."""
    text = "# comment\ntai42-skeleton[toolbox,files]==0.3.1\ntai42-backend-arq==0.3.1\n\n"
    names = check_docs_refs._requirement_names(text)
    assert names == {"tai42-skeleton", "tai42-backend-arq"}, names
    print("  requirement names: extras and version pins stripped")


def test_matching_roster_passes(tmp_path: Path) -> None:
    """A roster block naming exactly the pinned set produces no problems."""
    (tmp_path / "tai-distribution" / "docker").mkdir(parents=True)
    (tmp_path / "tai-distribution" / "docker" / "pypi-requirements.txt").write_text(
        "tai42-skeleton[toolbox,files]==0.3.1\ntai42-backend-arq==0.3.1\n"
    )
    docs = [("self-hosted/index.mdx", _roster_doc("`tai42-skeleton` and `tai42-backend-arq`"))]
    problems, _ = check_docs_refs.check_core_roster(docs, workspace_root=tmp_path)
    assert problems == [], problems
    print("  matching roster: no problems")


def test_roster_missing_and_extra_flagged(tmp_path: Path) -> None:
    """A roster that drops a bundled package and adds a non-bundled one flags both."""
    (tmp_path / "tai-distribution" / "docker").mkdir(parents=True)
    (tmp_path / "tai-distribution" / "docker" / "pypi-requirements.txt").write_text(
        "tai42-skeleton==0.3.1\ntai42-backend-arq==0.3.1\n"
    )
    docs = [("self-hosted/index.mdx", _roster_doc("`tai42-skeleton` and `tai42-channel-slack`"))]
    problems, _ = check_docs_refs.check_core_roster(docs, workspace_root=tmp_path)
    assert len(problems) == 2, problems
    assert any("tai42-backend-arq" in p and "missing" in p for p in problems), problems
    assert any("tai42-channel-slack" in p and "does NOT bundle" in p for p in problems), problems
    print("  roster drift: missing and extra packages both flagged")


def test_absent_roster_block_fails(tmp_path: Path) -> None:
    """A present requirements file with no roster block in the docs is drift."""
    (tmp_path / "tai-distribution" / "docker").mkdir(parents=True)
    (tmp_path / "tai-distribution" / "docker" / "pypi-requirements.txt").write_text("tai42-skeleton==0.3.1\n")
    docs = [("self-hosted/index.mdx", "no markers here\n")]
    problems, _ = check_docs_refs.check_core_roster(docs, workspace_root=tmp_path)
    assert len(problems) == 1, problems
    assert "no core-roster block" in problems[0], problems[0]
    print("  absent roster block: flagged")


def test_absent_requirements_notes_not_fails() -> None:
    """Offline (no tai-distribution checkout) the roster check notes, never fails."""
    docs = [("self-hosted/index.mdx", _roster_doc("`tai42-skeleton`"))]
    problems, notes = check_docs_refs.check_core_roster(docs, workspace_root=Path("/nonexistent"))
    assert problems == [], problems
    assert len(notes) == 1, notes
    assert "not present offline" in notes[0], notes
    print("  absent requirements: offline note, no failure")


# --- bundled-plugin env presets --------------------------------------------


def _bundled_env_doc(rows: list[tuple[str, str, str]]) -> str:
    start = check_docs_refs.BUNDLED_PLUGIN_ENV_MARKER_START
    end = check_docs_refs.BUNDLED_PLUGIN_ENV_MARKER_END
    body = "\n".join(f"| `{pkg}` | `{var}` | `{value}` |" for pkg, var, value in rows)
    return f"line one\n{{/* {start} */}}\n| a | b | c |\n{body}\n{{/* {end} */}}\n"


def _write_dist_env(tmp_path: Path, compose: str, env_example: str) -> None:
    compose_dir = tmp_path / "tai-distribution" / "compose"
    compose_dir.mkdir(parents=True)
    (compose_dir / "docker-compose.yml").write_text(compose)
    (compose_dir / ".env.example").write_text(env_example)


_FIXTURE_COMPOSE = (
    "x-tai-app-env: &tai-app-env\n"
    "  ARQ_REDIS_URL: redis://redis:6379/0\n"
    '  SANDBOX_DOCKER_HOST: "${SANDBOX_DOCKER_HOST:-}"\n'
    '  SANDBOX_LOCAL_ROOT: "${SANDBOX_LOCAL_ROOT:-}"\n'
    "services:\n"
    "  serve:\n"
    "    image: x\n"
    "    environment:\n"
    "      <<: *tai-app-env\n"
    "      SANDBOX_DOCKER_NETFILTER_IMAGE: docker:dind-rootless\n"
)
_FIXTURE_ENV = (
    "# comment\nSANDBOX_DOCKER_HOST=tcp://sandbox-engine:2376\nSANDBOX_LOCAL_ROOT=/var/lib/tai-sandbox-local\n"
)

# Synthetic bundled-plugin namespaces (the registry prefixes the real derivation
# reads) injected into the check so these tests never touch the live registry.
_FIXTURE_NAMESPACES = BundledEnvNamespaces(
    prefixes=frozenset({"ARQ_", "SANDBOX_DOCKER_", "SANDBOX_LOCAL_"}),
    env_vars=frozenset(),
)

_MATCHING_ROWS = [
    ("tai42-backend-arq", "ARQ_REDIS_URL", "redis://redis:6379/0"),
    ("tai42-sandbox-docker", "SANDBOX_DOCKER_HOST", "tcp://sandbox-engine:2376"),
    ("tai42-sandbox-docker", "SANDBOX_DOCKER_NETFILTER_IMAGE", "docker:dind-rootless"),
    ("tai42-sandbox-local", "SANDBOX_LOCAL_ROOT", "/var/lib/tai-sandbox-local"),
]


def _check(docs: list[tuple[str, str]], tmp_path: Path) -> tuple[list[str], list[str]]:
    """Run the bundled-plugin-env check with the synthetic namespaces injected."""
    return check_docs_refs.check_bundled_plugin_env(docs, workspace_root=tmp_path, namespaces=_FIXTURE_NAMESPACES)


def test_compose_env_presets_merges_anchor_and_services() -> None:
    """The preset reader resolves a literal and a ``${VAR:-default}``, leaves out a
    key that sets no value (``${VAR:?msg}``, an empty default, an empty literal), and
    merges each service's own ``environment`` block over the shared anchor."""
    presets = check_docs_refs._compose_env_presets(
        _FIXTURE_COMPOSE.replace(
            "  SANDBOX_LOCAL_ROOT:",
            '  POSTGRES_PASSWORD: "${POSTGRES_PASSWORD:?set it}"\n'
            '  ARQ_QUEUE: "${ARQ_QUEUE:-default}"\n'
            '  ARQ_EMPTY: ""\n'
            "  SANDBOX_LOCAL_ROOT:",
        )
    )
    assert presets == {
        "ARQ_REDIS_URL": "redis://redis:6379/0",
        "ARQ_QUEUE": "default",
        # From serve's own environment block, merged over the anchor.
        "SANDBOX_DOCKER_NETFILTER_IMAGE": "docker:dind-rootless",
    }
    print("  compose env presets: anchor + service env merged, valueless keys left out")


def test_compose_env_presets_conflicting_service_values_raise() -> None:
    """A key two services set to disagreeing values is a source ambiguity and raises."""
    compose = (
        "x-tai-app-env: &tai-app-env\n"
        "  ARQ_REDIS_URL: redis://redis:6379/0\n"
        "services:\n"
        "  serve:\n"
        "    environment:\n"
        "      <<: *tai-app-env\n"
        '      KNOB: "1"\n'
        "  backend:\n"
        "    environment:\n"
        "      <<: *tai-app-env\n"
        '      KNOB: "2"\n'
    )
    with pytest.raises(RuntimeError, match="conflicting values"):
        check_docs_refs._compose_env_presets(compose)
    print("  compose env presets: conflicting service values raise")


def test_env_example_parse_skips_comments() -> None:
    """The env-template parse records uncommented ``KEY=value`` and skips comments and
    empty values."""
    values = check_docs_refs._parse_env_example("# skip me\nSANDBOX_LOCAL_ROOT=/var/lib/tai-sandbox-local\nEMPTY=\n")
    assert values == {"SANDBOX_LOCAL_ROOT": "/var/lib/tai-sandbox-local"}
    print("  env template: comments and empty values skipped")


def test_bundled_plugin_env_matching_passes(tmp_path: Path) -> None:
    """A block matching the dist presets (env-template value winning over the anchor
    default, plus the netfilter image from a service block) produces no problems."""
    _write_dist_env(tmp_path, _FIXTURE_COMPOSE, _FIXTURE_ENV)
    docs = [("self-hosted/index.mdx", _bundled_env_doc(_MATCHING_ROWS))]
    problems, notes = _check(docs, tmp_path)
    assert problems == [], problems
    assert notes == [], notes
    print("  matching bundled-plugin-env: no problems")


def test_bundled_plugin_env_value_drift_flagged(tmp_path: Path) -> None:
    """A documented value that differs from the dist value is flagged (docs->source)."""
    _write_dist_env(tmp_path, _FIXTURE_COMPOSE, _FIXTURE_ENV)
    rows = list(_MATCHING_ROWS)
    rows[0] = ("tai42-backend-arq", "ARQ_REDIS_URL", "redis://wrong:6379/0")
    docs = [("self-hosted/index.mdx", _bundled_env_doc(rows))]
    problems, _ = _check(docs, tmp_path)
    assert len(problems) == 1, problems
    assert "ARQ_REDIS_URL" in problems[0], problems[0]
    assert "!=" in problems[0], problems[0]
    print("  bundled-plugin-env value drift: flagged")


def test_bundled_plugin_env_missing_var_flagged(tmp_path: Path) -> None:
    """A preset in a bundled prefix that the table omits is flagged (source->docs)."""
    _write_dist_env(tmp_path, _FIXTURE_COMPOSE, _FIXTURE_ENV)
    docs = [("self-hosted/index.mdx", _bundled_env_doc(_MATCHING_ROWS[:2]))]
    problems, _ = _check(docs, tmp_path)
    assert any("missing" in p and "SANDBOX_LOCAL_ROOT" in p for p in problems), problems
    print("  bundled-plugin-env missing var: flagged")


def test_bundled_plugin_env_new_preset_under_bundled_prefix_flagged_missing(tmp_path: Path) -> None:
    """A preset ADDED to the compose for a bundled prefix, absent from the table, is
    flagged missing — the expected set follows the bundle, not a hand-kept list."""
    compose = _FIXTURE_COMPOSE.replace(
        "  ARQ_REDIS_URL: redis://redis:6379/0\n",
        "  ARQ_REDIS_URL: redis://redis:6379/0\n  ARQ_EXTRA: on\n",
    )
    _write_dist_env(tmp_path, compose, _FIXTURE_ENV)
    docs = [("self-hosted/index.mdx", _bundled_env_doc(_MATCHING_ROWS))]
    problems, _ = _check(docs, tmp_path)
    assert any("missing" in p and "ARQ_EXTRA" in p for p in problems), problems
    print("  bundled-plugin-env new preset under bundled prefix: flagged missing")


def test_bundled_plugin_env_extra_var_flagged(tmp_path: Path) -> None:
    """A table row for a variable outside every bundled prefix is flagged extra."""
    _write_dist_env(tmp_path, _FIXTURE_COMPOSE, _FIXTURE_ENV)
    rows = [*_MATCHING_ROWS, ("tai42-mystery", "MYSTERY_VAR", "x")]
    docs = [("self-hosted/index.mdx", _bundled_env_doc(rows))]
    problems, _ = _check(docs, tmp_path)
    assert any("presets no value for" in p and "MYSTERY_VAR" in p for p in problems), problems
    print("  bundled-plugin-env extra var: flagged")


_REQUIRED_HOST_COMPOSE = _FIXTURE_COMPOSE.replace(
    '"${SANDBOX_DOCKER_HOST:-}"', '"${SANDBOX_DOCKER_HOST:?set SANDBOX_DOCKER_HOST}"'
)
_EMPTY_HOST_ENV = _FIXTURE_ENV.replace("SANDBOX_DOCKER_HOST=tcp://sandbox-engine:2376\n", "SANDBOX_DOCKER_HOST=\n")
_ROWS_WITHOUT_HOST = [row for row in _MATCHING_ROWS if row[1] != "SANDBOX_DOCKER_HOST"]


@pytest.mark.parametrize(
    "compose",
    [_FIXTURE_COMPOSE, _REQUIRED_HOST_COMPOSE],
    ids=["empty-default", "required"],
)
def test_bundled_plugin_env_operator_set_var_is_no_preset(tmp_path: Path, compose: str) -> None:
    """A bundled-namespace variable the bundle leaves for the operator (empty in the
    env template, and an empty default or required in compose) ships no value: the
    block passes without its row."""
    _write_dist_env(tmp_path, compose, _EMPTY_HOST_ENV)
    docs = [("self-hosted/index.mdx", _bundled_env_doc(_ROWS_WITHOUT_HOST))]
    problems, _ = _check(docs, tmp_path)
    assert problems == [], problems
    print("  bundled-plugin-env operator-set var: no preset, passes without its row")


@pytest.mark.parametrize(
    "compose",
    [_FIXTURE_COMPOSE, _REQUIRED_HOST_COMPOSE],
    ids=["empty-default", "required"],
)
def test_bundled_plugin_env_operator_set_var_row_flagged(tmp_path: Path, compose: str) -> None:
    """A row for a variable the bundle ships no value for is flagged, naming it."""
    _write_dist_env(tmp_path, compose, _EMPTY_HOST_ENV)
    docs = [("self-hosted/index.mdx", _bundled_env_doc(_MATCHING_ROWS))]
    problems, _ = _check(docs, tmp_path)
    assert len(problems) == 1, problems
    assert "presets no value for" in problems[0], problems[0]
    assert "SANDBOX_DOCKER_HOST" in problems[0], problems[0]
    print("  bundled-plugin-env operator-set var row: flagged")


def test_bundled_plugin_env_required_var_set_by_template_matches(tmp_path: Path) -> None:
    """A required compose variable the env template sets ships the template's value."""
    _write_dist_env(tmp_path, _REQUIRED_HOST_COMPOSE, _FIXTURE_ENV)
    docs = [("self-hosted/index.mdx", _bundled_env_doc(_MATCHING_ROWS))]
    problems, _ = _check(docs, tmp_path)
    assert problems == [], problems
    print("  bundled-plugin-env required var set by template: matches")


def test_bundled_plugin_env_empty_template_value_falls_back_to_compose_default(tmp_path: Path) -> None:
    """An empty env-template value sets nothing, so a ``${VAR:-default}`` ships its default."""
    compose = _FIXTURE_COMPOSE.replace('"${SANDBOX_DOCKER_HOST:-}"', '"${SANDBOX_DOCKER_HOST:-tcp://fallback:2376}"')
    _write_dist_env(tmp_path, compose, _EMPTY_HOST_ENV)
    rows = [
        (pkg, var, "tcp://fallback:2376" if var == "SANDBOX_DOCKER_HOST" else value)
        for pkg, var, value in _MATCHING_ROWS
    ]
    docs = [("self-hosted/index.mdx", _bundled_env_doc(rows))]
    problems, _ = _check(docs, tmp_path)
    assert problems == [], problems
    print("  bundled-plugin-env empty template value: compose default ships")


def test_bundled_plugin_env_absent_dist_notes(tmp_path: Path) -> None:
    """Offline (no dist compose/env) the check notes, never fails."""
    docs = [("self-hosted/index.mdx", _bundled_env_doc(_MATCHING_ROWS))]
    problems, notes = _check(docs, tmp_path)
    assert problems == [], problems
    assert len(notes) == 1, notes
    assert "not present offline" in notes[0], notes
    print("  bundled-plugin-env absent dist: noted, no failure")


# --- whole tree ------------------------------------------------------------


def test_current_tree_passes() -> None:
    """The committed docs tree has no reference drift (problems empty)."""
    problems, notes = check_docs_refs.evaluate()
    assert problems == [], "\n".join(problems)
    print(f"  current tree: no drift ({len(notes)} offline-gated note(s))")


def main() -> int:
    # Delegate to pytest so fixture-scoped tests and list-driven skips run correctly.
    return int(pytest.main([str(Path(__file__)), "-q"]))


if __name__ == "__main__":
    raise SystemExit(main())
