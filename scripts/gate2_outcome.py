#!/usr/bin/env python3
"""Put the outcome back in front of the PM at Gate 2. Exit 0 = shown, 2 = unreadable.

The outcome is framed at Gate 1 from what was believed before any evidence existed, and until
this script nothing ever went back and asked whether it still frames what the research found.
Every other decision in the flow has a gate; this one had none.

IT CANNOT FAIL A RUN, and that is deliberate rather than an omission. It prints facts and stops.
Whether an outcome still fits its evidence is a judgement about the claim, and a checker that
guessed would fire on the wrong outcomes and be ignored. What is enforced is not the answer but
that somebody was asked — `validate_run.py` raises OUTCOME_NOT_CONFIRMED once solutioning has
started and no answer is on file. The only exit code other than 0 is 2, for files it cannot read.

Sibling of `gate3_questions.py`, which does the same job one gate later.
"""
from __future__ import annotations
import argparse
import json
import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.discovery_lib.requires import require_python  # noqa: E402

require_python()

from scripts.discovery_lib import cli, model, outcome, paths  # noqa: E402

cli.escape_unencodable_output()

# Long free text is folded rather than truncated. Run B's baseline is a 40-word paragraph
# explaining why no baseline is derivable from round 1, with citations — the most informative
# thing either run has ever put in the field, and a `[:60]` would have cut it at "unknown —".
WRAP = 88
LABEL = 12

# How many failed or deferred sources are named before the list defers to `--json`. Five, because
# Run A recorded 55 failures and printing all of them buried the four numbers above them —
# the review is one screen a PM reads before answering a question, not an incident log. The reason
# text goes with them: the shortest of those 55 reasons runs to 90 characters.
NAMED_SOURCES = 5


def _state(slug: str) -> dict:
    """state.json as a mapping, or an empty one.

    Absent is normal — this runs at Gate 2 and a run can reach it with very little recorded —
    and unreadable is `validate_run.py`'s report to make, under STATE_UNREADABLE. Either way
    this script still has an outcome and a ledger to show, and refusing to show them because a
    sidecar file is malformed would withhold the review over the wrong fault.
    """
    try:
        state = json.loads(paths.state_path(slug).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return state if isinstance(state, dict) else {}


def _field(label: str, value) -> None:
    text = str(value).strip() if str(value or "").strip() else "not set"
    wrapped = textwrap.wrap(text, WRAP) or ["not set"]
    print(f"  {label:<{LABEL}}{wrapped[0]}")
    for line in wrapped[1:]:
        print(f"  {'':<{LABEL}}{line}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slug")
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args()

    try:
        tree = model.load(paths.ost_path(args.slug))
        ledger = model.load(paths.evidence_path(args.slug))
    except (FileNotFoundError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

    found = outcome.review(tree, ledger, _state(args.slug))

    if args.as_json:
        print(json.dumps(found, indent=2, ensure_ascii=False))
        return 0

    rounds = found["round"]
    header = f"OUTCOME REVIEW — {args.slug}"
    if rounds is not None:
        header += f", after research round {rounds}"
        if found["rounds_max"] is not None:
            header += f" of {found['rounds_max']}"
    print(header)
    print()
    _field("Statement", found["statement"])
    _field("Metric", found["metric"])
    _field("Baseline", found["baseline"])
    _field("Target", found["target"])

    opps = found["opportunities"]
    print("\n  What now hangs off it")
    mix = ", ".join(f"{n} {name}" for name, n in sorted(opps["confidence"].items()))
    print(f"    {opps['total']} opportunit{'y' if opps['total'] == 1 else 'ies'}, "
          f"{opps['unsupported']} unsupported" + (f" — {mix}" if mix else ""))
    if opps["total"]:
        print(f"    each resting on {opps['evidence_min']} to {opps['evidence_max']} records")

    print("\n  How much of the research this tree uses")
    print(f"    {found['records']} records collected")
    print(f"    {found['supporting']} support the outcome, an opportunity or a solution")
    # Pointed at rather than recomputed. EVIDENCE REACH prints the four-way split at this same
    # gate, and two lines built from two readings of one ledger is how they start to disagree —
    # which has happened here before, across three consecutive disclosure lines.
    print("    EVIDENCE REACH in the integrity check splits the rest")

    print("\n  Still open")
    for label, items in (("source(s) failed", found["sources_failed"]),
                         ("source(s) deferred to a later round", found["sources_deferred"])):
        print(f"    {len(items)} {label}"
              + (f" — first {NAMED_SOURCES}:" if len(items) > NAMED_SOURCES else ""))
        for item in items[:NAMED_SOURCES]:
            named = item.get("source") if isinstance(item, dict) else item
            print(f"      - {str(named).strip()[:100]}")
    if rounds is not None and found["rounds_max"] is not None:
        left = found["rounds_max"] - rounds
        print(f"    research rounds used: {rounds} of {found['rounds_max']}"
              + (f", {left} still available" if left > 0 else ", none still available"))

    was = found["confirmation"]
    if isinstance(was, dict):
        print(f"\n  Last confirmed after round {was.get('round')}: "
              f"{was.get('decision')} on {was.get('date', 'an unrecorded date')}")

    print("\nKeep this outcome, amend it, or reframe it?")
    return 0


if __name__ == "__main__":
    sys.exit(main())
