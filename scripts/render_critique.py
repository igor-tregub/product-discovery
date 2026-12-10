#!/usr/bin/env python3
"""Render critique.md from critique.json, or check the file on disk still matches it.

Exit 0 = written, or in sync. 1 = drifted (--check only). 2 = critique.json unreadable.

The plan for this script argued no `--check` was needed because nothing downstream reads
critique.md. That is not so: `discovery-summary` folds the surviving objections into the summary
(discovery-summary/SKILL.md:39), so the PM reads the objections here and the meeting reads them
there. Two readers of one set of facts is exactly the condition that makes drift worth catching.
"""
from __future__ import annotations
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.discovery_lib.requires import require_python  # noqa: E402

require_python()

from scripts.discovery_lib import cli, critique, model, paths  # noqa: E402

cli.escape_unencodable_output()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slug")
    parser.add_argument("--check", action="store_true",
                        help="do not write; exit 1 if critique.md disagrees with critique.json")
    args = parser.parse_args()

    run = paths.run_dir(args.slug)

    try:
        document = model.load(run / "critique.json")
    except (FileNotFoundError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

    # Ahead of the --check branch, so both paths are guarded. Guarding only --check is the
    # shape this repo shipped once already, in render_summary.py's unclosed-sentinel handling:
    # the gate refused the document and the writer produced it anyway.
    if not isinstance(document.get(critique.REQUIRED_BLOCK), dict):
        print("ERROR   CRITIQUE_MISSING_UNVERIFIABLE: critique.json has no `unverifiable` "
              "block. Records citing a dropped file with no online original are excluded "
              "from the audit sample, so this assessment is the only examination they get.",
              file=sys.stderr)
        return 1

    md_path = run / "critique.md"
    expected = critique.render(document)

    if args.check:
        if not md_path.exists():
            print(f"{md_path} does not exist; render it before gating", file=sys.stderr)
            return 1
        if md_path.read_text(encoding="utf-8") != expected:
            print("ERROR   CRITIQUE_MD_DRIFT: critique.md disagrees with critique.json. "
                  "Regenerate it — the PM reads critique.md and the summary folds the same "
                  "objections in from critique.json")
            return 1
        print("OK — critique.md matches critique.json")
        return 0

    md_path.write_text(expected, encoding="utf-8")
    print(f"wrote {md_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
