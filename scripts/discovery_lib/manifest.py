"""The run's input manifest: which dropped files exist, what they are, and which step reads them.

The manifest is the single front door for file input. It is tracked in git while the files
themselves are not, so it is the only thing that will still say what `interviews-q2.pdf` was
once the folder is gone.

Rules are hand-written here rather than checked against `input-manifest.schema.json`, because
nothing in this repo validates JSON Schema in Python — the schemas are structured-output
contracts for subagents. Same division as `market-gaps.schema.json` and `check_gaps`.
"""
from __future__ import annotations
import re

# parse_date is borrowed rather than reimplemented so a manifest date and the record date it
# becomes are judged by one parser; check_ledger already validates the record date with it.
from .validate import SOURCES, Problem, parse_date

STEPS = {"feedback", "market_research", "solutioning"}

# `date` and `placed` must match this shape as well as parse as a real calendar date.
# datetime.strptime("%Y-%m-%d") alone is lenient about zero-padding — it accepts "2026-5-4" —
# but schema/input-manifest.schema.json specifies "^\\d{4}-\\d{2}-\\d{2}$" for both fields, and
# accepting an unpadded date here would reopen the same schema/check() divergence that
# unknown-key rejection above was written to close, one field over.
DATE_SHAPE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# The keys `input-manifest.schema.json` gives an entry. The schema sets
# additionalProperties: false, so anything else is a typo, and a typo is worse than a
# rejection: `plcaed` for `placed` leaves the field the PM meant to set silently absent and
# the record's export_date falls back to whatever the collector chooses. Kept in step with
# the schema by hand, the way STEPS and SOURCES are — nothing here reads a schema at runtime.
ENTRY_KEYS = {"filename", "step", "what_it_is", "date", "placed", "source", "url", "account"}

# The keys an entry cannot be complete without, kept in step with the schema's own `required`
# list by SchemaParityTests. `placed` is here because it becomes the record's `export_date`, and
# validate.py fails every access_mode "file" record that lacks one (MISSING_EXPORT_DATE). Left
# optional it produced a manifest that passed this check and a fragment where every record
# failed the gate — with the error naming the records rather than the field nobody filled in.
REQUIRED_KEYS = {"filename", "step", "what_it_is", "date", "placed"}

# A stub must not validate. If it did, generating a skeleton and committing it unchanged
# would declare every file as feedback with no description — an undescribed file collected
# under a default, which is the failure the manifest exists to prevent.
UNFILLED = "FILL_ME"


def _files(document):
    files = (document or {}).get("files")
    # A non-list is check()'s to report, not ours to walk. filenames() raised TypeError on
    # {"files": 5} where check() reports cleanly, and skeleton() walked {"files": "nope"} and
    # stubbed n, o, p and e as filenames.
    return files if isinstance(files, list) else []


def _name(entry):
    """The filename an entry declares, or "" if it declares none usable.

    The one derivation check(), filenames() and skeleton() all share, so they cannot disagree
    about which files a document declares — check() stripped and filenames() did not, and one
    stray space was enough to make check() clean while Task 4 failed a record against a name
    the PM could see declared. A non-string is no name: str()-ing 123 or ["a.pdf"] puts '123'
    and "['a.pdf']" in the set, which can never match a file on disk.

    The strip is deliberate and has a known cost. POSIX lets `a.md` and ` a.md` be two real
    files, and this collapses them: filenames() returns one name, skeleton() stubs both, and
    check() then reports MANIFEST_DUPLICATE_FILE on the generator's own output, blaming a
    duplicate declaration rather than the padding. That is rarer than the hand-edited padded
    name the strip exists to absorb, and the alternative is worse — without it check() and
    filenames() derive names differently and disagree, which is the bug this function closed.
    """
    if not isinstance(entry, dict):
        return ""
    value = entry.get("filename")
    return value.strip() if isinstance(value, str) else ""


def filenames(document):
    """Every filename the manifest declares, whatever state its entry is in.

    Tolerates a non-dict entry the same way check() does: check() reports it as
    MANIFEST_BAD_ENTRY rather than raising, and Task 4 calls both functions against the same
    manifest, so this must not crash where check() reports.
    """
    return {name for name in map(_name, _files(document)) if name}


def skeleton(document, present):
    """The manifest as it stands, plus an unfilled stub for each file not yet declared.

    Never edits or drops an existing entry: this is the PM's document and the generator only
    ever adds. A declared file missing from the folder is left in place — the manifest is
    authoritative, so its absence is the PM's business and not the generator's.
    """
    known = filenames(document)
    out = list(_files(document))
    for name in sorted(set(present) - known):
        out.append({
            "filename": name,
            "step": UNFILLED,
            # ASCII only. manifest_skeleton.py prints with json.dumps(indent=2), which escapes
            # non-ASCII, so the em-dash that used to sit here printed as a literal backslash
            # -u escape, in every generated stub, in the document the PM then hand-edits.
            # ensure_ascii=False was rejected: it writes non-ASCII to stdout, which raises
            # UnicodeEncodeError under an ASCII locale, turning an eyesore into a dead CLI.
            "what_it_is": f"{UNFILLED}: what this file IS, never what it shows",
            "date": UNFILLED,
            # Stubbed rather than omitted: it becomes export_date, which every file-mode record
            # needs. A PM never prompted for it commits a manifest that checks clean and whose
            # records all fail the gate.
            "placed": UNFILLED,
        })
    return {"files": out}


