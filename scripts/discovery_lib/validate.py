"""Mechanical invariants over the tree and the evidence ledger.

Every rule here exists because an LLM under a long context will otherwise
violate it silently: citations get dropped, inference gets promoted to
evidence, and named individuals leak into the ledger.
"""
from __future__ import annotations
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime

STALE_EXPORT_DAYS = 30

SOURCES = {"jira", "confluence", "gdrive", "productboard", "gong", "hubspot", "web", "local", "mcp"}
ACCESS_MODES = {"mcp", "rest", "file"}
KINDS = {"verbatim", "summary", "metric", "artifact"}

# The eight fields `schema/evidence-record.schema.json` requires of every record. Held here
# rather than read from the schema — nothing in this repo reads a schema at runtime — and bound
# to it by RecordSchemaParityTests, which fails if either side moves alone.
#
# Five of these were caught only *incidentally*, by the enum and format rules below rejecting an
# absent value. `retrieved` and `source_ref` had no such rule, so a record missing both passed
# the whole of check_run with no error and no warning while a tree node cited it. Requiredness
# is a property of its own and is now checked as one: it does not survive being a side effect of
# rules that exist to check something else.
RECORD_REQUIRED = frozenset({
    "access_mode", "date", "excerpt", "kind", "retrieved", "source", "source_ref", "voice",
})

# Whose mouth the words came from — not whose opinion they describe. A product marketing
# lead at your own company relaying a prospect's win/loss feedback is `internal`, because that is who you are trusting
# to have relayed it faithfully. Filing it as `customer` would hide the exact thing the review's
# overall observation asked about: how much of a recommendation rests on the PM's own company restating itself.
#
# An enum, not free text, because the question is a count. `speaker_role` stays beside it and
# stays free text: it is what makes a wrong `voice` visible to a reader, since `voice: customer`
# next to "sales lead at your own company" is legible as a mistake in a way a lone enum never is.
VOICES = frozenset({"customer", "partner", "internal", "vendor", "published"})

# Kinds that are somebody speaking. `artifact` (a document as an object) and `metric` (a
# number) have no speaker, so requiring a role on them would be noise. The rule exists
# because 51 of 227 records in run B carried no role and validated clean — 12 of
# them direct quotations with no indication whose words they were.
SPEAKER_KINDS = {"verbatim", "summary"}

# Keys that would put a named individual in the ledger. Roles only.
FORBIDDEN_KEYS = {
    "speaker_name", "contact_name", "person", "person_name",
    "email", "full_name", "attendee", "attendees",
}

# A required field is a field somebody will fill with anything. These satisfy the letter of
# MISSING_PROVENANCE and leave the ledger exactly as unattributable as an empty one. Matched
# whole, never as substrings — "account manager" contains "na". The list is a speed bump and
# cannot be complete; a vacuous but well-formed role is the auditor's job, not the validator's.
NON_ROLES = {"unknown", "n/a", "na", "none", "null", "-", "tbd", "?", "unattributed",
             "unspecified", "not specified", "anonymous"}

# The same rule, enforced on values. FORBIDDEN_KEYS guards the shape the CSV adapter
# produced, where the person sat in a column of their own and could simply not be read.
# A live connector hands back whatever the API returns: Productboard's `customer` is
# "<email> @ <Company> (<domain>)", one string fusing an external client's address to the
# account name we deliberately keep. Copied into `account` it passes every key-based check.
# A bare domain — "Brand A (brand-a.example)" — is not an address and does not match.
EMAIL_PATTERN = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]*\w")

ID_PATTERN = re.compile(r"^(OUT|OPP|SOL|ASM)-\d+$")
INFERENCE_ID_PATTERN = re.compile(r"^INF-\d+$")

FRAMINGS = {"pain", "desire", "need"}
CONFIDENCES = {"low", "medium", "high"}
DEPTHS = {"sketch", "design"}
FEASIBILITIES = {"low", "medium", "high", "unknown"}
EFFORTS = {"S", "M", "L", "XL"}
ASSUMPTION_TYPES = {"desirability", "viability", "feasibility", "usability"}

# The width of a mermaid node box that stays readable at the size ost.md is read at. Held here
# rather than in render.py because two modules now depend on it — the renderer draws to it and
# the validator requires a label past it — and a second copy would let a tree validate against
# one number and render against another.
LABEL_MAX = 60

# The marker `lines_for_graph` draws inside the box of an opportunity carrying no evidence. It
# sits here for the same reason LABEL_MAX does: the renderer writes it and the validator has to
# subtract it, and a second copy would let the two disagree about how wide the box really is.
UNSUPPORTED_PREFIX = "[!] "

# What happened to an opportunity once the PM has chosen. `not_shortlisted` is the ordinary
# outcome and must still be stated: an opportunity nobody wrote a disposition for is
# indistinguishable from one nobody considered.
DISPOSITIONS = {"shortlisted", "runner_up", "owned_elsewhere", "declined", "not_shortlisted"}

# A run may declare it predates a quality rule. It may not waive these on a customer's behalf:
# the excerpts are permanent in the runs repo, which is safe only because that repo is
# forbidden a remote, and the run is not the party with standing to consent. Nor may it vouch for
# its own demo mark, which is what lets the demo pass a gate without a person.
NEVER_GRANDFATHERABLE = frozenset({"PII_FIELD", "PII_VALUE", "DEMO_MARK_INVALID"})


@dataclass(frozen=True)
class Problem:
    code: str
    message: str


