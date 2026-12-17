---
name: discovery-feedback
description: Turn customer feedback into themes backed by exact quotes. Use when a PM uploads or pastes support tickets, call notes, survey answers or a feedback export and wants to know what customers are saying, or when discovery-run dispatches feedback collection or ingests a feedback input file.
---

# Discovery Feedback Collection

**Before writing, read [writing-style.md](../discovery-run/references/writing-style.md).**

Collects feedback evidence for one discovery run. Normally dispatched by `discovery-run`,
one subagent per source.

## Which mode

- **Run mode:** you were given a `slug`, a `mode` or a run's folder, by `discovery-run` or by the
  user. Follow everything below except "On its own".
- **Standalone mode:** you were given none of them. Read
  [standalone.md](../discovery-run/references/standalone.md), then follow only "On its own". The
  rest of this page is about files a run has and you do not, except where that section sends you
  to it.

If the user points at a run's folder without saying what they want from it, ask.

## On its own

**You need** a file or pasted notes, and what the user wants to learn. If they did not say what, ask.

1. **Count before you read.** For a table, count the rows with code, as parsed rows and not lines: a
   comment with a line break in it is one row. Then read every row, in batches if there are many.
   If you cannot finish, say which rows you left out.
2. **Sort the voices.** Keep a colleague's opinion apart from customers' own words. A support agent
   describing a customer is a colleague. A request for a feature is evidence of a need: report the
   need, and the feature as its context.
3. **Check the quotes.** Before answering, check with code that every quote appears in the source,
   ignoring only differences in whitespace and quotation marks. Correct or drop one that does not.
   If a quote names a person, choose a part of it without the name.

**Answer with:**

- "Read <read> of <total> rows", or the same for notes ("read 3 of 3 notes").
- The themes, strongest first. Each has a count of the rows behind it, how many customers they came
  from, and two or three quotes with their row, role and customer.
- Where the sources disagree.
- Which customers dominate, as a number: "2 of 14 customers wrote 9 of 20 rows".
- What is missing: what the user asked about and nobody mentioned.

Without a way to run code, say that the counts and quotes were checked by eye.

## Inputs

- `slug` — the run
- `outcome` — the measurable outcome from `brief.md`
- `terms` — scoped search terms from the interview
- `source` — the single source this invocation covers
- `access_mode` — `mcp`, `rest`, or `file`, as decided at Gate 1
- `round` — 1 for the initial research pass, 2 or 3 for iteration rounds

## Workflow

1. Read [references/evidence-record.md](references/evidence-record.md). It is the contract.
2. Read the adapter for your source under `references/sources/`. If `access_mode` is `file`,
   also read [references/file-drop.md](references/file-drop.md).

   **If you were sent to a file the run's manifest declares, read
   [references/sources/local.md](references/sources/local.md) as well** — whatever `source` the
   entry names. A manifest entry may name a known source, and then both apply: `local.md` governs
   the manifest-side fields (`local_ref`, `export_date`, the citation rule) and the named source's
   own adapter governs everything it knows about that source's shape. Neither replaces the other.

   **If no adapter exists for your source** — list `references/sources/` rather than assuming;
   the set grows, and [references/sources/any-mcp.md](references/sources/any-mcp.md) covers a
   connector the PM already has that no guide names — then [references/evidence-record.md](references/evidence-record.md) plus
   [references/file-drop.md](references/file-drop.md) are the whole specification. Do not invent
   source-side conventions: they must match across rounds or dedup fails silently and the ledger
   double-counts. Use these defaults and state in `coverage_note` that you ran without an adapter.

   - **`source_ref`** — the export's own stable id column (`id`, `call_id`, `ticket_id`). If the
     export has no id column, say so in `coverage_note` and use the row number, noting that a
     re-export may renumber it.
   - **`url`** — the record's link if the export carries one. If it does not and you are
     reading a file the run declared, leave `url` null and name that file in `local_ref` —
     a weaker citation, counted and disclosed as one. With neither, the row cannot become a
     record: report the whole source in `sources_failed` with that reason rather than emitting
     citations a reader cannot open.
   - **`date`** — the column naming when the material was created, never the export date.
   - **`account`** — the account column, never a name column.
   - **`speaker_role`** — the role column, never a name column. **Required for `verbatim` and
     `summary`** — `null` only for `artifact` and `metric`; placeholders like `unknown` are
     rejected.
     If the export has no column naming a role, do not relabel the record `artifact` to escape
     the requirement and do not invent one — say what the export lacks in `coverage_note` and
     give the narrowest role its content supports, or report the source in `sources_failed`.
   - **`voice`** — one of `customer`, `partner`, `internal`, `vendor`, `published`. **Whose mouth
     the words came from, not whose opinion they describe.** Someone at your own company (a product marketing lead, say)
     relaying win/loss feedback is `internal`, not `customer` — you are trusting the relay, and a
     recommendation resting on your own company restating its customers is the thing this field exists
     to count. A prospect speaking in a call is `customer`; an implementation agency is
     `partner`; a vendor's own documentation or marketing is `vendor`; a published third-party
     article, report or dataset is `published`.
3. Search. Start from the outcome, not from the terms — the terms are a starting point, and
   the most useful evidence often uses different vocabulary than the PM did.
4. Write `$RUN/evidence-fragments/<source>-r<round>.json` matching
   `${CLAUDE_PLUGIN_ROOT}/schema/evidence-record.schema.json`.

   **If you were dispatched for one manifest entry rather than for a whole source, the name is
   `local-<nn>-<slug>-r<round>.json`** — `<nn>` the entry's 1-based position in the manifest's
   `files` array zero-padded to two digits, `<slug>` the filename lowercased with runs of
   non-alphanumerics collapsed to single hyphens. Two dropped files both declared `source: local`
   would otherwise both write `local-r<round>.json`, and the second would overwrite the first:
   the merge then reports a clean run over evidence deleted between collection and merge, which
   nothing downstream can detect. The position prefix is what makes the name unique — the slug is
   lossy, since `a b.txt` and `a-b.txt` are two files the manifest accepts and both slug alike.
5. Return the manifest only.

## Judgement

**What counts as evidence.** A customer describing their situation is evidence. A colleague
speculating about customers is `inference`. A customer proposing a solution is evidence of
their *need* — record the need, and the requested solution as context.

**Look for absence.** If the outcome concerns a workflow and no source mentions it, that is a
finding. Report it in `coverage_note`; do not pad with weakly related records.

**Do not synthesise.** You collect. The master merges and `discovery-summary` concludes.
Resist writing a narrative — your job is the ledger.

## Synthesis mode

When invoked with `mode: synthesis` instead of a `source`, do not collect. Read the merged
`evidence.json` and write `$RUN/feedback.md`: themes with citation ids, disagreements between
sources, which accounts dominate the evidence, and every entry from `sources_failed` as a
stated gap.
