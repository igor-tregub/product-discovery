#!/usr/bin/env python3
"""PreToolUse hook for the product-discovery plugin. See `scripts/discovery_lib/guard.py`.

Reads the hook's JSON from stdin. Prints a PreToolUse decision on stdout when a call must be
denied or confirmed, and nothing otherwise; always exits 0. Runs on Python 3.8+ and never asks
for a newer one: refusing to start would let every call through, in every project.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from discovery_lib import guard  # noqa: E402

RANK = {"ask": 1, "deny": 2}


def _decide(tool_name: str, tool_input, cwd) -> Optional[Tuple[str, str]]:
    if not isinstance(cwd, str):
        raise TypeError(f"cwd is {type(cwd).__name__}, not a path")
    # The strictest answer across every runs directory the session might be under: a session
    # started inside a run, or inside the runs directory, has no `discovery/` below its cwd.
    best: Optional[Tuple[str, str]] = None
    for runs in guard.runs_dirs_for(cwd):
        if tool_name == "Bash":
            result = guard.git_remote_decision(tool_input["command"], cwd, runs)
        else:
            result = guard.decide(tool_name, runs)
        if result and (best is None or RANK[result[0]] > RANK[best[0]]):
            best = result
    return best


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0
    if not isinstance(payload, dict):
        return 0
    tool_name = payload.get("tool_name")
    tool_input = payload.get("tool_input")
    if not isinstance(tool_name, str):
        return 0
    if tool_name == "Bash":
        if not (isinstance(tool_input, dict) and isinstance(tool_input.get("command"), str)):
            return 0
    elif not tool_name.startswith("mcp__") or guard.is_read(tool_name):
        return 0

    # From here the call is one the guard exists for, so an error must not let it through:
    # a hook that exits non-zero is a non-blocking error, and the call proceeds.
    try:
        result = _decide(tool_name, tool_input, payload.get("cwd") or os.getcwd())
    except Exception as exc:  # noqa: BLE001 - any failure to decide is a deny
        result = ("deny", f"product-discovery hook error: {type(exc).__name__}: {exc}. The "
                          "guard could not decide, so this call is denied rather than allowed.")

    if result:
        decision, reason = result
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
            "permissionDecisionReason": reason,
        }}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
