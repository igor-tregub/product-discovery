"""Deterministic evidence sampling for the precision audit.

Two frames, because they catch different failures. `stratified` tests the *instrument*: a
collector misreading its source shows up as repeated failures inside one source, so every
source must appear. `decision` tests the *conclusion*: it draws from the records the
recommendation leans on, and deliberately reaches records that only declined nodes cite —
the class a past run found the hard way, where the two records most damaging to the
chosen plan hung off solutions nobody had reason to open.

Both are seeded and reproducible. That is the point rather than a convenience: an auditor
choosing its own five chooses the five it remembers, and a sample nobody can re-derive is a
result nobody can dispute.
"""
from __future__ import annotations
import random

# How a record was obtained, not which source it came from. These two axes agreed while
# every source was wholly live or wholly exported, so keying on the source name worked by
# coincidence. Productboard broke that on 2026-08-13: its connector reaches triaged notes
# and nothing else, so one source now splits both ways and only the record knows which
# side it is on. An unrecognised mode is human-only — assuming reachability is how a
# coverage hole goes silent.
AGENT_VERIFIABLE_MODES = frozenset({"mcp", "rest"})

HUMAN_ONLY_REASONS = {
    "productboard": (
        "collected from an export. The connector only returns feedback linked to a "
        "feature or component, so untriaged notes are unreachable live"
    ),
    "gong": "no connector and no export path",
    "hubspot": "no connector; SUP tickets cross-link HubSpot but must not be followed",
    "gdrive": "no connector; Confluence embeds Drive smartlinks that are read, not followed",
}
DEFAULT_HUMAN_ONLY_REASON = "not collected live; an agent cannot re-open the source unaided"

# A record with a dropped file behind it and no online original. Nobody can re-open it: not an
# agent, and not the PM either, because the file is not retained after the run. This is a third
# state, not a harder version of human-only — filing it under `human` would report "checkable by
# a person" about records checkable by no one, which is the confusion coverage() exists to stop.
NOBODY_REASON = "no online original, and the dropped file is not retained after the run"


def effective(records):
    """Records carrying evidential weight — duplicates are marked, not deleted."""
    return [r for r in records if not r.get("duplicate_of")]


def unverifiable(rec):
    """True when no one can re-open the source behind this record.

    Keyed on the record rather than on `source`. A `local` file exported from something online
    carries a url and is exactly as checkable as a Jira record; excluding it by source name
    would throw away real audit coverage and overstate how much of the ledger is unverifiable.

    Both sides are stripped, because both are read by a human in the end: a url of `"  "` is
    no more openable than a `local_ref` of `"  "`, and stripping only one of them would let
    whitespace on the other decide which bucket a record lands in.
    """
    return (bool(str(rec.get("local_ref") or "").strip())
            and not str(rec.get("url") or "").strip())


def unverifiable_count(records):
    """How many effective records nobody can re-open. A property of the run, not of a sample.

    Counted over the whole ledger on purpose. `stratified` excludes these from the draw, so a
    number taken from the sample would be zero at Gate 2 however much of the ledger rested on
    dropped files — a disclosure that reports nothing is worse than none, because it reads as
    a clean result.
    """
    return sum(1 for rec in effective(records) if unverifiable(rec))


def _by_id_order(records):
    def key(rec):
        try:
            return (0, int(str(rec["id"]).split("-")[1]))
        except (IndexError, ValueError):
            return (1, str(rec["id"]))
    return sorted(records, key=key)


def _allocate(counts, total):
    """One slot per source first, then the largest remaining pool takes each next slot.

    Guaranteeing every source a slot is what makes this a test of the instrument. A
    proportional-only split would drop the smallest source, and the smallest source is
    usually the newest adapter — the one most likely to be wrong.
    """
    names = sorted(counts)
    alloc = {n: min(1, counts[n]) for n in names}
    while sum(alloc.values()) < total:
        candidates = [n for n in names if alloc[n] < counts[n]]
        if not candidates:
            break
        # Ties break on name so the allocation is stable across runs.
        pick = max(candidates, key=lambda n: (counts[n] - alloc[n], n))
        alloc[pick] += 1
    return alloc


def stratified(records, total, seed):
    """Gate-2 frame: every source represented, remainder to the largest pools.

    Unverifiable records are out of the pool entirely, not merely unlikely to be drawn. The
    allocator guarantees every source a slot, so a source carrying only dropped files would
    spend one of five every run on a record whose audit verdict is `unreachable` by
    construction. They are counted instead, by `unverifiable_count`, over the whole ledger.
    """
    pool = [rec for rec in effective(records) if not unverifiable(rec)]
    if not pool:
        return []

    groups = {}
    for rec in pool:
        groups.setdefault(rec.get("source", "unknown"), []).append(rec)

    if len(groups) > total:
        raise ValueError(
            f"{len(groups)} sources but only {total} slots "
            f"({', '.join(sorted(groups))}); raise total rather than dropping a source silently"
        )

    alloc = _allocate({name: len(g) for name, g in groups.items()}, total)
    rng = random.Random(f"{seed}|stratified")
    picked = []
    for name in sorted(groups):
        picked.extend(rng.sample(_by_id_order(groups[name]), alloc[name]))
    return _by_id_order(picked)


