"""Generate the mechanical parts of `summary.md`, and detect when they stop matching the tree.

The PM's review named the summary cumbersome and the rendered tree clear. The difference is not
the author — it is that `ost.md` has its structure imposed and the summary invents one. So the
parts of the summary that are facts about the tree are generated here, and the agent writes only
the argument.

Generated regions sit between sentinel comments. That gives two things for one mechanism: drift
detection of the same kind `render.drift` provides for `ost.md`, and a word budget that needs no
section parsing — the agent's words are simply the words outside the sentinels.

The same diagnosis applies one level down, and a stakeholder review said so: the summary's risks
and tasks were named unreadable, and they were the two densest sections in the document — 23 words
per risk against 196 per item in `solutions.md`, which the same reviewer preferred. At 23 words
there is no room for a subject, a verb and a reason, so a noun stack is what gets written. Hence
the two halves of the fix here: sections 5 to 7 are generated question sheets so the author
answers rather than invents a container, and the budget is derived from how many questions the
tree poses rather than fixed at a number that cannot tell one run from another.
"""
from __future__ import annotations
import re

from . import mode, sample, validate
from .render import lines_for_graph
from .validate import Problem

REGIONS = ("outcome", "tree", "selected", "alternatives", "risks", "tasks",
           "evidence_base", "reproduce")

# The notice a quick run opens with. Outside REGIONS because a full run must not have it, and
# every reader of REGIONS asks for all of them.
QUICK_REGION = "quick_notice"
QUICK_NOTICE = ("> **Quick run: a first look, not a basis for a decision.** One research round, one "
                "bet designed. Evidence that was set aside was not re-checked against the "
                "recommendation.")
DEMO_NOTICE = " The demo confirmed its own gates; no person made these decisions."

# Every pursued solution is asked the same three questions. The review called section 6
# unreadable, and it was the section that answered none of them: at 23 words per risk there is
# no room for a subject, a verb and a reason, so "the seam inverts the run's intuition" is what
# gets written. Naming the category in the frame is half of the fix; paying for it is the other.
RISK_CATEGORIES = ("delivery", "commercial", "platform")

# Section 5 has asked for three alternatives since it was written, and `item_count` pays for
# exactly as many as `_alternatives_lines` renders. A budget that paid for three while the frame
# listed nine would be the drift this module exists to detect, in the module itself.
ALTERNATIVES_SHOWN = 3

# The budget is derived, not fixed. A flat 1,500 words is why the shipped summary compressed its
# risks to 23 words each while solutions.md ran to 196 words per item and read well — and the two
# sections the review called unreadable were the two most compressed in the document. A budget
# that does not know how many risks there are cannot tell a three-solution run from a ten.
#
# BASE covers section 4, the one section whose length does not scale with the tree. PER_ITEM is
# what an alternative, a risk or a task needs now that the frame states which solution and which
# category it belongs to — the author writes the finding, not the scaffolding. TECHNICAL is flat,
# because part 2 reports method and method does not grow with the tree.
#
# For a run the size of run A (4 design, 10 sketch, 9 assumptions) this derives 2,440
# words; run B (2 design, 26 sketch, 10 assumptions) derives 2,140. The review's "2,000
# words in total is acceptable" was an allowance, not a target, and tightening PER_ITEM to land
# on a round number would reproduce the defect this change exists to fix — 60 words an item is
# still under a third of the 196 per item solutions.md runs to, in the document the same
# reviewer preferred. The derived figure is a ceiling, not something to fill: a summary that
# comes in well under it is a better summary, and the check only ever fires upwards.
#
# PER_ITEM multiplies, so it is the first of the three to revisit once a real run has been
# written against this frame; BASE and TECHNICAL are each a single flat allowance.
BUDGET_BASE = 500
BUDGET_PER_ITEM = 60
BUDGET_TECHNICAL = 500


