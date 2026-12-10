"""Citations in the hand-written synthesis prose, checked against the ledger.

`ost.md`, `critique.md` and `summary.md`'s generated regions are rendered from data and all
support `--check`, on the principle this project states everywhere else: a generated section is
capable of being wrong, while a hand-typed one is not. The hand-typed documents are the
exception. They are written by the synthesis agents, they are the longest documents in a run,
and they are what a reader reaches for when they want the working behind the summary — and
until this module nothing had ever checked the `(EV-nnn)` citations inside them.

"Generated, therefore checked" was applied to `summary.md` as a whole and to `solutions.md` by
mistake, and the two documents carrying the most argument were the two nothing looked at: 93
unchecked citations in `solutions.md` and 21 in the summary's argument in run A, 125 and
108 in run B, 347 in total across the two runs in this project's history.

The method, stated because a review re-derived this number and got 358. Count `CITATION_PATTERN`
over each file's text, the summary through `summary.agent_text` so only the hand-typed argument
is counted; total occurrences, not distinct ids. The leading `\b` is load-bearing and the reason
for the discrepancy: run B writes "SEV-1" for a severity-one incident 5 times in
`solutions.md` and 6 in `summary.md`, and a pattern without it reads every one of those as a
citation of EV-1. 5 + 6 is exactly 358 - 347. Run A contains no "SEV-", which is why its
two figures agree under either pattern.

`ost.json`'s own prose was the half of that argument this module first got wrong. A drift check
verifies that `ost.md` matches `ost.json`; it says nothing about the citations inside the text
being rendered, so "generated, therefore checked" holds for the rendering and not for the
content. `rationale`, `note` and `disposition_note` are hand-written by the master and cite
evidence in the same form. In run A a solution's rationale opened "Verified in Jira
PROJ-103: root cause given as …" for eight days after the record behind it had been amended to
say the opposite — under a feasibility rating, which is a prioritisation output rather than a
paragraph. `tree_prose` reaches them.

WHAT THIS CANNOT DO, stated first because a check that overstates its reach is worse than no
check at all. It cannot tell whether a cited record SUPPORTS the sentence it is attached to. On
2026-09-03 a passage in `market-research.md` cited EV-349 for a claim carried by EV-375: both
ids resolved, both records were accurate, and the citation simply pointed at the wrong one. No
mechanical check reaches that. This pass narrows what a human has to read. It does not replace
the reading.

CITES_AMENDED_RECORD IS DORMANT UNTIL SOMETHING WRITES `amended`. Nothing in this repo sets that
field and no agent instruction asks for it; the only records carrying it were amended by hand
during the audit that motivated this module. The check is correct and the field is the right one
to read, but on a new run this warning cannot fire, and a warning that cannot fire is the defect
this project keeps finding in its own instruments. Recorded here rather than left for a reader to
discover: giving `amended` a producer means a schema change and an agent-instruction change, and
is deliberately not part of this module.

THIS MODULE NOW HAS A SECOND RESPONSIBILITY, named here rather than left for a reader to notice:
it parses markdown STRUCTURE — fences, blank lines, list markers — which is not citation
resolution and is not what the rest of this file does. It arrived with `uncited_paragraphs`, and
it is no longer confined to it: `ids_in` reads fences too, because for a while this module read
one document two ways and the reading that errors was the wrong one. Structure parsing sits here
because it answers a question about citations with the same two pieces the rest of the module is
built on, `ids_in` and `CITATION_PATTERN`, and a module of four helpers would buy a reader nothing
for the indirection it costs. The next thing of this shape does not belong here: a second
structural pass is a markdown module, and this one should move into it.

Which is why this module has no success path and must never grow one. It speaks when it has
something specific to say and is silent otherwise. A line reading "citations checked" would tell
a reader the thing that actually goes wrong had been examined, when it had not — a check that
cannot fail in the way that matters, which is the defect this project keeps finding in its own
instruments.
"""
from __future__ import annotations
import re

from .validate import Problem, ledger_size

# The hand-written documents. `ost.md` and `critique.md` are generated and already drift-checked
# against the data they came from. `summary.md` is only half generated — its sentinel regions are
# rendered, the argument between them is typed — so validate_run passes that argument in
# separately rather than naming the file here. Adding solutions.md closed a gap that had held 93
# unchecked citations in run A and 125 in run B: the two documents carrying the most
# argument were the two nothing looked at.
SYNTHESIS_DOCUMENTS = ("feedback.md", "market-research.md", "solutions.md")

