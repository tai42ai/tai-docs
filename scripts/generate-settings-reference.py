#!/usr/bin/env python3
"""Generate the settings / env-var reference from the registered settings groups.

The data source is the settings registry the ``GET /api/config/settings-schema``
route reports and that ``tai config lint`` validates offline: importing the API
surface with :func:`load_api_routes` registers every kit + skeleton settings class,
importing the descriptor modules of every installed first-party plugin
:func:`reference_plugins` selects (see ``_plugin_settings``) registers the plugin groups, and one synthesized
placeholder group stands in for the per-named-database Postgres settings.
:func:`registered_settings` then yields each group with its field metadata. This
runs entirely OFFLINE with no server, no manifest, and no auth — matching the
other reference generators, which introspect the installed packages rather than
calling a live server.

Only the field DEFAULT is rendered, never a resolved runtime value: the schema
route resolves each field's current value from the deployment's environment and the
stored env, so it can carry real secret values, which must never land in committed docs. The
default is the code-level default and is safe to publish; a secret field that
nonetheless ships a non-empty default is a LOUD error (it exits non-zero and
writes nothing) rather than being published.

The same refuse-rather-than-publish rule guards the page's shape: an empty settings
registry, or a field that is neither an environment variable nor a reference to a
nested group, likewise names what it found on stderr and exits non-zero instead of
writing a page.

Run it where ``tai42_skeleton`` resolves (the tai42-skeleton virtualenv)::

    cd tai42/core/skeleton && uv run python ../../../tai-docs/scripts/generate-settings-reference.py
"""

from __future__ import annotations

import builtins
import functools
import importlib
import importlib.metadata
import json
import sys
import tempfile
import types
from collections import defaultdict
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from pydantic_settings import BaseSettings, SettingsConfigDict

SCRIPT_DIR = Path(__file__).resolve().parent
DOCS_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

try:
    from tai42_kit.clients.settings import PostgresConnectionSettings
    from tai42_kit.settings import registered_settings
    from tai42_skeleton.app.route_registry import load_api_routes

    from _plugin_settings import PluginInfo, _all_settings_subclasses, discover_plugins, import_plugin_settings
    from mdx_escape import mdx_code_cell, mdx_code_span, mdx_table_cell
except ImportError as exc:  # pragma: no cover - environment guard
    print(
        f"generate-settings-reference: the tai42_skeleton/tai42_kit packages are not "
        f"importable ({exc}); run inside the tai42-skeleton virtualenv.",
        file=sys.stderr,
    )
    raise SystemExit(1) from exc

# Defaults derived from ``tempfile.gettempdir()`` resolve to a machine-specific
# path (``/var/folders/...`` on macOS, ``/tmp`` on Linux). The published page is
# a committed artifact checked for drift, so such defaults are rendered in the
# canonical POSIX form the deployment targets use.
_LOCAL_TMP_DIR = tempfile.gettempdir()
_CANONICAL_TMP_DIR = "/tmp"  # noqa: S108 - canonical path constant for output normalization, not a temp write
OUT_FILE = DOCS_ROOT / "reference" / "settings.mdx"
DOCS_JSON = DOCS_ROOT / "docs.json"

# The concept section defining the ``TAI_DEFAULT_*`` default connection
# namespace, linked from every Fallback cell that names one of its variables.
DEFAULT_NAMESPACE_DOC = "/concepts/config-and-secrets#default-connection-namespace"

# The Reference-tab nav group this page lives in. The generator owns this group
# the way gen_cli owns "CLI": it is created after the "CLI" group when absent,
# and its single page is (re)pinned on every run.
NAV_GROUP = "Settings"
NAV_GROUP_ICON = "sliders"
NAV_PAGE = "reference/settings"
NAV_INSERT_AFTER = "CLI"