def _solutions_by_depth(tree):
    """Split the solutions three ways, because the third is not a kind of solution.

    `discovery-solution` writes `depth: "sketch"` for every opportunity at Gate 3 and
    `depth: "design"` for the shortlist, and `validate.check_tree` raises BAD_ENUM on anything
    else. So a third value is a broken record, not an option somebody weighed. Filing it under
    "alternatives" — which `depth != "design"` would do silently — would buy it a share of the
    budget and present it in section 5 as something considered and rejected. It is named in the
    frame instead, where the person who has to fix the tree will see it.
    """
    solutions = tree.get("solutions") or []
    pursued = [s for s in solutions if s.get("depth") == "design"]
    alternatives = [s for s in solutions if s.get("depth") == "sketch"]
    unclassified = [s for s in solutions if s.get("depth") not in ("design", "sketch")]
    return pursued, alternatives, unclassified


def item_count(tree) -> int:
    """Alternatives, risks and tasks the author has to write — what the budget scales on.

    Exactly the stubs `render_frame` emits and nothing else, so the budget and the frame cannot
    come to disagree about how much there is to say.
    """
    pursued, alternatives, _ = _solutions_by_depth(tree)
    return (min(len(alternatives), ALTERNATIVES_SHOWN)
            + len(pursued) * len(RISK_CATEGORIES)
            + len(tree.get("assumptions") or []))


def budget_words(tree) -> int:
    return BUDGET_BASE + BUDGET_PER_ITEM * item_count(tree) + BUDGET_TECHNICAL


class DocumentPredatesFrame(ValueError):
    """A summary.md that has no region where the current frame puts one.

    A ValueError, so it travels the path `render_summary.py` already has for a document it
    refuses to rewrite — the unclosed sentinel — rather than adding a second refusal mechanism.
    Its own type, so the CLI can name the cause: reporting this one as SUMMARY_UNPARSEABLE
    would send somebody hunting for a broken comment that is not there.
    """


def _open(name):
    return f"<!-- generated:{name} -->"


def _close(name):
    return f"<!-- /generated:{name} -->"


def _region(name, lines):
    return [_open(name), *lines, _close(name)]


# A whole ID, so "SOL-10" does not answer SOL-1.
_ITEM_ID = re.compile(r"\b(?:SOL|ASM)-\d+\b")


def _prose_below(document, region) -> str:
    """The author's prose directly below one generated block, or "" when the region is absent.

    "Directly below" runs from the block's closing sentinel to the next generated block or the
    next `## ` heading, whichever comes first — the prose that answers this block, and not a
    later section that happens to mention the same solution.
    """
    text = str(document or "")
    start = text.find(_close(region))
    if start == -1:
        return ""
    start += len(_close(region))
    end = len(text)
    nxt = text.find("<!-- generated:", start)
    if nxt != -1:
        end = nxt
    heading = re.compile(r"^## ", re.M).search(text, start, end)
    if heading:
        end = heading.start()
    return text[start:end]


def answered_ids(document, region) -> set:
    """IDs the author's prose directly below one generated block names, as whole tokens."""
    return set(_ITEM_ID.findall(_prose_below(document, region)))


def _scaffold(write_below, guidance, done):
    """The instruction and guidance paragraph that open a block, until every item is answered."""
    return [] if done else [write_below, "", guidance, ""]


def _outcome_lines(tree):
    o = tree.get("outcome") or {}
    return [
        "## 1. Outcome",
        "",
        f'**{o.get("statement", "")}**',
        "",
        f'- **Metric:** {o.get("metric", "")}',
        f'- **Baseline:** {o.get("baseline", "unknown")}',
        f'- **Target:** {o.get("target") or "not set"}',
    ]


def _count(n, singular, plural=None):
    return f"{n} {singular if n == 1 else (plural or singular + 's')}"


def _tree_lines(tree):
    opportunities = tree.get("opportunities") or []
    solutions = tree.get("solutions") or []
    lines = [
        "## 2. The tree",
        "",
        f'{_count(len(opportunities), "opportunity", "opportunities")}, '
        f'{_count(len(solutions), "solution")}.',
        "",
    ]
    lines += lines_for_graph(tree)
    lines += ["", "| | Opportunity | Records | Confidence | Disposition |", "|---|---|---|---|---|"]
    for o in opportunities:
        note = o.get("disposition_note")
        disp = o.get("disposition") or "not yet decided"
        lines.append(
            f'| {o.get("id")} | {o.get("need", "")} | {len(o.get("evidence") or [])} '
            f'| {o.get("confidence", "")} | {disp}{f" — {note}" if note else ""} |'
        )
    return lines


