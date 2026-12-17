"""What the plugin's PreToolUse hook decides: which tool calls a discovery run must not make.

Two rules, both enforced by `hooks/write_guard.py` rather than by instructions to a model:

- **Sources stay read-only while a run collects.** An MCP tool that is not plainly a read is
  denied while any run under the runs directory is in `interview` or `research` (or has a
  state file nobody can read, or no known phase), and needs the user's permission in
  `solutioning`, `critique` and `publishing`. A finished run constrains nothing. The connectors
  these runs read from have no undo, so a tool name nobody classified counts as a writer.
- **Run repos never get a remote.** They hold customer excerpts, and history is forever, so
  `git push`, `git bundle`, `git remote add` and `git remote set-url` aimed at a run's folder
  are denied in every phase, `done` included.

A run is a folder holding `state.json`, `ost.json` and `evidence.json`, which
`scaffold_run.py` always writes (see `is_run_dir`). Nothing else is a run, whatever its
`state.json` says, so a project with no discovery run never sees this hook.

This file runs on every MCP and Bash call in every session where the plugin is installed,
under whatever `python3` the user has — 3.9 on stock macOS. It must therefore parse and run on
Python 3.8, and it imports nothing but the standard library. A hook that refused to start would
fail open on every call in every project.
"""
from __future__ import annotations

import errno
import json
import os
import re
import shlex
from pathlib import Path
from typing import Iterable, List, Mapping, Optional, Tuple

# `resolve` is not a read: `resolve_review_thread` changes state, and a read verb is what lets a
# tool through.
READ_VERBS = {"get", "list", "search", "read", "fetch", "query", "find", "describe", "view",
              "lookup", "retrieve", "show"}
WRITE_VERBS = {"create", "update", "edit", "delete", "remove", "add", "post", "send",
               "transition", "move", "replace", "manage", "set", "write", "upload", "comment",
               "reply", "archive", "link", "assign", "operations", "merge", "publish", "import",
               "close", "reopen", "upsert", "insert", "patch", "put", "modify", "save", "submit",
               "execute", "run", "approve", "cancel", "share", "invite"}

# Whole names that are reads although no verb above says so. Atlassian's connector finds its less
# common tools with `discover` and runs them through `executeRead`, `executeWrite` or
# `executeDestructive`. The match is exact, so nothing near these names passes. The guard sees only
# the name: that `executeRead` refuses to run a writer is the connector's promise, not ours.
READ_NAMES = {("execute", "read"), ("discover",)}

_RANK = {None: 0, "ask": 1, "deny": 2}
_PREFIX = "product-discovery: "
_ABSENT = (errno.ENOENT, errno.ENOTDIR)
RUN_FILES = ("state.json", "ost.json", "evidence.json")


def runs_dir_for(cwd, environ: Optional[Mapping[str, str]] = None) -> Path:
    """Where runs live for a session rooted at `cwd`. `paths.runs_dir()` is this, at Path.cwd().

    The one statement of the rule, kept here so the hook can apply it to the `cwd` its stdin
    names without importing anything else from the library.
    """
    env = os.environ if environ is None else environ
    raw = env.get("DISCOVERY_RUNS_DIR")
    if raw:
        return Path(raw).expanduser()
    return Path(cwd) / "discovery"


def _run_status(path) -> Optional[bool]:
    """True when `path` holds all of RUN_FILES, False when one is absent (or `path` is not a
    folder), None when the folder cannot be searched to tell."""
    for name in RUN_FILES:
        try:
            os.stat(os.path.join(str(path), name))
        except OSError as exc:
            return False if exc.errno in _ABSENT else None
        except ValueError:  # a path with a NUL byte names nothing that can be checked
            return None
    return True


def is_run_dir(path, unknown: bool = True) -> bool:
    """Whether `path` is a run: it holds state.json, ost.json and evidence.json.

    The one marker the guard uses everywhere. What state.json says does not matter: a run with
    an unreadable or invalid state file, or no known phase, is still a run, and the phase table
    denies for it. `unknown` is the answer when the folder cannot be searched (EACCES): True,
    failing closed, inside a runs directory the session names; False for an ancestor of `cwd`,
    so one locked folder does not make unrelated projects under it deny.
    """
    status = _run_status(path)
    return unknown if status is None else status


def _holds_a_run(folder: Path) -> bool:
    """Whether some child of `folder` is plainly a run. An unlistable folder holds none."""
    try:
        with os.scandir(str(folder)) as it:
            names = [entry.name for entry in it]
    except OSError:
        return False
    return any(is_run_dir(folder / name, unknown=False) for name in names)