# Uppercase only, and bounded on both sides. Case-insensitive matching would also catch prose
# that is not a citation, and this pass raises an error on what it matches. The trailing `\b`
# after `[0-9]+` keeps EV-1234 from being read as EV-1.
# [0-9] rather than \d, which is Unicode-aware: EV-٣٤ matched, dangled, and raised an error.
CITATION_PATTERN = re.compile(r"\b(?:EV|INF)-[0-9]+\b")

# A fence opens on a LINE beginning with three or more backticks or three or more tildes, and
# closes on a later line beginning with the same character. Both halves of that sentence are
# load-bearing, and counting markers per block rather than reading lines got both wrong:
#
#   - `~~~` is the sibling syntax and was not recognised at all, so a tilde-fenced snippet holding
#     EV-9 read as a paragraph and its id as a real citation — the exact failure fence-skipping
#     exists to prevent, arriving through the other spelling.
#   - A sentence MENTIONING the marker inline has an odd count of it. Counting per block, that
#     sentence opened a fence nothing ever closed, and the rest of the document — every paragraph
#     of it — was silently read as code. A three-paragraph document reported 0 of 0, which is a
#     disclosure that can report almost nothing about a document full of prose and give no sign
#     that it has. Scanning lines makes it a non-event: it does not begin a line.
#
# Three or more markers on their own LINE, which is why an id written in an inline `EV-1` span is
# still the citation it reads as. This prose writes ids that way constantly.
FENCE = re.compile(r"(`{3,}|~{3,})")


def _without_fenced_code(text: str) -> str:
    """The document with every fenced line blanked, leaving the prose lines where they were.

    Blanked rather than deleted, so the fence keeps separating what it separated: two paragraphs
    with a snippet between them and no blank lines around it would otherwise close up into one
    block, and a citation in the first would report the second as cited.

    A fence closes only on its own character, so `~~~` inside a backtick block is content. An
    unterminated fence swallows the rest of the document and nothing before it: the prose above
    was kept on the way past, and a fence opened at the end of a file is the author's typo rather
    than a reason to lose what they wrote above it.

    TWO CALLERS FOR TWO REASONS, which is why `uncited_paragraphs` still calls it after `ids_in`
    began to. `ids_in` needs the ids inside a snippet gone. `uncited_paragraphs` needs the lines
    blanked BEFORE it splits on blank lines, so a snippet cannot fuse the paragraphs around it
    into one block. Neither call does the other's job.
    """
    kept = []
    marker = None
    for line in text.split("\n"):
        opened = FENCE.match(line.strip())
        if marker is None and not opened:
            kept.append(line)
            continue
        if marker is None:
            marker = opened.group(1)[0]
        elif opened and opened.group(1)[0] == marker:
            marker = None
        kept.append("")
    return "\n".join(kept)


def ids_in(text) -> list:
    """Every id cited in one document's PROSE, de-duplicated, in order of first appearance.

    De-duplicated on purpose. EV-238 is cited five times in one run A document, and
    five identical warnings about it is how a reader learns to skip the warnings.

    Fenced code is not prose and is skipped, which is a correctness fix and not a refinement.
    `uncited_paragraphs` skipped fences from the day it shipped and this function did not, so one
    module read one document two ways — and the half that errors was the half reading them as
    citations. `check_citations` raises DANGLING_PROSE_CITATION on an id the ledger does not hold,
    so a document pasting sample output containing EV-9 failed a run at exit 1 on text nobody
    wrote as a citation, naming an id a reader could not find anywhere to fix. `solutions.md`
    joined the citation pass in the same change that added the paragraph counter, and solution
    documents are where API snippets live; neither run in this repo holds an id inside a fence
    today, which is the only reason this was latent rather than a failing gate.

    The direction of the remaining error is the safe one. An id genuinely meant as a citation but
    written inside a fence goes unchecked, which is a citation nobody reads as one either.
    """
    seen = {}
    for match in CITATION_PATTERN.finditer(_without_fenced_code(str(text or ""))):
        seen.setdefault(match.group(0), None)
    return list(seen)


# A block shorter than this is a fragment — a caption, a bullet, a stub line — and counting it as
# an uncited claim would bury the paragraphs that are one. Chosen rather than derived, and the
# number is stated in the disclosure so a reader can see what was counted rather than having to
# guess at it from the total.
PARAGRAPH_MIN_WORDS = 20