def _selected_lines(tree):
    lines = ["## 3. Selected opportunities and solutions", ""]
    chosen = [o for o in tree.get("opportunities") or []
              if o.get("disposition") == "shortlisted"]
    if not chosen:
        lines.append("_Nothing shortlisted._")
        return lines
    for o in chosen:
        lines += [f'### {o.get("id")} — {o.get("need", "")}', ""]
        for s in tree.get("solutions") or []:
            if s.get("opportunity") == o.get("id") and s.get("depth") == "design":
                lines += [
                    f'- **{s.get("id")}** — {s.get("summary", "")}',
                    f'  - Feasibility {s.get("feasibility", "")} · effort '
                    f'{s.get("effort", "")} · evidence '
                    f'{", ".join(s.get("evidence") or []) or "none"}',
                ]
        lines.append("")
    return lines


def _write_below(what):
    """The one instruction that keeps the author's words where the budget can see them.

    Everything between a pair of sentinels is regenerated by `refresh` on the next render and
    stripped by `agent_text`, so prose typed inside a block is destroyed and, until it is,
    uncounted and unchecked for citations. The blocks below are a question sheet, not a form.

    It is scaffolding for while the section is being written: once the prose below the block
    names every item the block lists, the next render drops it with the guidance paragraph.
    A block that lists nothing keeps it, because there is no item whose answer would retire it.
    """
    return (f"_Write {what} below this block, not inside it: everything between the sentinels "
            f"is regenerated from `ost.json`, and only what you write outside counts towards "
            f"the word budget._")


def _unclassified_line(unclassified):
    """A solution whose depth is neither sketch nor design, said out loud.

    Silence here would be the worst of the three options: the solution would be missing from
    both the alternatives and the risks with nothing to say why.
    """
    if not unclassified:
        return []
    named = ", ".join(f'{s.get("id")} (depth {s.get("depth")!r})' for s in unclassified)
    one = len(unclassified) == 1
    return ["", f'_{_count(len(unclassified), "solution")} {"carries" if one else "carry"} a '
            f'depth that is neither `sketch` nor `design`, and so '
            f'{"appears" if one else "appear"} in neither this section nor the risks: {named}. '
            f'Fix `ost.json` — `validate_run.py` reports this as BAD_ENUM._']


def _alternatives_lines(tree, answered=frozenset()):
    """Section 5's frame: which three, named, with the facts the tree already holds.

    Which three is a real choice, and the tree has no ranking field — the skill says so, and
    says the ordering is the author's argument. So the frame takes the first three sketched
    solutions in tree order and states that that is all it did, rather than ranking by
    feasibility or effort, which would be the frame making the argument the author is here to
    make and doing it invisibly. Three, because the section has asked for three since it was
    written and because `item_count` pays for exactly what is rendered here.
    """
    _, alternatives, unclassified = _solutions_by_depth(tree)
    shown = alternatives[:ALTERNATIVES_SHOWN]
    write = _write_below("one paragraph per solution")
    lines = ["## 5. Top three alternative solutions", ""]
    if not shown:
        lines += [write, "",
                  "_No solution was sketched and set aside, so there is no alternative to "
                  "report. Say that in a sentence rather than leaving the section empty._"]
        return lines + _unclassified_line(unclassified)
    lines += _scaffold(
        write,
        f'_The first {_count(len(shown), "solution")} not taken to design, in tree order. '
        f'The tree holds no ranking, so this is a list and not one — reorder what you '
        f'write if these are not the three worth answering. Each needs the specific '
        f'reason it lost: evidence weight, feasibility or effort, against the same '
        f'outcome._',
        all(s.get("id") in answered for s in shown))
    for s in shown:
        lines += [
            f'- **{s.get("id")}** — {s.get("summary", "")}',
            f'  - Opportunity {s.get("opportunity", "")} · feasibility '
            f'{s.get("feasibility", "")} · effort {s.get("effort", "")}',
        ]
        if s.get("id") not in answered:
            lines.append("  - Owed: **why it lost**")
    rest = len(alternatives) - len(shown)
    if rest:
        lines += ["", f'_Not listed here: {_count(rest, "further sketched solution")}. '
                  f'`ost.md` has the full list._']
    return lines + _unclassified_line(unclassified)