def _may_hold_a_run(folder: Path) -> bool:
    """Whether `folder` holds a run or might: it cannot be listed (other than being absent), or
    a child's status cannot be told. Fails closed, for the one folder a session is rooted in."""
    try:
        with os.scandir(str(folder)) as it:
            names = [entry.name for entry in it]
    except OSError as exc:
        return exc.errno not in _ABSENT
    return any(_run_status(folder / name) is not False for name in names)


def runs_dirs_for(cwd, environ: Optional[Mapping[str, str]] = None) -> List[Path]:
    """Every runs directory a session at `cwd` might be working under, deduplicated.

    The hook takes the strictest decision across all of them, because `runs_dir_for` alone
    sees nothing when the session started inside a run or inside the runs directory:

    - `runs_dir_for(cwd)`: `DISCOVERY_RUNS_DIR`, else `cwd/discovery`;
    - `$CLAUDE_PROJECT_DIR/discovery`, when Claude Code names the project;
    - `cwd` named `discovery` that holds a run or might (it, or a child of it, cannot be
      listed or searched): the session is rooted there, so unknown fails closed;
    - any ancestor of `cwd` named `discovery` that plainly holds a run;
    - the parent of `cwd` or of any ancestor that is a run (see `is_run_dir`), which finds
      a runs directory with a custom name.

    The last two need a run they can see: a folder named `discovery` with no run in it, or a
    project whose own `state.json` happens to name a phase, is not a runs directory.
    """
    env = os.environ if environ is None else environ
    found: List[Path] = [runs_dir_for(cwd, env)]
    project = env.get("CLAUDE_PROJECT_DIR")
    if project:
        found.append(Path(project).expanduser() / "discovery")
    here = _real(cwd)
    for folder in [here] + list(here.parents):
        if folder.name == "discovery":
            if _may_hold_a_run(folder) if folder == here else _holds_a_run(folder):
                found.append(folder)
        if folder.parent != folder and is_run_dir(folder, unknown=False):
            found.append(folder.parent)
    unique: List[Path] = []
    seen = set()
    for path in found:
        key = os.path.realpath(os.path.expanduser(str(path)))
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return unique


def tool_words(tool_name: str) -> List[str]:
    """`mcp__atlassian__getJiraIssue` -> ["get", "jira", "issue"]."""
    name = tool_name
    parts = name.split("__", 2)
    if len(parts) == 3 and parts[0] == "mcp":
        name = parts[2]
    name = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", name)
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    return [w.lower() for w in re.split(r"[_\-\s]+", name) if w]


def is_read(tool_name: str) -> bool:
    ordered = tool_words(tool_name)
    if tuple(ordered) in READ_NAMES:
        return True
    words = set(ordered)
    return bool(words & READ_VERBS) and not (words & WRITE_VERBS)


def phase_decision(phase: Optional[str]) -> Optional[str]:
    if phase in ("interview", "research"):
        return "deny"
    if phase in ("solutioning", "critique", "publishing"):
        return "ask"
    if phase == "done":
        return None
    return "deny"


def _runs(runs: Path) -> Tuple[Optional[str], List[Tuple[str, Optional[str]]]]:
    """(why the runs dir cannot be listed, or None; [(slug, phase or None if unreadable)]).

    os.scandir rather than Path.glob: glob swallows PermissionError, so a runs dir or run dir
    nobody can read looked exactly like an empty one, and the guard let every write through.
    Only ENOENT/ENOTDIR mean "not there"; any other error is a run whose phase is unknown.
    A child that is not a run (see `is_run_dir`) is skipped, whatever its state.json says.
    """
    try:
        with os.scandir(str(runs)) as it:
            names = sorted(entry.name for entry in it)
    except OSError as exc:
        if exc.errno in _ABSENT:
            return None, []
        return f"cannot be listed ({exc.strerror})", []
    found: List[Tuple[str, Optional[str]]] = []
    for name in names:
        run = Path(runs) / name
        if not is_run_dir(run):
            continue
        try:
            text = (run / "state.json").read_text(encoding="utf-8")
        except (OSError, ValueError):
            # Not provably a run when the folder could not be searched at all.
            found.append((name, _UNCHECKED if _run_status(run) is None else None))
            continue
        found.append((name, _phase_in(text)))
    return None, found


# Phase stand-in for a child of the runs folder whose run status could not be checked.
_UNCHECKED = "<unchecked>"


def _phase_in(text: str) -> Optional[str]:
    try:
        state = json.loads(text)
    except ValueError:
        return None
    phase = state.get("phase") if isinstance(state, dict) else None
    return phase if isinstance(phase, str) else None


