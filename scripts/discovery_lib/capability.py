"""Which capability questions bear on the solutions being shortlisted.

Gate 3 used to present "any capability question that left feasibility unknown". That filters on
the wrong attribute: it surfaces the doubt a sketcher **admitted** and hides the belief a sketcher
**resolved wrongly** — and a wrong resolution reads as `high`.

On one past run, 21 of 29 capability questions attached only to solutions rated high or medium,
and 7 bore on the two solutions the PM went on to shortlist. Under the old rule the gate would have
shown 8 questions and none of those 7. Two designs in that run rested on beliefs contradicted by
the vendor's own documentation, and both sat on solutions rated high.

So the filter is relevance to the candidates, and feasibility does not enter into it.
"""
from __future__ import annotations
import re

OPP_PATTERN = re.compile(r"\bOPP-\d+\b")


def _opportunities_named(question):
    return set(OPP_PATTERN.findall(str(question.get("would_change") or "")))


REQUIRED_QUESTION_KEYS = ("question", "would_change")


def check_questions(questions):
    """Raise `ValueError` unless the document matches `solution-sketch.schema.json`.

    Nothing validates `capability-questions.json` against that schema at runtime — the
    standard-library rule keeps a JSON Schema implementation out — so this is the only place the
    shape is enforced. `gate3_questions.py` prints both keys by subscript, and without this a
    missing one raised `KeyError` as an uncaught traceback: exit 1 with a stack trace, in a tool
    where 1 means an invariant was violated and 2 means the input could not be read.

    `ValueError` because that is what `bearing_on` already raises and what the CLI already turns
    into exit 2.

    KEYS PRESENT, NOT VALUES NON-EMPTY. The schema requires both keys and sets no minimum
    length, so a blank `would_change` conforms — it is a question naming no opportunity, which
    `unmapped` exists to report. Rejecting it here would make this module stricter than the
    contract it reads, which is the same drift the parity tests exist to catch, pointing the
    other way.
    """
    if not isinstance(questions, list):
        raise ValueError(
            f"capability questions must be a list, got {type(questions).__name__}")
    for index, question in enumerate(questions):
        where = f"capability_questions[{index}]"
        if not isinstance(question, dict):
            raise ValueError(f"{where} is not an object, got {type(question).__name__}")
        for key in REQUIRED_QUESTION_KEYS:
            if key not in question:
                raise ValueError(
                    f"{where} has no {key!r}; solution-sketch.schema.json requires "
                    f"{' and '.join(repr(k) for k in REQUIRED_QUESTION_KEYS)} on every entry")
            if not isinstance(question[key], str):
                raise ValueError(
                    f"{where}.{key} must be a string, got "
                    f"{type(question[key]).__name__}")


def bearing_on(questions, tree, solution_ids):
    """Questions touching the opportunities served by any of `solution_ids`."""
    if not solution_ids:
        raise ValueError("no candidate solutions given; there is nothing to filter against")

    # `.get("id")` rather than `s["id"]`: nothing calls check_tree before gate3_questions.py
    # runs, so a solution with no id reached this line and raised KeyError instead of the
    # ValueError the CLI knows how to turn into an exit code. Dropping it is right — a solution
    # with no id cannot be named, so it cannot be one of `solution_ids`, and the refusal below
    # is then the accurate answer rather than a crash.
    by_id = {s["id"]: s for s in tree.get("solutions", []) if s.get("id")}
    missing = [s for s in solution_ids if s not in by_id]
    if missing:
        raise ValueError(
            f"unknown solution id(s): {', '.join(missing)}. Returning an empty list here would "
            f"read as 'no open questions' at the one gate where that is most expensive to believe"
        )

    wanted = {by_id[s].get("opportunity") for s in solution_ids}
    return [q for q in questions if _opportunities_named(q) & wanted]


def unmapped(questions):
    """Questions naming no opportunity at all — they belong to no candidate's list.

    Reported rather than dropped: a question that matches nothing is invisible to every call of
    `bearing_on`, so without this it would leave the run without ever being seen again.
    """
    return [q for q in questions if not _opportunities_named(q)]