def _risks_lines(tree, answered=frozenset()):
    """Section 6's frame: every pursued solution against every category, named.

    The review called this section unreadable, and it was the densest in the document at some
    23 words per risk. The frame cannot write the risk, but it can stop the author inventing a
    container for it: the rows are fixed by the tree and the three categories the skill has
    always asked for, so what is left to write is the finding.
    """
    pursued, _, _ = _solutions_by_depth(tree)
    write = _write_below("one paragraph per row")
    lines = ["## 6. Risks", ""]
    if not pursued:
        lines += [write, "",
                  "_No solution is at design depth, so there is nothing pursued to carry a "
                  "risk. Say so rather than leaving the section empty._"]
        return lines
    lines += _scaffold(
        write,
        "_One row per pursued solution per category. Each paragraph says what could go "
        "wrong, why it is plausible in this run and not in general, and what it would "
        "cost. Fold in the critique's surviving objections that bear on delivery._",
        all(s.get("id") in answered for s in pursued))
    for s in pursued:
        lines.append(f'- **{s.get("id")}** — {s.get("summary", "")}')
        for category in RISK_CATEGORIES:
            lines.append(f"  - **{category}**")
    return lines


def _tasks_lines(tree, answered=frozenset()):
    """Section 7's frame: one row per assumption, riskiest first, with the four attributes named.

    The skill has demanded the statement, the type, how it could be falsified and the cheapest
    test since it was written, as a sentence the author had to remember. Two of the four are
    facts the tree already holds and are printed here; the other two are labels, so a missing
    one is visible in the document rather than only in a reviewer's memory.

    Riskiest first because the ranking is what says which to test first — `validate.check_tree`
    warns when no assumption carries the flag for exactly that reason. The sort is stable, so
    everything unflagged keeps tree order.
    """
    assumptions = list(tree.get("assumptions") or [])
    ordered = sorted(assumptions, key=lambda a: a.get("riskiest") is not True)
    write = _write_below("one task per assumption")
    lines = ["## 7. Tasks to validate and mitigate", ""]
    if not ordered:
        lines += [write, "",
                  "_The tree records no assumption, so there is no task to derive from one. "
                  "A design pass that named none is itself worth a sentence here._"]
        return lines
    lines += _scaffold(
        write,
        "_Riskiest first, then tree order. Each task names **how it could be falsified** "
        "and **the cheapest test** that would do it — cheapest in days and access, not in "
        "ambition._",
        all(a.get("id") in answered for a in ordered))
    for a in ordered:
        flag = " _(riskiest)_" if a.get("riskiest") is True else ""
        lines += [f'- **{a.get("id")}**{flag} — {a.get("statement", "")}',
                  f'  - Type: {a.get("type", "")} · tests {a.get("parent", "")}']
        # Whether a test exists, not the test itself. The recorded tests in both real runs run
        # to 100-150 words each, and this section sits in part 1, which a general audience
        # reads — quoting ten of them verbatim would make section 7 unreadable in the other
        # direction from the one the review complained about, and duplicate `ost.md` besides.
        if str(a.get("test") or "").strip():
            lines.append("  - The tree records a test for this one; read it in `ost.md`")
        else:
            lines.append("  - The tree records no test for this one — `validate_run.py` warns "
                         "ASSUMPTION_WITHOUT_TEST, and this task is where that is answered")
        if a.get("id") not in answered:
            lines.append("  - Owed: **how it could be falsified**, **the cheapest test**")
    return lines


def _sources_failed_lines(ledger, state=None):
    """Report unreachable sources, from where the master actually writes them.

    `sources_failed` is a field on the fragment schema and the merge does not carry it into
    `evidence.json`; the master records it in `state.json`. Reading only the ledger printed
    "not recorded" on a run holding 55 of them, which is worse than silence — it reads as a
    statement about the run rather than about the plumbing, and it defeats the rule the
    discovery-run skill closes on: every `sources_failed` entry reaches the summary.

    Three states are kept, because they are three different findings. Named: somebody
    recorded failures. None: somebody counted and found zero. Not recorded: nobody counted.
    An absent key and an empty list must never render the same.

    Entries are rendered one per line. Joining them into a sentence produced stringified
    dicts, and the reasons are paragraphs — the source names belong in the summary and the
    reasons stay in state.json, which the line says.
    """
    for holder in (state, ledger):
        if holder is not None and "sources_failed" in holder:
            failed = holder.get("sources_failed") or []
            break
    else:
        return ["**Sources that could not be reached:** not recorded — no `sources_failed` "
                "key in `state.json` or `evidence.json`"]

    if not failed:
        return ["**Sources that could not be reached:** none reported"]

    lines = [f"**Sources that could not be reached:** {len(failed)} — "
             f"reasons are recorded in full in `state.json`", ""]
    for entry in failed:
        if isinstance(entry, dict):
            lines.append(f"- {entry.get('source', 'unnamed source')}")
        else:
            lines.append(f"- {entry}")
    return lines