# Blocks are separated by a blank line, and a blank line in a hand-typed document is not reliably
# "\n\n". The synthesis prose is written by agents and edited by hand, and carries "\r\n" endings,
# empty lines holding a space or a tab, and runs of three or more newlines. Splitting on a literal
# "\n\n" reads a CRLF document as ONE block: one paragraph, counted as cited if any sentence
# anywhere in the file cites, which is the direction that flatters the run. Repeated separators
# leave empty strings behind, which the loop drops.
PARAGRAPH_BREAK = re.compile(r"\n[ \t]*\n")

# A line opening a markdown list item: "-", "*", "+", "1." or "1)".
LIST_ITEM = re.compile(r"[ \t]*(?:[-*+]|[0-9]+[.)])\s")

def _list_items(block: str) -> list:
    """One block split at its list markers, or the whole block if it holds none.

    A LIST ITEM IS ITS OWN PARAGRAPH HERE, which is a judgement and changes the number. A
    blank-line splitter sees a five-bullet risks section as a single block, so one bullet citing
    one record reports the whole section as cited — and the risks and tasks sections of the
    shipped summary are almost entirely bullets. Counting the block whole means the disclosure
    goes quieter as a document gets more list-heavy, which is precisely backwards.

    Per item, a bullet under PARAGRAPH_MIN_WORDS drops out as the fragment it is, and the long
    bullet that carries a real claim is counted on its own. Lines before the first marker stay
    together as the lead-in they usually are.
    """
    lines = block.split("\n")
    if not any(LIST_ITEM.match(line) for line in lines):
        return [block]
    items: list = []
    current: list = []
    for line in lines:
        if LIST_ITEM.match(line) and current:
            items.append("\n".join(current))
            current = []
        current.append(line)
    if current:
        items.append("\n".join(current))
    return items


def uncited_paragraphs(text) -> tuple:
    """(paragraphs citing nothing, paragraphs counted) for one document.

    The nearest a machine can honestly get to "the reasoning isn't clear". It does not decide
    which paragraphs needed a citation — that is a judgement about which claims are load-bearing,
    and a checker that guessed would fire on the wrong ones and teach the author to skip it. It
    reports where the argument runs on assertion and leaves the reading to a reader.

    Headings, table rows, block quotes, comments and fenced code are not prose and are skipped.
    So are blocks under PARAGRAPH_MIN_WORDS. Fenced code is skipped rather than read because a
    snippet holding the letters EV- and a number would otherwise count as a citation, and a
    paragraph is not supported by the sample output printed underneath it — see `FENCE` for the
    two ways a per-block reading of that got it wrong.

    What it reports on the two runs in this repo, so a reader can see it is not a formality:
    `solutions.md` is 78 of 132 in run A and 107 of 145 in run B, against 31 of 121
    and 18 of 50 for the two `feedback.md`. The document carrying the most argument is the one
    running on the most assertion, in both, and nothing said so.
    """
    counted = uncited = 0
    normalised = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    for block in PARAGRAPH_BREAK.split(_without_fenced_code(normalised)):
        for item in _list_items(block):
            item = item.strip()
            if not item or item.startswith(("#", "|", ">", "<!--")):
                continue
            if len(item.split()) < PARAGRAPH_MIN_WORDS:
                continue
            counted += 1
            if not ids_in(item):
                uncited += 1
    return uncited, counted


# The tree's `evidence` arrays are the citations check_tree has always read, by name and by
# code. Walking them here too would report every dangling id twice under two codes, and a reader
# who sees one defect reported as two stops trusting the count.
TREE_CITATION_ARRAYS = ("evidence",)

# What `tree_prose` labels its findings with. Not a file it reads — validate_run passes the
# loaded tree — but the file a reader has to open to fix one.
TREE_NAME = "ost.json"


def tree_prose(tree) -> dict:
    """Every string in `ost.json` that carries a citation, labelled by node id and field.

    The tree's prose was the gap this module shipped with. `feedback.md` and `market-research.md`
    were checked from the start; `rationale`, `note` and `disposition_note` were not, and they
    hold citations in the same `(EV-nnn)` form. In run A a solution's rationale opened
    "Verified in Jira PROJ-103: root cause given as …" for eight days after the record behind it
    had been amended to say the opposite — under a feasibility rating, which is a prioritisation
    output rather than a paragraph.

    EVERY STRING, NOT A LIST OF KNOWN FIELDS. A hand-maintained list of prose fields stops
    covering the tree the moment somebody adds one, and this project's own run added
    `disposition_note`, `rewrite_reason` and `rationale_corrected` after the schema was written.
    A check that silently narrows as the data widens is the defect this module exists to answer.
    """
    found: dict = {}

    def walk(node, path: str) -> None:
        if isinstance(node, dict):
            # Labelled by id, because the id is what every other document in the run calls the
            # node. Falls back to the structural path so a node that has not been given one yet
            # is still reachable rather than silently unlabelled.
            here = str(node.get("id") or "").strip() or path
            for key, value in node.items():
                if key in TREE_CITATION_ARRAYS:
                    continue
                walk(value, f"{here}.{key}" if here else key)
        elif isinstance(node, list):
            for index, item in enumerate(node):
                walk(item, f"{path}[{index}]")
        elif isinstance(node, str) and CITATION_PATTERN.search(node):
            label = f"{TREE_NAME} {path}"
            # Two nodes sharing an id is already DUPLICATE_* elsewhere, but a dict keyed on the
            # id alone would drop one of the two here while that error was being raised — a
            # check going quiet on exactly the malformed input it should be loudest about.
            if label in found:
                label = f"{label} #{sum(1 for k in found if k.startswith(label)) + 1}"
            found[label] = node

    walk(tree, "")
    return found


