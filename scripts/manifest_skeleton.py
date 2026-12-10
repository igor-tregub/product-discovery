#!/usr/bin/env python3
"""Print the run's input manifest with a stub for every dropped file not yet declared.

Exit 0 = printed. 2 = something that had to be read could not be: the run directory does not
exist, any path on the way to the manifest or the drop folder cannot be classified at all,
`inbox/local` exists but is not a listable directory, the drop folder will not list, an
existing manifest will not parse or is not a JSON object — or argparse rejected the arguments
(no slug), which is argparse's own 2 and collides with these. validate_run.py carries the same
collision; a distinct code for it would buy nothing a message does not already say.

An absent `inbox/local` is not in that list: no folder means no files dropped, which is the
ordinary case and prints `{"files": []}` in silence.

Writes to stdout, never to the manifest. The manifest is the PM's document; a generator that
overwrote it would discard hand-written provenance the moment somebody re-ran it out of habit.
"""
from __future__ import annotations
import argparse
import json
import stat
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.discovery_lib.requires import require_python  # noqa: E402

require_python()

from scripts.discovery_lib import cli, manifest, paths  # noqa: E402

cli.escape_unencodable_output()


def _dropped(local: Path) -> "tuple[list, list, str | None]":
    """The filenames to stub, the drops skipped and why, and why the folder would not read.

    Absent is not a failure: no folder means nothing has been dropped yet, which is the
    ordinary case. Anything else that is not a listable directory is a failure, because the
    two states are not the same news and `[]` reports them as if they were — a PM who runs
    `cp interviews-q2.pdf $RUN/inbox/local` before `local/` exists gets a *file* called
    `local` holding the PDF, and "nothing was dropped" is how that file never enters the run.

    A dangling symlink is judged with the failures, not with absent. Path.exists() follows the
    link and answers False, which is why it read as absent once; the un-followed lstat in
    paths.look sees the link itself. Something is at that path and it cannot be read, so it
    is not an empty folder.

    Both looks are needed. The link tells us whether anything is there; the target tells us
    whether it is a folder, and which noun the message should use — a link to a readable
    *file* is not a link "resolving to nothing", and sending the PM to hunt for a target that
    is not missing wastes the one message they get about this path.
    """
    node, why = paths.look(local)
    if why:
        return [], [], why
    if node is None:
        return [], [], None

    target, why = paths.look(local, follow=True)
    if why:
        return [], [], why
    if target is None or not stat.S_ISDIR(target.st_mode):
        if stat.S_ISLNK(node.st_mode):
            detail = ("is a symlink resolving to nothing readable" if target is None
                      else "is a symlink to something that is not a directory")
        else:
            detail = "is not a directory"
        return [], [], f"{detail}; dropped files must sit inside a folder at that path"

    present, skipped = [], []
    try:
        for p in sorted(local.iterdir()):
            # A skip is reported rather than silent, per validate_run.py's rule that an
            # unreadable X and no X must not be silently equivalent. The dot rule is right
            # for .DS_Store and wrong for a file the PM meant to drop; the count and the
            # names are what let them tell which one happened.
            if p.name.startswith("."):
                skipped.append(f"{p.name} (dotfile)")
            elif p.is_file():
                present.append(p.name)
            elif p.is_symlink() and not p.exists():
                skipped.append(f"{p.name} (symlink to nothing)")
    except OSError as exc:
        # Unreadable is 2, not the traceback-and-1 this used to give. 1 means an invariant is
        # violated, which is the one thing a folder nobody can list does not tell us.
        return [], [], f"will not list ({exc})"
    return present, skipped, None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slug")
    args = parser.parse_args()

    # Every node on the way in is classified by paths.look rather than by exists()/is_dir(),
    # so that "not there" and "cannot tell" stay apart the whole way down. A run directory that
    # lost its execute bit used to print `{"files": []}` over a manifest sitting inside it,
    # and its siblings all exit 2 on the same directory.
    #
    # `inbox/` needs no node of its own: an lstat of `inbox/local` fails with the same EACCES
    # when `inbox/` will not open, and returns ENOENT when `inbox/` is simply not there — so
    # _dropped already tells those two apart, and a fourth branch here would only repeat it.
    run = paths.run_dir(args.slug)
    node, why = paths.look(run, follow=True)
    if why:
        print(f"{run}: {why}", file=sys.stderr)
        return 2
    if node is None or not stat.S_ISDIR(node.st_mode):
        # A slug naming no run is model.load()'s message in every sibling CLI, and this one
        # reported `{"files": []}` and success for it. Same wording, so a typo'd slug reads
        # the same whichever CLI the PM happened to run.
        print(f"missing discovery artifact: {run}", file=sys.stderr)
        return 2

    path = run / "input-manifest.json"

    # Un-followed, so a dangling link here is something rather than nothing. exists() follows
    # it, answers False, and the CLI printed a fresh skeleton as if nothing had ever been
    # declared — which the PM may then pipe back over the real manifest.
    document = None
    node, why = paths.look(path)
    if why:
        print(f"{path}: {why}", file=sys.stderr)
        return 2
    if node is not None:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            print(f"{path}: will not read ({exc})", file=sys.stderr)
            return 2
        try:
            document = json.loads(text)
        except ValueError as exc:
            print(f"{path}: will not parse ({exc})", file=sys.stderr)
            return 2
        if not isinstance(document, dict):
            print(f"{path}: is not a JSON object", file=sys.stderr)
            return 2

    local = paths.inbox_dir(args.slug, "local")
    present, skipped, problem = _dropped(local)
    if problem:
        print(f"{local}: {problem}", file=sys.stderr)
        return 2
    if skipped:
        # stdout is the document and a caller parses it, so the note goes to stderr.
        print(f"{local}: skipped {len(skipped)} drop(s): {', '.join(skipped)}",
              file=sys.stderr)

    print(json.dumps(manifest.skeleton(document, present), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
