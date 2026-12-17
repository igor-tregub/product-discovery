#!/usr/bin/env python3
"""Turn a quick run into a full one, keeping its evidence and its tree.

Usage: continue_full.py <slug> [--today YYYY-MM-DD]

The run goes back to Gate 2 if research has finished, because that is the first decision a quick
run answered with less on offer: no second round, then one bet. A run still in interview or
research keeps its place. The quick summary, critique, page and any second audit are renamed with
`-quick`, so nothing written for a first look can pass as the full run's. Its designed
solutions become sketches again, because Gate 3 is about to be asked again; `state.json` lists them
as `designed_in_quick_run`, and their text stays in solutions.md.

Exit 0 = the run is full now. 2 = refused, and nothing changed: the run is the demo, is not quick,
is in a phase this does not know, cannot be read, or a file is already in the way.
"""
from __future__ import annotations
import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.discovery_lib.requires import require_python  # noqa: E402

require_python()

from scripts.discovery_lib import cli, mode, model, paths  # noqa: E402

cli.escape_unencodable_output()

ROUNDS = 2
BEFORE_GATE_2 = ("interview", "research")
AFTER_GATE_2 = ("solutioning", "critique", "publishing", "done")
RENAMES = (("summary.md", "summary-quick.md"), ("critique.md", "critique-quick.md"),
           ("critique.json", "critique-quick.json"),
           ("audit-summary.json", "audit-summary-quick.json"),
           ("page.md", "page-quick.md"))


def _refusal(run: Path, state: dict, moves: list) -> "str | None":
    if not state:
        return "state.json is missing or cannot be read"
    if mode.is_demo(state):
        return "this is the demo, and its decisions were nobody's; start a run on your own topic"
    if not mode.is_quick(state):
        return "this is not a quick run"
    if state.get("phase") not in BEFORE_GATE_2 + AFTER_GATE_2:
        return f"its phase is {state.get('phase')!r}, which this does not know how to continue"
    for _, new in moves:
        there, why = paths.look(run / new)
        if there is not None or why:
            return f"{new} is already there; move it aside first"
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description="Turn a quick run into a full one.")
    ap.add_argument("slug")
    ap.add_argument("--today", default=None, help="YYYY-MM-DD, the date to record")
    args = ap.parse_args()

    run = paths.run_dir(args.slug)
    state = mode.read_state(run)
    moves = [(old, new) for old, new in RENAMES if paths.look(run / old) != (None, None)]
    refusal = _refusal(run, state, moves)
    if refusal:
        print(f"{args.slug} was not changed: {refusal}", file=sys.stderr)
        return 2

    state.update(mode="full", iterations_max=ROUNDS,
                 continued_from_quick=args.today or date.today().isoformat())
    if state["phase"] in AFTER_GATE_2:
        state.update(phase="research", awaiting="gate-2")

    ost = paths.ost_path(args.slug)
    try:
        tree_before = ost.read_bytes()
        tree = model.load(ost)
        designed = [s for s in tree.get("solutions") or [] if s.get("depth") == "design"]
    except (OSError, ValueError, AttributeError):
        print(f"{args.slug} was not changed: ost.json is missing or cannot be read",
              file=sys.stderr)
        return 2
    if designed:
        state["designed_in_quick_run"] = [s.get("id") for s in designed]
        for solution in designed:
            solution["depth"] = "sketch"

    moved = []
    try:
        for old, new in moves:
            (run / old).rename(run / new)
            moved.append((old, new))
        if designed:
            model.save(ost, tree)
        model.save(paths.state_path(args.slug), state)
    except OSError as exc:
        if designed:
            ost.write_bytes(tree_before)
        for old, new in reversed(moved):
            (run / new).rename(run / old)
        print(f"{args.slug} was not changed: {exc.strerror}", file=sys.stderr)
        return 2

    where = "at Gate 2" if state.get("awaiting") == "gate-2" else f"in {state['phase']}"
    print(f"{args.slug} is a full run now, {where} (phase {state['phase']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
