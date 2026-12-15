"""Whether a run is quick, whether it is the packaged demo, and what either one changes.

`state.json` carries `"mode": "quick"` on a quick run and `"demo": true` on the demo. This module
is the only reader of both, so the scaffold, the validator and the summary cannot disagree about
what they mean. Anything unexpected reads as a full run: a misspelled mode must cost a run its
shortcuts, never its checks.
"""
from __future__ import annotations
import json
from pathlib import Path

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
