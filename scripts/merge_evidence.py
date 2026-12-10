#!/usr/bin/env python3
"""Merge every fragment file in a run's evidence-fragments/ into evidence.json.

Fragment file shape: {"records": [...], "inference": [...]}
Reads *.json in sorted order so merges are reproducible.
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.discovery_lib.requires import require_python  # noqa: E402

require_python()

from scripts.discovery_lib import cli, merge, model, paths  # noqa: E402

cli.escape_unencodable_output()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slug")
    args = parser.parse_args()

    ledger_path = paths.evidence_path(args.slug)
    ledger = model.load(ledger_path) if ledger_path.exists() else model.empty_ledger()

    frag_dir = paths.fragments_dir(args.slug)
    if not frag_dir.exists():
        print(f"no fragments directory at {frag_dir}", file=sys.stderr)
        return 2

    fragments, inference = [], []
    for path in sorted(frag_dir.glob("*.json")):
        payload = model.load(path)
        fragments.append(payload.get("records", []))
        inference.extend(payload.get("inference", []))

    merged, report = merge.merge_fragments(ledger, fragments, inference=inference)
    model.save(ledger_path, merged)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
