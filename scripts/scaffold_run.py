#!/usr/bin/env python3
"""Create a new discovery run: its folders, its three starting files, and its own git repo.

Usage: scaffold_run.py <slug> [--quick]
       scaffold_run.py [<slug>] --demo [--today YYYY-MM-DD]

`--quick` marks a first-look run: no second research round, no second audit. `--demo` is a quick
run on the packaged example: it copies the brief, the five data files and their manifest in, with
`placed` set to today, and takes the next free `tallyloom` slug when none is given.

The run goes in `<runs_dir>/<slug>`, which is `./discovery/<slug>` unless DISCOVERY_RUNS_DIR
says otherwise. Each run is a repo of its own, never a subfolder of anyone else's, so a
project repo the PM happens to be working in cannot pick up customer excerpts by accident:
`<runs_dir>/.gitignore` holds a single `*` and is written only when absent; when a
user's own file is kept and an enclosing repo would still see the run, one warning goes to
stderr and the exit stays 0. Inside the run, `.gitignore` keeps `inbox/` and
`evidence-fragments/` (raw transcripts, CRM dumps) out of every commit.

Exit 0 = scaffolded. 2 = refused: no slug and no --demo, a malformed --today, the slug is not lowercase letters, digits and hyphens
starting with a letter or digit, the run already exists, git is not installed, or git failed.
argparse's own 2 for a missing slug is the same code and says the same thing.

The initial commit must work for someone who has never configured git. A configured identity
is used as it is; only a missing name or email is filled in, for that one commit and not
written to any config: `product-discovery <product-discovery@localhost>`.
"""
from __future__ import annotations
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.discovery_lib.requires import require_python  # noqa: E402

require_python()

from scripts.discovery_lib import cli, mode, paths  # noqa: E402

cli.escape_unencodable_output()

SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")
FALLBACK_NAME = "product-discovery"
FALLBACK_EMAIL = "product-discovery@localhost"

STATE = {"phase": "interview", "awaiting": "gate-1", "iterations_used": 0,
         "iterations_max": 2, "input_files_dispatched": {}}
OST = {"outcome": {"id": "OUT-1"}, "opportunities": [], "solutions": [], "assumptions": []}
EVIDENCE = {"records": [], "inference": []}
DEMO_SLUG = "tallyloom"


GIT_LOCATION_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
                     "GIT_COMMON_DIR")


def _git_env() -> dict:
    """The environment minus variables that would point git at some other repository."""
    return {k: v for k, v in os.environ.items() if k not in GIT_LOCATION_VARS}


def _git(run: Path, *args: str, check: bool = True) -> "subprocess.CompletedProcess":
    return subprocess.run(["git", "-C", str(run), *args], capture_output=True, text=True,
                          check=check, env=_git_env())


def _has(run: Path, key: str, env_names: "tuple[str, ...]") -> bool:
    if any(os.environ.get(n) for n in env_names):
        return True
    return bool(_git(run, "config", "--get", key, check=False).stdout.strip())


def _identity_flags(run: Path) -> "list[str]":
    flags = []
    if not _has(run, "user.name", ("GIT_AUTHOR_NAME", "GIT_COMMITTER_NAME")):
        flags += ["-c", f"user.name={FALLBACK_NAME}"]
    if not _has(run, "user.email", ("GIT_AUTHOR_EMAIL", "GIT_COMMITTER_EMAIL")):
        flags += ["-c", f"user.email={FALLBACK_EMAIL}"]
    return flags


def _write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _warn_if_enclosing_repo_sees(base: Path, run: Path) -> None:
    """A user-owned runs-level .gitignore is kept, so check it actually hides the run."""
    inside = subprocess.run(["git", "-C", str(base), "rev-parse", "--is-inside-work-tree"],
                            capture_output=True, text=True, env=_git_env())
    if inside.returncode != 0 or inside.stdout.strip() != "true":
        return
    ignored = subprocess.run(["git", "-C", str(base), "check-ignore", "-q", str(run)],
                             capture_output=True, text=True, env=_git_env())
    if ignored.returncode == 1:
        print(f"warning: the parent repo will see this run's files, because {base}/.gitignore "
              f"does not cover it \u2014 add `{base.name}/` to that repo's .gitignore",
              file=sys.stderr)