def _unverifiable_line(ledger):
    """Records nobody can re-open, reported as its own number.

    The same rule the audit appendix already carries: a pass rate quoted over only the
    reachable records reads as a property of the ledger when it is a property of what was
    reachable. Zero is stated rather than omitted, because an absent line and a zero count
    look identical and only one of them is a disclosure.

    Three states, not two. "none" means somebody counted and found zero; "not recorded" means
    the renderer was handed no ledger to count. `_sources_failed_lines` above draws the same
    distinction for the same reason.

    Counted through `sample.unverifiable_count` rather than re-derived here, so this number
    and the one `audit_sample.py` prints cannot disagree — they are quoted side by side.

    Keyed on `"records" not in ledger`, not on `ledger is None`. `render_summary._load_ledger`
    returns `{}` for an evidence.json that is missing or will not parse, and `{}.get("records")`
    is empty — so testing for None alone would print a confident "none" derived from a file
    nobody could read. `_sources_failed_lines` guards the same way for the same reason.
    """
    if ledger is None or "records" not in ledger:
        return ("**Records nobody can re-open:** not recorded — no readable evidence ledger "
                "reached the renderer")
    n = sample.unverifiable_count(ledger.get("records") or [])
    if not n:
        return "**Records nobody can re-open:** none"
    return (f"**Records nobody can re-open:** {n} — cited to a dropped file with no online "
            f"original, not retained after the run")


def _attribution_line(ledger):
    """How much of the ledger sits behind the attribution exemption, as its own number.

    `verbatim` and `summary` must name a speaker_role; `artifact` and `metric` need not,
    because an artefact genuinely has no speaker. The author picks the kind, so the exemption
    is reachable from the collector's side — and until this line nothing said how much of a
    ledger had gone through it. In run A it is 66 of 443, and in run B 51 of 227.

    Not a defect and phrased so it cannot be read as one. It is the surface no rule covers,
    which is a different statement from a rule that failed: MISSING_PROVENANCE reports those.

    Three states and zero stated, on the same rule as `_unverifiable_line` above — an absent
    line and a zero count look identical and only one of them is a disclosure. Counted through
    `validate.attribution_surface` rather than re-derived here, so this number and the one
    `validate_run.py` prints at every gate cannot come to disagree.
    """
    if ledger is None or "records" not in ledger:
        return ("**Records the validator does not ask to attribute:** not recorded — no "
                "readable evidence ledger reached the renderer")
    unattributed, exempt, total = validate.attribution_surface(ledger)
    volunteered = exempt - unattributed
    tail = (f" A further {volunteered} share those kinds and name a role anyway, so the kind "
            f"does not decide it." if volunteered else "")
    if not unattributed:
        return ("**Records the validator does not ask to attribute:** none — every record "
                "names a speaker_role or sits in a kind that has one." + tail)
    return (f"**Records the validator does not ask to attribute:** {unattributed} of {total} — "
            f"kinds `artifact` and `metric` are not asked for a speaker_role, because an "
            f"artefact has no speaker. Nothing checks whose words these are, and the author "
            f"chose the kind. Weigh them by reading, not by their having validated." + tail)


def _evidence_base_lines(ledger=None, state=None):
    records = (ledger or {}).get("records") or []
    by_source = {}
    for r in records:
        by_source[r.get("source")] = by_source.get(r.get("source"), 0) + 1
    lines = ["## Appendix — evidence base", "", f'{_count(len(records), "record")}.']
    for source in sorted(by_source, key=str):
        lines.append(f"- {source}: {by_source[source]}")
    lines += ([""] + _sources_failed_lines(ledger, state)
          + ["", _unverifiable_line(ledger), "", _attribution_line(ledger)])
    return lines