def _anchor(heading: str) -> str:
    """The Mintlify anchor slug for a Markdown heading.

    Lower-cased, punctuation dropped, spaces hyphenated (so ``Foo (tai42-bar)``
    slugs to ``foo-tai42-bar``).
    """
    kept = [c if (c.isalnum() or c in " -_") else "" for c in heading.lower()]
    return "".join(kept).replace(" ", "-")


@functools.cache
def _owner_label(module: str) -> str:
    """The distribution that ships ``module``'s top-level package.

    Used to disambiguate two settings groups that share a class name; the
    top-level package name itself when no installed distribution claims it (a
    synthetic module).
    """
    top_level = module.split(".", 1)[0]
    dists = importlib.metadata.packages_distributions().get(top_level)
    return min(set(dists)) if dists else top_level


# The per-named-database Postgres group is loaded once per named database under a
# ``TAI_DATABASE_<NAME>_`` prefix (``<NAME>`` a placeholder for the database name);
# ``default`` is the database every core Postgres store binds to unless a component
# names another. The group's fields are ``PostgresConnectionSettings``' (module
# below); the registry excludes that unprefixed base, so a prefixed subclass is
# registered under the placeholder prefix to render the group once.
_DATABASE_GROUP_PREFIX = "TAI_DATABASE_<NAME>_"
_DATABASE_GROUP_MODULE = PostgresConnectionSettings.__module__
_DATABASE_GROUP_NOTE = (
    "One connection block per named database, read under the `TAI_DATABASE_<NAME>_` prefix "
    "(`<NAME>` is a placeholder for the database name). `default` is the database every core "
    "Postgres store binds to unless a component names another."
)


def _register_database_group() -> type[PostgresConnectionSettings]:
    """Register the per-named-database Postgres group and return its class.

    ``PostgresConnectionSettings`` is registry-excluded (its field names are
    unprefixed; the DB registry loads it under a per-database prefix at runtime).
    A prefixed subclass self-registers through the ordinary registration path, so
    the group renders once with placeholder ``TAI_DATABASE_<NAME>_PG_*`` env vars.
    """

    class DatabaseConnection(PostgresConnectionSettings):
        model_config = SettingsConfigDict(env_prefix=_DATABASE_GROUP_PREFIX)

    return DatabaseConnection


# The tai42-agents package does not import against the current contract, so its settings
# groups are not part of the reference.
_UNREFERENCED_PLUGINS = frozenset({"tai42-agents"})


def reference_plugins(plugins: Mapping[str, PluginInfo]) -> list[PluginInfo]:
    """The discovered plugins whose settings the reference reads, in distribution-name order."""
    return [plugins[name] for name in sorted(plugins) if name not in _UNREFERENCED_PLUGINS]


def load_groups() -> list[dict]:
    """Every registered settings group with its field metadata, offline.

    Importing the API surface registers the kit + skeleton settings classes;
    importing the descriptor modules of every plugin :func:`reference_plugins` selects
    (``provides[].module``, the modules a live deployment imports) registers the
    plugin groups; and a prefixed subclass registers the per-named-database group.
    The assembled set equals the set ``GET /api/config/settings-schema`` reports
    for a deployment that has those plugins loaded PLUS the synthesized
    placeholder per-named-database group — without booting a server. Each field is
    dumped to the plain metadata mapping the route emits (``name``, ``env_var``,
    ``type``, ``default``, ``required``, ``secret``, ``description``,
    ``nested_group``); the resolved per-request ``value`` the route adds is
    deliberately NOT included, so no runtime value is published. A bundled plugin
    module the environment cannot import aborts the run loudly.
    """
    load_api_routes()
    plugins = discover_plugins()
    import_plugin_settings(reference_plugins(plugins))
    database_group = _register_database_group()
    database_group_qualname = f"{database_group.__module__}.{database_group.__qualname__}"
    groups: list[dict] = []
    for cls_info in registered_settings():
        computed = computed_default_fields(cls_info.qualname, {database_group_qualname: database_group})
        group = {
            "name": cls_info.name,
            "module": cls_info.module,
            "qualname": cls_info.qualname,
            "fields": [
                {**field.model_dump(), "computed": field.name in computed and field.nested_group is None}
                for field in cls_info.fields
            ],
        }
        if cls_info.qualname == database_group_qualname:
            # The subclass lives in this generator's module; render the note and
            # the module the fields actually come from.
            group["module"] = _DATABASE_GROUP_MODULE
            group["note"] = _DATABASE_GROUP_NOTE
        groups.append(group)
    if not groups:
        print(
            "generate-settings-reference: no settings groups registered — the "
            "settings registry is empty, refusing to write an empty reference.",
            file=sys.stderr,
        )
        raise SystemExit(1)
    return groups


