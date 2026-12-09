# Any Connected MCP Source

The dedicated guides ([jira.md](jira.md), [confluence.md](confluence.md),
[productboard.md](productboard.md)) are **worked examples** of a source adapter, not the list of
sources the toolset supports. Any MCP server the PM has already connected can be a feedback
source. This file says how Phase 1 finds them and what a collector does with one that has no
guide.

## The probe

In Phase 1, before agreeing scope:

1. **List the tools in your session whose names begin with `mcp__`.** Tool names have the shape
   `mcp__<server>__<tool>`. Do not guess at servers from the PM's description of their stack; the
   session's tool list is the only evidence a connector exists.
2. **Group them by server** (the middle part of the name).
3. **Keep a server only if it exposes at least one read tool.** A tool counts as a read when its
   name contains a read verb and no write verb, which is what `guard.is_read` decides and what the
   plugin's PreToolUse hook enforces. The read verbs are `get`, `list`, `search`, `read`, `fetch`,
   `query`, `find`, `describe`, `view`, `lookup`, `retrieve` and `show`; a name that also carries a
   write verb (`create`, `update`, `delete`, `send`, `post`, `resolve` and so on) is not a read.
   A server with no read tool cannot be a source: drop it silently.
4. **Probe each kept server with one read call, capped at one result** (`limit: 1`,
   `maxResults: 1`, the narrowest fields). A probe answers *does this connector respond*, nothing
   more. If the hook denies it, the name did not read as a read; pick another read tool or drop the
   server.
5. **Propose every server that answered to the PM at Gate 1 as a candidate source**, one line
   each: the server, the read tools it exposes, and what it plausibly holds (tickets, call
   recordings, a CRM, chat). **Only the sources the PM confirms are used.** A connector that
   exists in the session is not a connector the PM agreed to have mined; silence is not consent.
   Record the confirmed ones, and the ones declined, in `state.json.source_access`.

## Collecting from a source with no guide

A collector dispatched for a confirmed server that has no adapter under `references/sources/`
follows the no-adapter defaults in [SKILL.md](../../SKILL.md) and the record contract in
[evidence-record.md](../evidence-record.md), and in addition:

- **Use only read tools**, the ones the probe found. Never call a tool the probe classed as a
  write; the hook will deny it during interview and research, and the connectors have no undo.
- **Record it under `source: "mcp"`** with `access_mode: "mcp"`. The `source_ref` **must start
  with the server name**, then a colon, then the system's own stable id: `notion:page/abc123`,
  `linear:ENG-412`. The validator rejects `source: "mcp"` with any other `source_ref` shape or any
  other `access_mode`. The prefix keeps two servers' ids from colliding and tells a reader where
  to look. If the system *is* one the schema names (`jira`, `gong`, and so on) and has a guide,
  use that name and its guide instead.
- **Name the fragment per server**: `evidence-fragments/mcp-<server>-r<round>.json`, so two
  unguided servers in one round do not overwrite each other.
- **Fix your source-side choices and write them down in `coverage_note`**: which field is the
  `source_ref`, which is the `url`, which timestamp is the `date`. They must match across rounds
  or dedup fails silently.
- **Strip people.** Most connectors return names and addresses alongside the content. Take the
  role and the account, drop the person, and scan excerpts for mentions before writing.
- **Cap every call.** Narrow fields, a result limit, and follow pagination only as far as the
  question needs; say in `coverage_note` how far you went.
- **If a call fails, report it** as `sources_failed` with the actual error. Do not fall back to
  a browser or to a different tool. Only when the probe or the calls fail outright is an export
  in `inbox/local` the fallback: tell the PM at Gate 1 that one would bring the source in.

If the same unguided source turns up in several runs, that is the sign to write it a guide
alongside the three examples.