def parse_date(value):
    try:
        return datetime.strptime(str(value), "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


def normalise(value) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip().lower()


def graph_prefix(node) -> str:
    """What `lines_for_graph` will put in this opportunity's box before its label.

    One predicate, called by the renderer that draws the marker and by the check that has to
    budget for it. Written as a function rather than as two matching `if`s because the two
    modules agreeing is the whole point, and the flag is read for truthiness, not identity —
    a tree with `unsupported: "yes"` gets the marker and must be charged for it.
    """
    return UNSUPPORTED_PREFIX if node.get("unsupported") else ""


def ledger_size(ledger) -> int:
    """How many records the ledger holds: the one number the disclosure lines report.

    One predicate, called by all three of them, for the reason `graph_prefix` is one: the gate
    prints `ATTRIBUTION SURFACE`, `EVIDENCE REACH` and `VOICE CONCENTRATION` one after another,
    each opening with a count of the same ledger, and two implementations of "how many records"
    are two numbers waiting to disagree. They did. `attribution_surface` and `voice_mix` counted
    this list while `citations.reach` counted a set of ids, so a ledger with one duplicated id
    was described as 11, 10 and 11 records in three consecutive sentences.

    THE RAW LIST, not the distinct ids. A disclosure describes the ledger it was handed: a record
    written down twice is two records in the file, and a record carrying no id at all is one the
    id set drops silently while every attribution rule still counts it. The ids remain the right
    universe for `reach`'s own buckets — a bucket is a thing you can look up — and it reports
    their number separately as `distinct`.

    Only reachable on a run that DUPLICATE_EVIDENCE_ID already fails, which is exactly why it
    survived twelve tasks: nothing clean could show it. `voice_mix`'s docstring names the
    defect — two disclosures contradicting each other about one number is worse than either
    being wrong alone — and guarded against it in one direction while the third line went the
    other way.
    """
    return len((ledger or {}).get("records") or [])


def check_inference(ledger: dict) -> tuple[list, list]:
    """Well-formedness of the quarantine itself.

    Quarantine means no tree node may cite it. It does not mean nobody reads it: the synthesis
    docs cite INF- ids by hand, and a reader weighing an argument counts how many separate
    inferences point the same way. A claim duplicated across four ids reads as four independent
    judgements. Nothing checked this until 2026-08-11, which is exactly how a merge defect
    inflated the quarantine 21 -> 100 across four merges without one loud failure.
    """
    errors: list[Problem] = []
    warnings: list[Problem] = []

    seen_ids: set[str] = set()
    first_seen: dict[tuple, str] = {}

    for item in ledger.get("inference", []):
        iid = item.get("id", "<no id>")

        if not INFERENCE_ID_PATTERN.match(str(iid)):
            errors.append(Problem(
                "BAD_INFERENCE_ID",
                f"{iid}: inference ids must look like INF-7; an EV- id here would read as evidence",
            ))
        if iid in seen_ids:
            errors.append(Problem("DUPLICATE_INFERENCE_ID", f"{iid}: id used more than once"))
        seen_ids.add(iid)

        claim, basis = normalise(item.get("claim")), normalise(item.get("basis"))
        if not claim or not basis:
            errors.append(Problem(
                "INFERENCE_WITHOUT_BASIS",
                f"{iid}: needs both a claim and the basis for it; unattributed judgement is "
                f"indistinguishable from evidence once it is quoted",
            ))
            continue

        # Basis is part of the key on purpose: one conclusion reached two independent ways is
        # two claims, and that pair is worth more than either alone.
        key = (claim, basis)
        if key in first_seen:
            errors.append(Problem(
                "DUPLICATE_INFERENCE",
                f"{iid}: repeats {first_seen[key]} verbatim (same claim, same basis); "
                f"keep the lower id and drop this one — never renumber",
            ))
        else:
            first_seen[key] = iid

    return errors, warnings


def attribution_surface(ledger) -> tuple[int, int, int]:
    """`(unattributed, exempt, total)` — the size of the surface no attribution rule covers.

    A record's kind decides whether this module asks it to name a `speaker_role`, and the
    record's author picks the kind, so `artifact` and `metric` are an escape hatch from
    attribution. EV-238 went through it: an interested party's positioning document filed
    kind=artifact with speaker_role=null, validating clean and reaching the tree unweighable.
    It was caught by somebody reading the merge, and nothing mechanical could have caught it.

    THIS COUNTS AND DOES NOT GATE, because two gating rules were tried on the real ledgers and
    both were wrong. Requiring a role on every kind forces collectors to invent one, and
    invented roles are what NON_ROLES already exists to catch — the PM declined that rule and
    the decline stands. Flagging exempt records whose excerpt reads as collector prose does not
    discriminate: EV-346, EV-348 and EV-349 are kind=metric, carry no quotation marks, run to
    several hundred words and are entirely legitimate, and a warning that fires on them is one
    nobody reads.

    `exempt` is reported alongside `unattributed` because the gap between them is the finding.
    In run B 61 records sit in exempt kinds and 10 of them name a role anyway: the hatch
    is a choice collectors make, not a property of the material they collected.

    Uses the same `normalise` and `NON_ROLES` as MISSING_PROVENANCE, so the count and the rule
    cannot come to disagree about what a role is. A record with an unrecognised kind counts as
    exempt — UNKNOWN_KIND reports that separately, and whatever else is wrong with it, nothing
    asked it to name a speaker.
    """
    records = (ledger or {}).get("records") or []
    exempt = [r for r in records
              if isinstance(r, dict) and r.get("kind") not in SPEAKER_KINDS]
    unattributed = [r for r in exempt
                    if not normalise(r.get("speaker_role"))
                    or normalise(r.get("speaker_role")) in NON_ROLES]
    return len(unattributed), len(exempt), ledger_size(ledger)


def voice_mix(tree, ledger) -> dict:
    """Whose voice the ledger carries, overall and per node, with the most concentrated named.

    A measurement, not a rule. The review's overall observation was that too much weight sat on
    internal Jira and Confluence artefacts; nothing in the flow could answer that, because
    `source` records an access mode and the inbox holds customer transcripts and internal
    analyses under the same one.

    `most_concentrated` is a maximum, not a threshold — it names the node with the largest
    single-voice share and states the share. No count here is a defect and the caller must not
    render it as one.

    `voice` is required on every record (MISSING_REQUIRED_FIELD fails a record without one), so
    "unset" looks like dead code — but this function is called on every run, including one
    `check_run` has already failed, because the caller prints its disclosures unconditionally
    (see validate_run.py, which computes this beside `reach` before it knows whether `errors` is
    empty). A record missing `voice` still sits in the ledger and still reaches here on that
    invalid run; "unset" is what keeps it counted rather than silently dropped from `overall`.
    """
    # Counted from the raw list, not a dict keyed by id: a dict collapses a duplicated id to its
    # last occurrence, which would make `overall` disagree with `attribution_surface` about the
    # size of the same ledger — two disclosures contradicting each other about one number is
    # worse than either being wrong alone. DUPLICATE_EVIDENCE_ID already fails a run that does
    # this; this function still has to describe the ledger it was actually handed. `records` is
    # `ledger_size` for the same reason, which is where that argument now lives — it had to,
    # because `citations.reach` was the third line printed and counted the other way.
    raw_records = ledger.get("records") or []
    overall: dict = {}
    for rec in raw_records:
        v = str(rec.get("voice") or "").strip() if isinstance(rec, dict) else ""
        overall[v or "unset"] = overall.get(v or "unset", 0) + 1

    # A lookup for node resolution only, keyed by id and built separately from the count above.
    # Last-wins on a duplicated id is fine here — DUPLICATE_EVIDENCE_ID already fails the run
    # over it, and a node citing that id resolves to *a* record either way — this dict just is
    # not also the thing that answers "how many records are there".
    by_id = {r.get("id"): r for r in raw_records if isinstance(r, dict) and r.get("id")}

    by_node: dict = {}
    most_concentrated = None
    # Assumptions are excluded on purpose: they are never given an `evidence` array (see
    # check_tree), so including them here would only ever add empty counts. citations.node_ids
    # includes them because a future assumption schema might carry evidence; this function does
    # not need to hedge for that until it happens.
    nodes = (tree.get("opportunities") or []) + (tree.get("solutions") or [])
    for node in nodes:
        # A repeated citation is one record, not two. `evidence: ["EV-1", "EV-1"]` names a single
        # piece of support written down twice; counting it twice would manufacture exactly the
        # kind of one-record "100%" the two-record floor below exists to keep out of the title.
        # dict.fromkeys rather than set() to keep first-seen order, so the tie-break two lines
        # down stays deterministic rather than depending on set iteration order.
        seen_refs = list(dict.fromkeys(node.get("evidence") or []))
        counts: dict = {}
        for ref in seen_refs:
            rec = by_id.get(ref)
            if rec is None:
                continue
            v = str(rec.get("voice") or "").strip() or "unset"
            counts[v] = counts.get(v, 0) + 1
        if not counts:
            continue
        # by_node keeps every node that cites anything, one-record nodes included: --json lists
        # all of them, and a node dropped here would look like it cited nothing at all. Two
        # nodes sharing an id do overwrite each other here — DUPLICATE_NODE_ID already fails
        # that run, and this disclosure does not attempt to disambiguate ids the validator has
        # already rejected.
        by_node[node.get("id")] = counts
        total = sum(counts.values())
        # A node naming exactly one record is, definitionally, 100% one voice — that is not a
        # measurement of concentration, it is the absence of a second data point to concentrate
        # against. Left in the running, a single-citation node would always outrank the real
        # finding this disclosure exists to surface (measured: SOL-6 at 6 of 8, 75%) on the
        # strength of a sample too small to mean anything. So a node needs at least two records
        # to compete for the title; its own counts still reach --json regardless.
        if total < 2:
            continue
        # Ties are common on small nodes and the fraction alone cannot break them. `kv[0]`
        # (the voice name) is the tie-break, picked for no reason but determinism — the two
        # voices are equally concentrated, so which one is named cannot be a judgement, only a
        # stable answer. Pinned by test so a change here is a decision, not a drift.
        voice, count = max(counts.items(), key=lambda kv: (kv[1], kv[0]))
        if most_concentrated is None or count / total > most_concentrated[2] / most_concentrated[3]:
            most_concentrated = (node.get("id"), voice, count, total)

    return {"records": ledger_size(ledger), "overall": overall,
            "by_node": by_node, "most_concentrated": most_concentrated}


# A node is named when its evidence rests on this many source systems or fewer. One, not two,
# and the setting is the whole loudness of this disclosure. Measured on run B's 42
# evidenced nodes: at one system it names 8, at two it names 16. The eight it would add are
# two-system nodes like OPP-13 — eleven distinct documents across Jira and Productboard, which
# is reasonable support flagged only for spanning two channels rather than three. A list naming
# more than a third of a run is one a reader skims, and the stricter setting loses none of the
# three shapes below.
SINGLE_SYSTEM_MAX = 1

# Or when one document supplies this share of the node's records. The shape the systems count
# cannot see: SOL-16 rests on 10 records across 3 systems and nothing about its spread looks
# thin, but 5 of the 10 are one Jira ticket.
DOMINANT_DOCUMENT_SHARE = 0.5

# Or when one SYSTEM supplies this share of them, which is a different question from the two
# above and the reason this constant exists at all. Those two ask how independent a node's
# sourcing is; this asks how balanced it is. Without it the review item that motivated this whole
# function went unreported by it: run A's SOL-6, the reviewer's own named example at 6 of
# 8 records from Jira, spans three systems and has no dominant document, so it passed both other
# tests cleanly.
#
# Three quarters rather than half, and the gap between them is not close. At half this names 10 of
# Run A's 21 evidenced nodes and 31 of run B's 42 — a list covering most of a run,
# which is a list nobody reads. At three quarters it names 2 and 13. Chosen, not derived, like the
# two above.
DOMINANT_SYSTEM_SHARE = 0.75

# ...on a node with at least this many records, shared by both share tests. The floor is what
# keeps a share measuring concentration rather than thinness: on two records one document is
# ALWAYS half, and on three it is half whenever any two share a document, so without a floor the
# document rule fires on every small node and says nothing. Four is chosen, not derived, and at
# exactly four it is admittedly marginal — two of four records from one ticket names run B's
# SOL-4, the weakest of the eight. Named on that margin deliberately rather than by accident: a
# reader who disagrees can see the arithmetic on the line and dismiss it in a second.
#
# It does almost nothing for the system test, which is worth saying rather than leaving a reader
# to wonder why it is shared: below four records a node at or above three quarters of one system
# is nearly always a node resting on ONE system, which SINGLE_SYSTEM_MAX has already named. The
# floor is shared because two floors would be two numbers to keep in agreement for no gain.
DOMINANCE_FLOOR = 4


def source_concentration(tree, ledger) -> dict:
    """How independent each node's evidence is, and which nodes rest on the least of it.

    A measurement, not a rule. The caller prints it and must never raise it: there is no number
    of independent sources a claim requires, because that is a judgement about the claim. One
    well-documented incident can be the whole of the honest support for an opportunity, and a
    rule would be wrong about it while teaching the collectors to pad nodes with corroborating
    junk to clear the threshold — which is worse than the thing it set out to fix.

    WHAT THE TREE COULD NOT ANSWER UNTIL NOW. Every node must cite at least one record
    (UNCITED_NODE) and `ost.md` prints how many it cites. Nothing asked whether those records
    are independent of each other, so "rests on 6 records" could not be told apart from one
    document quoted six times. Three shapes, all measured in run B and all identical in
    `ost.md`:

    - SOL-28 rests on six records. All six are excerpts of one Jira ticket, PROJ-102.
    - SOL-25 rests on six records from six different Productboard items — one channel, and it is
      one of only two `depth: design` solutions in that run, which is to say the recommendation.
      Its parent OPP-13 is 9 Productboard and 2 Jira, so the whole branch sits in one channel.
    - SOL-16 rests on 10 records across 3 systems and looks healthy on every number the tool
      prints. Five of the ten are one Jira ticket, PROJ-101.

    THE PLAN DECLINED TO BUILD THIS, on the stated premise that "no node in either run rests on
    fewer than three source systems. It could not fire." That is false and recorded here because
    a premise nobody re-derived is how the gap survived a twelve-task plan written to close gaps
    of exactly this kind. Distinct source systems per evidenced node, measured:

        Run A   1 system: 0    2 systems: 0    3+: 21   (of 21)
        Run B   1 system: 4    2 systems: 9    3+: 29   (of 42)

    THREE TESTS, EACH EARNING ITS PLACE, and a fourth candidate dropped.

    - **One source system** reaches SOL-28 and SOL-25.
    - **One document supplying half of four or more records** is the only thing that reaches
      SOL-16, SOL-9 and SOL-4, which span three systems each and look healthy on every other
      number the tool prints.
    - **One system supplying three quarters of them** asks a different question from the other
      two: not how independent the sourcing is, but how balanced. It was added after the first
      two shipped, because without it this function did not report the finding that motivated the
      review item it answers — run A's SOL-6 at 6 of 8 records from Jira spans three
      systems with no dominant document, so it passed both other tests cleanly, and the whole
      run printed 0 of 21.

    The candidate dropped is a count of distinct DOCUMENTS, the obvious companion to the system
    count. It earns nothing: on both runs it flags no node the system count does not already flag,
    because a node narrow enough to rest on one or two documents is a node resting on one system.
    It is still reported per node, because a reader needs it to tell SOL-28's six records in one
    document from SOL-25's six in six.

    WHAT THIS CANNOT DO. It counts how independently a node was sourced. It says nothing about
    whether that is enough, which is the question a reader still has to answer, and nothing about
    whether the records support the node — `check_citations` cannot do that either. A node named
    here is not thereby wrong, and the caller's wording must not suggest it is.

    THE OUTCOME NODE IS NOT COVERED, and not by oversight. It has no `evidence` array in either
    run and no rule asks it for one, so there is nothing here to concentrate — the goal statement
    every opportunity hangs off has never had to say what it rests on. That is a real gap and a
    different change: it alters what a valid run must contain, where this function alters nothing.
    Deliberately left, and named here rather than left for a reader to find.
    """
    raw_records = (ledger or {}).get("records") or []
    by_id = {r.get("id"): r for r in raw_records if isinstance(r, dict) and r.get("id")}

    # Assumptions are excluded for the reason voice_mix excludes them: they are never given an
    # `evidence` array, deliberately — an assumption is a claim proposed for testing, and
    # requiring it to rest on existing evidence would select for the assumptions already
    # answered, which are the ones least worth testing.
    nodes = ((tree or {}).get("opportunities") or []) + ((tree or {}).get("solutions") or [])

    by_node: dict = {}
    for node in nodes:
        if not isinstance(node, dict):
            continue
        # Deduplicated for the reason voice_mix deduplicates: `evidence: ["EV-1", "EV-1"]` is one
        # piece of support written down twice, and counting it twice manufactures a second record
        # out of nothing and inflates every share computed below.
        hits = [by_id[ref] for ref in dict.fromkeys(node.get("evidence") or []) if ref in by_id]
        # A node whose every citation dangles is not an evidenced node. DANGLING_EVIDENCE already
        # fails that run; putting it in the denominator here would make the flagged share of the
        # tree look smaller than it is.
        if not hits:
            continue
        # "unset" rather than dropped, for the reason voice_mix buckets a blank voice: `source`
        # is required, so a record without one already fails MISSING_REQUIRED_FIELD — but the
        # caller prints this line before it knows whether the run failed, and a dropped record
        # would describe the node as resting on less than it does.
        systems: dict = {}
        documents: dict = {}
        for r in hits:
            system = str(r.get("source") or "").strip() or "unset"
            systems[system] = systems.get(system, 0) + 1
            label = f'{system} {str(r.get("source_ref") or "").strip() or "unset"}'
            documents[label] = documents.get(label, 0) + 1
        # Ties broken by the label, for determinism only: two documents supplying the same number
        # of records are equally dominant, so which one is named cannot be a judgement. Resolved
        # in the same direction as `voice_mix`'s identical tie-break — last by label — because the
        # two lines print next to each other and both name a "top" thing, and two adjacent
        # disclosures breaking ties in opposite directions is the kind of quiet inconsistency this
        # project keeps finding in its own instruments. Pinned by test in both places.
        top_document, top_records = max(documents.items(), key=lambda kv: (kv[1], kv[0]))
        top_system, top_system_records = max(systems.items(), key=lambda kv: (kv[1], kv[0]))
        by_node[node.get("id")] = {
            "id": node.get("id"),
            "records": len(hits),
            "systems": len(systems),
            "documents": len(documents),
            "top_system": top_system,
            "top_system_records": top_system_records,
            "top_document": top_document,
            "top_records": top_records,
        }

    def named(entry) -> bool:
        if entry["systems"] <= SINGLE_SYSTEM_MAX:
            return True
        if entry["records"] < DOMINANCE_FLOOR:
            return False
        return (entry["top_records"] / entry["records"] >= DOMINANT_DOCUMENT_SHARE
                or entry["top_system_records"] / entry["records"] >= DOMINANT_SYSTEM_SHARE)

    # Fewest systems first, then most dominated by one system, then by one document, then id. The
    # order is what a reader reads down, so the node resting on the least independent support
    # comes first; the id is the tie-break, for determinism rather than judgement.
    flagged = sorted(
        (e for e in by_node.values() if named(e)),
        key=lambda e: (e["systems"],
                       -e["top_system_records"] / e["records"],
                       -e["top_records"] / e["records"],
                       str(e["id"])))

    return {"nodes": len(by_node), "flagged": flagged, "by_node": by_node}


def tag_counts(ledger) -> list:
    """Every tag in the ledger with how many records carry it, most-cited first.

    The weakest of the disclosures here, and deliberately so. The review asked for three
    comparison tables that turned out to be already collected and never rendered — 42 records
    tagged for one product and no table anywhere. A check that tried to decide which tags
    deserved a table would need to match names against prose and would fire on the wrong ones.
    A count cannot be wrong; it just has to be looked at.

    What it counts is the tag and not the topic, so every number here is a floor. The same
    product is named in 56 of that run's records and carries the tag on 42 of them, and no
    reading of this list can recover the other 14 — a record discussing something nobody tagged
    is invisible to a counter of tags.

    Three things a naive `for tag in rec["tags"]: counts[tag] += 1` would get wrong, all found in
    review and repeated here on purpose:

    - A tag repeated on one record ("adyen", "adyen") is one record carrying it, not two. The
      docstring says "how many records carry it", so counting is per distinct tag *per record*,
      not per occurrence — the same shape of fabricated count `voice_mix` was fixed for two
      commits ago, there from a repeated evidence citation rather than a repeated tag.
    - "Adyen" and "adyen" are the same product spelled two ways. Splitting one signal across two
      spellings is exactly the kind of undercount this disclosure exists to catch — the review's
      finding was one product at 42 records, not two products at 21 apiece. *Grouped* through
      `normalise` (collapse whitespace, strip, lowercase — the same helper `MISSING_PROVENANCE`
      uses for `speaker_role`), so "Adyen" and " adyen " fall into one bucket regardless of which
      spelling a given record used.
    - Grouping case-insensitively is not the same decision as *printing* case-insensitively. The
      bucket's label is the first original spelling this function encounters for it, in ledger
      order, whitespace-trimmed but otherwise untouched — a gate line reading "tco" where the
      ledger says "TCO" costs a reader more than the normalisation saves them. Only the sort key
      is normalised, so the label shown does not decide where in the ranking its own tag lands.

    `tags` is typed as an array of strings in `schema/evidence-record.schema.json`, but nothing
    in this repo validates a ledger against that schema at runtime (see RecordSchemaParityTests'
    docstring) — a hand-typed `"tags": "adyen"` is a bare string, not a one-element list, and
    Python iterates a string character by character. Counted naively that record would silently
    contribute five fabricated one-letter "tags" instead of one real one. Guarded by an
    `isinstance` check: a record whose `tags` is not a list contributes nothing, rather than
    guessing at what a malformed value was supposed to mean.
    """
    counts: dict = {}
    labels: dict = {}
    for rec in ledger.get("records") or []:
        if not isinstance(rec, dict):
            continue
        raw_tags = rec.get("tags")
        if not isinstance(raw_tags, list):
            continue
        seen_on_record: set = set()
        for tag in raw_tags:
            key = normalise(tag)
            if key and key not in seen_on_record:
                seen_on_record.add(key)
                counts[key] = counts.get(key, 0) + 1
                # First spelling wins and is never replaced — later occurrences only add to the
                # count, matching the grouping rule above.
                if key not in labels:
                    labels[key] = str(tag).strip()
    # Ordered by count, ties broken by the normalised key so the ranking cannot depend on which
    # spelling of a tag happened to appear first in the ledger — only the label shown does.
    ordered = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return [(labels[key], count) for key, count in ordered]


def check_ledger(ledger: dict, today: date) -> tuple[list, list]:
    errors: list[Problem] = []
    warnings: list[Problem] = []
    seen: set[str] = set()

    for rec in ledger.get("records", []):
        rid = rec.get("id", "<no id>")

        if rid in seen:
            errors.append(Problem("DUPLICATE_EVIDENCE_ID", f"{rid}: id used more than once"))
        seen.add(rid)

        # Ahead of the value rules, so the reader meets "this field is absent" before "this
        # field's value is invalid" — the second is a consequence of the first and reads as a
        # separate defect otherwise. Blank counts as absent for the same reason NON_ROLES
        # exists: a field somebody filled with nothing leaves the record exactly as unusable.
        for field in sorted(RECORD_REQUIRED):
            if not str(rec.get(field) or "").strip():
                errors.append(Problem(
                    "MISSING_REQUIRED_FIELD",
                    f"{rid}: {field} is required by the record contract and is missing or blank"))

        # An amendment is a claim about the past: this record used to say something else.
        # `amended` alone gives a reader no way to check that claim, so the stamp, the reason
        # and a record of the old value move together or not at all. Ten records were amended
        # by hand in run A before scripts/amend_record.py existed; this is what stops
        # the next hand-edit landing half-done. Keyed on `amended` alone, because the companions
        # without the stamp are a ledger somebody is midway through editing rather than a
        # violated invariant.
        #
        # ANY `<field>_before_amendment`, not `excerpt_before_amendment` specifically. Written
        # narrowly at first on the reasoning that `amended` means the excerpt was rewritten —
        # which is what CITES_AMENDED_RECORD warns a reader about — and that reasoning survives
        # for the warning but not for the invariant. The ledger's own convention is one such
        # field per field corrected, and run A already carries date_, kind_ and
        # speaker_role_ variants. The narrow rule raised an error on EV-6, a complete amendment
        # of `kind`. A guard that fires on correctly-recorded data teaches its reader to
        # discount it, which costs more than the case it was reaching for.
        if str(rec.get("amended") or "").strip():
            missing = []
            if not str(rec.get("amendment_reason") or "").strip():
                missing.append("amendment_reason")
            if not any(k.endswith("_before_amendment") and str(rec.get(k) or "").strip()
                       for k in rec):
                missing.append("any <field>_before_amendment")
            if missing:
                errors.append(Problem(
                    "INCOMPLETE_AMENDMENT",
                    f"{rid}: carries amended but not {', '.join(missing)}. An amendment says "
                    f"the record used to read differently — without the previous value and a "
                    f"reason, that is a claim nobody can check. Use scripts/amend_record.py",
                ))
            if parse_date(rec.get("amended")) is None:
                errors.append(Problem(
                    "MALFORMED_AMENDED_DATE",
                    f"{rid}: amended is {rec.get('amended')!r}, not YYYY-MM-DD",
                ))

        # A record cites an online original, a dropped file, or both. Never neither.
        # Load-bearing: the malformed-url condition must not consult `local`. Collapsing these
        # two branches into one combined condition is what reopens the hole, and
        # test_a_malformed_url_still_fails_even_with_a_local_ref is what catches that.
        url = str(rec.get("url") or "")
        local = str(rec.get("local_ref") or "").strip()
        if url and not url.startswith(("http://", "https://")):
            errors.append(Problem("MISSING_URL", f"{rid}: url must be http(s), got {url!r}"))
        elif not url and not local:
            errors.append(Problem(
                "MISSING_URL",
                f"{rid}: needs either a resolvable url or a local_ref, and has neither"))

        # A local_ref names the file a collector read, so it is only meaningful on a record read
        # from one. Unconstrained it is a one-token escape from MISSING_URL: an adapter that
        # cannot build a resolvable url — the Confluence adapter's refusal path — sets url null,
        # names any file, and validates clean. Coupled to access_mode and nothing more: a
        # manifest entry may name a known source whose own adapter still governs collection, so
        # source "gdrive" with access_mode "file" is a legitimate carrier of one.
        #
        # This raises the price of the escape; it does not abolish it. access_mode is
        # self-declared, so a determined collector can claim "file" and a plausible export_date
        # and get back to where it was. What actually closes it is check_local_refs, which reads
        # local_ref against the run's input manifest. Do not read this rule as the citation
        # requirement being enforced.
        if local and rec.get("access_mode") != "file":
            errors.append(Problem(
                "LOCAL_REF_WITHOUT_FILE_MODE",
                f"{rid}: local_ref {rec.get('local_ref')!r} on an access_mode "
                f"{rec.get('access_mode')!r} record; only a record read from a file has one"))

        if parse_date(rec.get("date")) is None:
            errors.append(Problem("BAD_DATE", f"{rid}: date must be YYYY-MM-DD, got {rec.get('date')!r}"))

        if not str(rec.get("excerpt") or "").strip():
            errors.append(Problem("EMPTY_EXCERPT", f"{rid}: excerpt is empty"))

        if rec.get("source") not in SOURCES:
            errors.append(Problem("UNKNOWN_SOURCE", f"{rid}: source {rec.get('source')!r} not in {sorted(SOURCES)}"))

        if rec.get("source") == "mcp":
            # An unguided connector has no adapter to fix its source_ref shape, so the server
            # name is what keeps two servers' ids from colliding and says where to look.
            if not re.match(r"^[^\s:]+:\S", str(rec.get("source_ref") or "")):
                errors.append(Problem(
                    "MCP_SOURCE_REF",
                    f"{rid}: source 'mcp' needs a source_ref starting with the server name, "
                    f"like 'notion:page/abc123', got {rec.get('source_ref')!r}"))
            if rec.get("access_mode") != "mcp":
                errors.append(Problem(
                    "MCP_SOURCE_ACCESS_MODE",
                    f"{rid}: source 'mcp' is read through a connector, so access_mode must be "
                    f"'mcp', got {rec.get('access_mode')!r}"))

        if rec.get("access_mode") not in ACCESS_MODES:
            errors.append(Problem("UNKNOWN_ACCESS_MODE", f"{rid}: access_mode {rec.get('access_mode')!r} invalid"))

        if rec.get("kind") not in KINDS:
            errors.append(Problem("UNKNOWN_KIND", f"{rid}: kind {rec.get('kind')!r} not in {sorted(KINDS)}"))

        # Guarded on voice being non-empty so an absent field reports MISSING_REQUIRED_FIELD
        # alone. Reporting both would present one defect as two, which the field-ordering
        # comment above already argues against.
        voice = str(rec.get("voice") or "").strip()
        if voice and voice not in VOICES:
            errors.append(Problem(
                "BAD_VOICE",
                f"{rid}: voice {rec.get('voice')!r} not in {sorted(VOICES)}"))

        role = normalise(rec.get("speaker_role"))
        if rec.get("kind") in SPEAKER_KINDS and (not role or role in NON_ROLES):
            errors.append(Problem(
                "MISSING_PROVENANCE",
                f"{rid}: kind {rec.get('kind')!r} needs speaker_role, got "
                f"{rec.get('speaker_role')!r} — a role like 'support engineer relaying client "
                f"report', never a person's name. If nobody was speaking, the record is an "
                f"artifact or a metric, not a quote",
            ))

        for key in FORBIDDEN_KEYS & set(rec):
            errors.append(Problem("PII_FIELD", f"{rid}: field {key!r} may name an individual; use speaker_role"))

        for key, value in sorted(rec.items()):
            if isinstance(value, str) and EMAIL_PATTERN.search(value):
                errors.append(Problem(
                    "PII_VALUE",
                    f"{rid}: field {key!r} contains an email address; these are external client "
                    f"contacts. Keep the account, drop the person",
                ))

        if rec.get("access_mode") == "file":
            exported = parse_date(rec.get("export_date"))
            if exported is None:
                errors.append(Problem("MISSING_EXPORT_DATE", f"{rid}: file-mode records need export_date"))
            elif (today - exported).days > STALE_EXPORT_DAYS:
                warnings.append(Problem(
                    "STALE_EXPORT",
                    f"{rid}: export is {(today - exported).days} days old ({rec['export_date']}); "
                    f"this is a snapshot, not current data",
                ))

    errors += check_reimported_amendments(ledger)
    ie, iw = check_inference(ledger)
    return errors + ie, warnings + iw


def check_reimported_amendments(ledger: dict) -> list:
    """A record whose dedup key equals another record's key as collected is that record's
    pre-amendment text, re-added by a merge that did not recognise the amendment. It carries the
    wording an audit corrected, it is citable, and nothing marks it stale. merge.py now skips
    these; this names the ones ledgers merged before the fix already hold."""
    from .merge import _dedup_key, collected_keys  # merge imports this module

    originals: dict = {}
    for rec in ledger.get("records", []):
        for key in collected_keys(rec):
            originals.setdefault(key, rec.get("id"))
    problems = []
    for rec in ledger.get("records", []):
        source_id = originals.get(_dedup_key(rec))
        if source_id and source_id != rec.get("id"):
            problems.append(Problem(
                "REIMPORTED_AMENDED_RECORD",
                f"{rec.get('id')}: repeats the text {source_id} had before it was amended — a "
                f"merge re-imported the original fragment record. Remove {rec.get('id')} if "
                f"nothing cites it; otherwise repoint those citations to {source_id} first"))
    return problems


def check_tree(tree: dict, ledger: dict) -> tuple[list, list]:
    errors: list[Problem] = []
    warnings: list[Problem] = []

    evidence_ids = {r.get("id") for r in ledger.get("records", [])}
    inference_ids = {i.get("id") for i in ledger.get("inference", [])}

    outcome = tree.get("outcome", {})
    node_ids = {outcome.get("id")}
    if not str(outcome.get("metric") or "").strip():
        errors.append(Problem(
            "OUTCOME_NOT_MEASURABLE",
            f"{outcome.get('id')}: outcome needs a metric; an outcome without one cannot root a tree",
        ))
    # The metric was the only thing ever asked of an outcome, so an outcome with no statement at
    # all validated clean — and `render_tree` printed the goal of the whole discovery as `****`
    # with an empty box in the diagram the PM approves a shortlist against. `check_label` below
    # cannot catch it: it fires on text too LONG for the box, and the empty string is short.
    #
    # Required, unlike evidence, and the difference is timing. A statement is what the PM says at
    # Gate 1 and is available the moment the tree exists; evidence is not, because at Gate 1 the
    # ledger is empty. Both runs in this repo already satisfy this.
    if not str(outcome.get("statement") or "").strip():
        errors.append(Problem(
            "OUTCOME_WITHOUT_STATEMENT",
            f"{outcome.get('id')}: outcome needs a statement; it is the sentence the PM approves "
            f"at Gate 1 and the root every opportunity hangs off, and an empty one renders as an "
            f"empty box in the diagram the gate presents",
        ))

    opportunities = tree.get("opportunities", [])
    solutions = tree.get("solutions", [])
    assumptions = tree.get("assumptions", [])

    # Pass 1: collect ids so parent refs may point forward or backward.
    for node in opportunities + solutions + assumptions:
        nid = node.get("id", "<no id>")
        if nid in node_ids:
            errors.append(Problem("DUPLICATE_NODE_ID", f"{nid}: id used more than once"))
        if not ID_PATTERN.match(str(nid)):
            errors.append(Problem(
                "BAD_ID_FORMAT",
                f"{nid}: ids must be flat and sequential like OPP-7, not hierarchical",
            ))
        node_ids.add(nid)

    def check_enum(nid, field, value, allowed):
        if value not in allowed:
            errors.append(Problem("BAD_ENUM", f"{nid}: {field}={value!r} not in {sorted(allowed)}"))

    def check_citations(node, nid, require=True):
        """Validate what a node cites, and — unless told otherwise — that it cites something.

        The two halves are separable because the outcome needs one and not the other. Nothing
        requires the outcome to rest on evidence, and nothing should: it is framed at Gate 1,
        before any research has run, when the ledger is empty. But until this took a parameter
        the outcome got NEITHER half, because it was simply not in the loop — so
        `evidence: ["EV-404"]` on the outcome passed clean while the identical array on any
        opportunity was DANGLING_EVIDENCE. It sat in the one blind spot between the two passes
        that read citations: this one never saw it, and `citations.tree_prose` skips `evidence`
        arrays by name on the grounds that this function owns them.
        """
        refs = node.get("evidence") or []
        for ref in refs:
            if ref in inference_ids:
                errors.append(Problem(
                    "INFERENCE_CITED",
                    f"{nid}: cites {ref}, which is quarantined analyst inference, not evidence",
                ))
            elif ref not in evidence_ids:
                errors.append(Problem("DANGLING_EVIDENCE", f"{nid}: cites {ref}, which is not in the ledger"))
        if not refs and require:
            if node.get("unsupported") is True:
                warnings.append(Problem("UNSUPPORTED_NODE", f"{nid}: no evidence, flagged unsupported"))
            else:
                errors.append(Problem(
                    "UNCITED_NODE",
                    f"{nid}: has no evidence and is not flagged unsupported: true",
                ))

    def check_parent(nid, parent):
        if parent not in node_ids:
            errors.append(Problem("DANGLING_PARENT", f"{nid}: parent {parent!r} does not exist"))

    def check_label(nid, node, field, prefix=""):
        """A node whose diagram box would be truncated must carry a label that is not.

        The label is not a convenience. `ost.md` is what the gate presents, and every node in
        both runs in this repo exceeds LABEL_MAX — so the diagram has never shown a complete
        label to the PM approving the shortlist.

        A node the renderer will mark shares the box with the marker, so its budget is smaller
        by exactly that much. Charging every node for a prefix most never get would be simpler
        and would quietly redefine LABEL_MAX as something narrower than the box it names; the
        limit each message quotes is therefore the one that applied to that node.
        """
        limit = LABEL_MAX - len(prefix)
        label = str(node.get("label") or "").strip()
        if label:
            if len(label) > limit:
                errors.append(Problem(
                    "LABEL_TOO_LONG",
                    f"{nid}: label is {len(label)} characters against a limit of {limit}; "
                    f"it would be truncated in ost.md exactly like the text it exists to replace"))
            return
        text = str(node.get(field) or "")
        if len(text) > limit:
            errors.append(Problem(
                "MISSING_SHORT_LABEL",
                f"{nid}: {field} is {len(text)} characters and the diagram truncates at "
                f"{limit}, so ost.md shows an ellipsis where the gate needs a title. Add a "
                f"`label` of {limit} characters or fewer — a shorter sentence, not this one "
                f"cut short"))

    # Assumptions are deliberately absent from this list: `lines_for_graph` draws the outcome,
    # the opportunities and the solutions, and renders assumptions as untruncated body text. A
    # label rule over text no diagram box holds would be a rule that cannot be right.
    check_label(outcome.get("id"), outcome, "statement")
    # `require=False`: an outcome need not cite anything, and must not be made to — it is framed
    # before the research that would supply the citations. What it may not do is cite an id the
    # ledger does not hold, or a quarantined inference, which is what this call now catches and
    # nothing did before.
    check_citations(outcome, outcome.get("id", "<no id>"), require=False)

    for opp in opportunities:
        nid = opp.get("id", "<no id>")
        check_enum(nid, "framing", opp.get("framing"), FRAMINGS)
        check_enum(nid, "confidence", opp.get("confidence"), CONFIDENCES)
        check_parent(nid, opp.get("parent"))
        check_citations(opp, nid)
        check_label(nid, opp, "need", graph_prefix(opp))

    for sol in solutions:
        nid = sol.get("id", "<no id>")
        check_enum(nid, "depth", sol.get("depth"), DEPTHS)
        check_enum(nid, "feasibility", sol.get("feasibility"), FEASIBILITIES)
        check_enum(nid, "effort", sol.get("effort"), EFFORTS)
        check_parent(nid, sol.get("opportunity"))
        check_citations(sol, nid)
        check_label(nid, sol, "summary")

    riskiest = 0
    for asm in assumptions:
        nid = asm.get("id", "<no id>")
        check_enum(nid, "type", asm.get("type"), ASSUMPTION_TYPES)
        check_parent(nid, asm.get("parent"))
        if not str(asm.get("test") or "").strip():
            warnings.append(Problem("ASSUMPTION_WITHOUT_TEST", f"{nid}: no test described"))
        if asm.get("riskiest") is True:
            riskiest += 1

    if riskiest > 1:
        warnings.append(Problem(
            "MULTIPLE_RISKIEST",
            f"{riskiest} assumptions flagged riskiest; exactly one should be",
        ))
    elif riskiest == 0 and assumptions:
        # "Exactly one" fails in two directions and only one was reported. A design pass that
        # lists ten assumptions and ranks none of them is the more likely failure of the two,
        # and the ranking is the point: it names what to test first.
        warnings.append(Problem(
            "NO_RISKIEST",
            f"{len(assumptions)} assumptions and none flagged riskiest; "
            "the ranking is what says which to test first",
        ))

    assumption_parents = {a.get("parent") for a in assumptions}
    for sol in solutions:
        if sol.get("depth") == "design" and sol.get("id") not in assumption_parents:
            warnings.append(Problem(
                "DESIGN_WITHOUT_ASSUMPTION",
                f"{sol.get('id')}: fully designed but names no assumption to test",
            ))

    return errors, warnings


def check_dispositions(tree: dict) -> tuple[list, list]:
    """Every opportunity must state its fate once solutioning has reached design depth.

    The disposition column in the run B summary was typed by hand, because ost.json had
    nowhere to hold it. Nothing could compare it against the tree, so it could not be wrong in a
    way anybody would notice. Generating it means it can be.

    Silent before design depth: at sketch depth no shortlist exists yet, and demanding a
    disposition then would only teach agents to write a placeholder.
    """
    errors: list[Problem] = []
    warnings: list[Problem] = []

    if not any(s.get("depth") == "design" for s in tree.get("solutions") or []):
        return errors, warnings

    seen: set[str] = set()
    for opp in tree.get("opportunities") or []:
        nid = opp.get("id", "<no id>")
        disp = normalise(opp.get("disposition"))
        if not disp:
            errors.append(Problem(
                "MISSING_DISPOSITION",
                f"{nid}: needs a disposition once solutioning has run at design depth — one of "
                f'{", ".join(sorted(DISPOSITIONS))}. "not_shortlisted" is a real answer; '
                f"no answer is not",
            ))
        elif disp not in DISPOSITIONS:
            errors.append(Problem(
                "UNKNOWN_DISPOSITION",
                f"{nid}: disposition {opp.get('disposition')!r} is not one of "
                f'{", ".join(sorted(DISPOSITIONS))}',
            ))
        else:
            seen.add(disp)

    if seen and "shortlisted" not in seen:
        errors.append(Problem(
            "NOTHING_SHORTLISTED",
            "no opportunity is shortlisted, but solutioning ran at design depth — design work "
            "was done against a shortlist the tree does not record",
        ))

    return errors, warnings


def check_gaps(gaps: dict | None, tree: dict) -> tuple[list, list]:
    """Every market-research gap must name the opportunity it became, or why it did not.

    In run B, market research named six places the product was behind and called one of
    them the single largest gap. It reached no opportunity and appeared nowhere in the rendered
    tree, surviving only as a phrase inside an unrelated solution's rationale. Nothing in the flow
    asked where it went.

    Per gap, not per run: declining a whole research section is one edit, and naming the gap you
    are choosing not to pursue is an act somebody has to justify. Same principle as
    `grandfathered_rules`.
    """
    errors: list[Problem] = []
    warnings: list[Problem] = []

    known = {str(o.get("id")).lower() for o in (tree or {}).get("opportunities") or []}
    for gap in (gaps or {}).get("gaps") or []:
        opp = normalise(gap.get("opportunity"))
        reason = normalise(gap.get("declined_reason"))
        if opp and opp not in known:
            errors.append(Problem(
                "UNKNOWN_GAP_OPPORTUNITY",
                f'{gap.get("id")}: names opportunity {gap.get("opportunity")!r}, which is not in '
                f"the tree",
            ))
        elif not opp and not reason:
            errors.append(Problem(
                "UNDISPOSED_GAP",
                f'{gap.get("id")}: {str(gap.get("statement"))[:80]!r} reached no opportunity and '
                f"records no reason. Name the OPP- id it became, or say why it was not pursued "
                f"— a gap that is neither is one nobody decided about",
            ))
    return errors, warnings


def check_local_refs(ledger: dict, declared: "set[str] | None",
                     manifest_unreadable: bool = False) -> tuple[list, list]:
    """Every `local_ref` in the ledger names a file the input manifest declared.

    `declared` is None when nothing could be derived from a manifest. That is not a reason to
    check nothing: a run with no manifest dropped no files, so a record citing one is citing a
    file that never existed. Only the message differs from the undeclared case.

    `manifest_unreadable` tells the two None cases apart. A manifest that exists but will not
    load leaves `declared` None exactly as an absent one does, and the absent one's sentence is
    a lie about it: it tells a PM who dropped the file, declared it and typo'd a comma that
    nothing ever declared it, sending them to re-drop files rather than to the syntax error one
    line down. Both runs still fail — the citations genuinely went unchecked either way.

    A flag rather than the reason itself, so a 200-record ledger does not repeat one parse
    error 200 times. The reason is the caller's MANIFEST_UNREADABLE warning, which names the
    file and what went wrong with it.

    A record with no `local_ref` is not this function's business, so the ordinary run — no
    manifest, no dropped files, no local citations — passes clean.

    Takes filenames rather than the manifest document because `manifest.py` imports from this
    module. The dependency stays one-way: `validate_run.py` derives the set and reports the
    manifest's own well-formedness by calling `manifest.check()` itself.
    """
    # NFC on both sides. macOS normalises filenames on the filesystem while a hand-edited JSON
    # carries whatever the editor produced, so `café.pdf` declared composed and cited
    # decomposed are two strings that look identical, name one real file that opens fine, and
    # failed this check. Not casefold(): `A.pdf` and `a.pdf` are two names a PM may have meant
    # to keep apart, and collapsing them is a trade-off this rule does not get to make.
    known = {unicodedata.normalize("NFC", d) for d in declared} if declared is not None else None

    errors: list[Problem] = []
    for rec in ledger.get("records", []):
        name = str(rec.get("local_ref") or "").strip()
        if not name:
            continue
        if known is None and manifest_unreadable:
            errors.append(Problem(
                "UNKNOWN_LOCAL_REF",
                f"{rec.get('id', '<no id>')}: cites {name!r}, but the run's input manifest "
                f"could not be read, so nothing checked that citation against it — see the "
                f"MANIFEST_UNREADABLE warning for what is wrong with the file"))
        elif known is None:
            errors.append(Problem(
                "UNKNOWN_LOCAL_REF",
                f"{rec.get('id', '<no id>')}: cites {name!r}, but the run has no input "
                f"manifest at all, so nothing ever declared that file existed"))
        elif unicodedata.normalize("NFC", name) not in known:
            errors.append(Problem(
                "UNKNOWN_LOCAL_REF",
                f"{rec.get('id', '<no id>')}: cites {name!r}, which the input manifest does "
                f"not declare; a citation naming an undeclared file cannot be checked by "
                f"anyone, including you"))
    return errors, []


def check_dispatch_record(ledger: dict, dispatched: dict | None) -> tuple[list, list]:
    """Every input file the ledger proves was read is recorded in `input_files_dispatched`.

    Two ledgers know which dropped files a run has collected. `evidence.json` knows by the
    `local_ref` on each record; `state.json.input_files_dispatched` is what the *next* round
    reads to decide which files still need collecting. When they disagree, the next round
    re-reads files it already has, at the full cost of a subagent per file.

    The skill has always instructed this, in bold. Nothing read the field, so nothing noticed
    when it was skipped: in run A round 1 all eight files were collected, 156 records
    carried a `local_ref`, and the record stayed `{}`. An instruction nothing can check is the
    same defect as a check that cannot fail, seen from the other end.

    **Only one direction is checkable, and it is the cheaper one.** A file cited by records but
    absent from the record is caught here. A file wrongly marked dispatched — a collector that
    died, recorded anyway — is never retried by any later round, and is indistinguishable from
    a collector that legitimately found nothing, since both produce zero records. That half
    cannot be closed from the ledger and stays with the skill's rule to write the record after
    the collector returns rather than before. Saying so here matters: a check whose coverage is
    read as wider than it is buys less safety than no check, because it stops anyone looking.

    `dispatched` is None when there is no `state.json`, or one that will not parse. Silent then
    — `validate_run.py` already reports that, and it is the cause of this symptom rather than a
    second finding. Repeating it once per file would bury the line that explains the wall.

    Reported per file rather than per record: the unit of the failure is the file nobody wrote
    down, not each of the 156 records proving it was read.
    """
    if dispatched is None:
        return [], []

    # NFC on both sides, for the reason check_local_refs normalises: macOS composes filenames
    # on the filesystem while a hand-edited state.json carries whatever the editor produced.
    known = {unicodedata.normalize("NFC", str(k)) for k in dispatched}

    errors: list[Problem] = []
    seen: set[str] = set()
    for rec in ledger.get("records", []):
        name = str(rec.get("local_ref") or "").strip()
        if not name or name in seen:
            continue
        if unicodedata.normalize("NFC", name) not in known:
            seen.add(name)
            errors.append(Problem(
                "DISPATCH_RECORD_MISSING",
                f"{name!r} produced evidence but is not in state.json.input_files_dispatched, "
                f"so a later round has no way to know it was already read and will collect it "
                f"again; record it as dispatched for the round whose collector returned it"))
        else:
            seen.add(name)
    return errors, []


def check_run(tree: dict, ledger: dict, today: date, gaps: dict | None = None,
              declared_files: "set[str] | None" = None,
              manifest_unreadable: bool = False,
              dispatched: dict | None = None) -> tuple[list, list]:
    le, lw = check_ledger(ledger, today=today)
    te, tw = check_tree(tree, ledger)
    de, dw = check_dispositions(tree)
    ge, gw = check_gaps(gaps, tree)
    fe, fw = check_local_refs(ledger, declared_files, manifest_unreadable)
    pe, pw = check_dispatch_record(ledger, dispatched)
    fe, fw = fe + pe, fw + pw
    # `fe` stays last: a manifest problem is the cause of every citation error it produces, and
    # the caller emits manifest problems ahead of this list, so the reader meets the one line
    # explaining the wall before the wall.
    return le + te + de + ge + fe, lw + tw + dw + gw + fw


def grandfather(errors: list, warnings: list, rules: list | None) -> tuple[list, list, dict, list]:
    """Downgrade errors whose code a run has declared it predates.

    Returns `(errors, warnings, suppressed, refused)`. `suppressed` maps code to how many
    problems it hid. The caller is expected to print that count: an exemption nobody can see
    is the same defect these rules exist to catch, and a run must not look clean on the
    strength of its own exemption list.

    `refused` is a sorted list of listed codes that are in NEVER_GRANDFATHERABLE and so were
    not exempted: a run may honestly predate a quality rule, but it cannot waive a customer's
    privacy on that customer's behalf, or declare itself the demo. Those errors stay errors. The refusal is reported for
    the same reason a suppression is — silently ignoring the request would be indistinguishable
    from an exemption that quietly did nothing, which is the defect this function exists to
    prevent.

    Deliberately per-code rather than per-run. Exempting a whole run is one edit; naming the
    specific rule you are opting out of is an act somebody has to justify.
    """
    listed = set(rules or ())
    refused = sorted(listed & NEVER_GRANDFATHERABLE)
    exemptable = listed - NEVER_GRANDFATHERABLE

    kept, moved = [], []
    for problem in errors:
        (moved if problem.code in exemptable else kept).append(problem)

    suppressed: dict = {}
    for problem in moved:
        suppressed[problem.code] = suppressed.get(problem.code, 0) + 1

    downgraded = [Problem(p.code, f"{p.message} [grandfathered]") for p in moved]
    return kept, warnings + downgraded, suppressed, refused
