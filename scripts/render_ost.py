#!/usr/bin/env python3
"""Render ost.md from ost.json, or check the file on disk still matches it.

Exit 0 = written, or in sync. 1 = drifted (--check only). 2 = run unreadable.

`--check` is the reason this exists. Rendering was already safe: a throwaway script did it
correctly for a whole run. Nothing compared the result against its source, so the Phase D
trip-wire for this module — "the first time the two disagree" — could never fire. The gate
presents ost.md and every agent reads ost.json, so a tree edited without a re-render lets a
shortlist be approved against a view that no longer exists.
"""
from __future__ import annotations
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.discovery_lib.requires import require_python  # noqa: E402

require_python()

from scripts.discovery_lib import cli, model, paths, render  # noqa: E402

cli.escape_unencodable_output()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slug")
    parser.add_argument("--check", action="store_true",
                        help="do not write; exit 1 if ost.md disagrees with ost.json")
    args = parser.parse_args()

    try:
        tree = model.load(paths.ost_path(args.slug))
    except (FileNotFoundError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

    md_path = paths.run_dir(args.slug) / "ost.md"

    if args.check:
        if not md_path.exists():
            print(f"{md_path} does not exist; render it before gating", file=sys.stderr)
            return 1
        problem = render.drift(tree, md_path.read_text(encoding="utf-8"))
        if problem:
            print(f"ERROR   {problem.code}: {problem.message}")
            return 1
        print("OK — ost.md matches ost.json")
        return 0

    md_path.write_text(render.render_tree(tree), encoding="utf-8")
    print(f"wrote {md_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