def audit_secrets(groups: list[dict]) -> None:
    """Fail LOUDLY if any secret field ships a non-empty default.

    Defaults are the only values this page publishes. A code-level default is
    normally ``None``/empty for a secret; a non-empty secret default would leak a
    baked-in credential into committed docs, so it aborts the whole run rather
    than being redacted-and-forgotten.
    """
    offenders: list[str] = [
        f"{group['name']}.{field['name']} (${field.get('env_var')})"
        for group in groups
        for field in group["fields"]
        if field.get("secret") and field.get("default") not in (None, "")
    ]
    if offenders:
        print(
            "generate-settings-reference: secret field(s) ship a non-empty default — "
            "refusing to publish a baked-in credential:\n  " + "\n  ".join(offenders),
            file=sys.stderr,
        )
        raise SystemExit(1)


# Default factories that build an empty container are literal defaults, as is a
# factory that only assembles constants; a factory that reaches a module or calls a
# function computes its value from the generating machine (CPU count, hostname,
# temp directory, clock), so the page must not carry that machine's value.
_LITERAL_FACTORIES: frozenset[Callable[[], Any]] = frozenset({list, dict, set, tuple, frozenset})
COMPUTED_DEFAULT = "computed at startup"


def _is_literal_factory(factory: Callable[[], Any]) -> bool:
    """True when the factory builds an empty container or only assembles constants.

    A constant-assembling factory's code references, beyond its own constants,
    only empty-container constructors and plain non-callable module values (a
    module-level dict it copies); any free variable, module, or callable it
    reaches can read the machine, so such a factory counts as computed.
    """
    if any(factory is literal for literal in _LITERAL_FACTORIES):
        return True
    code = getattr(factory, "__code__", None)
    if code is None or code.co_freevars:
        return False
    namespace: dict[str, Any] = getattr(factory, "__globals__", {})
    for name in code.co_names:
        value = namespace.get(name, getattr(builtins, name, None))
        if any(value is literal for literal in _LITERAL_FACTORIES):
            continue
        if isinstance(value, types.ModuleType) or callable(value):
            return False
    return True


def computed_default_fields(qualname: str, known: Mapping[str, type[BaseSettings]] | None = None) -> frozenset[str]:
    """The names of the registered class's fields whose default is computed.

    Computed means by a factory other than an empty-container constructor.
    The registry evaluates a zero-argument factory and reports its value, which
    is machine-specific for such a factory; this reads the class's own field
    declarations to tell those defaults apart from literal ones. ``qualname`` is
    the registry's qualified name (module plus qualified class name); a class the
    subclass walk cannot find is a loud failure, never a page with bare values.
    ``known`` supplies classes the subclass walk may not reach, such as the
    transient placeholder database class this generator registers itself.
    """
    by_qualname: dict[str, type[BaseSettings]] = {
        f"{cls.__module__}.{cls.__qualname__}": cls for cls in _all_settings_subclasses()
    }
    by_qualname.update(known or {})
    cls = by_qualname.get(qualname)
    if cls is None:
        raise LookupError(f"registered settings class {qualname!r} not found among TaiBaseSettings subclasses")
    return frozenset(
        name
        for name, info in cls.model_fields.items()
        if info.default_factory is not None and not _is_literal_factory(info.default_factory)
    )


