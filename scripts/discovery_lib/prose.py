"""The labelled prose a run's citations sit in, read from disk the one way both CLIs need.

`validate_run.py` warns under these labels and `record_reread.py` records a re-read under them,
so the two must agree on the set exactly. They did not: each kept its own list, and only the
validator's grew `summary.md (argument)`. On one past run that left six
CITES_AMENDED_RECORD warnings nothing could clear — the re-read was refused as "not a passage in
this run" while the warning went on naming it. One reader here, called by both, is the fix;
a test that compares two lists would only notice the next drift after it shipped.

The tree's prose is not read here: it comes from `citations.tree_prose` over a tree both callers
have already loaded, and `validate_run.py` needs the documents apart from it to count paragraphs.
"""
from __future__ import annotations
from . import paths, summary
from .citations import SYNTHESIS_DOCUMENTS
from .validate import Problem

def _synthesis(slug: str) -> "tuple[dict, list]":
    """The hand-written synthesis prose, and a warning per document that will not read.

    Absent is normal and silent: not every run has reached synthesis, and a warning on every
    fresh run is a warning nobody reads by Gate 2. A document that exists but cannot be read
    must not be silently equivalent to that — an unreadable feedback.md and no feedback.md
    would otherwise both validate clean, and only one of them has citations nobody checked.

    paths.look rather than exists(): exists() follows
    symlinks and swallows every OSError, so a dangling link and an ELOOP chain both answer
    "not there", which is the one answer that is silent.
    """
    documents = {}
    problems = []
    for name in SYNTHESIS_DOCUMENTS:
        path = paths.run_dir(slug) / name
        node, why = paths.look(path)
        if node is None and why is None:
            continue
        if why is None:
            try:
                documents[name] = path.read_text(encoding="utf-8")
                continue
            except (OSError, ValueError) as exc:
                # lstat succeeds on a chmod 000 file, on a directory and on a dangling link,
                # so the read is where all three fail. "is there but" is load-bearing: a
                # dangling link fails with ENOENT, and "No such file or directory" alone
                # would read as exactly the absent case this branch keeps separate. ValueError
                # alongside OSError because a UnicodeDecodeError is a ValueError, not an
                # OSError - a stray Latin-1 byte in a hand-typed file must warn here rather
                # than escape as a traceback that takes out every other check in the run.
                #
                # strerror, not the exception, for OSError: its text repeats the run path the
                # message already implies. But a UnicodeDecodeError is a ValueError with
                # strerror = None, and "will not read (None)" names nothing - so fall back to
                # the exception itself, which says which byte at which offset.
                detail = getattr(exc, "strerror", None) or exc
                why = f"is there but will not read ({detail})"
        problems.append(Problem(
            "CITATION_SOURCE_UNREADABLE",
            f"{name}: {why}; its citations were not checked"))
    return documents, problems


# The label the summary's argument is reported under. Not "summary.md": the file also holds
# generated regions this pass deliberately does not read, and a reader told "summary.md cites
# EV-404" would go looking through the whole document, including the half that cannot be at
# fault.
SUMMARY_ARGUMENT = "summary.md (argument)"


def _summary_argument(slug: str) -> "tuple[dict, list]":
    """The hand-typed half of summary.md, keyed for the citation pass.

    Not in SYNTHESIS_DOCUMENTS because only part of the file qualifies. The generated regions are
    rendered from the ledger, so checking their citations would check the renderer's output
    against the source it was built from; the argument between them is typed by an agent and had
    21 unchecked citations in run A and 108 in run B.

    Same three states and the same code as `_synthesis` above, because they are the
    same three facts: absent is normal and silent — most runs reach Gate 2 long before a summary
    exists — while a summary that is there and will not read must not validate as quietly as one
    that was never written.

    An unclosed sentinel makes the boundary unknowable, so it warns rather than guessing which
    half it is reading; `summary.argument_text` raises ValueError on one, and the same call in
    `render_summary.py` refuses to write for the same reason.

    A summary older than the frame is the same fact one step along — the boundary is unknowable
    there too, because the sections the current frame generates are sitting in the document
    unsentinelled — so it takes the same refusal and the same code rather than a fourth
    behaviour for a reader at a gate to learn. `summary.argument_text` is where that decision
    lives, alongside the one `refresh` already makes about the same shape; this pass used to
    report exit 0 and file the generated question sheet under UNCITED PARAGRAPHS as the author's.
    """
    path = paths.run_dir(slug) / "summary.md"
    node, why = paths.look(path)
    if node is None and why is None:
        return {}, []
    if why is None:
        try:
            return {SUMMARY_ARGUMENT: summary.argument_text(path.read_text(encoding="utf-8"))}, []
        except summary.DocumentPredatesFrame as exc:
            # Before the OSError/ValueError branch below, which it is a subclass of. "is there
            # but" would be false here — the file reads perfectly — so this one says what
            # actually stopped the pass, and the exception's own text names the regions.
            why = str(exc)
        except (OSError, ValueError) as exc:
            # ValueError covers two unrelated failures that need the same answer: a file that is
            # not UTF-8, and an unclosed generated sentinel. strerror for the OSError, whose text
            # would otherwise repeat the run path; the exception itself for the ValueErrors,
            # which have strerror = None and say what they actually found.
            why = f"is there but will not read ({getattr(exc, 'strerror', None) or exc})"
    return {}, [Problem(
        "CITATION_SOURCE_UNREADABLE",
        f"summary.md: {why}; the citations in its argument were not checked")]


def documents(slug: str) -> "tuple[dict, list]":
    """Every document a citation can sit in, by label, and a warning per one that will not read.

    The synthesis documents by filename, then the summary's argument under SUMMARY_ARGUMENT.
    """
    found, problems = _synthesis(slug)
    argument, argument_problems = _summary_argument(slug)
    found.update(argument)
    return found, problems + argument_problems
