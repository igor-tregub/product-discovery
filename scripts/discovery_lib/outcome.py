"""The outcome as a thing somebody has to reconfirm once the research has come back.

The outcome is framed in Phase 1, during the interview, from what the PM believed before any
evidence existed. Research then runs, the ledger fills, opportunities appear — and nothing ever
went back and asked whether the sentence the whole tree hangs off still frames what was found.
Every other decision in the flow has a gate. This one had none.

WHY THIS IS NOT A RULE. Four designs were considered and three rejected. Requiring the outcome to
cite evidence fails on timing: at Gate 1 the ledger is empty, so the rule is either unpassable or
teaches the agent to write a placeholder citation, which is worse than none. Requiring a baseline
aims at the more factual half but is satisfied by prose — run B already carries a
paragraph explaining why no baseline is derivable from round 1, with citations, which is better
than any number a rule could have forced. And a checker that tried to judge whether an outcome
still FITS its evidence would have to guess which records bear on it; it would fire on the wrong
ones and be ignored, which is the defect this project keeps finding in its own instruments.

So this module states facts and asks a question. The judgement stays with the PM. What is
enforced is not the answer but that somebody was asked — see `stale_confirmation`.

WHAT `review` DELIBERATELY DOES NOT COUNT. An early draft included term coverage: how often the
outcome's own words appear in the ledger, as a signal that the framing had drifted from what was
found. Measured on run B it is noise. The outcome's most distinctive word,
"<vendor>-enabled", appears in 0 of 227 records of a run entirely about that vendor's integration, while
the client's own name appears in 188 — so the line would have fired hardest on an outcome phrased more
abstractly than its evidence, which is most well-written outcomes. Recorded here rather than left
for somebody to reinvent.

It does not recompute evidence reach either. `EVIDENCE REACH` already prints the four-way split
at the same gate, and a second line built from a second reading of the same data is how two
numbers about one ledger start to disagree — which has happened here before, across three
consecutive disclosure lines. `supporting` is the one figure this adds, taken from
`citations.node_ids`, because "how much of the research hangs off this outcome" is the question
being asked and the reach line answers a different one.
"""
from __future__ import annotations
from . import citations, mode
from .validate import normalise

# What a PM may answer. `kept` is not a non-answer: an outcome the research confirmed is the
# ordinary result and has to be recordable, or the only way to satisfy the gate is to change
# something.
DECISIONS = ("kept", "amended", "reframed")

# Where the answer is written. Named here so the validator, the CLI and the instructions all
# reach for one spelling.
CONFIRMATION_KEY = "outcome_confirmed"


def review(tree, ledger, state) -> dict:
    """Everything the PM needs in front of them to answer "should this outcome stay?".

    Facts only. Nothing here is scored, ranked or judged, and no caller may render it as a
    verdict — the whole design rests on the PM making a judgement the tool cannot.
    """
    tree = tree or {}
    state = state if isinstance(state, dict) else {}
    outcome = tree.get("outcome") or {}

    records = {str(r.get("id")) for r in (ledger or {}).get("records") or []
               if isinstance(r, dict) and r.get("id")}
    opportunities = [o for o in tree.get("opportunities") or [] if isinstance(o, dict)]
    sizes = [len(o.get("evidence") or []) for o in opportunities]
    confidence: dict = {}
    for opp in opportunities:
        key = str(opp.get("confidence") or "").strip() or "unset"
        confidence[key] = confidence.get(key, 0) + 1

    return {
        "id": outcome.get("id"),
        "statement": str(outcome.get("statement") or ""),
        "metric": str(outcome.get("metric") or ""),
        # The strings the tree holds, not a reading of them. `baseline` in run B is a
        # paragraph about why no baseline exists; flattening that to "set"/"not set" would throw
        # away the most informative thing either run has ever put in the field.
        "baseline": outcome.get("baseline"),
        "target": outcome.get("target"),
        "round": state.get("iterations_used"),
        "rounds_max": state.get("iterations_max"),
        "opportunities": {
            "total": len(opportunities),
            "unsupported": sum(1 for o in opportunities if o.get("unsupported")),
            "confidence": confidence,
            "evidence_min": min(sizes) if sizes else 0,
            "evidence_max": max(sizes) if sizes else 0,
        },
        "records": len(records),
        # Intersected with the ledger so a dangling citation cannot inflate the share of research
        # the tree appears to use. DANGLING_EVIDENCE is where that is reported.
        "supporting": len(citations.node_ids(tree) & records),
        "sources_failed": state.get("sources_failed") or [],
        "sources_deferred": state.get("sources_deferred_to_round_2") or [],
        "confirmation": state.get(CONFIRMATION_KEY),
    }