def _reproduce_lines(tree):
    return ["## Appendix — how to reproduce", "",
            f'- Run: `{tree.get("run", "")}`',
            "- Tree: `ost.json` / `ost.md`",
            "- Ledger: `evidence.json`"]


def _notice_block(state):
    """The quick notice as a whole region, or None on a full run."""
    if not mode.is_quick(state):
        return None
    text = QUICK_NOTICE + (DEMO_NOTICE if mode.is_demo(state) else "")
    return "\n".join(_region(QUICK_REGION, [text]))


def _with_notice(document, state):
    """The document with the notice where this run's mode says it belongs: under the title, or
    nowhere. Unlike the other regions it can be put back, because it has one right place."""
    out = document
    inner = _extract(out, QUICK_REGION)
    if inner is not None:
        old = _open(QUICK_REGION) + inner + _close(QUICK_REGION)
        out = out.replace(old + "\n\n", "").replace(old, "")
    block = _notice_block(state)
    if block is None:
        return out
    title = re.match(r"\s*# [^\n]*\n+", out)
    at = title.end() if title else 0
    return out[:at] + block + "\n\n" + out[at:]


def render_frame(tree, ledger=None, state=None, document=None):
    """The full document skeleton: generated regions, plus the headings the agent writes into.

    Two parts, because the review asked for one document a general audience can read and a
    technical account behind it, and because the split is what lets part 1 stop explaining the
    tool. Part 2 holds the method and both generated appendices.

    Sections 5, 6 and 7 are generated question sheets rather than blank headings. The module's
    own diagnosis — that `ost.md` has its structure imposed and the summary invents one — reads
    the same way one level down: an author given "## 6. Risks" and 23 words per risk invents a
    container, and a noun stack is what fits. Given the row and the category, what is left is
    the finding. The prose goes below each block, which is where the budget can see it.

    The question sheet is scaffolding, and a finished summary should not read as a list of work
    still owed. Given the `document` being refreshed, each `Owed:` prompt goes once the prose
    directly below its block names that item's ID, and a block whose every listed item is named
    loses its instruction and guidance paragraph too (see `answered_ids`). With no document —
    the first render — every prompt is shown.
    """
    lines = [f'# Discovery Summary — {tree.get("run", "")}', ""]
    notice = _notice_block(state)
    if notice:
        lines += [notice, ""]
    lines += ["## Part 1 — For everyone", "",
             "_No knowledge of the discovery tool is needed to read this part._", ""]
    lines += _region("outcome", _outcome_lines(tree)) + [""]
    lines += _region("tree", _tree_lines(tree)) + [""]
    lines += _region("selected", _selected_lines(tree)) + [""]
    lines += ["## 4. Why this, and not the others", "", ""]
    lines += _region("alternatives", _alternatives_lines(
        tree, answered_ids(document, "alternatives"))) + [""]
    lines += _region("risks", _risks_lines(tree, answered_ids(document, "risks"))) + [""]
    lines += _region("tasks", _tasks_lines(tree, answered_ids(document, "tasks"))) + [""]
    lines += ["---", "", "## Part 2 — How this conclusion was reached", "",
              "_For the PM who ran the discovery._", "",
              "## 8. Method and what it rests on", "", ""]
    lines += _region("evidence_base", _evidence_base_lines(ledger, state)) + [""]
    lines += _region("reproduce", _reproduce_lines(tree))
    return "\n".join(lines).rstrip("\n") + "\n"


def _extract(document, name):
    """Return the text inside one generated region, or None when it is absent."""
    text = str(document or "")
    start = text.find(_open(name))
    if start == -1:
        return None
    end = text.find(_close(name), start)
    if end == -1:
        raise ValueError(
            f"generated region {name!r} is opened and never closed — an unclosed sentinel would "
            f"hide everything after it from both the drift check and the word budget"
        )
    return text[start + len(_open(name)):end]


def agent_text(document):
    """Everything outside the generated regions: the words the budget applies to."""
    text = str(document or "")
    for name in (*REGIONS, QUICK_REGION):
        inner = _extract(text, name)
        if inner is None:
            continue
        text = text.replace(_open(name) + inner + _close(name), " ")
    return text


