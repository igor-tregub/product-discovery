---
name: discovery-solution
description: Define solution options for opportunities in a Product Discovery tree — thin feasibility sketches for every opportunity, then deep design for a shortlist — grounded in your product's docs and the capabilities and constraints in the brief's Product context, the counterparty platform's own documentation, and specs the PM dropped into the run. Use when discovery-run dispatches solutioning or ingests a solutioning input file.
---

# Discovery Solutioning

**Before writing, read [writing-style.md](../discovery-run/references/writing-style.md).**

Three passes, and Pass 0 only when the run has dropped files for solutioning. **Never do two in
one invocation.**

## Which mode

- **Run mode:** you were given a `slug`, a `mode` or a run's folder, by `discovery-run` or by the
  user. Follow everything below except "On its own".
- **Standalone mode:** you were given none of them. Read
  [standalone.md](../discovery-run/references/standalone.md), then follow only "On its own". The
  rest of this page is about files a run has and you do not, except where that section sends you
  to it.

If the user points at a run's folder without saying what they want from it, ask.

## On its own

**You need** a problem, and what the product can and cannot do today. If the limits are missing, ask for
them before proposing anything: an option that ignores them wastes the reader's time.

If the user brought a solution instead of a problem, name the problem it seems to solve, and keep
their solution as one of the options.

**Answer with:**

- The recommendation, in a sentence.
- Two or three genuinely different options, not sizes of the same one. For each: what the user of
  the product does differently, feasibility (high, medium, low or unknown), effort (S, M or L), and
  what has to be true for it to work. Say which of those you verified and which you assumed.
- Why the recommended one wins, and what would change your mind.
- Assumptions to test. Give each a type (desirability, viability, feasibility or usability) and a
  test that takes under two weeks. Mark exactly one as the riskiest. If a type is missing, say so.

When you cannot tell whether something is feasible, write "unknown" and the question that would
settle it. Do not guess.

## Pass 0 — ingest (`mode: ingest`)

Dispatched in Phase 2 alongside the other collectors, one invocation per manifest entry whose
`step` is `solutioning`. You are collecting, not designing: read one file and write a fragment.

Read [`discovery-feedback/references/sources/local.md`](../discovery-feedback/references/sources/local.md)
— the record contract and the field mapping are shared, and they are not restated here.

- **`kind` is `artifact`** for a document as an object, which is what a spec, PRD or architecture
  memo is. `artifact` carries no `speaker_role`, which is correct: a document is not somebody
  speaking. If the file contains a quoted line from a person, that line is a `verbatim` record and
  needs a role like any other.
- **Do not mine internal planning documents for customer need.** A PRD is evidence that a plan
  existed, never that a customer wanted it. Say so in `coverage_note` if the file is planning
  material.
- **Date the capability claim, not the file.** A spec describes what somebody intended to build.
  Whether it was built is a different question, and the sketch pass is where it gets checked
  against the product docs and the tracker.

Write `$RUN/evidence-fragments/local-<nn>-<slug>-r<round>.json`, where `<nn>` is the entry's
1-based position in the manifest's `files` array, zero-padded to two digits, and `<slug>` is the
filename lowercased with runs of non-alphanumerics collapsed to single hyphens. Return the
manifest only.

**The position prefix is what makes the name unique, not the slug.** The slug is lossy — `a b.txt`
and `a-b.txt` are two files the manifest accepts and both slug to `a-b-txt` — and two invocations
writing one fragment path means the second silently overwrites the first. The merge would then
report a clean run over evidence that had been deleted between collection and merge, which nothing
downstream can detect. The prefix also keeps fragment order equal to manifest order, since the
merge reads the folder in filename order.

The sketch and design passes then cite the resulting `EV-` ids like any other evidence. That is
the point of ingesting at all: `rationale` is required on every solution and rendered into
`ost.md`, so a feasibility claim has to name what verified it. A spec that settles a capability
question needs an id, or the rationale reads "verified in a spec" with nothing behind it.

## Pass 1 — sketch (`mode: sketch`)

For **every** opportunity in `ost.json`, produce 1-2 candidate solutions as one-liners with a
feasibility flag and a rough effort band. This is not design work: it exists so feasibility can
inform which opportunity to target.

Ground feasibility in what you can verify:

1. **The product docs URL named in the brief's `## Product context`** — what the APIs and
   surfaces actually expose today
2. **The capabilities and constraints listed in that same section** — the PM's own statement of
   what the product can and cannot do. Check any architecture page or spec you lean on against
   its last-updated date; an old page is not current capability
