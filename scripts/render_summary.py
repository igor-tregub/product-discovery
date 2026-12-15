#!/usr/bin/env python3
"""Write or check the generated regions of summary.md.

Exit 0 = written, or in sync and within budget. 1 = drifted, over budget, unparseable, or a full
run with no second audit (`--check` only).
2 = run unreadable.

Writing is not a full overwrite. The agent's prose lives outside the generated regions, and a
re-render that discarded it would make the renderer the thing that destroys the argument. Existing
regions are replaced in place; everything else is left exactly as found.
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.discovery_lib.requires import require_python  # noqa: E402

require_python()

from scripts.discovery_lib import cli, mode, model, paths, summary  # noqa: E402

cli.escape_unencodable_output()


def _load_ledger(slug):
    path = paths.evidence_path(slug)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


def _load_state(slug):
    """`sources_failed` lives here, not in the ledger.

    Returns `{}` on a missing or unparseable file, which renders as "not recorded" rather
    than as "none reported" — an unreadable file must never produce a reassurance.
    """
    path = paths.run_dir(slug) / "state.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


def _unparseable(exc) -> int:
    print(f"ERROR   SUMMARY_UNPARSEABLE: {exc}")
    return 1


def _predates_frame(exc) -> int:
    """Same refusal, different cause, and the cause is worth naming.

    The document is perfectly parseable; it is older than the frame. Reporting it as
    unparseable would send the reader looking for a broken sentinel that is not there.
    """
    print(f"ERROR   SUMMARY_PREDATES_FRAME: {exc}")
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slug")
    parser.add_argument("--check", action="store_true",
                        help="do not write; exit 1 on drift or an over-budget document")
    args = parser.parse_args()

    try:
        tree = model.load(paths.ost_path(args.slug))
    except (FileNotFoundError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

    ledger = _load_ledger(args.slug)
    state = _load_state(args.slug)
    md_path = paths.run_dir(args.slug) / "summary.md"

    if args.check:
        if not md_path.exists():
            print(f"{md_path} does not exist; render it before gating", file=sys.stderr)
            return 1
        document = md_path.read_text(encoding="utf-8")
        try:
            drifted = summary.drift(tree, document, ledger, state)
            errors, _ = summary.check_budget(document, tree)
        except ValueError as exc:
            return _unparseable(exc)

        problems = ([drifted] if drifted else []) + errors
        audit_missing = mode.audit_problem(paths.run_dir(args.slug), state)
        if audit_missing:
            problems.append(audit_missing)
        for problem in problems:
            print(f"ERROR   {problem.code}: {problem.message}")
        if problems:
            return 1
        # The budget is printed beside the count because it is no longer a constant anybody
        # can carry in their head: it is derived from the tree, and a run with more solutions
        # buys more words. A count with nothing to compare it against says nothing.
        print(f"OK — summary.md matches ost.json, "
              f"{summary.word_count(document)} words of argument "
              f"against a budget of {summary.budget_words(tree)}")
        return 0

    if md_path.exists():
        # Refuse rather than write, on either cause. An unclosed sentinel makes the region
        # boundaries unknowable, and a document older than the frame cannot be repaired into a
        # readable one by adding regions to the end of it. A partial or reordered rewrite of
        # somebody's argument is worse than no rewrite at all.
        try:
            document = summary.refresh(tree, md_path.read_text(encoding="utf-8"), ledger, state)
        except summary.DocumentPredatesFrame as exc:
            return _predates_frame(exc)
        except ValueError as exc:
            return _unparseable(exc)
    else:
        document = summary.render_frame(tree, ledger, state)

    md_path.write_text(document, encoding="utf-8")
    print(f"wrote {md_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
