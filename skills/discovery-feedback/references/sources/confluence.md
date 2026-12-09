# Confluence Adapter

**Tool names verified live on 2026-07-31** against the Rovo MCP Server. Resolve tools from your
own session regardless — if no Confluence tool is present, report `sources_failed` and stop.
Guessing produces an agent that improvises and reports success.

| Purpose | Tool |
|---|---|
| CQL search | `mcp__atlassian__searchConfluenceUsingCql` |
| Fetch one page body | `mcp__atlassian__getConfluencePage` with `contentFormat: "markdown"` |
| Space inventory | `mcp__atlassian__getConfluenceSpaces` |
| Page discussion | `mcp__atlassian__getConfluencePageFooterComments` / `…InlineComments` |

The record shape is defined once in [../evidence-record.md](../evidence-record.md). This file
adds only the Confluence-side facts that cannot be derived from it.

## Probing, as opposed to collecting

If you are only confirming the connector answers — the master's Gate-1 access probe — pass
**`limit: 1`** and stop at the first response. An uncapped probe overflowed here on 2026-07-31
and again on 2026-08-11; 15 pages across 6 spaces is a small result set and still too large,
because each carries body excerpts and author metadata.

There is a second reason to cap it here that Jira does not have: **the search payload embeds
author `email`, `publicName` and `displayName`**, and personal spaces are titled with a person's
name. A one-row probe keeps almost all of that out of context in the first place, which is
cheaper than redacting it afterwards.

## Retrieval

1. Reuse the `cloudId` from the Jira handshake.
2. Search with `text ~ "<term>" AND type = page ORDER BY lastmodified DESC`. Prioritise, in
   order: customer research write-ups, discovery notes, post-mortems, then architecture pages.
3. Search results carry a `summary` field. **That is a search snippet, not the page** — never
   quote from it. Fetch the page and quote what you actually read.
4. **The search response is far more PII-dense than the page fetch.** Each search result embeds
   `content.history.createdBy` with `email`, `publicName` and `displayName`. The page fetch
   carries only opaque `authorId` / `ownerId` account ids — no name, no address. Verified
   2026-08-11. Take metadata from the fetch where you can, and never copy a field from the
   search result's `createdBy` block into a record.
5. **Watch for personal spaces.** `resultGlobalContainer.title` is the space name, and personal
   spaces are titled with a person's name. That is a space title, not evidence about a customer:
   do not put it in `account`, and do not let it reach an excerpt.

## Dates — corrected 2026-08-11

**An earlier version of this file said the connector cannot return a creation date. That was
wrong, and it is worth knowing why: it was written from one probe of one response shape and
generalised.** Both paths carry it, verified live 2026-08-11:

- **CQL search** → `results[].content.history.createdDate`, ISO (`2026-07-29T12:06:22.177Z`)
- **Page fetch** → top-level `createdAt`, ISO, same format

`lastModified` is also ISO in the search response (`2026-08-11T09:51:51.000Z`). The
human-formatted string is `friendlyLastModified` ("about 3 hours ago") — a different field.

Resolve `date` in this order:

1. **A date stated in the page content.** Research write-ups on this instance head each session
   with one (`## 30.06.2026`). Prefer it: that is the date the conversation happened, which is
   what `date` means, and a page created today may describe a conversation from months ago.
2. **`createdDate` / `createdAt`**, truncated to its first ten characters.
3. **`lastModified`**, only when you are recording what the page *currently asserts* rather than
   when it was written. Say so in the excerpt — a 2023 page edited last week otherwise looks new.

The old step 3 (bracketing `created` with repeated CQL probes) is deleted. It was an expensive
workaround for a problem that does not exist.

## Source-side choices

- **`source_ref`** — the page id, never the page title (titles change; ids do not, and dedup
  keys on this).
- **`url`** — **construct it. There is no `webUrl` field**; verified 2026-08-11, an earlier
  version of this file named one that does not exist. The search result carries a relative
  `url` (and an identical `content._links.webui`) such as
  `/spaces/ABC/pages/1234567890/Page+Title`. Prefix it with
  `https://<your-site-host>/wiki` to get an openable link. The page *fetch* response
  carries no link at all — build it from the page id if that is all you have. Never use
  `_links.self`: it is a `rest/api` url that will not open for a human reader.

  **This defect would have emitted zero records, not bad ones.** No `webUrl` means no `url`, and
  a Confluence record read over MCP has no other citation available to it — `local_ref` belongs
  only to records read from a dropped file. So a collector following the old text would have
  reported Confluence in `sources_failed` and looked like a source with nothing to say.

  **That refusal is correct, and it is not to be worked around.** A collector that cannot build a
  resolvable url does not reach for `local_ref` instead; naming a file you did not read fails
  `LOCAL_REF_WITHOUT_FILE_MODE` at the gate, and would in any case put a citation nobody can open
  into the ledger. Report the source as failed and say why.
- **`date`** — per the section above.
- **`account`** — usually `null`. A research write-up is the author's synthesis, not a customer
  speaking. If it quotes a customer, attribute the account and use `kind: "verbatim"` for that
  excerpt.
- **`speaker_role`** — **required for `verbatim` and `summary`.** "Not a customer speaking" is
  not "nobody speaking": the author is the speaker, and their standing is what a reader weighs —
  `product manager (project brief author)`, `CSM / product recurring feedback review`, `head of
  CRM consultancy`. For a quoted customer use their role, not the page author's. `null` only for
  `artifact` and `metric`; placeholders like `unknown` are rejected.
- **`voice`** — always `internal`. A page written inside your company is your company's voice even where it
  quotes a customer verbatim; `voice` counts who wrote the page, not whose words it carries.
- **Granularity** — one record per distinct finding, **and one per dated section**. Interview
  pages here accumulate sessions under dated headings years apart; one record spanning two of
  them carries a single date that is wrong for half its content.

## Instance conventions

Every Confluence site has its own conventions. Learn yours early and note them in
`coverage_note`.

- Space names often follow a convention (type prefixes such as `[team] …`, or per-service
  platform spaces). Read the space list once before you search.
- Product and research spaces usually hold the discovery-relevant material: customer interview
  write-ups titled by account name, recurring feedback-review pages, release changelogs,
  per-project briefs. Client-success and support spaces hold client-facing operational
  material. Engineering spaces hold architecture.
- Research write-ups are dense with personal names — colleagues, buyers, and pasted chat
  threads with display names attached. This is where the roles-only rule earns its keep: take
  the role, drop the name.