3. **Specs the PM dropped in `inbox/local`**, ingested in Pass 0 and citable as `EV-` ids —
   **weighted by the document's own date, not the day it was dropped.** A PRD describes what
   somebody intended to build, which is not evidence it was built. Check it against the product
   docs or the tracker before treating it as current capability, and where they disagree the
   shipped system wins and the disagreement is worth stating.
4. **The counterparty platform's own documentation** — when the outcome concerns an integration,
   the other platform's public API reference, help centre and changelog. This is the receive
   side, and it is the half your own product's documentation cannot tell you about.

Prior attempts in the ticket tracker are worth a look too: a closed "won't do" with a reason is
gold. When the ledger holds such records, cite them.

Return an object matching `${CLAUDE_PLUGIN_ROOT}/schema/solution-sketch.schema.json`.

**`capability_questions` is the important field.** When you cannot determine feasibility from
available sources — "does the <resource> support <per-customer setting>?" — do not guess
a feasibility. Set `feasibility: "unknown"` and record the question. These become the iteration
triggers the master offers the PM at Gate 2.

## Pass 2 — design (`mode: design`, with `shortlist`)

For shortlisted opportunities only, write `$RUN/solutions.md`. Per solution:

- What the user does differently, described from the user's side
- Which of your product's surfaces change: the APIs, admin UI and customer-facing surfaces the product docs describe, and any integrations
- What has to be true technically, and which of those you verified versus assumed
- Delivery risks and dependencies, including pricing and packaging implications for different customer segments
- Assumptions to test, each typed (desirability / viability / feasibility / usability), with
  exactly one flagged riskiest, and a test cheap enough to run in under two weeks

**Assumptions carry no evidence, and that is deliberate.** Every other node in the tree must cite
`EV-` ids or declare `unsupported: true`; assumptions are exempt, and `validate.py` exempts them
on purpose. An assumption is a claim you are proposing to *test* — requiring it to rest on
existing evidence would invert what it is for, and would quietly select for assumptions that are
already answered, which are the ones least worth testing. If a claim is already evidenced, it
belongs in the solution's rationale with its citation, not in the assumption list.

This reads like a gap in the schema when you meet it. It is not. Leave it.

**Do not let the type mix drift toward feasibility.** It is the easiest of the four to write,
because it is the one you can research. One past run produced ten assumptions — six
feasibility, two desirability, two usability, and **zero viability** — so nothing in it asked what
the work displaces or whether it was worth doing at all. If a type is missing, say so explicitly
rather than leaving the absence to be noticed downstream.

## Judgement

**Do not converge early.** Two genuinely different approaches beat one polished approach. Where
a build-versus-partner or configure-versus-code choice exists, name it.

**Separate verified from assumed.** "The <product> API exposes <resource> per <dimension>
(verified in the product docs)" and "we assume <setting> can be scoped per <customer>" carry different
weight. Blurring them is how an infeasible option reaches a prioritisation meeting.

**Cite evidence.** Solutions carry `evidence` ids like any node. A solution the ledger does not
support needs `unsupported: true`, or `validate.py` raises `UNCITED_NODE` and the run stops.

**The flag does not reach `ost.md`, so say it in the rationale as well.** `unsupported: true`
raises an `UNSUPPORTED_NODE` warning at the gate and nothing further. The renderer marks
unsupported *opportunities* — `[!] ` in the diagram box, `⚠ UNSUPPORTED` on the heading — and
marks nothing on a solution, which renders as `Evidence: none` and reads like one nobody got round
to citing. That asymmetry is a gap in the renderer rather than a decision, and this instruction
said "will be visibly flagged" while it stood: an instruction promising an enforcement that does
not exist is the defect this project keeps finding in its own instruments, and it had it. Until
the renderer closes it, the solution's `rationale` is the only place a reader of `ost.md` can
learn that nothing supports it.

**Treat capability as the round trip.** A field that is sent and cannot be consumed is not a
capability. Your own documentation says what your product *sends*; whether the other platform can *use*
it is a separate fact with a separate source, and the two are routinely confused.

**A solution that changes a partner-facing surface must cite at least one record from the
counterparty's own documentation, or say plainly that it could not be checked.** Neither is a
failure; the absence of both is. How you say it depends on the pass:

- **Sketch:** cite the record on the sketch, or record a `capability_question` naming what you
  could not determine and which sketch's feasibility the answer would change.
- **Design:** cite it in `solutions.md`, or raise it as an assumption of type `feasibility` with
  a test. There is no `capability_questions` field in this pass — the schema has one only for
  sketches — so an assumption is the only place an unanswered platform question can live. Do not
  quietly resolve it instead.

On one past run this produced a conclusion that a gap was a matter of positioning rather than
capability, resting on the PM's own company's description of its product. Dozens of records from
the counterparty's documentation were in the ledger; `solutions.md` cited almost none of them.
