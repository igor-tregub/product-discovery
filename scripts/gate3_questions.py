#!/usr/bin/env python3
"""List the capability questions bearing on each Gate-3 candidate. Exit 0 = listed, 2 = unreadable.

Gate 3 is where a shortlist is chosen, so it is where an unverified platform belief is most
expensive. This filters on relevance to the candidates and deliberately ignores their feasibility
rating — a sketcher that resolved a capability question wrongly records `high`, and the old rule
("show questions that left feasibility unknown") hid exactly those.
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.discovery_lib.requires import require_python  # noqa: E402

require_python()

from scripts.discovery_lib import capability, cli, model, paths  # noqa: E402

cli.escape_unencodable_output()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slug")
    parser.add_argument("candidates", nargs="+", help="candidate solution ids, e.g. SOL-1 SOL-25")
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args()

    try:
        tree = model.load(paths.ost_path(args.slug))
        questions = json.loads(
            (paths.run_dir(args.slug) / "capability-questions.json").read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

    try:
        # Before anything reads a key off one. The human-output path below prints both required
        # keys by subscript, so a malformed document used to leave this CLI with a KeyError
        # traceback and exit 1 — the code reserved for an invariant this run violated, on input
        # this run could not read.
        capability.check_questions(questions)
        per_candidate = {c: capability.bearing_on(questions, tree, [c]) for c in args.candidates}
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    orphans = capability.unmapped(questions)

    if args.as_json:
        print(json.dumps({"per_candidate": per_candidate, "unmapped": orphans,
                          "total_questions": len(questions)}, indent=2, ensure_ascii=False))
        return 0

    for cand, qs in per_candidate.items():
        print(f"\n{cand} — {len(qs)} of {len(questions)} capability questions bear on it")
        for q in qs:
            print(f"  - {q['question']}")
            print(f"    would change: {q['would_change']}")
    if orphans:
        print(f"\n{len(orphans)} question(s) name no opportunity and appear under no candidate:")
        for q in orphans:
            print(f"  - {q['question']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