def render_default(field: dict) -> str:
    """The Default cell: the code-level default, rendered as inline code.

    ``None`` (an unset optional) renders as an em dash; every other default —
    including ``false``, ``0``, ``""``, ``[]``, and ``{}`` — renders as its JSON
    literal so the empty and the absent cases stay distinct.

    A default a factory computes from the generating machine renders as
    ``computed at startup``, and a string default rooted in the running
    machine's temp directory is normalised to the canonical ``/tmp`` form, so
    the generated page is identical whatever machine generates it.
    """
    if field.get("computed"):
        return COMPUTED_DEFAULT
    default = field.get("default")
    if default is None:
        return "—"
    if isinstance(default, str) and default.startswith(_LOCAL_TMP_DIR):
        default = _CANONICAL_TMP_DIR + default[len(_LOCAL_TMP_DIR) :]
    return mdx_code_cell(json.dumps(default))


def render_description(field: dict, resolve_nested: Callable[[str], tuple[str, str]] | None = None) -> str:
    """The Description cell: the field description plus a Secret / reference note.

    The cell joins the field's own description with what the schema marks on it —
    a link to the nested group's own section below for a nested-group reference
    field (empty ``env_var``), a ``Secret.`` marker for masked fields and a
    key-material note. ``resolve_nested`` maps a nested-group
    name to the ``(display, anchor)`` of that group's (possibly disambiguated)
    heading; without it the name is used verbatim.
    """
    parts: list[str] = []
    description = field.get("description")
    if description:
        parts.append(mdx_table_cell(description))
    nested = field.get("nested_group")
    if not field.get("env_var") and nested:
        display, anchor = resolve_nested(nested) if resolve_nested else (nested, _anchor(nested))
        parts.append(f"Grouped settings — see [{mdx_table_cell(display)}](#{anchor}).")
    if field.get("secret"):
        parts.append("Secret.")
    if field.get("key_material"):
        parts.append("Key material — refused in a settings profile; rotate through its own path.")
    return " ".join(parts) if parts else "—"


def render_reload(field: dict) -> str:
    """Render the Reload cell from the field's ``reload_class``.

    The class is how a live
    [settings-profile](/concepts/config-and-secrets#settings-profiles) apply
    treats a change to it. ``hot`` re-reads the value in place, ``recycle``
    tears down and rebuilds the
    pooled resource behind it, ``excluded`` cannot change without a full process
    restart (a profile carrying an ``excluded`` key is refused). A nested-group
    reference row names no variable of its own, so it renders an em dash — the
    sub-group's own fields each carry their class.
    """
    if not field.get("env_var"):
        return "—"
    return mdx_code_cell(field.get("reload_class") or "hot")


def render_env_var(field: dict) -> str:
    """The Env var cell: the variable name, or an em dash for a reference field."""
    env_var = field.get("env_var")
    if not env_var:
        return "—"
    return mdx_code_cell(env_var)


def render_fallback(field: dict) -> str:
    """The Fallback cell: the ``TAI_DEFAULT_*`` var this field falls back to.

    A connection-identity field with a default-namespace mapping renders that
    variable, linked to the concept section that defines the namespace; every
    other field — behavior knobs and nested-group references — renders an em
    dash, since only the identity fields fall back.
    """
    default_var = field.get("default_namespace_var")
    if not default_var:
        return "—"
    return f"[{mdx_code_cell(default_var)}]({DEFAULT_NAMESPACE_DOC})"


