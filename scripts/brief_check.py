#!/usr/bin/env python3
"""Report which required sections a PM's discovery brief is missing.

Exit 0 = every required section is present. 1 = at least one is missing. 2 = the brief is
unreadable.

Matching is on the heading text only, case-insensitive, after any leading number: "## 3. Problem",
"### problem" and "## PROBLEM" are the same section. Optional sections are not checked; a brief
that omits them has simply chosen not to say.
"""
from __future__ import annotations
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.discovery_lib.requires import require_python  # noqa: E402

require_python()

from scripts.discovery_lib import cli  # noqa: E402

cli.escape_unencodable_output()

REQUIRED_SECTIONS = ("Decision this informs", "Problem", "Product context",
                     "Outcome you're aiming at", "Scope", "Evidence plan")

HEADING = re.compile(r"^#{1,6}[ \t]+(.+?)[ \t]*#*[ \t]*$", re.M)
NUMBERING = re.compile(r"^(?:section[ \t]+)?\d+[ \t]*[.:)]?[ \t]+", re.I)


def normalise(text: str) -> str:
    """Reduce a heading to the words a PM would call the section, for an exact comparison.

    Exact after this, never prefix: "Problem statement and context" is a different heading.
    """
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    text = re.sub(r"[*_]", "", text)
    text = re.sub(r"[ \t]+", " ", text).strip()
    text = NUMBERING.sub("", text)
    text = re.sub(r"\s*\([^()]*\)\s*$", "", text)
    text = re.sub(r"\s*:\s*$", "", text)
    return text.strip().casefold()


def headings(text: str) -> set:
    return {normalise(m.group(1)) for m in HEADING.finditer(text)}


def classify(text: str):
    found = headings(text)
    present = [s for s in REQUIRED_SECTIONS if s.casefold() in found]
    missing = [s for s in REQUIRED_SECTIONS if s.casefold() not in found]
    return missing, present


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("brief", help="path to the brief markdown file")
    parser.add_argument("--json", action="store_true",
                        help='print {"missing": [...], "present": [...]}')
    args = parser.parse_args()

    try:
        text = Path(args.brief).read_text(encoding="utf-8")
    except (OSError, ValueError) as exc:
        print(f"{args.brief}: {exc}", file=sys.stderr)
        return 2

    missing, present = classify(text)
    if args.json:
        print(json.dumps({"missing": missing, "present": present}, ensure_ascii=False))
    else:
        for section in missing:
            print(f"MISSING: {section}")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