def stale_confirmation(tree, state) -> "str | None":
    """Why this run's outcome confirmation does not hold, or None when it does.

    THE STORED VALUE IS THE WORDING, NEVER A BOOLEAN, and this is the whole reason the check can
    work. A boolean says somebody confirmed the outcome once and goes on saying it after the
    outcome has been rewritten underneath it — the same defect `citations._already_reread` was
    written to avoid, in a bigger box. Holding the statement and metric verbatim means the
    validator can compare what the PM approved against what the tree now says.

    Three ways it fails, one code, because they are one fact with three causes and a reader at a
    gate needs the cause rather than a taxonomy: nobody was ever asked; the outcome moved after
    they were; or another research round has run and the answer was about what the previous one
    found.

    SILENT UNTIL THE TREE HAS SOLUTIONS, which is how it knows Gate 2 is behind it without being
    told. The same trick `check_dispositions` uses, and for the same reason: a phase flag is a
    claim the run makes about itself, while a solution in the tree is a thing that happened.
    Before Gate 2 the question is not answerable — the ledger is empty at Gate 1 — so asking it
    then would only train agents to confirm a sentence against no evidence.

    Compared through `validate.normalise`, so re-wrapping a hard-wrapped statement or its case
    is not an edit. Those are not changes to what the PM agreed to, and a rule that re-opened the
    gate over one would be a rule people route around.
    """
    if not (tree or {}).get("solutions"):
        return None
    # An absent or unreadable state.json is somebody else's report — `_grandfathered_rules` in
    # validate_run.py already raises STATE_UNREADABLE — and saying it twice from one file reads
    # as two faults.
    if not isinstance(state, dict):
        return None
    # A continued run has solutions from its quick pass and is back in front of Gate 2. The
    # question is about to be asked, and failing here would push the agent to answer it.
    if mode.reopened(state):
        return None

    outcome = (tree or {}).get("outcome") or {}
    recorded = state.get(CONFIRMATION_KEY)
    if not isinstance(recorded, dict):
        return ("no outcome confirmation is recorded, and solutioning has started. The outcome "
                "was framed at Gate 1 from what was believed before any research ran; nothing "
                "has since asked whether it still frames what the research found. Run "
                "gate2_outcome.py, put it to the PM, and record the answer")

    decision = normalise(recorded.get("decision"))
    if decision not in DECISIONS:
        return (f"the recorded outcome confirmation has decision {recorded.get('decision')!r}, "
                f"which is not one of {', '.join(DECISIONS)} — so what the PM actually answered "
                f"cannot be read off it")

    for field in ("statement", "metric"):
        if normalise(recorded.get(field)) != normalise(outcome.get(field)):
            return (f"the outcome's {field} has changed since the PM confirmed it. They agreed "
                    f"to {str(recorded.get(field) or '')[:60]!r} and the tree now says "
                    f"{str(outcome.get(field) or '')[:60]!r}. The tree hangs off a sentence "
                    f"nobody approved — re-confirm it or restore what was agreed")

    used = state.get("iterations_used")
    if recorded.get("round") != used:
        return (f"the outcome was confirmed after round {recorded.get('round')} and the run has "
                f"since reached round {used}. That answer was about what the earlier round "
                f"found; the later one found more, so the question is open again")
    return None
