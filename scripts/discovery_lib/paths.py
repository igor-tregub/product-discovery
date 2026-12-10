"""Filesystem layout for discovery runs, and how to look at a path in it.

Runs live in `./discovery/<slug>` under the session's working directory, or under
`DISCOVERY_RUNS_DIR` when that is set. Each run is a git repo of its own with no remote, and
`<runs_dir>/.gitignore` ignores everything, so a project repo that contains `discovery/` never
tracks customer excerpts. The rule itself lives in `guard.runs_dir_for`, which the plugin's
PreToolUse hook applies to the `cwd` its stdin names; `runs_dir()` is that rule at this process's
working directory, so the CLIs and the hook cannot disagree about where runs are.

`look` lives here rather than in a CLI because every CLI that reads an optional file needs
it and each one had to decide, alone, whether a path it could not stat was absent. They
answered differently, and the ones that answered "absent" said nothing at all.
"""
from __future__ import annotations
import errno
import os
from pathlib import Path

from .guard import runs_dir_for


def runs_dir() -> Path:
    return runs_dir_for(Path.cwd())


def run_dir(slug: str) -> Path:
    return runs_dir() / slug


def ost_path(slug: str) -> Path:
    return run_dir(slug) / "ost.json"


def evidence_path(slug: str) -> Path:
    return run_dir(slug) / "evidence.json"


def state_path(slug: str) -> Path:
    return run_dir(slug) / "state.json"


def fragments_dir(slug: str) -> Path:
    return run_dir(slug) / "evidence-fragments"


def inbox_dir(slug: str, source: str) -> Path:
    return run_dir(slug) / "inbox" / source


def look(path: Path, follow: bool = False) -> "tuple[os.stat_result | None, str | None]":
    """Classify one path node: what is there, nothing is there, or we cannot tell.

    Returns (stat, None) when something is at the path, (None, None) when nothing is, and
    (None, reason) when the node cannot be classified at all.

    Every convenience call collapses the third state into the second. exists(), lexists(),
    is_dir() and is_file() all swallow OSError and answer False, so a path under a directory
    that lost its execute bit reports exactly as a path that was never created — and no
    caller of this module treats "nothing is there" and "I could not look" as the same news.
    Only errno separates them: ENOENT and ENOTDIR mean genuinely absent, and anything else
    (EACCES, ELOOP, EIO) means the answer is unknown and must be said out loud.

    `follow` picks stat over lstat. Off, a dangling symlink is something rather than nothing,
    which is what a sidecar path, the manifest path and `inbox/local` all need.
    """
    try:
        return (path.stat() if follow else path.lstat()), None
    except OSError as exc:
        if exc.errno in (errno.ENOENT, errno.ENOTDIR):
            return None, None
        return None, f"cannot be read ({exc.strerror})"
