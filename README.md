# tai-docs

[![docs](https://github.com/tai42ai/tai-docs/actions/workflows/docs.yml/badge.svg)](https://github.com/tai42ai/tai-docs/actions/workflows/docs.yml)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)

The unified documentation site for the TAI ecosystem, built with
[Mintlify](https://mintlify.com). One site covers the whole platform, with
hand-written pages beside generated ones.

The site is docs-as-code: every page is MDX in this repository, and the
reference sections are generated from source so they cannot drift from the code.

## Layout

Each section of the site is a directory of `.mdx` pages, and `docs.json` places every
page in the navigation. `STYLE.md` fixes the voice, tense, and vocabulary for authors.

## Preview locally

Install the Mintlify CLI and run the dev server from the repository root:

```bash
npm i -g mint
mint dev
```

`mint dev` renders the site at `http://localhost:3000` and hot-reloads on
change. Validate a change by confirming the navigation renders every section
with no broken internal links, in both the light and dark themes.

## Configuration

`docs.json` is the single source of navigation and site configuration; every
page it references exists as an `.mdx` file at the matching path.

Mintlify's hosting layer also serves these, with no local build step:

- **llms.txt / llms-full.txt** — Mintlify serves these automatically for the
  hosted site.
- **The page menu (copy as markdown, open in an assistant)** — its entries are the
  `contextual` options in `docs.json`.
- **The docs MCP server** — served at `/mcp` for the hosted site.

They are confirmed on the deploy preview, not in `mint dev`.

## Generated reference

The reference sections are generated from source so they cannot drift from the code. The
generators live in `scripts/` and run in the tai42 monorepo's environment, where the source
packages resolve. They escape their Markdown for MDX through the site's own Markdown reader
and writer, a Node.js package in `scripts/mdx_escape_remark`; install it once, with Node.js
on the `PATH`:

```bash
npm --prefix scripts/mdx_escape_remark ci
```

Then run a generator from a monorepo checkout beside this one, for example the CLI
reference's:

```bash
cd ../tai42/core/skeleton
uv run python ../../../tai-docs/scripts/gen_cli.py
```

The "Regenerate every reference section" step of `.github/workflows/docs.yml` runs every
generator, in the order they need; each script's docstring says what it writes.

Each generator fails loud: if its input cannot be loaded it exits non-zero and
leaves the committed reference untouched, never overwriting a good reference
with an empty or partial one. The `openapi` field in `docs.json` points at the
emitted `openapi.json`.

`gen_plugins.py` is the one network-fed generator: it reads the marketplace
public API (`MARKETPLACE_URL`, production default), writes one page per listed
plugin under `plugins/`, and emits `plugins/_registry.json` — the registry
snapshot the offline scripts read instead of the network. It is DELIBERATELY excluded from
the offline drift gate so a marketplace outage never fails a PR; the daily regen
workflow owns the Plugins section's freshness.

## Freshness checks

These checks keep the committed pages honest. Run `check_drift.py` from a monorepo
checkout (it needs the source packages and, as it re-runs the generators, the
Markdown packages installed above):

```bash
cd ../tai42/core/skeleton
uv run python ../../../tai-docs/scripts/check_drift.py      # committed reference == fresh regen

cd ../../../tai-docs
python3 scripts/check_docs.py                         # static build validation
python3 scripts/check_docs_refs.py                    # hand-written package/repo/config refs
```

- **`check_drift.py`** re-runs every offline generator and fails if the committed
  reference differs from a fresh run — the "generated files are checked in AND
  verified fresh in CI" pattern. It is non-mutating (it snapshots, regenerates,
  diffs, and restores). `gen_plugins.py` is excluded (network-fed).
- **`check_docs_refs.py`** fails if a hand-written package, repository or configuration
  reference has drifted from its source; its docstring says how each check runs.
- **`check_docs.py`** is the offline build gate, standing in for `mint`: its docstring
  lists what it validates.

The scripts' own tests run with `pytest`; see [CONTRIBUTING.md](CONTRIBUTING.md) § Dev for
the environment.

The Python under `scripts/` is linted with `ruff` (config in `pyproject.toml`,
aligned with the monorepo): `ruff check scripts/` and
`ruff format --check scripts/`.

## CI freshness pipeline

`.github/workflows/docs.yml` runs the freshness pipeline in hosted CI (it needs the source
checkouts, `uv`, and `mint`, so it does not run in an offline checkout). On pull requests
and pushes it validates the committed site; the comments at the head of the file and on each
step say what runs and why. On the source-repo push hook, manual dispatch, and a daily
schedule it regenerates the reference against source `main` HEAD and opens an automated PR
when the output drifts — it never pushes to `main`, so the deployed site always builds from
committed files. `ci/source-repo-docs-hook.yml` is the template a source repo copies into
its workflows to fire that hook.

Permissions are scoped per job, and the secrets the pipeline needs are described where
they are used: in `docs.yml` and in `ci/source-repo-docs-hook.yml`.

## Brand assets

`logo/` holds the TAI42 brand art, and `images/og-image.svg` is the social card.
`docs.json` names the file each place of the site uses, and the accent `colors`.

## License

Apache-2.0. See `LICENSE` and `NOTICE`.