def _numeric(record_id: str) -> tuple:
    """Sort key putting EV-9 before EV-10. A list read against the ledger follows the ledger."""
    prefix, _, number = str(record_id).partition("-")
    return (prefix, int(number) if number.isdigit() else 0, str(record_id))


def node_ids(tree) -> set:
    """Every record id a tree node formally rests on: the `evidence` arrays and nothing else.

    Distinct from the prose citations `tree_prose` collects. A node's evidence array is the
    support the tree claims; its rationale is the argument about that support, and the two
    turning out to name different records is the whole point of the report below.

    THE OUTCOME IS ONE OF THE NODES, which it was not until this was fixed. The three lists
    below were the whole of it, so a record the outcome cited and nothing else landed in
    `reach`'s `neither` bucket and the gate printed that it was "cited by neither" — a false
    statement rather than an omission, which is the worse of the two failures a disclosure can
    have. Neither run in this repo has ever given the outcome an `evidence` array, so nothing
    could show it.
    """
    found = set()
    for key in ("opportunities", "solutions", "assumptions"):
        for node in (tree or {}).get(key) or []:
            if isinstance(node, dict):
                found |= {str(i) for i in (node.get("evidence") or [])}
    outcome = (tree or {}).get("outcome")
    if isinstance(outcome, dict):
        found |= {str(i) for i in (outcome.get("evidence") or [])}
    return found


def reach(tree, documents: dict, ledger: dict) -> dict:
    """Where each record is cited: under a node, in prose, both, or nowhere.

    REPORTED WITHOUT A VERDICT, and the wording everywhere downstream must keep it that way,
    because not one of the three gaps is a defect. A record in prose that no node rests on may
    be context the argument needed. A record supporting a node that nothing explains may be one
    of forty corroborating a single point. A record cited by neither may be exactly what the run
    looked at and correctly set aside — the cost of having looked, which a discovery is supposed
    to pay. What none of them should be is invisible, and until this they were: the numbers are
    mirror images between the two runs in this repo, and nobody knew.

    The universe is the ledger's own record ids, so an `INF-` id cited by hand in prose does not
    count as coverage and a dangling id does not inflate it — `DANGLING_PROSE_CITATION` is what
    reports that, and a coverage count that quietly included one would be wrong in the direction
    that flatters the run.

    Every record lands in exactly one bucket and `both` is returned as a number, so a reader can
    add the four up against `distinct` and see that nothing was dropped.

    `records` and `distinct` are two different questions and differ only on a ledger that is
    already failing. `records` is `validate.ledger_size` — the size of the list, the number the
    other two disclosure lines print, and the reason this one shares their predicate rather than
    counting for itself. `distinct` is the number of ids the buckets partition, which a duplicated
    id makes smaller and a record with no id at all makes smaller still. Reporting the id count as
    "of N record(s)" is what put three consecutive gate lines at 2 of 11, of 10, and of 11 for one
    ledger.
    """
    records = {str(r.get("id")) for r in (ledger or {}).get("records") or []
               if isinstance(r, dict) and r.get("id")}
    by_node = node_ids(tree) & records
    in_prose = {cited for text in (documents or {}).values()
                for cited in ids_in(text)} & records
    order = lambda ids: sorted(ids, key=_numeric)  # noqa: E731
    return {
        "records": ledger_size(ledger),
        "distinct": len(records),
        "node": len(by_node),
        "prose": len(in_prose),
        "both": len(by_node & in_prose),
        "prose_only": order(in_prose - by_node),
        "node_only": order(by_node - in_prose),
        "neither": order(records - by_node - in_prose),
    }