def count_rows(groups: list[dict]) -> tuple[int, int]:
    """The table's row split: (variable rows, nested-group reference rows).

    Every field renders one row, but a field with an empty ``env_var`` is a
    reference to a nested settings group rather than an environment variable, so
    the two are counted apart and never summed into a "variables" total.

    A field that is neither — no ``env_var`` and no ``nested_group`` — cannot be
    rendered as either row kind and fails LOUDLY: it matches neither branch, so it
    would otherwise be counted in neither total while ``render`` still emits a row
    for it — leaving the summary's entry count short of the rows actually on the
    page, and that row naming nothing: an em-dash Env var cell (with Default and
    Description em dashes too when unset) beside a filled-in Type and Required.
    """
    variables = 0
    references = 0
    offenders: list[str] = []
    for group in groups:
        for field in group["fields"]:
            if field.get("env_var"):
                variables += 1
            elif field.get("nested_group"):
                references += 1
            else:
                offenders.append(f"{group['name']}.{field['name']}")
    if offenders:
        print(
            "generate-settings-reference: field(s) carry neither an env var nor a nested "
            "group — refusing to publish a row that names nothing:\n  " + "\n  ".join(offenders),
            file=sys.stderr,
        )
        raise SystemExit(1)
    return variables, references


def count_noun(count: int, singular: str, plural: str) -> str:
    """A count with the noun form that agrees with it: ``1 variable``, ``3 variables``.

    Both forms are spelled out rather than derived by appending ``s``, so an
    irregular noun (``entry``/``entries``) reads correctly too.
    """
    return f"{count} {singular if count == 1 else plural}"


def _heading_of(group: dict, groups_by_name: Mapping[str, list[dict]]) -> str:
    """The group's rendered heading, disambiguated by owner when its name collides.

    Two registered classes can share a name (e.g. a channel's and a tool's
    ``TwilioSettings``); a collided name is qualified with the owning distribution
    so its heading — and so its anchor — is unique.
    """
    if len(groups_by_name[group["name"]]) > 1:
        return f"{group['name']} ({_owner_label(group['module'])})"
    return group["name"]


def _resolve_nested_from(
    referencing_group: dict, groups_by_name: Mapping[str, list[dict]]
) -> Callable[[str], tuple[str, str]]:
    """A resolver mapping a nested-group name to its ``(heading, anchor)``.

    A collided nested name resolves to the candidate owned by the same
    distribution as ``referencing_group`` when one exists, else the first
    candidate; every link lands on the disambiguated anchor.
    """

    def resolve(nested_name: str) -> tuple[str, str]:
        candidates = groups_by_name.get(nested_name, [])
        if not candidates:
            return nested_name, _anchor(nested_name)
        if len(candidates) == 1:
            target = candidates[0]
        else:
            owner = _owner_label(referencing_group["module"])
            target = next((c for c in candidates if _owner_label(c["module"]) == owner), candidates[0])
        heading = _heading_of(target, groups_by_name)
        return heading, _anchor(heading)

    return resolve


