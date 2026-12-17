#!/usr/bin/env python3
"""Write `page.md`, the version of a finished summary that can be published.

Usage: render_page.py <slug> [--title TEXT] [--ready]

`--ready` writes nothing. It asks whether the run can be published at all, including whether
another run in reach would make the write guard deny the post.

Exit 0 = written, or ready. 1 = refused, with the reason: the run is not finished, its summary
fails its own check or has unwritten parts, it cites a record that does not exist, or another run
is in the way. 2 = run unreadable. A refusal leaves an existing page.md alone.
"""
from __future__ import annotations
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.discovery_lib.requires import require_python  # noqa: E402

require_python()

from scripts.discovery_lib import cli, guard, mode, model, page, paths, summary  # noqa: E402
from scripts.discovery_lib.validate import Problem  # noqa: E402

cli.escape_unencodable_output()

FINISHED = ("done", "publishing")


def _refuse(problems) -> int:
    for problem in problems:
        print(f"ERROR   {problem.code}: {problem.message}")
    return 1


def _blocked() -> list:
    return [Problem(
        "PUBLISH_BLOCKED",
        f'"{slug}" is {phase if phase == "unreadable" else "in " + phase}, and while it is, the '
        f"write guard denies every post. Finish that run, or set its phase to done if it is "
        f"abandoned") for slug, phase in guard.blocking_runs(Path.cwd())]


def main() -> int:
    ap = argparse.ArgumentParser(description="Write the publishable page of a finished run.")
    ap.add_argument("slug")
    ap.add_argument("--title", default="", help="the page's title; default: from the slug")
    ap.add_argument("--ready", action="store_true",
                    help="write nothing; exit 1 if the run cannot be published now")
    args = ap.parse_args()

    run = paths.run_dir(args.slug)
    try:
        tree = model.load(paths.ost_path(args.slug))
        ledger = model.load(paths.evidence_path(args.slug))
        document = (run / "summary.md").read_text(encoding="utf-8")
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

    state = mode.read_state(run)
    phase = state.get("phase")
    if phase not in FINISHED:
        return _refuse([Problem(
            "RUN_NOT_FINISHED",
            f"this run's phase is {phase!r}, and only a run that is done can be published")])

    title = " ".join(args.title.split()) or page.title_for(args.slug)
    try:
        problems = summary.check(tree, document, ledger, state, run)
        if problems:
            return _refuse(problems)
        owed = summary.unfinished(document, tree)
        if owed:
            return _refuse([Problem(
                "SUMMARY_UNFINISHED",
                f"summary.md has nothing written for: {', '.join(owed)}. Write below the block that "
                f"asks for it, opening with the item's id where there is one, then run this again")])
        text = page.build(document, tree, ledger, title)
    except page.UnknownCitation as exc:
        return _refuse([Problem(
            "PAGE_CITES_UNKNOWN_RECORD",
            f"{exc}. The page would point at nothing; fix the citation in summary.md")])
    except page.CitedRange as exc:
        return _refuse([Problem(
            "PAGE_CITES_RANGE",
            f"{exc}. Name every record in full, as in (EV-3, EV-4), so each one gets its own "
            f"source")])
    except ValueError as exc:
        return _refuse([Problem("SUMMARY_UNPARSEABLE", str(exc))])

    if args.ready:
        blocked = _blocked()
        if blocked:
            return _refuse(blocked)
        print("OK — ready to publish")
        return 0

    (run / "page.md").write_text(text, encoding="utf-8")
    print(f"OK — page.md written, {page.source_count(text)} sources")
    print(title)
    return 0


if __name__ == "__main__":
    sys.exit(main())