def _reason(tool_name: str, runs: Path, slug: str, phase: Optional[str], decision: str) -> str:
    if decision == "ask":
        return (f'{_PREFIX}run "{slug}" is in {phase}; {tool_name} may write to a source, '
                "which cannot be undone. Allow it only if you mean to publish.")
    # An abandoned run blocks writes until someone ends it, so the reason says how.
    release = (f" If the run is abandoned, to release, set phase to done in "
               f"{Path(runs) / slug / 'state.json'} or delete the run folder.")
    if phase in ("interview", "research"):
        return (f'{_PREFIX}run "{slug}" is in {phase}; sources are read-only until '
                f"solutioning. {tool_name} is not a read.{release}")
    if phase == _UNCHECKED:
        return (f'{_PREFIX}the folder "{slug}" in {runs} could not be checked (it cannot be '
                f"searched), so it may be a run; sources stay read-only until it can be. "
                f"{tool_name} is not a read. To release, make {Path(runs) / slug} readable or "
                f"start the session elsewhere.")
    shown = "an unreadable state.json" if phase is None else f'unknown phase "{phase}"'
    return (f'{_PREFIX}run "{slug}" has {shown}; sources stay read-only until its '
            f"state.json names a phase. {tool_name} is not a read.{release}")


def decide(tool_name: str, runs: Path) -> Optional[Tuple[str, str]]:
    """The strictest decision any run under `runs` asks for, or None to let the call through."""
    if not tool_name.startswith("mcp__") or is_read(tool_name):
        return None
    problem, found = _runs(Path(runs))
    if problem:
        return ("deny", f"{_PREFIX}the runs directory {runs} {problem}, so no run's phase can be "
                        f"read; sources stay read-only until it can. {tool_name} is not a read.")
    best: Optional[Tuple[str, str]] = None
    for slug, phase in found:
        decision = phase_decision(phase)
        if _RANK[decision] > _RANK[best[0] if best else None]:
            best = (decision, _reason(tool_name, Path(runs), slug, phase, decision))
    return best


def blocking_runs(cwd, environ: Optional[Mapping[str, str]] = None) -> List[Tuple[str, str]]:
    """(slug, phase) of every run that denies a write to a session at `cwd`, in folder order.

    Asked before a finished run is published, so the PM hears which run is in the way before
    answering anything. A runs directory that cannot be listed is named by its own path.
    """
    blocking: List[Tuple[str, str]] = []
    for runs in runs_dirs_for(cwd, environ):
        problem, found = _runs(Path(runs))
        if problem:
            blocking.append((str(runs), "unreadable"))
        for slug, phase in found:
            if phase_decision(phase) == "deny":
                shown = "unreadable" if phase in (None, _UNCHECKED) else phase
                blocking.append((slug, shown))
    return blocking


# --- git remotes --------------------------------------------------------------------------

_SEGMENT_SPLIT = re.compile(r"&&|\|\||;|\||\n")
_TEXT_REMOTE = re.compile(r"\bgit\b.*(\b(push|bundle|remote\s+(add|set-url))\b"
                          r"|\bconfig\b.*\bremote\.\S*\.(push)?url\b)", re.IGNORECASE)
# Keys git reads a remote's address from; section and key names are case-insensitive.
_REMOTE_URL_KEY = re.compile(r"remote\..*\.(url|pushurl)", re.IGNORECASE)
# git's global options that take their value as the next argument.
_GIT_ARG_OPTIONS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env",
                    "--super-prefix"}
_GIT_PATH_OPTIONS = {"-C", "--git-dir", "--work-tree"}


def _real(path) -> Path:
    return Path(os.path.realpath(os.path.expanduser(str(path))))


def _in_a_run(path, runs) -> bool:
    """Whether `path` is a run under `runs`, or inside one. A folder under `runs` that cannot
    be searched counts as a run: it may be one."""
    root, folder = _real(runs), _real(path)
    while root in folder.parents:
        if is_run_dir(folder):
            return True
        folder = folder.parent
    return False


# Words of a command that may name a path; quotes are stripped from each before it is used.
_WORD = re.compile(r"[^\s;|&()<>]+")
_UNRESOLVABLE = set("$`*?[{")


def _names_a_run(command: str, cwd, runs: Path) -> bool:
    """Whether the command's text names a run under `runs`: a word mentioning `discovery/` or
    the runs directory that resolves (against `cwd`) to a run or into one. A word the shell
    would expand first cannot be resolved here; it counts only when `runs` holds a run."""
    unresolved = False
    for word in _WORD.findall(command):
        word = word.replace('"', "").replace("'", "")
        if "discovery/" not in word and str(runs) not in word:
            continue
        if "=" in word:
            word = word.split("=", 1)[1]
        if _UNRESOLVABLE & set(word):
            unresolved = True
            continue
        if _in_a_run(Path(cwd) / os.path.expanduser(word), runs):
            return True
    if not unresolved:
        return False
    problem, found = _runs(Path(runs))
    return bool(problem or found)


