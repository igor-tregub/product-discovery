"""Merge per-agent evidence fragments into the ledger.

Collector agents must not invent ids: stable ids are what lets the tree
survive two rounds of iteration.

STRING NORMALISATION COMES FROM `validate`, and did not until 2026-09-23. This module had four
copies of `re.sub(r"\\s+", " ", str(x or "")).strip().lower()` — a private helper and three
inlined repeats of the same expression, all character-identical to the validator's. Nothing made
them agree, and what they decide is whether two records are the same record: the exact dedup key,
the inference key, and the near-duplicate report that stops one artefact being counted twice in
the evidence behind a recommendation. The same shape of duplication put three consecutive
disclosure lines at 2 of 11, of 10 and of 11 for one ledger, which is why `ledger_size` and
`graph_prefix` exist. One definition cannot drift from itself.
"""
from __future__ import annotations
import difflib
import re

from .validate import normalise

DEDUP_EXCERPT_CHARS = 120

# Two independent collectors over the same corpus paraphrase the same point differently, so
# the exact dedup key misses it — most sharply when they quote an identical sentence and then
# diverge past the 120-char cutoff. Such pairs are *reported*, never auto-skipped: a ticket
# raising three distinct needs is legitimately three records, and silently collapsing those
# would lose evidence. The master decides.
NEAR_DUPLICATE_RATIO = 0.55


def _next_number(existing_ids: set, prefix: str) -> int:
    numbers = [int(m.group(1)) for i in existing_ids
               if (m := re.match(rf"^{prefix}-(\d+)$", str(i)))]
    return max(numbers, default=0) + 1


def _dedup_key(rec: dict) -> tuple:
    return (rec.get("source"), rec.get("source_ref"),
            normalise(rec.get("excerpt"))[:DEDUP_EXCERPT_CHARS])


KEY_FIELDS = ("source", "source_ref", "excerpt")


def collected_keys(rec: dict) -> set:
    """The dedup keys a record answered to before anyone amended it.

    Fragments are never rewritten and every merge re-reads them, so an amended ledger record
    must still match the fragment it came from. Keyed on the current excerpt alone it did not:
    Run C's EV-732 was amended at Gate 2 and its original text came back as EV-928 at
    the next merge. `<field>_before_amendment` holds only the previous value, which after a
    second amendment is the first amendment rather than what the fragment says, so
    `excerpt_as_collected` (written once by amend_record.py, never overwritten) is checked too.
    """
    keys = set()
    for suffix in ("_before_amendment", "_as_collected"):
        prior = {f: rec[f + suffix] for f in KEY_FIELDS
                 if str(rec.get(f + suffix) or "").strip()}
        if prior:
            keys.add(_dedup_key({**rec, **prior}))
    keys.discard(_dedup_key(rec))
    return keys


def _inference_key(item: dict) -> tuple:
    """Full claim and basis, not a prefix: inference entries are short, and two genuinely
    different claims can share an opening clause."""
    return (normalise(item.get("claim")), normalise(item.get("basis")))


def merge_fragments(ledger: dict, fragments: list, inference: list | None = None) -> tuple[dict, dict]:
    records = list(ledger.get("records", []))
    inferences = list(ledger.get("inference", []))

    seen = {_dedup_key(r) for r in records}
    for r in records:
        seen |= collected_keys(r)
    next_ev = _next_number({r.get("id") for r in records}, "EV")
    next_inf = _next_number({i.get("id") for i in inferences}, "INF")

    added, skipped = 0, 0
    per_source: dict[str, int] = {}

    for fragment in fragments:
        for rec in fragment:
            if "id" in rec:
                raise ValueError(
                    f"fragment records must not assign ids (got {rec['id']!r}); merge assigns them"
                )
            key = _dedup_key(rec)
            if key in seen:
                skipped += 1
                continue
            seen.add(key)
            records.append({"id": f"EV-{next_ev}", **rec})
            per_source[rec.get("source")] = per_source.get(rec.get("source"), 0) + 1
            next_ev += 1
            added += 1

    # Inference must dedup for the same reason records do: merge_evidence.py re-reads every
    # fragment on every run, so an unconditional append multiplies the quarantine on each merge.
    # It failed silently precisely because inference is quarantined — no tree node may cite it,
    # so no validation rule ever looked at it.
    seen_inf = {_inference_key(i) for i in inferences}
    inf_added, inf_skipped = 0, 0
    for item in inference or []:
        key = _inference_key(item)
        if key in seen_inf:
            inf_skipped += 1
            continue
        seen_inf.add(key)
        inferences.append({"id": f"INF-{next_inf}", **item})
        next_inf += 1
        inf_added += 1

    merged = {"records": records, "inference": inferences}
    report = {"added": added, "duplicates_skipped": skipped, "per_source": per_source,
              "total": len(records), "inference_added": inf_added,
              "inference_duplicates_skipped": inf_skipped,
              "inference_total": len(inferences),
              "near_duplicates": find_near_duplicates(records)}
    return merged, report


def find_near_duplicates(records: list, ratio: float = NEAR_DUPLICATE_RATIO) -> list:
    """Records sharing a (source, source_ref) whose excerpts are similar but not identical.

    Scoped to one source_ref deliberately: similar wording about *different* tickets is
    ordinary language reuse, not double-counting. Only a repeat of the same point about the
    same artifact inflates that evidence's weight in the recommendation.
    """
    buckets: dict[tuple, list] = {}
    for rec in records:
        buckets.setdefault((rec.get("source"), rec.get("source_ref")), []).append(rec)

    found = []
    for (source, source_ref), group in buckets.items():
        if len(group) < 2:
            continue
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                a, b = normalise(group[i].get("excerpt")), normalise(group[j].get("excerpt"))
                similarity = difflib.SequenceMatcher(None, a, b).ratio()
                if similarity >= ratio:
                    found.append({
                        "source": source,
                        "source_ref": source_ref,
                        "a": group[i].get("id"),
                        "b": group[j].get("id"),
                        "similarity": round(similarity, 2),
                    })
    return sorted(found, key=lambda p: -p["similarity"])