def missing_regions(document) -> list:
    """Regions the current frame writes that this document does not have, in frame order.

    One predicate for the two readers that refuse over it — `refresh`, which will not rewrite
    such a document, and `argument_text`, which will not read one — because "which regions are
    absent" answered twice is two answers waiting to diverge.
    """
    return [name for name in REGIONS if _extract(document, name) is None]


def argument_text(document):
    """The hand-typed argument, refusing a document whose frame is only half there.

    `agent_text` strips the regions it can find and returns the rest. That is right at both ends
    of the range. A document of the current shape has every region marked, so what is left is
    exactly the argument. A document with no sentinels anywhere was never rendered — a draft
    typed before the tool ran — so all of it is the author's words and all of it should be
    checked, which is why that case is read whole rather than refused.

    The half-way case is the one that lies. A document carrying *some* of the frame's regions was
    written by the frame, an older one, and the sections the current frame generates are sitting
    in it unsentinelled. Stripping only what is marked then hands the citation pass the tool's own
    question sheet as the author's argument: measured on a summary predating the sections-5-to-7
    split, 6 uncited paragraphs of 6 counted, every one of them written by `render_frame` and
    every one attributed to the author at the gate.

    `refresh` refuses this shape and `render_summary.py --check` reports it as drift. This is the
    third reader of the same document and was the one that said nothing.
    """
    missing = missing_regions(document)
    if missing and len(missing) < len(REGIONS):
        raise DocumentPredatesFrame(
            f"was written against an older frame: it carries some of the generated regions but "
            f'has no {"region" if len(missing) == 1 else "regions"} for {", ".join(missing)}. '
            f"Everything the current frame would generate there is indistinguishable from the "
            f"argument, so reading it as the argument reports the tool's own words as the "
            f"author's. Move summary.md aside, run render_summary.py again for a fresh frame, "
            f"and move your argument into the new sections")
    return agent_text(document)


def word_count(document):
    return len(agent_text(document).split())


def refresh(tree, existing, ledger=None, state=None):
    """Replace the generated regions in an existing document, preserving everything else.

    A re-render that overwrote the file would discard the agent's argument, which would make
    keeping the summary current and keeping it written mutually exclusive.

    Two cases that look alike are kept apart. A region that is **present but stale** is what
    this function is for: it is replaced in place and everything around it is left alone. A
    region that is **absent entirely** is refused.

    Absent regions used to be appended at the end, which was a recovery path and read as a
    generous one. It was not. A summary written before this frame existed is missing three
    regions, and appending them put sections 5 to 7 after both appendices, beneath the
    hand-typed headings they replace — a document that passes `--check` while reading out of
    order and stating section 6 twice. A green check on that is worse than a red one, and the
    only honest repair is a fresh frame with the argument moved into it by the person who
    wrote the argument.
    """
    fresh = render_frame(tree, ledger, state, document=existing)
    out = str(existing or "")
    # Computed before anything is rewritten: a refusal must leave the document untouched, and
    # a half-refreshed file is exactly what the unclosed-sentinel guard already refuses to make.
    missing = missing_regions(out)
    if missing:
        raise DocumentPredatesFrame(
            f"summary.md has no generated "
            f'{"region" if len(missing) == 1 else "regions"} for {", ".join(missing)}, so it '
            f"was written against an older frame. Refusing to refresh: appending the missing "
            f"{'region' if len(missing) == 1 else 'regions'} would land those sections after "
            f"the appendices, below the headings they replace, and the document would pass "
            f"--check while reading out of order. Move summary.md aside, run this script again "
            f"to write a fresh frame, and move your argument into the new sections"
        )
    out = _with_notice(out, state)
    for name in REGIONS:
        want, got = _extract(fresh, name), _extract(out, name)
        out = out.replace(_open(name) + got + _close(name),
                          _open(name) + want + _close(name))
    return out


