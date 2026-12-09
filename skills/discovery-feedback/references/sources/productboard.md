# ProductBoard Adapter

**Live, via the official MCP connector.** Server `https://mcp.productboard.com`, user scope,
OAuth. Your workspace is the one at `<workspace>.productboard.com`. The record shape is defined once in
[../evidence-record.md](../evidence-record.md); this file adds only the ProductBoard-side facts
that cannot be derived from it.

This adapter replaced a CSV file-drop path. The figures below were measured on one live
workspace against the export it replaced; they show the *shape* of the gaps to expect, not the
numbers you will see. Measure your own and report them in `coverage_note`.

## What this connector can and cannot see

`feedback_list_feedback` **requires** entity ids — it returns feedback *linked to* features,
components, products or subfeatures. It has no by-id lookup and no free-text search over notes.

**Therefore untriaged notes are unreachable.** Every item returned across all probes came back
`processed: true`, and an explicit `processed: false` query returned empty. In the export it
replaced, about one in ten topic-matching notes was `Unprocessed`, and nearly all of those were
recent — untriaged skews recent, so the gap is in the freshest material.

This is acceptable **only if triage at the PM's company is routine hygiene, done continuously and
independently of any run** — ask the PM at Gate 1 whether it is. If that ever stops being true, this adapter goes
blind in a way it cannot detect, and the file-drop path has to come back. Say so at Gate 1 if the
PM mentions triaging *for* the discovery — evidence hand-picked for relevance before collection is
a prior, not a finding, and no downstream bias check can see it.

There is also no note entity type. `entities_get_entities` rejects a numeric note id and a note
URL alike with `invalid_id_format`. Do not try to look a note up directly.

## Retrieval — two sweeps, unioned

Run both. They find different things, and neither is a superset.

### 1. Walk the component tree (primary)

```
entities_search_entities(entityTypes: ["component"],
                         filter: {type: simple, target: "name", operator: "CONTAINS", value: ["<topic>"]})
```

then, for each component found, its features **by parent, not by name**:

```
entities_search_entities(entityTypes: ["feature"],
                         filter: {type: simple, target: "parent", operator: "IN", value: ["<component id>"]})
```

**Name-matching features is not sufficient and fails silently.** On the workspace measured, a
topic component held 30 features and searching feature names for the topic found 25. The 5
missing features held 5 ledger records that a name-only sweep reported as unreachable.
Neighbouring components matter too: a broad parent component can hold close to a hundred features,
and the topic's evidence is spread across it.

Start from components, take their features by parent, and include the components themselves as
feedback targets — feedback attaches at component level as well.

### 2. Search entity names (complement)

The same `CONTAINS` search on feature names, for entities that sit outside the components you
found. Union the ids with sweep 1 and dedupe before listing feedback.

### 3. List the feedback

```
feedback_list_feedback(ids: [<every entity id from both sweeps>])
```

Ids combine with OR, so pass them in one call. Pagination is an opaque cursor at 20 items per
page — **follow `nextCursor` until it is absent**, or you will silently take the newest 20.
Archived feedback is hidden unless you pass `archived: true`; make one extra call with it set.

**Never construct or transform an id.** Pass whatever a tool returned, verbatim.

## Field mapping

| Record field | From | Notes |
|---|---|---|
| `source_ref` | the trailing number in `displayUrl` | the note id, the same id space the old export used |
| `url` | `displayUrl`, verbatim | **Do not construct it.** The API returns the canonical one |
| `date` | `createdAt`, first 10 chars | Not any updated timestamp, which moves when someone re-tags a note years later |
| `excerpt` | `content` | Conversation feedback arrives with `**Customer:**`/`**Agent:**` turn prefixes; opportunity feedback as `Key: value` lines |
| `account` | `customer`, **person stripped** — see below | |
| `tags` | `tags` | |
| `access_mode` | `"mcp"` | Load-bearing: `sample.py` decides verifiability from this, not from the source name |
| `speaker_role` | the turn prefix on the line you excerpted — see below | **Required** for `verbatim` and `summary`. `validate.py` rejects the record without it |
| `voice` | `**Agent:**` → `internal`; `**Customer:**` → `customer` for a brand, `partner` for an agency filing on a client's behalf — see below | Same prefix that sets `speaker_role`, plus the account convention below |
| `kind` | `verbatim` when `content` is the client's own words, which it often is; `summary` when one of your colleagues wrote up what a client said | |

## Who was speaking

**This adapter used to say `speaker_role` is "usually null".** It was followed exactly: on one
past run most ProductBoard records carried no role, some of them direct quotations. The rule and
the data agreed perfectly, which is why nothing noticed for a month.

Conversation feedback arrives with turn prefixes in `content`. The role comes from the prefix on
the turn you actually excerpted — not from the note as a whole, because one note routinely
contains both:

