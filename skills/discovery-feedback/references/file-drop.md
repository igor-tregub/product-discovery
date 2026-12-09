# File-Drop Fallback

Used when a source has no MCP connector and no REST token. Records are identical in shape;
only provenance differs.

## Mechanics

1. Raw exports live in `$RUN/inbox/<source>/`. This directory is gitignored — it holds
   unredacted material and must not enter history.
2. **Never read a large export row by row into your context.** Past a few hundred rows you will
   start skimming, and nothing announces it — the fragment still comes back with records, a
   coverage note and no error. A quietly truncated pass is the failure mode here, because it is
   indistinguishable from a thin source.

   **Triage with a script instead.** Count the rows, then emit a compact table of just the
   columns you need to judge relevance, and read only the rows that survive:

   ```bash
   python3 -c "
   import csv,sys
   rows=list(csv.DictReader(open(sys.argv[1])))
   print(len(rows),'rows;',list(rows[0]))
   for i,r in enumerate(rows):
       print(i, '|', str(r.get('title',''))[:60], '|', str(r.get('notes',''))[:80])
   " "$RUN/inbox/<source>/<file>.csv"
   ```

   Adapt the column names to the export. The bulk never enters your context; only your triage
   view and the rows you then read in full do. This is the same technique that handles an
   oversized API response — extract, then fetch selectively.

   **Corrected 2026-08-11.** This step previously told you to refuse any export over roughly 200
   rows. That number was a guess written before any real export existed, and refusing was the
   wrong response: it pushes a human into hand-picking rows to fit an arbitrary ceiling, which
   silently makes their selection the corpus boundary. Scripted triage removes the need. If an
   export is genuinely too large to triage this way, say so in `sources_failed` with the row
   count — but try the script first.
3. Report in `coverage_note` how many rows the file held, how many you triaged, how many you
   read in full, and how many became records. A filtered corpus must never be described as a
   complete one, and the drop between those numbers is what tells a reader how filtered it is.

## Provenance rules

- `access_mode: "file"`
- `export_date`: the date the human exported the file. **Required.** If you cannot determine
  it, ask; do not guess.
- `export_filter`: the view, tag, or date range the human applied, as far as you can tell from
  the file. Say "unknown" if it is not discoverable — that itself is useful.
- `speaker_role`: the role column, never a name column. **Required for `verbatim` and
  `summary`** — `null` only for `artifact` and `metric`; placeholders like `unknown` are
  rejected. If the export has no column naming a role, do not relabel the record `artifact` to
  escape the requirement and do not invent one — say what the export lacks in `coverage_note`
  and give the narrowest role its content supports, or report the source in `sources_failed`.
- `voice`: **required on every record, and this file has no generic default for it.** A named
  source's adapter states its own (`jira` and `confluence` are always `internal`; `productboard`
  depends on which turn you excerpted); with none, decide it per record the way
  [sources/local.md](sources/local.md) does, and cross-check it against `speaker_role` — the two
  should never disagree about who was speaking.

## Why this matters

A manual export is a snapshot and it was filtered by a person. Both facts change how much
weight a conclusion drawn from it deserves, and neither is visible unless recorded.
