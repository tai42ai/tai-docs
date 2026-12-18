# Contributing to tai-docs

`tai-docs` is the source of the TAI documentation site at
[docs.tai42.ai](https://docs.tai42.ai). Pages are MDX in this repo and the navigation lives
in `docs.json`. The site is deployed from committed files on `main`, so a merged
change is a published change — this repo ships no released version of its own.
The shared contribution discipline for the whole ecosystem is documented on the
site itself, which is the single source of truth:

**https://docs.tai42.ai/contributing**

Please read that page before opening a documentation pull request.

## Ground rules

- **Follow the style guide.** [STYLE.md](STYLE.md) fixes the voice, tense, and
  vocabulary every page on the site follows; it is a mandatory input to any
  narrative page.
- **Never hand-edit generated reference.** `reference/cli/`,
  `reference/python-sdk/`, `reference/studio-sdk/`, `reference/capability-map.mdx`,
  `reference/settings.mdx`, `openapi.json`, the `plugins/` section, and the
  standard-toolbox table in
  `guides/standard-toolbox.mdx` are written by the generators in `scripts/`.
  Change the source repository or the generator and regenerate;
  `scripts/check_drift.py` fails the build when a committed page differs from a
  fresh regeneration.
- **Examples are single-sourced and executed.** Every worked example lives once
  under `examples/`. `scripts/sync_examples.py` renders it into
  `snippets/examples/` for the guides to import, and `scripts/run_examples.py`
  runs the `.sh` / `.yaml` ones against a live app, asserting the outcome each
  declares in its `#|` metadata block. Edit the file under `examples/`, never
  the generated snippet.
- **The site must still build.** `scripts/check_docs.py` is the offline stand-in
  for the hosted Mintlify build: it validates that `docs.json` parses, that
  every navigation entry and redirect resolves to a real page, and that every
  internal link points at an existing page or asset.

## Layout

Narrative content:

- `index.mdx` — the site landing page; `contributing.mdx` — the site's own
  contributing page
- `getting-started` — installation, quickstart, and the mental model
- `concepts` — what each part of the platform is
- `guides` — task-shaped how-tos
- `studio` — the Studio UI: screens, login, API keys, plugins, deploy
- `integrations` — connecting MCP clients (Claude Desktop, Cursor, and others)
- `marketplace` — browsing, installing, and advisories

Generated reference:

- `reference/cli`, `reference/python-sdk`, `reference/studio-sdk`,
  `reference/capability-map.mdx`, `reference/settings.mdx` — generated from source
- `plugins/` — the Plugins section, generated from the marketplace registry
- `reference/api` — the HTTP API section, rendered from the generated
  `openapi.json`
- `snippets/examples` — generated MDX wrappers of the `examples` tree, imported
  by the guides

Tooling and assets:

- `examples` — the single source of every worked example
- `scripts` — the reference generators, the freshness/integrity checks, and
  their own pytest suite
- `ci` — `source-repo-docs-hook.yml`, the workflow template the tai42 monorepo
  and tai-studio copy in to trigger a reference rebuild
- `docs.json` — the Mintlify configuration: navigation, theme, and redirects
- `images`, `logo` — static assets

## Naming

PyPI is a flat namespace with no owner in the path, so distributions carry the
`tai42-` prefix. Import packages follow the distribution. Each package lives as a
member directory of the `tai42` monorepo.

| Surface | Form |
| --- | --- |
| Distribution — PyPI, `pip install`, dependency pins | `tai42-<name>` |
| Import package | `tai42_<name>` |
| Monorepo member | `core/<name>` or `plugins/<name>` |

So a dependency is declared as `tai42-<name>` while it resolves in-tree from its
`core/<name>` or `plugins/<name>` member.

Some surfaces are deliberately different, and must not be renamed: the `tai` CLI
command (`tai42` is an alias), the Prometheus metric namespace (`tai_tool_*`),
`TAI_*` environment variables, and the `tai-plugin.yml` descriptor filename.

## Dev

Preview the changed pages locally with the Mintlify CLI:

```bash
npm i -g mint                # the Mintlify CLI
mint dev                     # local preview of the changed pages
```

The `scripts/` directory carries the site's helper tooling and its own tests; if
you change it, keep it green:

```bash
uv venv --python 3.13
uv pip install --no-sources --group dev
npm --prefix scripts/mdx_escape_micromark ci   # the site's Markdown reader and writer, which the generators escape through
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync pytest
```

With the `tai-distribution` sibling checked out, `check_docs_refs.py` and `pytest` need the bundled plugins installed, so run them from the monorepo skeleton environment (`cd ../tai42/core/skeleton && uv sync --all-packages --all-extras && uv run --no-sync pytest ../../../tai-docs/scripts -q`); a docs-only clone runs the plain flow above and the distribution-dependent checks report a note and pass.

`make dev` installs the `tai42` monorepo members `core/contract`, `core/kit`, `core/skeleton`, and `plugins/identity-redis` as editable installs for local cross-repo development.

Before any commit, run a secret scan over `scripts/` and `examples/` (e.g.
`detect-secrets scan`).

For security reports see [SECURITY.md](SECURITY.md); for community expectations
see [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## License

By contributing you agree your contributions are licensed under Apache-2.0.
