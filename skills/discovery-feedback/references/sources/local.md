# Source Adapter — Local Files

**Access is `file`, always.** The manifest entry is the whole input. Do not go looking for the
material anywhere else, and do not follow a link out of the file into a system you were not sent to.

Read [file-drop.md](../file-drop.md) first. Its triage rule applies unchanged: a file too large to
read whole gets a scripted triage pass, and `coverage_note` reports how many units the file held,
how many you triaged, how many you read in full, and how many became records. The drop between
those numbers is what tells a reader how filtered the pass was.

## Your input

One manifest entry, from `$RUN/input-manifest.json`:

```json
{
  "filename": "acme-call-2026-05-14.txt",
  "step": "feedback",
  "what_it_is": "call transcript, Acme operations",
  "date": "2026-05-14",
  "placed": "2026-08-17",
  "source": "local",
  "url": null,
  "account": "Acme"
}
```

The file is at `$RUN/inbox/local/<filename>`.

**`what_it_is` tells you what the file is, never what it says.** That is a rule on the PM and it
is deliberate. It is not a summary of findings, and if one has crept in, do not treat it as one —
read the file and let it say what it says. A collector that goes looking for what it was told to
find will find it, and nothing downstream can tell that apart from evidence.

## When the entry names a known source

If `source` is one of `jira`, `confluence`, `gdrive`, `productboard`, `gong`, `hubspot` or `web`,
**read that source's adapter too and let it govern the field mapping.** A ProductBoard export
routed through the manifest still gets the ProductBoard treatment — the sweep, the turn-prefix
mapping, the note-id handling. That knowledge exists because those defects were shipped once, and
arriving through a different door does not make them go away.

**Not every one of those names has an adapter file.** Every source in that list is one the
manifest accepts, and adapters were written for the sources that had been collected from live —
so a HubSpot or Gong export is an ordinary case with nothing source-specific to read. List
`references/sources/` and see, rather than assuming either way; the set grows. If there is no
file for the name, this adapter plus the field-mapping defaults in
[discovery-feedback](../../SKILL.md) are the whole specification — do not invent source-side
conventions of your own, because they must match across rounds or dedup fails silently and the
ledger double-counts. Say in `coverage_note` that you ran without an adapter, so a thin pass is
legible as one.

`source: "local"`, or no `source` at all, means this adapter is the whole specification.

## Field mapping

| Field | From |
|---|---|
| `source` | the entry's `source`, defaulting to `"local"` |
| `access_mode` | `"file"` |
| `local_ref` | the entry's `filename`, exactly |
| `url` | the entry's `url`, or `null` |
| `source_ref` | a location **within** the file — page, section, row, timestamp. Never the filename; that is `local_ref`'s job |
| `date` | the entry's `date` — when the material was created |
| `export_date` | the entry's `placed` |
| `account` | the entry's `account`, or null. Never a person |
| `speaker_role` | from the file's own content — an attendee list, a header, a speaker label |
| `voice` | decided per record, not defaulted per source or per file — see below |
| `kind` | `verbatim` for a quoted line, `summary` for your condensation, `artifact` for the document as an object, `metric` for a number |

**Copy `local_ref` from the entry, not from the path you opened.** They are the same string
today, and a normalised or resolved one will not match the manifest at the gate
(`UNKNOWN_LOCAL_REF`).

**Every field in that table is present.** `filename`, `step`, `what_it_is`, `date` and `placed`
are required of the manifest and the gate rejects an entry missing any of them, so you will never
be handed an entry that leaves `export_date` to your judgement. If one reaches you anyway, that is
a defect in the run and not a gap for you to fill: report the file in `sources_failed`, naming the
missing field, rather than inventing a date. A guessed `export_date` reads downstream as a measured
snapshot age.

**`url: null` makes every record from this file unverifiable.** Nobody can re-open it — not an
agent, not the PM, not later. Such records are excluded from the precision audit sample and
counted separately in the summary. That is by design, and it is also the reason to be more careful
here than anywhere else: nothing downstream will catch a mistake you make in this file.

## Excerpts and personal names

**Quote the file exactly. Never substitute, never redact.** Personal names already in the prose of
an excerpt are kept — a dropped transcript names people in running text where you cannot drop a
column, and altering an excerpt is exactly what the precision audit exists to catch. This is the
`access_mode: "file"` exception in [evidence-record.md](../evidence-record.md) item 5, and
`discovery-audit` carries the matching one, so a faithful quote is not reported as a defect. It
covers a name in an excerpt and nothing else: never in another field, and never a name you went
looking for rather than one the span you needed happened to carry.

**Email addresses are the exception and are not negotiable.** An address in any field fails
`PII_VALUE`, which no run may waive. When the sentence you wanted contains one:

1. **Quote a different span** that carries the same claim without the address. Choosing which
   sentence to quote is not altering a quotation.
2. If no span carries the claim without an address, **the claim does not become a record.** Say so
   in `coverage_note`, naming what was lost. Do not paraphrase it into a `summary` to get around
   the rule — that converts a quotation you could not use into an unattributable assertion.

## `speaker_role`

Required and non-empty on every `verbatim` and `summary` record. Take it from the file: an
attendee list, a document header, a speaker label on the line itself.

Do not invent one, and do not relabel a record `artifact` to escape the requirement — that is the
cheap way out and the merge checklist names it as such. If the file genuinely does not say who
was speaking, give the narrowest role its content supports and say in `coverage_note` what the
file lacks.

**Be careful here beyond the usual.** `validate.py` will reject an empty or placeholder role, but
its own comment says a vacuous-but-well-formed role "is the auditor's job, not the validator's" —
and unverifiable records are excluded from the auditor's sample. `meeting participant` on forty
records would pass every mechanical check in the flow and be read by nobody. Nothing here will
catch that except you.

## `voice`

**The inbox is not one source with one default.** A jira export and a confluence export are
always `internal`; this manifest entry could hold either of those, or a raw customer call
transcript, or an internal win/loss analysis, side by side across different files in the same
run. There is no single default this adapter can hand you.

**Decide it per record, the same way you decide `speaker_role` — not per file.** The common case
that makes this matter is a single call transcript that captures both sides of the conversation:
a customer on the call and one of your own AEs running it. That one file has no one voice.
Records drawn from the customer's turns are `customer`; records drawn from the AE's turns are `internal` — the
turn you actually excerpted decides it, exactly as it decides `speaker_role`.

**Cross-reference `speaker_role` once you have both — as a check on the answer, not a way to
reach it.** The two fields describe the same excerpt from different angles, and a mismatch
between them is a visible mistake rather than a silent one: `voice: customer` sitting next to a
`speaker_role` of "your sales lead" says one of your own employees' words were filed as the customer's
own. If you find yourself writing that pairing, one of the two fields is wrong — go back to the
file and check which.

## Never write

Never create, edit, comment on or move anything, in any system. Read only.