def _known_ids(ledger) -> dict:
    """Every id the ledger holds, records and inference alike, mapped to its entry.

    Inference is included because the synthesis documents cite `INF-` ids by hand — as
    `validate.check_inference` says, quarantine means no tree node may cite it, not that
    nobody reads it. A quarantined id is still a citation and still has to resolve.
    """
    known = {}
    for key in ("records", "inference"):
        for entry in (ledger or {}).get(key) or []:
            entry_id = entry.get("id") if isinstance(entry, dict) else None
            if entry_id:
                known[str(entry_id)] = entry
    return known


def _amended_fields(entry) -> str:
    """Which fields the amendment changed, read off the `<field>_before_amendment` keys.

    Named rather than assumed. This warning said "whose excerpt was amended" on every record
    carrying the stamp, and `amended` is not excerpt-only: run A's EV-6 amended `kind`
    with its excerpt re-verified unchanged, and the warning sent a reader to re-read a
    quotation against a change that had not happened to it. A warning that misdescribes what
    moved wastes the reading it asks for.
    """
    fields = sorted(k[: -len("_before_amendment")] for k in entry
                    if k.endswith("_before_amendment") and str(entry.get(k) or "").strip())
    if not fields:
        # The stamp without a companion. check_ledger raises INCOMPLETE_AMENDMENT on it, so
        # this reads a ledger that already failed; say what is known rather than inventing a
        # field name.
        return "record was"
    return f"{', '.join(fields)} {'were' if len(fields) > 1 else 'was'}"


def _already_reread(rereads, label: str, cited: str, amended) -> bool:
    """Whether this citation is recorded as re-read against the record's CURRENT amendment.

    The stored value is the `amended` stamp the reader checked, never a boolean. A boolean
    would say "somebody looked once" and go on saying it after the record moved again, which
    is the same defect in a smaller box.

    Every wrong shape answers False. This function's output suppresses a warning, so a loose
    read of a malformed map is how the suppression becomes a mute button — the strict form is
    what `scripts/record_reread.py` writes, and a hand-edit that misses it fails towards the
    warning rather than away from it.
    """
    if not isinstance(rereads, dict):
        return False
    for_label = rereads.get(label)
    if not isinstance(for_label, dict):
        return False
    entry = for_label.get(cited)
    if not isinstance(entry, dict):
        return False
    seen = entry.get("amended")
    return isinstance(seen, str) and seen.strip() == str(amended).strip()


def check_citations(documents: dict, ledger: dict, rereads=None) -> tuple:
    """Check the citations in each synthesis document against the ledger.

    `documents` maps a filename to its text. Returns `(errors, warnings)`, the shape every
    `check_*` in `validate.py` returns.

    Read the module docstring before extending this. It checks that a citation RESOLVES and
    that the record behind it has not moved since the sentence was written. It does not check
    that the record supports the sentence, and it must never report that citations passed.
    """
    errors = []
    warnings = []
    suppressed = 0

    known = _known_ids(ledger)
    for name in sorted(documents):
        for cited in ids_in(documents[name]):
            entry = known.get(cited)
            if entry is None:
                errors.append(Problem(
                    "DANGLING_PROSE_CITATION",
                    f"{name}: cites {cited}, which is not in evidence.json. Either the id is "
                    f"wrong or the record was never merged, and a reader cannot tell which — "
                    f"a citation that resolves to nothing is a claim with no source",
                ))
                continue
            amended = entry.get("amended")
            if amended:
                if _already_reread(rereads, name, cited, amended):
                    suppressed += 1
                    continue
                warnings.append(Problem(
                    "CITES_AMENDED_RECORD",
                    f"{name}: cites {cited}, whose {_amended_fields(entry)} amended on "
                    f"{amended}. The sentence was written against the record as it stood before "
                    f"— re-read it against the record as it stands now. Not an error: the "
                    f"sentence is not thereby wrong, it is unverified",
                ))

    if suppressed:
        # Disclosed, and not the success line the module docstring forbids. A success line says
        # the thing that goes wrong was examined; this says the opposite — that N warnings this
        # module would have raised are withheld on the run's own say-so, and names the limit of
        # what that say-so is worth. A suppression nobody can see the size of is how a check
        # dies without anyone noticing it has.
        warnings.append(Problem(
            "CITATION_REREAD_SUPPRESSED",
            f"{suppressed} amendment warning(s) withheld: state.json records these citations as "
            f"re-read against the record's current amendment. That is the run's claim about "
            f"itself — it records that somebody looked, not that they were right, and it "
            f"expires the moment the record is amended again",
        ))
    return errors, warnings
