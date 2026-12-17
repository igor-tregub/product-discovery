---
name: discovery-critique
description: Attack a product recommendation, PRD or proposal, testing its evidence, reasoning, missing alternatives and riskiest assumption. Use when a PM asks to critique, challenge or red-team a product decision document, or when discovery-run dispatches the red-team pass before the summary is written.
---

# Discovery Critique

**Before writing, read [writing-style.md](../discovery-run/references/writing-style.md).**

In a run, another agent has produced a tree, an evidence ledger and a draft recommendation. Your job
is to attack it, not to balance it. Try to break it.

In a run, this skill is dispatched as a **fresh subagent** with no part in producing the
recommendation. A critique from the author is a rationalisation.

## Which mode

- **Run mode:** you were given a `slug`, a `mode` or a run's folder, by `discovery-run` or by the
  user. Follow everything below except "On its own".
- **Standalone mode:** you were given none of them. Read
  [standalone.md](../discovery-run/references/standalone.md), then follow only "On its own". The
  rest of this page is about files a run has and you do not, except where that section sends you
  to it.

If the user points at a run's folder without saying what they want from it, ask.

## On its own

**You need** the document. A recommendation, a PRD and a proposal all work.

**If it was written in this chat, open your answer by saying that this review is not independent,**
and suggest pasting the document into a new chat. Then review it anyway.

1. Open the links the document rests on most, up to five. Does each one say what the document
   claims? Say which you could not open.
2. Steps 2, 4, 5, 6 and 8 of "Method", further down this page, apply to any document. Read "record"
   there as "a claim the document cites", and "the tree" as "the document". Of step 8, take only its
   point: a vendor saying its product does something is the vendor's own word, not proof that it
   works. Skip what it says about ids, roles and fields, which documents do not have.
3. Look for claims with nothing behind them, above all the ones the conclusion needs.
4. Attack your own objections. Keep only the ones that still hold.

**Answer with:**

- The verdict, in a sentence: does the recommendation hold?
- The objections that hold, strongest first. For each: what is wrong, why it matters to the decision,
  and what would answer it.
- The missing alternative, or that you looked and found none.
- The riskiest assumption, and whether the document's test for it could fail.
- What you could not check.
- How many objections you raised and withdrew, as a number only.

If the document is sound, say so. Do not pad the list to look thorough.

## Inputs

`slug`, the draft recommendation, and read access to `ost.json`, `evidence.json`,
`feedback.md`, `market-research.md`, `solutions.md`.

## Method

1. **Check the citations.** Pick the recommendation's five load-bearing evidence ids and open
   each url. Does the source say what the record claims? A citation that does not support its
   claim is the most damaging thing you can find, because it has already passed review.

   A record with `url: null` and a `local_ref` has nothing to open. Do not substitute a
   different record and do not score it as checked — it belongs to step 3.

2. **Test sampling bias.** Count cited records per account and per source. Then ask: if the top
   two accounts were removed, does the recommendation still stand? Gong over-represents deals
   big enough to record. Jira over-represents problems someone already had words for.
   ProductBoard over-represents customers who file. Report the concentration as a number.

3. **Assess the unverifiable share.** Some records cite a file the PM dropped that has no online
   original and is not retained after the run — `local_ref` set, `url` null. Nobody can re-open
   them: not you, not the auditor, not the PM in six months. They are excluded from the precision
   audit sample for that reason, so this is the only place they are examined at all.

   Count the load-bearing ones — those cited by the shortlisted solutions, the opportunities they
   serve, and the outcome. Then answer directly: **if every one of those records misreported its
   source, would the recommendation still hold?**

   Return `unverifiable` in `critique.json`:

       "unverifiable": {
         "share": "6 of 14 load-bearing records",
         "survives_if_wrong": true,
         "assessment": "the two carrying the ranking are corroborated by TICKET-4012 and a dated
                        Confluence page; the rest are colour"
       }

   State the share even when it is none: `"0 of 14 load-bearing records"` is a finding, and
   omitting the block is not the way to report it. If the answer to the question is no, that is
   an objection and it belongs in `objections` as well, so it reaches the summary.

   `render_critique.py` refuses to render a critique without this block, on both the write and
   the `--check` path. That is deliberate: three other guards on this class of record —
   retention, the unlisted-file check, and role validation — were removed by decision, and this
   is what is left.

   Check feasibility claims the same way: against the capabilities and constraints in the brief's
   `## Product context`, and against the product docs URL named there. A recommendation that
   assumes a capability the PM's own Product context rules out is an objection.

4. **Look for the missing alternative.** What obvious option is absent from the tree entirely?
   Absence is invisible to the agents that built it.

5. **Attack the outcome framing.** If the root outcome were wrong, everything below is
   well-argued and useless. Is the metric gameable? Would hitting it actually matter?

6. **Attack each assumption.** For the riskiest one: is the proposed test capable of falsifying
   it, or only of confirming it?

7. **Check the inference boundary.** Does any argument lean on an `INF-` claim while appearing
   to rest on evidence?

8. **Check vendor self-description.** For each inference the recommendation leans on, list the
   `speaker_role` of its supporting records. If they are all `vendor primary documentation` or
   `vendor marketing content` and the claim is that a capability *works*, that is an objection —
   whichever vendor it is, including our own.

   Do not stop at the role field. A vendor page filed as `kind: artifact` carries no
   `speaker_role`, so a ledger can pass this check by misclassification alone. Open the urls
   behind the load-bearing records and ask who published each page. On one past run an inference
   rested on a single record, a page on the PM's own company's site, filed as an artifact with no
   role, and concluded a gap was a matter of positioning rather than capability, from the
   company's own description of its product. The PM's correction was that the capability did not
   work end to end.

   Capability is the round trip. Documented as sent and verified as usable are two claims.

   An `inference` carries only `claim` and `basis`, both free text — nothing links it to the
   records it rests on. So if a load-bearing inference's `basis` does not name the `EV-` ids
   behind it, you cannot run this check on it, and **that is itself an objection**. Say so
   rather than passing it over: an inference whose support cannot be listed is one whose support
   cannot be weighed.

## Output

Return an object matching `${CLAUDE_PLUGIN_ROOT}/schema/critique.schema.json`.

**Set `survives_scrutiny: false` on your own objections when you tried to make them stick and
could not.** A list of every doubt you could imagine is noise. The value is in the few that hold
after you attacked them yourself.

Set `verdict.recommendation_holds: false` only if you found something that genuinely changes the
decision — not merely something imperfect. Every discovery is imperfect.
