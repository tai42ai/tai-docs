"""The YAML frontmatter block that opens every page the reference generators write."""

from __future__ import annotations


def _yaml_double_quoted(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def frontmatter(title: str, description: str, icon: str) -> str:
    """Return the frontmatter block for a page, each value a double-quoted YAML scalar."""
    fields = {"title": title, "description": description, "icon": icon}
    body = "".join(f"{key}: {_yaml_double_quoted(value)}\n" for key, value in fields.items())
    return f"---\n{body}---\n"