def coverage(sampled):
    """Split a sample into what an agent can check, what only a human can, and what nobody can.

    Reported alongside every audit. An audit that quietly sampled only the reachable
    sources would pass by construction — the failure shape this project has hit three
    times already.

    `nobody` never fires on a `stratified` sample, whose pool now excludes those records. It
    fires on the decision and declined-only paths, which deliberately do not filter them, and
    it is what makes this function correct in isolation rather than correct only in the caller
    it happens to have today.

    `nobody_reason` is separate from `reasons` rather than an entry in it. `reasons` is keyed
    by source name and printed under a "hand these to the PM as a click-list" header; a cause
    that is not a source and must not be clicked does not belong in that key space.
    """
    agent, human, nobody, reasons = [], [], [], {}
    for rec in sampled:
        source = rec.get("source", "unknown")
        if unverifiable(rec):
            nobody.append(rec["id"])
        elif rec.get("access_mode") in AGENT_VERIFIABLE_MODES:
            agent.append(rec["id"])
        else:
            human.append(rec["id"])
            reasons[source] = HUMAN_ONLY_REASONS.get(source, DEFAULT_HUMAN_ONLY_REASON)
    return {"agent_verifiable": agent, "human_only": human, "nobody": nobody,
            "reasons": reasons, "nobody_reason": NOBODY_REASON if nobody else ""}


def _require_shortlist(shortlist):
    """A shortlist is a sequence of node ids. Anything else is an error, never a silent miss.

    `set(shortlist)` over a dict yields its KEYS. On 2026-09-02 a run wrote the shortlist as a
    rich object — decided_by, solutions, master_note — so no key matched a solution id: the
    summary-stage decision sample drew zero records and the CLI exited 0, while the
    declined-only scan swelled from 71 to 147 by counting the recommendation's own evidence as
    severed from it. A sampler that reports a clean audit over nothing is precisely the failure
    it exists to prevent, so the shape is checked rather than assumed.

    A bare string is rejected for the same reason: iterating it yields characters, which match
    no id and produce the same empty draw.
    """
    if not isinstance(shortlist, (list, tuple)):
        raise ValueError(
            f"shortlist must be a list of node ids, got {type(shortlist).__name__}. "
            f"Put the ids in state.json.shortlist and any commentary in a sibling key such "
            f"as shortlist_note; a dict here matches its own keys against solution ids and "
            f"draws an empty sample"
        )
    for item in shortlist:
        if not isinstance(item, str):
            raise ValueError(
                f"shortlist must contain node ids as strings, got {item!r} "
                f"({type(item).__name__})"
            )
    return list(shortlist)


def _live_node_ids(tree, shortlist):
    """The shortlisted solutions, the opportunities they serve, and the outcome."""
    shortlisted = set(_require_shortlist(shortlist))
    live = {tree.get("outcome", {}).get("id")} | shortlisted
    for sol in tree.get("solutions", []):
        if sol.get("id") in shortlisted:
            live.add(sol.get("opportunity"))
    return live


def _cited(nodes):
    out = set()
    for node in nodes:
        out.update(node.get("evidence") or [])
    return out


def _all_nodes(tree):
    outcome = tree.get("outcome")
    return (
        ([outcome] if isinstance(outcome, dict) else [])
        + list(tree.get("opportunities", []))
        + list(tree.get("solutions", []))
        + list(tree.get("assumptions", []))
    )


def declined_only(records, tree, shortlist):
    """Records the tree cites, but only through nodes that were not shortlisted.

    Not the same as uncited: an uncited record was never claimed by anything, which is an
    ordinary and often correct outcome. A declined-only record *was* claimed, argued from,
    and then severed from the recommendation by a Gate 3 decision — so it reads as
    well-cited from the ledger while being unreachable from the decision.
    """
    live = _live_node_ids(tree, shortlist)
    nodes = _all_nodes(tree)
    orphan_ids = _cited(nodes) - _cited(n for n in nodes if n.get("id") in live)
    return _by_id_order([r for r in effective(records) if r["id"] in orphan_ids])


def decision(records, tree, shortlist, total, seed):
    """Pre-summary frame: the records the recommendation actually rests on.

    Deliberately excludes the declined-only set. Precision asks whether a source says what
    its record claims, and the answer is worth most where the decision leans hardest. The
    declined-only set is handled by `scan_list`, exhaustively, because its risk is
    semantic rather than a question of faithfulness.
    """
    if not shortlist:
        raise ValueError(
            "decision sampling needs a shortlist; with none, every node reads as declined "
            "and the sample would describe a decision that was never taken"
        )

    pool = {r["id"]: r for r in effective(records)}
    live_ids = _cited(n for n in _all_nodes(tree) if n.get("id") in _live_node_ids(tree, shortlist))
    live = _by_id_order([pool[i] for i in live_ids if i in pool])

    rng = random.Random(f"{seed}|decision")
    return _by_id_order(rng.sample(live, min(len(live), total)))


def scan_list(records, tree, shortlist, cap=200):
    """The declined-only set, in full, for an agent to read against the recommendation.

    Returns `(records, dropped)`. Sampling here would be the wrong instrument: on the
    one past run 154 of 204 cited records were declined-only, and the two that mattered
    mattered because they contradicted the chosen plan's delivery mechanism — not because
    of where they sat in the tree. A draw of two would have found them by luck or not at
    all. `dropped` is returned rather than logged so a truncated scan can never be
    reported as a complete one.
    """
    items = declined_only(records, tree, shortlist)
    if len(items) <= cap:
        return items, 0
    return items[:cap], len(items) - cap
