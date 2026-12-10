"""Shared setup every CLI entry point in scripts/ performs before it prints anything."""
from __future__ import annotations
import sys


def escape_unencodable_output() -> None:
    """Put stdout and stderr in a state where printing a message cannot raise.

    sys.stdout defaults to the locale's encoding with errors="strict". Under an ASCII stdout
    that turns one em-dash in a Problem message into a UnicodeEncodeError, so a gate tool
    answers the question it was invoked to answer with a traceback -- and, when the run's only
    findings were warnings, with exit 1 in place of the documented exit 0. sys.stderr already
    defaults to backslashreplace, so stdout was the whole exposure; stderr is included anyway
    so that the two streams cannot drift apart on some future interpreter.

    Reaching that failure takes an explicit PYTHONIOENCODING=ascii, since PEP 538/540 coerce
    the C/POSIX locale to UTF-8. The guard is not about that likelihood. It is that the set of
    characters this repo can emit is open: render.py writes U+2026 and U+26A0 by design, three
    CLIs dump JSON with ensure_ascii=False, and several validate.py messages interpolate
    repr() of text a customer wrote. Sweeping today's em-dashes out of the messages would
    leave every one of those routes intact.

    **Both arguments are load-bearing, and neither substitutes for the other.**

    encoding="utf-8" rather than escaping into whatever the stream declared: `--json` is a
    machine contract. "é" escaped for an ASCII stream is "\\xe9", which JSON does not define
    as an escape, so the consumer's json.loads() raises where a UnicodeEncodeError used to.
    Swapping a loud crash for silently malformed output is not a fix. Overriding the declared
    encoding is the lesser cost: it can garble the non-ASCII characters on an ASCII terminal,
    but the rule code, the sentence around it, and the exit code all still arrive.

    errors="backslashreplace" on top of that: UTF-8 is not total. A path or filename is bytes,
    and one that is not valid UTF-8 reaches Python as a lone surrogate, which utf-8/strict
    also refuses to encode. Without this, the crash simply moves -- and stops depending on
    anyone's locale. (reconfigure(encoding=...) resets errors to strict, so it must be passed
    in the same call.) It displaces surrogateescape, stdout's default under UTF-8 mode, which
    would have written that byte back out verbatim -- a loss only for a consumer trying to
    round-trip bytes through a gate report, and surrogateescape was never going to survive the
    em-dash this guard exists for.
    """
    for stream in (sys.stdout, sys.stderr):
        # Absent when a caller has swapped in a plain object (io.StringIO has no
        # reconfigure); there is nothing to harden in that case and nothing to fail over.
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="backslashreplace")
