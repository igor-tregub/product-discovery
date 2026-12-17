---
name: discovery-summary
description: Turn finished product research or discovery notes into a one-page case for a decision, with the choice, why the alternatives lost, risks and next tests. Use when a PM asks to write up a product decision, or when discovery-run reaches the summary phase. Not for summarising emails, meetings, articles or other documents.
allowed-tools: Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/*")
---

# Discovery Summary

**Before writing, read [writing-style.md](../discovery-run/references/writing-style.md).**

In a run, write `$RUN/summary.md`. This document gets quoted in a prioritisation meeting, so every claim
must survive someone clicking its citation.

## Which mode

- **Run mode:** you were given a `slug`, a `mode` or a run's folder, by `discovery-run` or by the
  user. Follow everything below except "On its own".
- **Standalone mode:** you were given none of them. Read
  [standalone.md](../discovery-run/references/standalone.md), then follow only "On its own". The
  rest of this page is about files a run has and you do not, except where that section sends you
  to it.

If the user points at a run's folder without saying what they want from it, ask.

## On its own

**You need** finished notes or research. If they hold no choice, ask which option the user picked.
Offer your own recommendation beside the question, marked as yours.

**Answer with one page,** in this order:

- The outcome the decision serves, with its metric if the notes have one.
- The choice, and the two or three facts that carry it.
- Why the others lost: one specific reason each.
- The risks, and what each would cost.
- The next tests, cheapest first, each with the result that would change the decision.

Put the source beside each claim: a quote, a file or a link. **If a claim has no source in the notes,
keep it only if the argument needs it, and mark it "no source".** If the notes disagree with each
other, say so instead of picking a side quietly.

"State confidence honestly", "Commit to one" and "Surface every gap", under "Judgement" further down
this page, apply here too.

## Precondition

Before writing, run the integrity checklist in
`discovery-run/references/merge-and-check.md`. If any check fails, **report the failures and
stop.** A summary built on an invalid tree is worse than no summary.

The summary-stage precision audit must also have run. If it has not, stop and say so — the
checklist proves every citation *resolves*, which is not the same as the source saying what the
record claims, and this document exists to be quoted with its citations clicked.

**A quick run is the exception.** When `state.json` has `"mode": "quick"`, that audit is skipped on
purpose. Say so in section 8: the second audit was not run, so nobody checked whether the evidence
set aside at the shortlist argues against the recommendation. The notice at the top of the document
is generated; never edit, move or soften it.

`render_summary.py <slug> --check` must exit 0 before the summary is considered done. It catches
a generated section edited by hand, an over-budget argument and a full run with no second audit
(`audit-summary.json`), and it is the only mechanical
check on this document.

## The frame is generated; you write between the blocks

Run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/render_summary.py" <slug>` before you write a word. It lays
out the whole document — both part headings, every generated section, and the empty headings you
fill in. Run it again whenever `ost.json` changes: it replaces the generated regions in place and
leaves everything else exactly as it found it.

**Write below each generated block, outside the sentinels. Never inside one.** Everything between
a `<!-- generated:x -->` and its `<!-- /generated:x -->` is rewritten from `ost.json` at the next
render, so a paragraph typed inside a block is destroyed — and until it is destroyed it is
invisible: the word count ignores it, and so does every check that reads what you wrote. Sections
5, 6 and 7 are question sheets, not forms. Each block states what the tree already knows and lists
what is still owed; the answers go **underneath** it. Open each paragraph with the item's ID in
bold, for example `**SOL-2, the live counter**` (`SOL-n` in sections 5 and 6, `ASM-n` in section
7). Each `Owed:` prompt drops on the next render once its ID is named in the prose directly below
the block, and a block's instruction and guidance go once every item in it is named.

If the script refuses instead of writing, it names the cause, and neither cause is repaired by
running it again:

- `SUMMARY_PREDATES_FRAME` — `summary.md` was written against an older frame and has no region
  where this one puts sections 5 to 7. Move the file aside, run the script to write a fresh frame,
  and move your argument into the new sections yourself. Appending the missing regions would land
  those sections after the appendices, below the headings they replace, and the document would
  pass `--check` while reading out of order.
- `SUMMARY_UNPARSEABLE` — a sentinel comment is opened and never closed, which hides everything
  after it from both the drift check and the word count. Repair the comment.

## Structure

The document has two parts, and the boundary is about content, not about flattering an audience.
Part 1 carries the argument. Part 2 says how the conclusion was reached.

### Part 1 — For everyone

1. **Outcome** — generated.
2. **The tree** — generated: the diagram and a disposition table for every opportunity.
3. **Selected opportunities and solutions** — generated from `disposition: "shortlisted"`.
4. **Why this, and not the others.** The argument, with evidence ids inline. Name the two or
   three records doing the real work. State the objections that survived the challenge, in words
   a reader outside the run would follow: name what was challenged and what the answer was, not
   the mechanism that produced it. Say how much of the evidence came from where, and say it even
   when the answer is reassuring.
5. **Top three alternative solutions.** A generated block per solution, each naming the
   opportunity it sits under; your paragraph beneath each. Each needs the specific reason it lost,
   measured against the same outcome — evidence weight, feasibility, or effort. The block lists
   the first three sketched solutions in tree order because the tree holds no ranking. The ranking
   is your argument: if those are not the three worth answering, say which are and why, and make
   it attackable.
6. **Risks.** A generated row per pursued solution per category — delivery, commercial, platform;
   your paragraph under each. Say what could go wrong, why it is plausible in *this* run rather
   than in general, and what it would cost. The surviving objections that bear on delivery belong
   here, in the same ordinary words.
7. **Tasks to validate and mitigate.** A generated block per assumption, riskiest first; your task
   under each. Each names how the assumption could be falsified and the cheapest test that would
   do it — cheapest in days and access, not in ambition.

**Part 1 names nothing from inside the tool.** No field name, no script name, no phase name: not
`survives_scrutiny`, not `INF-`, not "the red-team pass", not "the ledger". Someone who has never
heard of this tool reads part 1 and follows the argument. Evidence ids stay, because they are what
a reader clicks. So do the `SOL-` and `ASM-` ids that open each paragraph in sections 5 to 7: the
render reads them to know an item is answered, and they are the one exception to the rule above.

### Part 2 — How this conclusion was reached

8. **Method and what it rests on.** How the conclusion was reached, and how much weight the
   evidence under it will bear. **Not the argument again** — two copies of one argument drift
   apart, and a reader then has to work out which is the real one. (`render.py` shares
   `lines_for_graph()` with the summary for the same reason: one drawing of the tree, not two.)
   Section 8 covers the following, none of which the renderer can derive:
   - The precision audit: how many records were sampled, how many the auditor could open, and the
     verdicts. Report the fraction that could not be checked at all as its own number — a pass
     rate quoted over only the reachable records reads as a property of the ledger when it is a
     property of the connectors.
   - Which accounts dominate the evidence, and any snapshot exports with their dates.
   - Uncited analyst inference, clearly separated and marked as not load-bearing. This is the only
     place in the document where `INF-` claims may appear.
   - What the unreachable sources would have changed. The generated evidence-base appendix names
     them already, from `state.json`, so do not repeat the list: say which conclusion each failure
     would most affect. That is the judgement no renderer can make.

Appendices — generated, and they close part 2: the evidence base, and how to reproduce.

Only objections with `survives_scrutiny: true` may appear anywhere in the document — either part,
under any wording.

**Part 2 is where the tool's vocabulary is allowed, and that is all it is.** Field names, script
names and file names are readable to the PM who ran the discovery, and that is who part 2 is for.
It is not an exemption from `writing-style.md`: a sentence here is as short, as plain and as
willing to say the uncomfortable thing as one in part 1.

## Judgement

**State confidence honestly.** "Three of five accounts we could reach raised this" is more
useful than "customers want this."

**Never promote inference.** `INF-` claims may appear in section 8. They may not appear anywhere
in part 1.

**Commit to one.** A hedge is not usable for prioritisation. Section 3 is generated from
`disposition: "shortlisted"`, so the commitment is recorded in the tree before you write —
your job in section 4 is to defend it, not to reopen it.

**Surface every gap.** If a source was unreachable, say so and say which conclusion would be
most affected. A confident document with a silent hole is the failure mode this whole flow
exists to avoid.

**Keep it short enough to be read.** The budget is derived from how much there is to say:
500 words for the argument, 60 for each alternative, risk and task, and 500 for part 2.
`render_summary.py --check` prints it beside your word count, as `N words of argument against a
budget of M`. It is not a target — a shorter summary is a better one — but it is not a
flat limit, which squeezed nine risks into 207 words.

Everything you write counts: section 4, section 8, and every paragraph below a generated block.
The blocks themselves do not.
