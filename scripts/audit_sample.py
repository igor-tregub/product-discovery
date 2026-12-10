#!/usr/bin/env python3
"""Draw the precision-audit sample for a run stage.

Exit 0 = drawn. 1 = the summary frame drew nothing, which is an empty audit wearing a clean
result. 2 = the run is unreadable or the shortlist is the wrong shape.

The sample is seeded from the slug and the stage, so it is identical on every re-run and
anyone can re-derive it to check the audit. Never pick the records by hand: an auditor
choosing its own five chooses the five it already remembers.
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.discovery_lib.requires import require_python  # noqa: E402

require_python()

from scripts.discovery_lib import cli, model, paths, sample  # noqa: E402

cli.escape_unencodable_output()


def _brief(rec):
    return {
        "id": rec["id"],
        "source": rec["source"],
        "source_ref": rec.get("source_ref"),
        "url": rec.get("url"),
        # A record read from a dropped file has no url. Without this it reaches the auditor
        # with `"url": null` and the filename nowhere in the payload — named by nothing.
        "local_ref": rec.get("local_ref"),
        "date": rec.get("date"),
        "retrieved": rec.get("retrieved"),
        "claim": rec.get("excerpt"),
        "speaker_role": rec.get("speaker_role"),
        "kind": rec.get("kind"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slug")
    parser.add_argument("--stage", choices=["gate-2", "summary"], required=True)
    parser.add_argument("--total", type=int, default=5)
    parser.add_argument("--scan-cap", type=int, default=200)
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args()

    try:
        ledger = model.load(paths.evidence_path(args.slug))
        tree = model.load(paths.ost_path(args.slug))
    except (FileNotFoundError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

    records = ledger.get("records", [])
    seed = f"{args.slug}:{args.stage}"
    out = {"slug": args.slug, "stage": args.stage, "seed": seed}

    if args.stage == "gate-2":
        picked = sample.stratified(records, total=args.total, seed=seed)
        out["frame"] = "stratified by source — tests the collectors"
    else:
        state_path = paths.run_dir(args.slug) / "state.json"
        try:
            shortlist = model.load(state_path).get("shortlist") or []
        except (FileNotFoundError, ValueError) as exc:
            print(str(exc), file=sys.stderr)
            return 2
        try:
            picked = sample.decision(records, tree, shortlist, total=args.total, seed=seed)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        scan, dropped = sample.scan_list(records, tree, shortlist, cap=args.scan_cap)
        if not picked:
            # An empty draw here is not "nothing to audit". The summary frame IS the
            # recommendation's own evidence, so drawing nothing means the shortlisted nodes
            # and the opportunities they serve cite no readable record between them. Reporting
            # that as a clean sample is how a precision audit passes having checked nothing.
            print(
                "ERROR   SUMMARY_SAMPLE_EMPTY: the summary frame is the recommendation's own "
                f"evidence and it drew nothing. Shortlist {shortlist} cites no record present "
                f"in the ledger. Fix the tree or the shortlist; do not treat this as a pass.",
                file=sys.stderr,
            )
            return 1
        out["frame"] = "the recommendation's own evidence — tests the conclusion"
        out["shortlist"] = shortlist
        out["declined_only_scan"] = [_brief(r) for r in scan]
        out["declined_only_dropped"] = dropped

    out["sample"] = [_brief(r) for r in picked]
    out["coverage"] = sample.coverage(picked)
    # Counted over the ledger, not the sample: `stratified` excludes these from the draw, so
    # a sample-derived number would report zero at gate-2 no matter how much of the ledger
    # rested on dropped files.
    out["unverifiable_in_ledger"] = sample.unverifiable_count(records)

    if args.as_json:
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return 0

    cov = out["coverage"]
    print(f"{out['frame']}\nseed: {seed} — re-run this command to reproduce the same draw\n")
    for rec in out["sample"]:
        if rec["id"] in cov["nobody"]:
            reach = "NOBODY"
        elif rec["id"] in cov["agent_verifiable"]:
            reach = "agent"
        else:
            reach = "HUMAN ONLY"
        # `url or local_ref` rather than `url`: a file-cited record printed its url as the
        # literal `None`, which named the record to nobody and read as a broken collector.
        cite = rec["url"] or (f"file: {rec['local_ref']}" if rec.get("local_ref")
                              else "no citation")
        print(f"  {rec['id']:<7} {rec['source']:<13} [{reach}]  {cite}")
    if not out["sample"]:
        # An empty draw and exit 0 is the shape of a clean audit. Say which empty this is:
        # nothing to audit, or everything excluded because nobody can re-open it.
        n = out["unverifiable_in_ledger"]
        print("  nothing was drawn — "
              + (f"all {n} record(s) in this frame are unverifiable: {sample.NOBODY_REASON}"
                 if n else "this frame has no records"))
    human = cov["human_only"]
    if human:
        print(f"\n{len(human)} of {len(out['sample'])} cannot be opened by an agent:")
        for src, why in sorted(cov["reasons"].items()):
            print(f"  {src}: {why}")
        print("  -> hand these to the PM as a click-list; do not score them as passed.")
    nobody = cov["nobody"]
    if nobody:
        # Kept out of the click-list above on purpose: there is nothing for the PM to click,
        # and sending them after a file the run no longer retains is worse than silence.
        print(f"\n{len(nobody)} of {len(out['sample'])} can be opened by nobody: "
              f"{cov['nobody_reason']}")
        print("  -> report these as unverified. They cannot be scored either way.")
    if out["unverifiable_in_ledger"] and out["sample"]:
        print(f"\nledger: {out['unverifiable_in_ledger']} record(s) nobody can re-open, "
              "sampled or not.")
    if args.stage == "summary":
        n, dropped = len(out["declined_only_scan"]), out["declined_only_dropped"]
        print(f"\ndeclined-only scan: {n} records to read in full"
              + (f" ({dropped} beyond --scan-cap NOT read)" if dropped else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
