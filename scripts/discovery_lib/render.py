"""Render `ost.md` from `ost.json`, and detect when the file on disk has stopped matching.

The rendering half was never the problem — a throwaway script did it correctly all run. The
detection half is the point. `ost.md` is what the PM reads at Gates 2 and 3; `ost.json` is what
every downstream agent reads. Nothing compared them, so a tree edited without a re-render would
have let a shortlist be approved against a view of the tree that no longer existed, and the
approval would have looked entirely normal.

Its trip-wire in the Phase D table was "the first time the two disagree", which nothing could
observe. That is the same shape as the three checks-that-cannot-fail this project has already
found, so the module is justified by the check rather than by the convenience.
"""
from __future__ import annotations
from .validate import LABEL_MAX, Problem, graph_prefix


def _text(value):
    """Flatten a value into something a mermaid node box can hold without breaking the block."""
    return str(value or "").replace('"', "'").replace("\n", " ")


def _label(node, field):
    """The diagram box: the node's `label` when it has one, else its long text, truncated.

    Still truncates rather than raising. `MISSING_SHORT_LABEL` is where an unlabelled node is
    reported; a renderer that refused to draw one would make the tree unviewable at exactly the
    moment somebody needs to look at it to see which nodes need labels.

    Truncates at LABEL_MAX even where `lines_for_graph` will add a marker in front. The marker
    is the validator's subtraction to make, against the same `graph_prefix`: a tree that passes
    the check draws a box within the limit, and one that does not is being shown precisely so
    somebody can see that it does not.
    """
    label = _text(node.get("label")).strip()
    if label:
        return label if len(label) <= LABEL_MAX else label[:LABEL_MAX] + "…"
    text = _text(node.get(field))
    return text if len(text) <= LABEL_MAX else text[:LABEL_MAX] + "…"


def lines_for_graph(tree):
    """The mermaid block. Public because `summary.py` embeds the same diagram.

    Deliberately shared rather than copied: two renderers drawing the same tree from two
    implementations would drift, and the second copy would be wrong in a way only a reader
    comparing the documents side by side would ever see.
    """
    out = ["```mermaid", "graph TD"]
    outcome = tree.get("outcome") or {}
    oid = outcome.get("id", "OUT-1")
    out.append(f'  {oid}["{_label(outcome, "statement")}"]')

    for o in tree.get("opportunities", []):
        out.append(f'  {o["id"]}["{graph_prefix(o)}{_label(o, "need")}"]')
    for s in tree.get("solutions", []):
        out.append(f'  {s["id"]}["{_label(s, "summary")}"]')

    for o in tree.get("opportunities", []):
        out.append(f'  {o.get("parent", oid)} --> {o["id"]}')
    for s in tree.get("solutions", []):
        out.append(f'  {s.get("opportunity")} --> {s["id"]}')
    out.append("```")
    return out


def render_tree(tree):
    outcome = tree.get("outcome") or {}
    lines = [
        f'# Opportunity Solution Tree — {tree.get("run", "")}',
        "",
        "_Generated from ost.json. Do not edit by hand._",
        "",
        f'## Outcome — {outcome.get("id", "OUT-1")}',
        "",
        f'**{outcome.get("statement", "")}**',
        "",
        f'- **Metric:** {outcome.get("metric", "")}',
        f'- **Baseline:** {outcome.get("baseline", "unknown")}',
        f'- **Target:** {outcome.get("target") or "not set"}',
        "",
        "## Tree",
        "",
    ]
    lines += lines_for_graph(tree)
    lines += ["", "## Opportunities", ""]

    solutions = tree.get("solutions", [])
    assumptions = tree.get("assumptions", [])

    for o in tree.get("opportunities", []):
        flag = " ⚠ UNSUPPORTED" if o.get("unsupported") else ""
        evidence = o.get("evidence") or []
        # Stated even before a shortlist exists. "not yet decided" and an absent line look
        # identical to a reader, and only one of them is a defect.
        disp = o.get("disposition") or "not yet decided"
        note = o.get("disposition_note")
        lines += [
            f'### {o["id"]} — {o.get("need", "")}{flag}',
            "",
            f'- **Framing:** {o.get("framing", "")}',
            f'- **Parent:** {o.get("parent", "")}',
            f'- **Confidence:** {o.get("confidence", "")}',
            f'- **Disposition:** {disp}' + (f' — {note}' if note else ""),
            f'- **Evidence ({len(evidence)}):** {", ".join(evidence) if evidence else "none"}',
            "",
        ]
        for s in [x for x in solutions if x.get("opportunity") == o["id"]]:
            sol_ev = s.get("evidence") or []
            lines += [
                f'#### {s["id"]} — {s.get("summary", "")}',
                "",
                f'- **Depth:** {s.get("depth", "")} · **Feasibility:** {s.get("feasibility", "")}'
                f' · **Effort:** {s.get("effort", "")}',
                f'- **Evidence:** {", ".join(sol_ev) if sol_ev else "none"}',
                # Required by solution-sketch.schema.json and read by nothing until now, so
                # every solution's feasibility reasoning was invisible in the file the PM reads.
                f'- **Rationale:** {s.get("rationale") or "none recorded"}',
                "",
            ]
            for a in [x for x in assumptions if x.get("parent") == s["id"]]:
                mark = " **RISKIEST**" if a.get("riskiest") else ""
                lines += [
                    f'- `{a["id"]}` ({a.get("type", "")}){mark}: {a.get("statement", "")}',
                    f'  - Test: {a.get("test", "")}',
                    "",
                ]
    return "\n".join(lines).rstrip("\n") + "\n"


def drift(tree, rendered_on_disk):
    """Return a Problem when the file no longer matches the tree, else None.

    Compares line by line and names the first difference. "They differ" is not actionable
    against a 372-line document; the line number is the whole value of the check.
    """
    expected = render_tree(tree).rstrip("\n").split("\n")
    actual = str(rendered_on_disk or "").rstrip("\n").split("\n")

    for n, (want, got) in enumerate(zip(expected, actual), start=1):
        if want != got:
            return Problem(
                "OST_MD_DRIFT",
                f"ost.md disagrees with ost.json from line {n}: "
                f"expected {want[:70]!r}, found {got[:70]!r}. Regenerate it — the gate presents "
                f"ost.md, and every agent reads ost.json",
            )
    if len(expected) != len(actual):
        n = min(len(expected), len(actual)) + 1
        longer = "ost.json" if len(expected) > len(actual) else "ost.md"
        return Problem(
            "OST_MD_DRIFT",
            f"ost.md disagrees with ost.json from line {n}: {longer} has more content. "
            f"Regenerate it — the gate presents ost.md, and every agent reads ost.json",
        )
    return None
