---
name: discovery-market-research
description: Research competing products, observable competitor roadmap signals and industry trends, with a link and date for every finding. Use when a PM asks what competitors offer or where their own product is behind, or when discovery-run dispatches market research or ingests a market-research input file.
---

# Discovery Market Research

**Before writing, read [writing-style.md](../discovery-run/references/writing-style.md).**

Collects externally-sourced evidence for one discovery run. Normally dispatched by
`discovery-run`, one subagent per research area.

## Which mode

- **Run mode:** you were given a `slug`, a `mode` or a run's folder, by `discovery-run` or by the
  user. Follow everything below except "On its own".
- **Standalone mode:** you were given none of them. Read
  [standalone.md](../discovery-run/references/standalone.md), then follow only "On its own". The
  rest of this page is about files a run has and you do not, except where that section sends you
  to it.

If the user points at a run's folder without saying what they want from it, ask.

## On its own

**You need** a topic. Ask for the user's product or competitors only if you can neither find them nor
infer them.

**You also need web search,** by whatever name this session has it. If there is none, say so and
stop. Do not answer from memory: what you remember about competitors is out of date, and the reader
cannot tell which parts.

Open the pages you cite and quote from what you read, not from a search result. "Judgement" and
"Vendor self-description is not verification", further down this page, apply here too. Read "record"
there as "finding", and write who published a page in plain words.

**Answer with:**

- What has shipped, by competitor.
- Where the user's product is behind or ahead, if you know the product. If you do not, leave this out
  and say so.
- Dated signals about where competitors are going.
- Your own inference, under its own heading. It rests only on findings you retrieved, and says which:
  what you remember does not belong there either.

Every finding has a link and the page's date, or "undated". If nobody has shipped the thing, say
that first: it is often the most useful finding.

## Inputs

- `slug`, `outcome`, `terms`, `round` — as for `discovery-feedback`
- `area` — one of `competitive-products`, `roadmap-signals`, `industry-trends`
- Instead of an `area`, this skill may be dispatched with a **manifest entry** for a dropped file,
  plus that entry's 1-based position in the manifest's `files` array. Read
  [`discovery-feedback/references/sources/local.md`](../discovery-feedback/references/sources/local.md)
  and write `$RUN/evidence-fragments/local-<nn>-<slug>-r<round>.json` — `<nn>` the position
  zero-padded to two digits, `<slug>` the filename lowercased with runs of non-alphanumerics
  collapsed to single hyphens. The position is what makes the name unique; the slug is lossy, and
  two files writing one fragment path lose the first silently. Step 4 below does not apply to this
  case: `source` and `access_mode` come from the entry, not from `web`/`rest`.

  The judgement rules below still apply — in particular, a vendor's own document dropped into the
  folder is vendor self-description exactly as it would be if you had fetched it. Being handed a
  file rather than finding it changes nothing about who wrote it.

## Workflow

1. Read `discovery-feedback/references/evidence-record.md` (in the skills directory alongside
   this one) — the record contract is shared.
2. Read [references/observable-signals.md](references/observable-signals.md).
3. Search with WebSearch; fetch promising pages with WebFetch and quote from what you actually
   read. Do not cite a page you only saw in search results.
4. Write `$RUN/evidence-fragments/web-<area>-r<round>.json`. Use `source: "web"`,
   `access_mode: "rest"`, `source_ref`: the vendor or publication name.
5. Return the manifest only.

## Judgement

**Say who is publishing.** A `verbatim` or `summary` record needs `speaker_role`, and
`validate.py` rejects it without one. For a published source that is the publisher's standing,
not a person: `industry analyst`, `vendor marketing content`, `vendor primary documentation`,
`merchant in a community forum`. This is weighing information — an integration vendor's blog
post arguing that customers underuse integrations is not the same evidence as that vendor's own
changelog, and a reader cannot tell them apart from the url alone. Placeholders like `unknown`
or `n/a` are rejected outright.

**Say whose voice it is.** Every record needs `voice`: `published` for third-party articles,
reports and datasets; `vendor` for a **third-party** vendor's own documentation, changelog or
marketing; `internal` for anything written inside the PM's own company, its own published material
included — filing your own marketing as `vendor` would hide the exact thing this field
counts, a recommendation resting on your own company restating itself; `customer` and `partner` for the
rare research record that quotes one directly. `voice` is whose mouth the words came from, not
whose opinion they describe. A vendor blog post *about* customers is `vendor`.

**A page published by a party with an interest in the claim is never an `artifact`.** `artifact`
is for a page with no attributable standing — a specification, a standard, a dataset. A vendor's
API reference, help centre, changelog or marketing page has very attributable standing: the
vendor. Record it as `summary` with the publisher's role, so that the rule below has something to
read. On one past run, the PM's own company's documentation was filed as an `artifact`, and
`artifact` carries no `speaker_role` at all — which is how the record that carried the conclusion
became the one record nothing could weigh.

## Vendor self-description is not verification

A record whose `speaker_role` is `vendor primary documentation` or `vendor marketing content` is
a claim by the party that benefits from it. It is evidence that something is *documented*, not
that it *works*.

**An inference asserting that a capability works, resting only on such records, must say the
round trip is unverified — and may not conclude "positioning rather than capability".** That
distinction is precisely what an unverified round trip cannot support.

This applies to your own product's documentation as much as to a competitor's. On one past run
an inference flagged the competitor and the counterparty platform as vendor content and left the
PM's own company's source unflagged, and it was that unflagged half that carried the conclusion. Flagging a weakness that does
not then stop the claim is the same failure as a check that cannot fail.

**Date everything.** `date` is the page's publication date, not today. If a page has no
discoverable date, say so in the excerpt — undated market claims age invisibly.

**Prefer specific over sweeping.** "Competitor X moved role-based pricing into its top tier in its
2026-04 release" is usable. "Competitors are investing in this area" is not, and does not
become usable by adding a citation.

**Absence is a finding.** If no competitor has shipped the capability under discussion, that
is one of the most decision-relevant things you can report. Say it explicitly rather than
filling the document with adjacent findings.

**Model priors are stale and were never reliable here.** Anything not retrieved in this
session belongs in `inference`, not `records`.

## Synthesis mode

When invoked with `mode: synthesis`, read the merged `evidence.json` and write
`$RUN/market-research.md`: what the market has actually shipped, where your product is ahead or
behind, dated signals about direction, and a clearly separated **Analyst inference** section
holding the `inference` entries. Tree nodes may not cite that section.

**Return the "where your product is behind" findings as structured gaps as well as prose**, matching
`${CLAUDE_PLUGIN_ROOT}/schema/market-gaps.schema.json`: one entry per gap, each with the statement in
one sentence and the `EV-` ids behind it. Leave `id` out — the master assigns `GAP-` ids, as it
does every id — and leave `opportunity` and `declined_reason` out; disposing of a gap is the
master's decision, not yours.

Every gap you name in prose belongs in that list. On one past run the section named six places
the product was behind and called one of them the single largest gap; it reached no opportunity and
appears zero times in `ost.md`, surviving only as a phrase inside an unrelated solution's
rationale. Prose alone is why nothing could ask where it went.