def _git_invocation(tokens: List[str]) -> Optional[Tuple[List[str], List[str]]]:
    """(path options in order, remaining arguments) for the first `git` in `tokens`, if any."""
    for i, tok in enumerate(tokens):
        if os.path.basename(tok) != "git":
            continue
        targets: List[str] = []
        j = i + 1
        while j < len(tokens) and tokens[j].startswith("-"):
            opt = tokens[j]
            if opt in _GIT_ARG_OPTIONS:
                if opt in _GIT_PATH_OPTIONS and j + 1 < len(tokens):
                    targets.append(tokens[j + 1])
                j += 2
                continue
            if opt.startswith("-C") and len(opt) > 2:
                targets.append(opt[2:])
            elif "=" in opt and opt.split("=", 1)[0] in _GIT_PATH_OPTIONS:
                targets.append(opt.split("=", 1)[1])
            j += 1
        return targets, tokens[j:]
    return None


def _adds_a_remote(args: List[str]) -> bool:
    if not args:
        return False
    if args[0] in ("push", "bundle"):
        return True
    if args[0] == "remote":
        rest = [a for a in args[1:] if not a.startswith("-")]
        return bool(rest) and rest[0] in ("add", "set-url")
    if args[0] == "config":
        return _config_sets_a_remote_url(args[1:])
    return False


# `git config` options that take their value as the next argument, and the ones that only read
# or remove a value.
_CONFIG_ARG_OPTIONS = {"-f", "--file", "--blob"}
_CONFIG_READ_OPTIONS = {"--get", "--get-all", "--get-regexp", "--list", "-l", "--unset",
                        "--unset-all"}


def _config_sets_a_remote_url(args: List[str]) -> bool:
    """Whether `git config <args>` writes a remote URL key: the key is there and a value follows
    it, or `--add` / `--replace-all` is given. Reads and unsets pass; anything else is a write."""
    options, words = set(), []
    skip = False
    for arg in args:
        if skip:
            skip = False
        elif arg in _CONFIG_ARG_OPTIONS:
            skip = True
        elif arg.startswith("-"):
            options.add(arg)
        else:
            words.append(arg)
    keys = [i for i, w in enumerate(words) if _REMOTE_URL_KEY.fullmatch(w)]
    if not keys:
        return False
    if options & {"--add", "--replace-all"}:
        return True
    if options & _CONFIG_READ_OPTIONS:
        return False
    return len(words) > keys[0] + 1


def _segments(command: str) -> Iterable[str]:
    return (s.strip() for s in _SEGMENT_SPLIT.split(command) if s.strip())


def git_remote_decision(command: str, cwd, runs: Path) -> Optional[Tuple[str, str]]:
    """("deny", reason) when `command` would give a run repo a remote or copy it off the machine.

    A git invocation counts when its subcommand is `push` or `bundle`, `remote add` /
    `remote set-url`, or `config` setting a `remote.<name>.url` / `pushurl` key, and it targets a
    run under `runs` (see `is_run_dir`): a `-C` (or `--git-dir`/`--work-tree`) inside one, the
    working directory inside one when there is none — following any `cd` earlier in the same
    command — or the command text naming a path in one (see `_names_a_run`). Being in the runs
    directory but in no run is not enough. A segment shlex cannot parse is matched on its text
    alone. Applies in every phase: a pushed history cannot be recalled.
    """
    if "git" not in command:
        return None
    try:
        os.stat(str(runs))
    except OSError as exc:
        # Absent is the only answer that lets this through. A runs dir that cannot be stat'ed
        # may hold run repos, so it is guarded as if it does.
        if exc.errno in _ABSENT:
            return None
    named = _names_a_run(command, cwd, runs)
    here = _real(cwd)
    for segment in _segments(command):
        try:
            tokens = shlex.split(segment)
        except ValueError:
            if _TEXT_REMOTE.search(segment) and (named or _in_a_run(here, runs)):
                return ("deny", _git_reason(segment))
            continue
        if tokens and tokens[0] == "cd":
            dest = tokens[1] if len(tokens) > 1 else "~"
            here = _real(here / os.path.expanduser(dest))
            continue
        found = _git_invocation(tokens)
        if not found:
            continue
        targets, args = found
        if not _adds_a_remote(args):
            continue
        where = here
        for t in targets:
            where = _real(where / os.path.expanduser(t))
        if named or _in_a_run(where, runs):
            return ("deny", _git_reason(segment))
    return None


def _git_reason(segment: str) -> str:
    return (f"{_PREFIX}`{segment}` would give a discovery run repo a remote or copy its history "
            "off this machine. Run repos hold customer excerpts and stay local; the plugin "
            "denies push, bundle, remote add, remote set-url and setting a remote URL through "
            "git config on them in every phase.")
