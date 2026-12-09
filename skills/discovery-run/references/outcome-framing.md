# Outcome Framing

A tree needs a measurable outcome at the root. Briefs almost never arrive that way, and a
solution-shaped root invalidates everything below it — subagents will diligently optimise the
wrong thing and nothing downstream can detect it.

## Diagnosis

| Brief shape | Example | Tell |
|---|---|---|
| Solution | "Build a dashboard widget for repeat bookings" | Names a thing to build |
| Output | "Ship the new booking portal in Q4" | Names a deliverable and a date |
| Activity | "Do research on appointment scheduling" | Names work, not change |
| **Outcome** | "Increase the share of repeat bookings made without calling the clinic" | Names a measurable behaviour change |

## Converting

Ask "if we shipped that and nothing about customer behaviour changed, would we be happy?" The
answer names the outcome.

Then find the metric. An outcome without a metric is a slogan, and the integrity checklist
rejects a tree whose outcome has no metric.

## Procedure

1. Diagnose the shape and say which it is, plainly.
2. Offer two or three candidate outcomes, each with a proposed metric, and say which you would
   pick and why.
3. Do not proceed to research until the PM picks one or writes their own.
4. If the PM insists on a solution-shaped root after you have explained the consequence, that
   is their call: record it in `brief.md` as an accepted risk, note that the tree is rooted in a
   solution, and continue. Their judgement outranks yours; the record is what matters.

## What is settled here is provisional

Everything above happens before any evidence exists. The outcome is the PM's best reading of a
problem they have not yet researched, and it is the only thing in the flow framed that way — so
**it comes back to them at Gate 2**, once the ledger is full and the tree has opportunities
hanging off it. `gate2_outcome.py` puts it in front of them with what the research found, and
they keep it, amend it or reframe it; see [gates.md](gates.md).

Say so here, at Gate 1. A PM told the wording is provisional argues about it usefully instead of
either rushing it or treating it as a commitment. It is also why nothing at this gate asks the
outcome to cite evidence: there is none yet, and a rule demanding it would only produce a
placeholder citation. What it must have is a statement and a metric, and both are checked
(`OUTCOME_WITHOUT_STATEMENT`, `OUTCOME_NOT_MEASURABLE`).

## Keep the solution

The original solution idea is not wasted — it usually belongs in the tree as a candidate
solution once an opportunity exists to hang it from. Say so, so the PM does not feel their idea
was discarded.
