"""Render `critique.md` from the object `discovery-critique` returns.

The skill has always returned a structured object; `critique.md` was free prose nothing asked
for, with no audience and no format. The PM read it and asked what the skill was for — which is a
fair question to ask of an artifact whose shape nobody chose.

Rendering it gives the critique the same treatment that makes `ost.md` consistent, and keeps the
audit trail of objections the critic killed itself. That list is not noise: it is evidence the
critic attacked its own doubts rather than listing every one it could imagine.

Runs on whatever the subagent returned rather than on a validated object, so every field is
rendered in three states — stated, stated as false, and absent. Collapsing the third into either
of the first two puts words in the critic's mouth.
"""
from __future__ import annotations

KILLED_HEADING = "## Objections the critic killed itself"
UNVERIFIABLE_HEADING = "## Unverifiable evidence"

# The block `render_critique.py` refuses to render without, named here so the CLI, the renderer
# and `schema/critique.schema.json` cannot drift apart. The schema sets additionalProperties:
# false, so requiring a block it does not declare would build a gate no conforming critique
# could pass; SchemaParityTests pins the three together.
REQUIRED_BLOCK = "unverifiable"


def _yes_no(value):
    if value is True:
        return "yes"
    if value is False:
        return "no"
    return "not reported"


def _verdict_line(verdict):
    holds = verdict.get("recommendation_holds")
    reason = str(verdict.get("reason") or "").strip()
    if holds is True:
        head = "**The recommendation holds.**"
    elif holds is False:
        head = "**The recommendation DOES NOT HOLD.**"
    else:
        head = "**No verdict stated.** The critique returned without one."
    return f"{head} {reason}".rstrip()


def _objection_lines(o, n):
    wrong = str(o.get("what_would_make_it_wrong") or "").strip() or "not stated"
    return [
        f'### {n}. {o.get("target", "recommendation")} — {o.get("objection", "")}',
        "",
        f"**What would make it wrong:** {wrong}",
        "",
    ]


def _unverifiable_lines(block):
    """Rendered in three states like everything else here, because absent and zero are
    different facts and only one of them means the critic looked.

    Full sentences rather than a yes/no field: this is the one assessment standing in for the
    retention rule, the unlisted-file check and role validation, all three of which decisions 2,
    11 and 15 removed from this class of record. A reader skimming the document should not be
    able to take "no" for a formatting artifact.
    """
    survives = block.get("survives_if_wrong")
    if survives is False:
        head = "**The recommendation DOES NOT SURVIVE if these records are wrong.**"
    elif survives is True:
        head = "**The recommendation survives if these records are wrong.**"
    else:
        head = "**Whether the recommendation survives is not reported.**"
    return [
        UNVERIFIABLE_HEADING,
        "",
        f'- **Share of load-bearing evidence:** {block.get("share") or "not reported"}',
        f"- {head}",
        f'- **Assessment:** {block.get("assessment") or "not reported"}',
        "",
    ]


def render(document):
    doc = document or {}
    objections = doc.get("objections") or []
    surviving = [o for o in objections if o.get("survives_scrutiny")]
    killed = [o for o in objections if not o.get("survives_scrutiny")]
    bias = doc.get("sampling_bias") or {}

    lines = [
        "# Red-team critique",
        "",
        "_Generated from critique.json. Do not edit by hand._",
        "",
        "## Verdict",
        "",
        _verdict_line(doc.get("verdict") or {}),
        "",
        "## Surviving objections",
        "",
    ]
    if not surviving:
        lines += ["_No objections survived the critic's own attack._", ""]
    for n, o in enumerate(surviving, start=1):
        lines += _objection_lines(o, n)

    lines += [KILLED_HEADING, ""]
    if not killed:
        lines += ["_None._", ""]
    for n, o in enumerate(killed, start=1):
        lines += _objection_lines(o, n)

    lines += _unverifiable_lines(doc.get(REQUIRED_BLOCK) or {})

    lines += [
        "## Sampling assessment",
        "",
        f'- **Concentration:** {bias.get("concentration") or "not reported"}',
        f'- **Survives dropping the top accounts:** '
        f'{_yes_no(bias.get("survives_dropping_top_accounts"))}',
        f'- **Assessment:** {bias.get("assessment") or "not reported"}',
    ]
    return "\n".join(lines).rstrip("\n") + "\n"