def check_budget(document, tree):
    """Error when the agent's prose exceeds what the tree pays for.

    Deliberately an error, not a warning. The skill has said "two pages" since it was written and
    the shipped summary was roughly twelve; a limit nobody must act on is how that happened.

    Counts only text outside the generated regions, so a large tree cannot consume the argument's
    allowance — the tree is not what makes a summary unreadable. The limit, however, does depend
    on the tree: a ten-solution run has more risks to write than a three-solution one, and the
    flat 1,500 that could not tell them apart is what compressed the risks to 23 words each.

    The message states the arithmetic, not just the number. A limit a reader cannot reconstruct
    is one they argue with instead of acting on.
    """
    limit = budget_words(tree)
    count = word_count(document)
    if count <= limit:
        return [], []
    pursued, alternatives, _ = _solutions_by_depth(tree)
    return [Problem(
        "SUMMARY_TOO_LONG",
        f"summary.md has {count} words of argument against a budget of {limit} "
        f"(generated sections excluded). The budget comes from the tree: {BUDGET_BASE} for "
        f"section 4, {BUDGET_PER_ITEM} words for each of {item_count(tree)} items "
        f"({min(len(alternatives), ALTERNATIVES_SHOWN)} alternatives, {len(pursued)} pursued "
        f"solutions × {len(RISK_CATEGORIES)} risk categories, "
        f'{len(tree.get("assumptions") or [])} assumptions to test), and {BUDGET_TECHNICAL} '
        f"for part 2. Cut what the tree does not pay for",
    )], []


def drift(tree, document, ledger=None, state=None):
    """Return a Problem when a generated region no longer matches the tree, else None.

    `state` is threaded through for the same reason `ledger` is: the failed-sources region is
    built from it, so a drift check that rebuilt the frame without it would report drift
    against a correctly-rendered document on every run that recorded a failure.
    """
    expected = render_frame(tree, ledger, state, document=document)
    if _with_notice(document, state) != document:
        return Problem(
            "SUMMARY_DRIFT",
            f"summary.md's {QUICK_REGION!r} region does not match this run's mode in state.json. "
            f"A quick run opens with the generated notice, directly under the title, and a full "
            f"run has none. Re-render it",
        )
    for name in REGIONS:
        want = _extract(expected, name)
        got = _extract(document, name)
        if got is None:
            return Problem(
                "SUMMARY_DRIFT",
                f"summary.md is missing the generated region {name!r}. Regenerate it — a summary "
                f"whose generated sections were deleted states the tree's facts from memory",
            )
        if want.strip() != got.strip():
            return Problem(
                "SUMMARY_DRIFT",
                f"summary.md's generated region {name!r} is out of date with ost.json or the prose "
                f"below it. Re-render it — the prioritisation meeting reads summary.md and every "
                f"agent reads ost.json",
            )
    return None


def check(tree, document, ledger, state, run) -> list:
    """Every reason this summary is not done: drift, length, and a full run's missing second audit.

    One list for the two scripts that ask, so a page can never be built from a summary the
    summary's own gate would fail. Raises ValueError on an unclosed generated region.
    """
    drifted = drift(tree, document, ledger, state)
    errors, _ = check_budget(document, tree)
    audit_missing = mode.audit_problem(run, state)
    return (([drifted] if drifted else []) + errors
            + ([audit_missing] if audit_missing else []))


def _written(text) -> bool:
    """Whether there is anything to read once comments and rules are set aside."""
    return bool(re.sub(r"<!--.*?-->|^---$", "", text, flags=re.S | re.M).strip())


def unfinished(document, tree) -> list:
    """What the author still owes: every listed item no prose names, and every section left empty.

    `check` passes both, because a summary is checked while it is being written. Someone outside
    the run would read them as finished. A section the tree lists nothing for still needs its
    sentence, or the reader meets a bare heading.
    """
    text = str(document or "")
    start = text.find("## 4. Why this, and not the others")
    end = text.find(_open("alternatives"))
    section = text[start:end].split("\n", 1)[1:] if 0 <= start < end else []
    owed = [] if section and _written(section[0]) else ["section 4"]
    pursued, alternatives, _ = _solutions_by_depth(tree)
    for number, region, items in (
            (5, "alternatives", alternatives[:ALTERNATIVES_SHOWN]),
            (6, "risks", pursued),
            (7, "tasks", tree.get("assumptions") or [])):
        if not items and not _written(_prose_below(document, region)):
            owed.append(f"section {number}")
        answered = answered_ids(document, region)
        owed += [f'{i.get("id")} (section {number})' for i in items if i.get("id") not in answered]
    return owed