def _day(value: str) -> str:
    """A zero-padded calendar date. strptime alone accepts `2027-1-5`, which the manifest refuses."""
    try:
        if datetime.strptime(value, "%Y-%m-%d").date().isoformat() == value:
            return value
    except ValueError:
        pass
    raise argparse.ArgumentTypeError(f"{value!r} is not a date like YYYY-MM-DD")


def _free_demo_slug(base: Path) -> str:
    """`tallyloom`, then `tallyloom-2` and up. A name that cannot be checked is returned as it
    is, so the caller's own look at it reports why."""
    slug, n = DEMO_SLUG, 1
    while paths.look(base / slug)[0] is not None:
        n += 1
        slug = f"{DEMO_SLUG}-{n}"
    return slug


def _copy_demo(run: Path, today: str) -> None:
    (run / "brief.md").write_bytes((mode.DEMO_DIR / "brief.md").read_bytes())
    for name, source in mode.DEMO_FILES.items():
        (run / "inbox" / "local" / name).write_bytes(source.read_bytes())
    manifest = json.loads(
        (mode.DEMO_DIR / "inbox" / "input-manifest.json").read_text(encoding="utf-8"))
    for entry in manifest["files"]:
        entry["placed"] = today
    _write_json(run / "input-manifest.json", manifest)


def main() -> int:
    ap = argparse.ArgumentParser(description="Scaffold a discovery run as its own git repo.")
    ap.add_argument("slug", nargs="?")
    ap.add_argument("--quick", action="store_true", help="a first look, not a full run")
    ap.add_argument("--demo", action="store_true", help="a quick run on the packaged example")
    ap.add_argument("--today", type=_day, default=None,
                    help="YYYY-MM-DD, the day the demo files count as placed")
    args = ap.parse_args()
    if args.slug is None and not args.demo:
        ap.error("a slug is required unless --demo is given")
    slug = args.slug if args.slug is not None else _free_demo_slug(paths.runs_dir())

    if not SLUG.match(slug):
        print(f"bad slug {slug!r}: use lowercase letters, digits and hyphens, "
              "starting with a letter or digit", file=sys.stderr)
        return 2
    if shutil.which("git") is None:
        print("git is not installed or not on PATH — runs need git", file=sys.stderr)
        return 2

    base = paths.runs_dir()
    run = base / slug
    stat, reason = paths.look(run)
    if reason is not None:
        print(f"{run} {reason}", file=sys.stderr)
        return 2
    if stat is not None:
        print(f"run {slug} already exists — resume it instead", file=sys.stderr)
        return 2

    state = dict(STATE)
    if args.quick or args.demo:
        state.update(iterations_max=0, mode="quick")
    if args.demo:
        state["demo"] = True

    try:
        (run / "inbox" / "local").mkdir(parents=True)
        (run / "evidence-fragments").mkdir()
        _write_json(run / "state.json", state)
        _write_json(run / "ost.json", OST)
        _write_json(run / "evidence.json", EVIDENCE)
        if args.demo:
            _copy_demo(run, args.today or date.today().isoformat())
        # Raw transcripts and CRM dumps stay out of history; `add -A` then respects this.
        (run / ".gitignore").write_text("inbox/\nevidence-fragments/\n", encoding="utf-8")
        ignore = base / ".gitignore"
        kept_existing = paths.look(ignore)[0] is not None
        if not kept_existing:
            ignore.write_text("*\n", encoding="utf-8")
        _git(run, "init", "-q")
        _git(run, "add", "-A")
        _git(run, *_identity_flags(run), "commit", "-q", "-m", f"{slug}: scaffold")
    except (OSError, subprocess.CalledProcessError) as exc:
        detail = (exc.stderr or "").strip() if isinstance(exc, subprocess.CalledProcessError) \
            else str(exc)
        print(f"could not scaffold run {slug}: {detail}", file=sys.stderr)
        shutil.rmtree(run, ignore_errors=True)
        return 2

    if kept_existing:
        _warn_if_enclosing_repo_sees(base, run)
    print(run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