def _bad_filename_detail(name):
    """None if name can be a file in `inbox/local`, otherwise the reason it cannot.

    `../../.ssh/id_rsa` and `/etc/passwd` used to declare clean, and a record citing the same
    string passed against them. This does not defeat the guard as designed — the manifest is
    the PM's tracked document and folder-versus-manifest matching is deliberately out of scope
    — but the declared vocabulary should be limited to things that can actually be dropped
    files. manifest_skeleton.py lists top-level regular files and does not recurse, so a name
    holding a separator can never be one it would stub.

    "/" only, not "\\". A backslash is an ordinary character in a POSIX filename, so rejecting
    it would fail a file the PM really can drop; "/" can never be part of one.
    """
    if "/" in name:
        return "must name a file in the drop folder, not a path — remove the '/'"
    if name in (".", ".."):
        return f"{name!r} is a directory, not a file"
    return None


def _bad_choice_detail(value, allowed):
    """None if value is one of allowed, otherwise the reason it is not.

    Membership is tested only after the isinstance, because `value not in allowed` raises
    TypeError on a list or a dict — and a check that raises is a gate that tracebacks where
    it should have named the field to edit. A list where a string belongs is a plausible
    hand-edit and is exactly what an LLM emits over-structuring a field. Both sets hold only
    strings, so a non-string is never a member and is the same problem to the PM either way.
    """
    if isinstance(value, str) and value in allowed:
        return None
    return f"{value!r} must be one of {sorted(allowed)}"


def _bad_date_detail(value):
    """None if value is a zero-padded YYYY-MM-DD string naming a real calendar date.

    Otherwise the reason it fails, so a PM who typed "2026-5-4" (wrong shape) and a PM who
    typed "2026-02-30" (impossible date) see different messages — they have different
    problems and need to fix different things.
    """
    if not isinstance(value, str) or not DATE_SHAPE.match(value):
        return f"must look like YYYY-MM-DD (zero-padded), got {value!r}"
    if parse_date(value) is None:
        return f"must be a real calendar date, got {value!r}"
    return None


def check(document):
    """Problems with the manifest itself. Errors only; an unreadable file is the caller's job."""
    problems = []
    files = (document or {}).get("files")
    if files is None:
        return problems
    if not isinstance(files, list):
        problems.append(Problem("MANIFEST_BAD_ENTRY", "files must be a list"))
        return problems

    seen = set()
    for n, entry in enumerate(files):
        if not isinstance(entry, dict):
            problems.append(Problem("MANIFEST_BAD_ENTRY", f"entry {n} is not an object"))
            continue
        name = _name(entry) or f"<entry {n}>"

        def bad(detail):
            problems.append(Problem("MANIFEST_BAD_ENTRY", f"{name}: {detail}"))

        unknown = sorted(set(entry) - ENTRY_KEYS)
        if unknown:
            bad(f"key(s) {unknown} are not in the manifest schema — check the spelling, "
                f"the field you meant to set is not set")

        if not _name(entry):
            bad(f"filename must be a non-empty string, got {entry.get('filename')!r}")
        elif name in seen:
            problems.append(Problem(
                "MANIFEST_DUPLICATE_FILE",
                f"{name}: declared more than once; dispatch is per file, so this collects it "
                f"twice under two descriptions and dedup will not catch it"))
        else:
            seen.add(name)

        # Kept out of the chain above so that a path declared twice reports both problems: the
        # PM has two separate edits to make and either message would otherwise hide the other.
        name_detail = _bad_filename_detail(name) if _name(entry) else None
        if name_detail is not None:
            bad(f"filename {name_detail}")

        # Any field, not just the three skeleton() stubs today: a list kept in step with the
        # generator by hand is how a check quietly stops covering a field. Named one field at
        # a time so the PM sees every unfilled one at once — what_it_is used to pass on being
        # merely non-empty, so a PM told only about step and date fixed those two, committed
        # clean, and left "FILL_ME — what this file IS" as the permanent record of the file.
        for key, value in entry.items():
            if isinstance(value, str) and UNFILLED in value:
                bad(f"{key} is still {UNFILLED} — replace the placeholder with the real value")

        step_detail = _bad_choice_detail(entry.get("step"), STEPS)
        if step_detail is not None:
            bad(f"step {step_detail}")
        # A string, for the same reason filename is one: str(value or "") let what_it_is: 123
        # through, and this is the permanent tracked record of what the file was, so it would
        # have read `123` after the folder was gone. It also closes a hole in the sentinel
        # scan above, which only inspects top-level str values — ["FILL_ME"] passed it.
        what_it_is = entry.get("what_it_is")
        if not isinstance(what_it_is, str) or not what_it_is.strip():
            bad(f"what_it_is must be a non-empty string saying what the file IS, never what "
                f"it shows, got {what_it_is!r}")
        date_detail = _bad_date_detail(entry.get("date"))
        if date_detail is not None:
            bad(f"date {date_detail}")

        if entry.get("placed") is None:
            bad("placed is required and missing — it becomes the record's export_date, which "
                "every file-mode record needs and whose age the gate reports as snapshot drift")
        else:
            placed_detail = _bad_date_detail(entry.get("placed"))
            if placed_detail is not None:
                bad(f"placed {placed_detail}")
        if "source" in entry and entry.get("source") is not None:
            source_detail = _bad_choice_detail(entry.get("source"), SOURCES - {"mcp"})
            if source_detail is not None:
                bad(f"source {source_detail}")
        # Optional and free-text, so nothing is asked of the content — but the schema says
        # ["string", "null"], and a non-string hides a nested sentinel from the top-level-only
        # scan above exactly as what_it_is did. Type only; an empty account is the PM's call.
        if entry.get("account") is not None and not isinstance(entry.get("account"), str):
            bad(f"account must be a string or null, got {entry.get('account')!r}")
        if entry.get("url"):
            if not str(entry["url"]).startswith(("http://", "https://")):
                bad(f"url must be http(s) or null, got {entry['url']!r}")

    return problems
