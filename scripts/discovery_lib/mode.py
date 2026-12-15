"""Whether a run is quick, whether it is the packaged demo, and what either one changes.

`state.json` carries `"mode": "quick"` on a quick run and `"demo": true` on the demo. This module
is the only reader of both, so the scaffold, the validator and the summary cannot disagree about
what they mean. Anything unexpected reads as a full run: a misspelled mode must cost a run its
shortcuts, never its checks.
"""
from __future__ import annotations
import json
from pathlib import Path

from . import manifest
from .validate import Problem

DEMO_DIR = Path(__file__).resolve().parents[2] / "examples" / "demo"

# Flat name in the run's inbox/local -> packaged file. Flat because a manifest filename cannot
# contain a folder.
DEMO_FILES = {p.name: p for p in (
    DEMO_DIR / "inbox" / "calls.csv",
    DEMO_DIR / "inbox" / "tickets.csv",
    DEMO_DIR / "inbox" / "market-notes.md",
    DEMO_DIR / "inbox" / "notes" / "interview-fernhollow-2026-10-07.md",
    DEMO_DIR / "inbox" / "notes" / "interview-halden-2026-10-21.md",
)}


def is_quick(state) -> bool:
    return isinstance(state, dict) and state.get("mode") == "quick"


def is_demo(state) -> bool:
    return isinstance(state, dict) and state.get("demo") is True


def read_state(run: Path) -> dict:
    """The run's `state.json`, or `{}` when it is absent, unreadable or not an object."""
    try:
        state = json.loads((run / "state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return state if isinstance(state, dict) else {}


def demo_problem(run: Path, state) -> "Problem | None":
    """Why this run may not call itself the demo, or None when it may or does not claim to.

    The demo is the one run that passes gates without a person, and it may because its decisions
    concern an invented company. So the mark is checked against the packaged files rather than
    taken at its word: a real brief, or one real file declared beside the demo's, makes the
    decisions real and the mark false.
    """
    if not is_demo(state):
        return None
    causes = []
    try:
        if (run / "brief.md").read_bytes() != (DEMO_DIR / "brief.md").read_bytes():
            causes.append("brief.md is not the packaged demo brief")
    except OSError as exc:
        causes.append(f"brief.md could not be compared with the packaged one ({exc.strerror})")
    try:
        declared = json.loads((run / "input-manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        declared = None
    if not isinstance(declared, dict):
        causes.append("input-manifest.json is missing or cannot be read")
    else:
        extra = sorted(manifest.filenames(declared) - set(DEMO_FILES))
        if extra:
            causes.append(f"the manifest declares files the demo does not have: {', '.join(extra)}")
    if not is_quick(state):
        causes.append('its mode is not "quick"')
    if not causes:
        return None
    return Problem(
        "DEMO_MARK_INVALID",
        f"state.json says this is the packaged demo, and {'; '.join(causes)}. Only the packaged "
        f"demo may confirm its own gates. Restore what changed, or remove `demo` from state.json "
        f"and take every gate to the PM")


def audit_problem(run: Path, state) -> "Problem | None":
    """Why this run's summary lacks its second audit, or None when it has one or is quick.

    The saved result is the only proof the audit ran, so a file that cannot be read, or that
    holds the Gate 2 audit, is the same as no file.
    """
    if is_quick(state):
        return None
    try:
        audit = json.loads((run / "audit-summary.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        audit = None
    if isinstance(audit, dict) and audit.get("stage") == "summary":
        return None
    return Problem(
        "SUMMARY_AUDIT_MISSING",
        "audit-summary.json does not hold a summary-stage audit. A full run needs one before its "
        "summary is done: draw it with audit_sample.py --stage summary, dispatch discovery-audit, "
        "and save the result as audit-summary.json")
