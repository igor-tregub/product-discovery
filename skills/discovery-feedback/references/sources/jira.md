# Jira Adapter

**Tool names verified live on 2026-07-31** against the Rovo MCP Server.
Resolve tools from your own session regardless — if one is absent, report
`sources_failed` rather than improvising.

| Purpose | Tool |
|---|---|
| cloudId handshake | `mcp__atlassian__getAccessibleAtlassianResources` |
| JQL search | `mcp__atlassian__searchJiraIssuesUsingJql` |
| Fetch one issue with comments | `mcp__atlassian__getJiraIssue` |
| Field-label → `customfield_*` id map | `mcp__atlassian__getJiraIssue` with `expand: "names"` |
| Project list, if the interview named none | `mcp__atlassian__getVisibleJiraProjects` |

The record shape is defined once in [../evidence-record.md](../evidence-record.md). This file
adds only the Jira-side facts that cannot be derived from it.

## Probing, as opposed to collecting

If you are only confirming the connector answers — the master's Gate-1 access probe — pass
**`maxResults: 1`** as well as a narrow `fields` list, and stop at the first response.

The two are not the same rule and narrow fields do not substitute for the cap. An uncapped probe
overflowed here on 2026-07-31 and again on 2026-08-11 **with** `["key","summary","created",
"project"]` in place, because 50 rows of anything overflows. A probe needs one row. Record what
the probe showed — including `isLast: false`, which tells you the corpus is larger than the page
and is worth writing into `source_access` — and leave the searching to collection.

## Retrieval

1. Obtain the `cloudId` via `getAccessibleAtlassianResources`. Never hard-code a site URL.
2. Search with JQL built from the discovery's scoped terms. Start broad, then narrow:
   - `text ~ "<term>" ORDER BY created DESC`
   - Add `AND project IN (…)` only if the interview named projects.

   **Always pass a narrow `fields` list — and do not include `project`.** Corrected 2026-08-11:
   the previously recommended `["key","summary","created","project"]` **still overflows**
   (73k characters, 1,230 lines for 50 issues) because `project` expands to a full object with
   avatar urls. Use `["key","summary","created"]` and scope the project in the JQL instead
   (`AND project = DTCT`), which returns inline. Verified both directions live.

   `maxResults` has a floor of 50, so you cannot take a cheap sample — narrow the JQL instead.
   Leave `searchResultMode` at its default; never request counts.

   **Check `isLast`.** The response carries `isLast` and a `nextPageToken`. `isLast: false` means
   more issues match than you saw — say so in `coverage_note` with the count you did see. A
   truncated search reported as a complete one is the failure this whole contract exists to stop.

   **If a response does overflow**, it is spilled to a file rather than returned. Do not read that
   file wholesale into your context — extract what you need
   (`jq -r '.issues[] | "\(.key) | \(.fields.created[0:10]) | \(.fields.summary)"'`) and then
   fetch the promising issues individually.
3. For each promising issue, call `getJiraIssue` with an explicit field list plus `"comment"`,
   and `responseContentFormat: "markdown"` so `description` arrives as text rather than ADF.
   Mine summary, description, comments, links and labels.

## Source-side choices

These must be the same every run — dedup keys on `source_ref`, and the leakage audit keys on
`date`.

- **`source_ref`** — the issue key (`PROJ-1234`), never the numeric issue id.
- **`url`** — the `webUrl` the response already carries
  (`https://<your-site-host>/browse/<key>`). Never `self`: that is an
  `api.atlassian.com` REST URL and will not open for a human reader.
- **`date`** — `fields.created` truncated to its first ten characters. It arrives as
  `2026-07-28T10:57:26.909+0200`, and the offset is the reporter's, so an issue filed late in
  the evening can land a day either side. Accept that; do not invent precision. When quoting a
  comment, use that comment's `created`.
- **`account`** — from the custom fields named below, else the account named in the text, else
  `null`.
- **`speaker_role`** — **required for `verbatim` and `summary`**, and never their name. Jira
  reporters are your colleagues, so the role is theirs: `support engineer`, `L3
  engineer`, `product owner`. When the ticket relays a client, say so — `support engineer
  relaying client report` carries the provenance chain that a bare `support engineer` loses.
  `null` only for `artifact` and `metric`; placeholders like `unknown` are rejected.
- **`voice`** — always `internal`. Jira is your company's system: a ticket quoting a client verbatim is
  still your company restating the client, which is exactly what `voice` exists to count separately
  from `customer`.
- **Granularity** — one record per distinct point, not one per issue. A ticket raising three
  separate needs is three records.

## Instance conventions

Every Jira instance has its own conventions. Learn yours in the first call or two and keep the
notes in `coverage_note`; do not assume another instance's.

- **Find which projects carry customer-reported issues** (often a support project) and which carry
  internal work. Customer-facing summaries are often account-prefixed (`Acme: …`), which is the
  cheapest account signal you will get.
- **Account-bearing custom fields.** Never hard-code the ids — call `getJiraIssue` once with
  `expand: "names"` and read the returned `names` map, because ids are per-instance and move.
  Look for fields named for a client, brand, organization or CRM account, and use them in
  priority order of how specific they are.
- **CRM links are cross-links, not integrations.** Descriptions may carry blocks of links to a CRM
  (HubSpot, Salesforce). Treat these as pointers for a future adapter: do not follow them, and
  never report a CRM ticket as Jira evidence.
- Rich-text **custom** fields can still return ADF objects even with
  `responseContentFormat: "markdown"` — only `description` is converted.

## Traps

- **The payload is full of PII.** `reporter`, `assignee`, `creator`, comment `author`,
  attachment `author` and several person-typed custom fields each carry `displayName` **and**
  `emailAddress`. Comment bodies embed `@Name` mention text. Copy none of it into a record, and
  strip mention text out of an excerpt before writing it.
- **Comments paginate.** `fields.comment` reports its own `maxResults` and `total`. If `total`
  exceeds what arrived, say so in `coverage_note` instead of treating the visible comments as
  the whole thread.
- A closed "won't do" with a stated reason is unusually valuable — record it, and note it for
  `discovery-solution`, which uses prior attempts to judge feasibility.

## Failure handling

If the connector is unavailable or a call fails, do not fall back to browser navigation.
Return `sources_failed: [{"source": "jira", "reason": "<the actual error>"}]` along with
whatever records you did gather.
