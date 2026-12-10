#!/usr/bin/env python3
"""Record that a passage's citations have been re-read against the records as they now stand.

Exit 0 = recorded. 1 = refused. 2 = the run is unreadable.

`CITES_AMENDED_RECORD` warns that a sentence cites a record whose value has changed since the
sentence was written. It had no notion of when the sentence was written, so it fired forever on
every citation of an amended record and could not tell prose that predates an amendment from
prose written afterwards to describe it. In run A, adding one correct assumption raised
the run's warning count from 15 to 19 — correct work made the noise grow fastest, and a guard
that accumulates noise is one readers stop reading.

This is the producer for that memory. It stores the `amended` stamp each citation was read
against, never a boolean: a boolean would say "somebody looked once" and go on saying it after
the record moved again, which is the same defect in a smaller box.

WHAT RECORDING DOES NOT MEAN, because a suppression tool that oversells itself is worse than
the noise it removes. It does not mean the sentence is right. Nothing here reads the prose or
the record; it takes the operator's word that they did, and `validate_run.py` discloses the
count of warnings withheld on every run so the silence is never total. The claim is "somebody
looked", it is this run's claim about itself, and it expires the moment the record is amended
again.

Per label, never per record. A correction reaching one passage is no evidence it reached
another: in run A EV-27's Gate-3 correction reached ost.json's SOL-6 rationale and never
reached feedback.md, and both cite it.
"""
from __future__ import annotations
import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.discovery_lib.requires import require_python  # noqa: E402

require_python()

from scripts.discovery_lib import citations, cli, model, paths, prose, validate  # noqa: E402

cli.escape_unencodable_output()


def _refuse(message: str) -> int:
    print(f"REFUSED {message}", file=sys.stderr)
    return 1


def _prose(slug: str, tree: dict) -> dict:
    """Every labelled text a citation can sit in, read the way `validate_run.py` reads them.

    `prose.documents` is the same call the validator makes, so a label it warns under is one
    this CLI accepts; a list kept here once lacked `summary.md (argument)` and refused every
    re-read of it. Its problems are dropped rather than printed. This CLI records a reading
    somebody has already done; `validate_run.py` is where an unreadable document is reported,
    and reporting it from two places reads as two faults.
    """
    found, _ = prose.documents(slug)
    found.update(citations.tree_prose(tree))
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slug")
    parser.add_argument("label",
                        help="the passage, exactly as validate_run.py names it: a filename like "
                             "feedback.md, or a tree location like 'ost.json SOL-6.rationale'")
    parser.add_argument("--ids", nargs="+", default=None,
                        help="the records re-read; defaults to every amended record this label "
                             "cites, which is every one validate_run.py is warning about")
    parser.add_argument("--date", default=None, help="YYYY-MM-DD, defaults to today")
    args = parser.parse_args()

    stamp = args.date or date.today().isoformat()
    if validate.parse_date(stamp) is None:
        return _refuse(f"--date {stamp!r} is not YYYY-MM-DD")

    try:
        tree = model.load(paths.ost_path(args.slug))
        ledger = model.load(paths.evidence_path(args.slug))
    except (FileNotFoundError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

    prose = _prose(args.slug, tree)
    if args.label not in prose:
        # Listed, because the tree labels are built from node ids and nobody types one from
        # memory. A refusal that does not say what would have worked sends the operator to
        # guess, and guessing at a suppression key is how the wrong passage gets silenced.
        return _refuse(f"{args.label!r} is not a passage in this run. These carry citations:\n  "
                       + "\n  ".join(sorted(prose)))

    known = citations._known_ids(ledger)
    cited = citations.ids_in(prose[args.label])
    amended = {cid: known[cid]["amended"] for cid in cited
               if cid in known and known[cid].get("amended")}

    if args.ids is None:
        wanted = amended
    else:
        missing = [cid for cid in args.ids if cid not in amended]
        if missing:
            return _refuse(f"{', '.join(missing)}: not cited in {args.label!r}, or cited there "
                           f"and not amended. A re-read is recorded against the passage it was "
                           f"done in, and there is nothing here to re-read")
        wanted = {cid: amended[cid] for cid in args.ids}

    if not wanted:
        return _refuse(f"{args.label!r} cites no amended record. Recording a re-read of nothing "
                       f"writes a suppression that can only ever mislead")

    state_path = paths.state_path(args.slug)
    try:
        state = model.load(state_path)
    except FileNotFoundError:
        state = {}
    except ValueError as exc:
        # Refused rather than overwritten. state.json holds the run's whole history, and this
        # CLI's business is one key in it.
        return _refuse(f"{state_path.name} will not parse ({exc}); fix it before recording")
    if not isinstance(state, dict):
        return _refuse(f"{state_path.name} is not a JSON object")

    rereads = state.setdefault("citation_rereads", {})
    if not isinstance(rereads, dict):
        return _refuse("citation_rereads is not a JSON object")
    for_label = rereads.setdefault(args.label, {})
    if not isinstance(for_label, dict):
        return _refuse(f"citation_rereads[{args.label!r}] is not a JSON object")
    for cid, value in sorted(wanted.items()):
        for_label[cid] = {"amended": value, "reread": stamp}

    model.save(state_path, state)
    print(f"recorded {len(wanted)} re-read(s) for {args.label}: "
          f"{', '.join(sorted(wanted))}")
    print("validate_run.py will withhold those warnings and disclose the count. They return "
          "if the record is amended again.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