| Prefix on the excerpted turn | `speaker_role` |
|---|---|
| `**Customer:**` | the client's function where the note states it — `operations lead at <account>`. Only if it does not: `client at <account>, in their own words` |
| `**Agent:**` | your support team, relaying a client report |

The same prefix sets `voice`, but the prefix alone does not finish the job. `**Agent:**` is
always `internal`, regardless of how closely it paraphrases the client, and so is an internal
submission from one of your own company's addresses filed on a client's behalf, whatever
`account` says (see the instance conventions below). A `**Customer:**` turn is `customer` only when the submitter
is a brand — the same conventions note that `customer` also carries agencies filing on a
client's behalf, and a submission from one of those is `partner`, not `customer`: an
implementation partner speaking for itself is not the client speaking, even though the field
that names the submitter is itself called `customer`.

Opportunity feedback arrives as `Key: value` lines with no prefix, and this leaves both fields
without one. **Which field carries the submitter is not yet established** — it needs a live
probe the connector has not been available for. Until it is, say so in `coverage_note` and give
both `speaker_role` and `voice` your best supported reading from the note text — `internal` if the
note reads as a write-up, `customer` or `partner` (by the same brand-versus-agency read as above)
if it reads as the submitter's own words. Do not write `null` and move on: that is what produced
the gap.

**Never derive the role from `kind`.** `verbatim` already means "the client's own words", so a
role computed from it would agree by construction, satisfy the validator, and tell a reader
nothing they did not already know.

**Placeholders are rejected.** `unknown`, `n/a`, `tbd`, `unspecified`, `anonymous` and similar
are treated as no role at all. If you genuinely cannot attribute an excerpt, the record is an
`artifact`, not a `verbatim`.

## The `customer` field carries PII, fused

`customer` arrives in one of three shapes:

```
jane.doe@example.com @ Acme Retail (acme.example)    <- email + account
Acme Retail (acme.example)                           <- account only
jane.doe@example.com                                 <- email only
```

**Take the account, drop the person.** Split on `" @ "` (space-at-space) and keep the right-hand
side; when nothing remains but an address, `account` is null rather than a domain guessed from it.
The CSV path kept `company_name` and `user_email` in separate columns and protected the roles-only
rule by simply never reading one of them. That safeguard does not survive the move — here the two
arrive fused, and the account is what the sampling-bias check counts, so you cannot drop the field
wholesale either.

`validate.py` enforces this independently: any email address in any record value is a `PII_VALUE`
error. Do not rely on it to catch your own output — it is the backstop, not the rule.

`content` is client-written prose and may quote colleagues by name. Scan before writing. It may
also carry unresolved mention tokens. **Leave mentions unresolved during collection**: the tool
that resolves them is a write-class call, and the plugin hook denies it during research. Take the
role from the surrounding text; if a mention's target matters, say so in `coverage_note` and let
the PM resolve it afterwards.

## Never write

`feedback_create_feedback`, `entities_entity_operations`, `entities_update_entity_status` and the
`documents_*` writers are in the tool surface. **A collector calls none of them.** ProductBoard's
own workspace guide states nothing created through these tools can be removed, and there is no
preview and no undo. A discovery reads.

## Instance conventions

Every workspace has its own. Learn yours from the first sweep and record them in `coverage_note`.

- **Roadmap-portal submissions look like boilerplate but frequently are not. Judge by content,
  never by title.** If your portal files submissions under templated titles (for example
  `<Company> Roadmap - vote for <X>`), expect most matches to carry the template and only a
  minority to be genuine votes-for-existence; on the workspace measured it was roughly 58 of 83
  against 23. The rest carried a specific, recordable need under a generic title.
- Votes for a feature to *exist* (often filed before it shipped) answer a different question from
  "what is missing from it". The component-level sweep returns these in bulk. Set them aside,
  record the rest, and say in `coverage_note` how many you set aside and on what basis.
- `customer` can include agencies as well as brands. An agency speaks for several clients; do not
  treat one as a single account when counting concentration.
- Notes filed by your own staff on a client's behalf show an internal address as the customer.
  The account is your company; the *client* is usually named in the body. Record what the body
  says, and never the address.

## `coverage_note` must state the blind spot

Every fragment from this source says, in words, that only triaged feedback was reachable, and that
notes not yet linked to a feature or component are invisible to the sweep. A source that quietly
returns the triaged subset reads exactly like a source that returned everything.

Report the sweep too: which components and features were walked, and how many entities each sweep
contributed. A narrow sweep fails by returning less, not by erroring.

## Failure handling

If the connector is unreachable, unauthenticated, or returns `FORBIDDEN`, report
`sources_failed: [{"source": "productboard", "reason": "<the message, verbatim>"}]`. Do not fall
back to a stale export without saying so — a file-mode record must carry `access_mode: "file"` and
an `export_date`, which is what keeps it out of the agent-verifiable half of the audit.

`PERMISSION_DENIED` on an entity type usually means the member's role is not on the workspace's
list of roles permitted to connect agents. That is an admin setting, not a bug to work around.