def render(groups: list[dict]) -> str:
    """Render the full settings-reference page as MDX."""
    variables, references = count_rows(groups)
    ordered = sorted(groups, key=lambda g: g["name"])

    groups_by_name: dict[str, list[dict]] = defaultdict(list)
    for group in groups:
        groups_by_name[group["name"]].append(group)

    lines: list[str] = [
        "---",
        'title: "Settings reference"',
        'description: "Every environment variable the tai server reads, grouped by settings group."',
        'icon: "sliders"',
        "---",
        "",
        "<Note>",
        "  Generated from `tai config settings-schema` — do not edit by hand; regenerate",
        "  with `scripts/generate-settings-reference.py`.",
        "</Note>",
        "",
        f"Every registered settings group and the environment variables it reads — the core "
        f"server groups, the groups of every first-party plugin but "
        f"{', '.join(mdx_code_span(name) for name in sorted(_UNREFERENCED_PLUGINS))} (its package does not "
        f"import against the current contract), and the per-named-database Postgres "
        f"group — {count_noun(variables + references, 'entry', 'entries')} across "
        f"{count_noun(len(ordered), 'group', 'groups')} "
        f"({count_noun(variables, 'variable', 'variables')} and "
        f"{count_noun(references, 'nested-group reference', 'nested-group references')}). A "
        "deployment reads only the groups its manifest loads; a plugin group appears here whether "
        "or not a given deployment loads it. Each variable "
        "row lists the variable, its type, its default, the `TAI_DEFAULT_*` variable it falls "
        "back to when set (a `—` for every field that is not a shared connection identity), whether it is "
        "required, its reload class (how a live "
        "[settings-profile](/concepts/config-and-secrets#settings-profiles) apply treats a change to it — "
        "`hot` re-reads in place, `recycle` rebuilds the pooled resource behind it, `excluded` needs a full "
        "restart), and a description where one exists; each nested-group reference row carries no "
        "variable of its own and links to that sub-group's section instead. "
        "Values shown are code-level defaults; "
        "a running server takes each variable from the deployment's environment when it is set "
        "there, else from the stored env, then from its `TAI_DEFAULT_*` fallback, then this default.",
        "",
    ]

    for group in ordered:
        heading = _heading_of(group, groups_by_name)
        lines.append(f"## {heading}")
        lines.append("")
        lines.append(f"Module {mdx_code_span(group['module'])}.")
        lines.append("")
        if group.get("note"):
            lines.append(group["note"])
            lines.append("")
        lines.append("| Env var | Type | Default | Fallback | Required | Reload | Description |")
        lines.append("|---|---|---|---|---|---|---|")
        resolve_nested = _resolve_nested_from(group, groups_by_name)
        for field in group["fields"]:
            required = "Required" if field.get("required") else "Optional"
            type_cell = mdx_code_cell(field["type"]) if field.get("type") else "—"
            cells = (
                render_env_var(field),
                type_cell,
                render_default(field),
                render_fallback(field),
                required,
                render_reload(field),
                render_description(field, resolve_nested),
            )
            lines.append("| " + " | ".join(cells) + " |")
        lines.append("")

    return "\n".join(lines) + "\n"


def update_nav() -> None:
    """Ensure the Reference > Settings group points at the generated page.

    Idempotent: an existing ``Settings`` group has its pages re-pinned; an absent
    one is inserted immediately after the ``CLI`` group. A missing Reference tab
    is a LOUD error.
    """
    data = json.loads(DOCS_JSON.read_text(encoding="utf-8"))
    for tab in data["navigation"]["tabs"]:
        if tab.get("tab") != "Reference":
            continue
        groups = tab["groups"]
        for group in groups:
            if group.get("group") == NAV_GROUP:
                group["pages"] = [NAV_PAGE]
                _write_nav(data)
                return
        insert_at = len(groups)
        for i, group in enumerate(groups):
            if group.get("group") == NAV_INSERT_AFTER:
                insert_at = i + 1
                break
        groups.insert(insert_at, {"group": NAV_GROUP, "icon": NAV_GROUP_ICON, "pages": [NAV_PAGE]})
        _write_nav(data)
        return
    raise RuntimeError("docs.json: Reference tab not found")


def _write_nav(data: dict) -> None:
    # ensure_ascii=False so hand-authored non-ASCII in docs.json (em dashes)
    # survives a regen byte-for-byte instead of re-encoding to \\uXXXX escapes —
    # matches gen_cli.
    DOCS_JSON.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def main() -> int:
    """Generate the settings-reference page from the registry; return a process exit code."""
    groups = load_groups()
    audit_secrets(groups)  # raises SystemExit(1) on a baked-in credential
    page = render(groups)

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(page, encoding="utf-8")
    update_nav()

    variables, references = count_rows(groups)
    print(
        f"generate-settings-reference: wrote {OUT_FILE.relative_to(DOCS_ROOT)} "
        f"({count_noun(len(groups), 'group', 'groups')}, "
        f"{count_noun(variables, 'variable', 'variables')}, "
        f"{count_noun(references, 'nested-group reference', 'nested-group references')})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
