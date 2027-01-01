# Style guide

The voice, tense, and vocabulary every page on this site follows. It is a
mandatory input to anyone authoring narrative content.

## Voice

- Direct and concrete. Address the reader as "you"; refer to the platform as
  "tai" or "the runtime", never "we".
- Explain what a thing **is** and what it **does** — never how it came to be.
  A page describes the product as it is now, never how, when, or by whom it
  was built: no history, no roadmap, no "coming soon".
- Lead with the point. The first sentence of a page states what the page is
  for; the first sentence of a section states its takeaway.

## Tense and mood

- Present tense for behaviour that is always true: "The manifest names the
  tools a server loads."
- Imperative mood for steps the reader performs: "Add the module to the
  manifest, then restart the server."
- Active voice. Name the actor: "the connector engine loads its catalog", not
  "the catalog is loaded".

## Structure

- Short paragraphs — three sentences or fewer. Prefer a list or a `Steps`
  block over a long paragraph when describing a sequence.
- One idea per section. Cross-link a concept the first time it appears rather
  than re-explaining it.
- Every concept page links out to the reference page for the surface it
  describes.

## Vocabulary (use these exact terms)

- **tool** — the atom of work: a plain Python function or a mounted MCP server.
- **extension** — a clip-on power that wraps or transforms a tool into a new
  variant. Not a "plugin" and not a "middleware".
- **preset** — a versioned, named wrap of a tool.
- **agent** — an LLM-driven engine at work in a session; also the agent template a
  session is opened from.
- **session** — a person's live run of an agent template, its turns run by a kind.
- **kind** — the installed `agent-kind` plugin item that runs a session's turns.
- **connector** — the recipe an installed plugin item ships for making a connection.
- **connection** — an account at an outside service (an OAuth grant, an API key or
  a bot token), held by the principal who made it.
- **manifest** — the declarative file a server loads at startup.
- **publication** — content or a page of the platform's served at an address of its
  own: a files publication, an app, or a page kind a plugin adds. "Published" is a
  publication's word alone; a shared agent template is *shared*, never published.
- **the runtime** / **a server** — a running skeleton. Say "the platform" for
  the whole system, "a server" for one running instance.
- **plugin** — any separately-shipped package that registers through the
  contract handle. Reserve the word for these; a tool or extension you write in
  your own app is not a "plugin".

Write "MCP client", "the MCP endpoint", "OAuth provider" — lowercase common
nouns, capitalised product names.

## Code samples

- Every code sample is real: copied from a passing test or an example file,
  never invented. Do not write an API call that does not exist.
- Worked examples that pages import are minimal and self-contained — never a
  shipped implementation.

## Components

- A `CardGroup` on every section index.
- `Steps` for the quickstart and any ordered procedure.
- `CodeGroup` wherever a task has more than one variant (CLI and SDK, or HTTP).
- `Note` / `Warning` / `Tip` for caveats.
- Per-page frontmatter — `title`, `description`, and an `icon` from the icon
  map — on every page.

## The impl-docs boundary

The site documents the **platform** — concepts and contracts. It does not document a
third-party plugin's specifics; those live in that plugin's own README. Plain hyperlinks out
to a repository are always fine — a link is not documentation.

The one carve-out is **operator setup for a first-party shipped
implementation**: the channel guides under Guides and the setup pages under
Operate and Integrations do carry a plugin's env vars, its manifest wiring, and
the provider-side console steps, because an operator cannot stand the platform
up without them. Those pages document setup only — behaviour, internals, and
API surface stay in the plugin's own repository.
