#!/usr/bin/env python3
"""Rewrite one evidence record's excerpt, preserving what it used to say.

Exit 0 = written. 1 = refused. 2 = the run or the excerpt file is unreadable.

This is the producer for `amended`. Before it existed the field was set by hand, which is how
ten records in one run came to carry it while no new run ever could — and `CITES_AMENDED_RECORD`
in discovery_lib/citations.py, which warns a reader that a cited sentence quotes text that has
since changed, could not fire at all. A warning that cannot fire is this project's signature
defect, so the field got a producer rather than an instruction.

Amendment is not correction-in-general. It means the excerpt was rewritten, which is what
`excerpt_before_amendment` preserves and what the downstream warning is about: a sentence
somebody wrote against text that no longer reads that way. Changing a record's `kind` or its
`date` is a different event and is not what this stamps.

A second amendment overwrites `excerpt_before_amendment` and the intermediate text is not kept
here. `excerpt_as_collected` is the exception: written on the first amendment and never again,
because the fragment the record came from still says it and merge.py must keep matching it.
That is deliberate. The runs directory is a git repository and every amendment is committed, so
the full history is in `git log -p evidence.json`; this field is a convenience for a reader
holding the file without the history, not the system of record.
"""
from __future__ import annotations
import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.discovery_lib.requires import require_python  # noqa: E402

require_python()

from scripts.discovery_lib import cli, model, paths, validate  # noqa: E402

cli.escape_unencodable_output()


def _refuse(message: str) -> int:
    print(f"REFUSED {message}", file=sys.stderr)
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slug")
    parser.add_argument("record_id", help="the EV- id to amend")
    parser.add_argument("--excerpt-file", required=True,
                        help="file holding the new excerpt; read as UTF-8. A file rather than "
                             "an argument because excerpts are long, quoted and multi-line, "
                             "and shell quoting is where they get mangled")
    parser.add_argument("--reason", required=True,
                        help="why the excerpt is being rewritten, in a sentence")
    parser.add_argument("--date", default=None, help="YYYY-MM-DD, defaults to today")
    args = parser.parse_args()

    stamp = args.date or date.today().isoformat()
    if validate.parse_date(stamp) is None:
        return _refuse(f"--date {stamp!r} is not YYYY-MM-DD")

    ledger_path = paths.evidence_path(args.slug)
    try:
        ledger = model.load(ledger_path)
    except (FileNotFoundError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

    try:
        excerpt = Path(args.excerpt_file).read_text(encoding="utf-8")
    except (OSError, ValueError) as exc:
        # ValueError alongside OSError: a UnicodeDecodeError is a ValueError, and an excerpt
        # file in the wrong encoding is unreadable rather than refused.
        print(f"{args.excerpt_file}: {exc}", file=sys.stderr)
        return 2

    excerpt = excerpt.strip()
    if not excerpt:
        return _refuse("the new excerpt is empty")
    if not args.reason.strip():
        return _refuse("--reason is blank; an amendment nobody explained is one nobody can "
                       "weigh")

    # The one place free text enters the ledger after the merge has run its PII check. Checked
    # here rather than left to validate_run because PII_VALUE is never grandfatherable: a run
    # cannot waive a customer's privacy, so no path may write past this.
    if validate.EMAIL_PATTERN.search(excerpt):
        return _refuse("PII_VALUE: the new excerpt contains an email address. Excerpts name "
                       "roles, never individuals, and this rule is one a run may not waive on "
                       "a customer's behalf")

    records = ledger.get("records") or []
    for record in records:
        if str(record.get("id")) == args.record_id:
            break
    else:
        return _refuse(f"{args.record_id} is not in {ledger_path.name}")

    if record.get("excerpt") == excerpt:
        # Stamping an amendment that changed nothing marks the record as rewritten when it was
        # not, and tells every reader of every sentence citing it to re-read against a change
        # that never happened.
        return _refuse(f"{args.record_id}: the new excerpt is identical to the current one")

    # Written once and never overwritten: the fragment this record came from still says this,
    # and merge.py matches re-read fragments against it. On a record amended before the field
    # existed, the previous excerpt is the collected one.
    record.setdefault("excerpt_as_collected",
                      record.get("excerpt_before_amendment") or record.get("excerpt"))
    record["excerpt_before_amendment"] = record.get("excerpt")
    record["excerpt"] = excerpt
    record["amended"] = stamp
    record["amendment_reason"] = args.reason.strip()

    ledger_path.write_text(
        json.dumps(ledger, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"amended {args.record_id} in {ledger_path}")
    print("Re-read any sentence in feedback.md or market-research.md that cites it — "
          "validate_run.py will now name them.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
