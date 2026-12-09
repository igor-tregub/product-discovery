# Evidence Record Contract

Every collector returns an object matching `${CLAUDE_PLUGIN_ROOT}/schema/evidence-record.schema.json`.

## Hard rules

1. **Never assign an `id`.** The master assigns `EV-N` when it merges. Ids must be stable
   across iterations, which only works if one actor issues them. The schema has no `id`
   property and forbids extra properties, so an attempt will fail at the tool layer.
2. **A reader must be able to get back to your source.** Either a resolvable `url` — one a
   reader can open to find your excerpt — or a `local_ref` naming the dropped file you read,
   or both. Never neither: no citation, no record. `local_ref` belongs only on a record whose
   `access_mode` is `file`, because nothing else read a file and so has no file to name.

   The two are not equals. A record cited only by a filename cannot be re-opened by anyone
   checking you, so the run counts these separately and discloses the share. Whenever the
   material has an online original, carry the `url` too — reading the export does not stop the
   original being citable.
3. **`date` is when the material was created**, not when you read it. `retrieved` is when
   you read it.
4. **`excerpt` is a short quotation or tight paraphrase.** Never paste a whole transcript,
   ticket, or page. If you need three separate points from one call, emit three records.
5. **Record the provenance, not the person.** `speaker_role` ("operations lead") is
   **required and non-empty on every `verbatim` and `summary` record** — `validate.py` rejects
   the record without one, and placeholders (`unknown`, `n/a`, `tbd`, `anonymous`) count as
   nothing. Never an individual's name. Account names in `account` are fine and are needed for
   the bias check later.

   The role is not decoration. "client, relayed verbatim by your support team" and "your L3
   engineer" are different kinds of evidence, and nothing downstream knows who any named
   individual is. If genuinely nobody was speaking — a page, a ticket, a number — the record is
   an `artifact` or a `metric`, and those carry no role.

   **One exception, scoped to `access_mode: "file"`: a name already in the prose of an excerpt.**
   A meeting note or transcript names people in running text, where a name cannot simply not be
   read the way a column can — removing it means altering the excerpt, and altering an excerpt is
   exactly what the precision audit exists to catch. So an excerpt from a file is quoted as the
   document has it, names intact, with `speaker_role` recorded alongside as for any other record.
   The role is still what carries the evidential weight; the name is a by-product of not editing.

   Scoped to the access mode and not to a source name, because that is the property that
   justifies it: a Drive export, a dropped call transcript and a consultant's PDF all put names
   in prose, and a live connector answering in structured fields does not. `discovery-audit`
   carries the matching exception, so a faithful quote is not reported as a defect.

   **This covers a name in prose in an `excerpt`, and nothing else.** It does not cover email
   addresses, which fail `PII_VALUE` in any field and cannot be waived by a run — see
   [sources/local.md](sources/local.md) for what to do when the span you wanted contains one. It
   does not license a name in any other field: `speaker_name`, `attendee` and the rest stay
   forbidden keys for every source, this one included. And it is not licence to *seek* names —
   quote the span that carries the claim, not the one that carries the introductions.
6. **`voice` is whose mouth the words came from, not whose opinion they describe.** Required and
   non-empty on **every** record — `validate.py` raises `BAD_VOICE` for a value outside
   `customer`, `partner`, `internal`, `vendor`, `published`, and `MISSING_REQUIRED_FIELD` for an
   absent one. Someone at your own company relaying a customer's feedback is `internal`, not `customer`: you
   are trusting the relay, and a conclusion resting on your own company restating its customers is the
   thing this field exists to let a reader count. `customer` and `partner` are reserved for the
   customer's or partner's own words, reached directly; `vendor` is a **third-party** vendor's
   own documentation or marketing — your own company's published material is `internal`, never `vendor`;
   `published` is third-party material with no vendor or partner behind it. Unlike
   `speaker_role`, this is not a source-field lookup — your source's adapter states its default,
   because who is speaking is a property of the source, not of any one row.
7. **Uncitable claims go in `inference`, not `records`.** Tree nodes may not cite inference.
   Put analyst judgement there and it survives into the summary as clearly-marked inference;
   put it in `records` with neither a `url` nor a `local_ref` and it will be rejected at the
   gate. Naming a file you did not read is not a way past that gate: a `local_ref` on anything
   other than an `access_mode: file` record is itself rejected.
8. **Report what you could not reach** in `sources_failed`. A thin result that looks complete
   is worse than a thin result that says so.
9. **State your coverage** in `coverage_note`: which terms you searched, and what you
   deliberately skipped.
10. **Choose `kind` by what the excerpt *is*, not by its source.** `verbatim` = a customer's own
    words. `summary` = your condensation of someone's analysis. `metric` = a number with a
    definition. `artifact` = platform documentation or a competitor's published material.

## What the adapters do and do not cover

This file is the only definition of the record shape. Your source's adapter file adds only what
cannot be derived from it: how to retrieve, which source field supplies `date`, what constitutes
one record, where `account` and `speaker_role` live, the source's default for `voice`, and traps
specific to that source. If an adapter appears to contradict this file, this file wins — report
the contradiction.

## Writing your fragment

Write to `$RUN/evidence-fragments/<source>-r<round>.json` (`mcp-<server>-r<round>.json` for a connector with no guide: see [sources/any-mcp.md](sources/any-mcp.md)) using the schema shape — `round` is
passed to you, and round-suffixing keeps each iteration's pass inspectable. Then return this
manifest as your final output:

```json
{"source": "jira", "records": 14, "inference": 1,
 "path": "…/evidence-fragments/jira-r1.json",
 "sources_failed": [], "top_findings": ["…", "…", "…"]}
```

Return the manifest only. Do not return the records themselves — the master's context must
stay free to hold the tree.
