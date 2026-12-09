import unittest

from scripts.discovery_lib import sample


def record(rid, source="jira", **over):
    rec = {
        "id": rid,
        "source": source,
        "access_mode": "mcp",
        "source_ref": "PROJ-1",
        "url": "https://jira.example.com/browse/PROJ-1",
        "date": "2026-03-04",
        "retrieved": "2026-08-11",
        "excerpt": "the sync stopped and nobody told us",
        "kind": "verbatim",
    }
    rec.update(over)
    return rec


def ledger(*counts_by_source):
    """ledger(("jira", 3), ("web", 2)) -> 5 records with sequential ids."""
    out, n = [], 0
    for source, count in counts_by_source:
        for _ in range(count):
            n += 1
            out.append(record(f"EV-{n}", source=source))
    return out


def tree(opportunities=None, solutions=None):
    return {
        "run": "demo",
        "outcome": {"id": "OUT-1", "statement": "s", "metric": "m"},
        "opportunities": opportunities or [],
        "solutions": solutions or [],
        "assumptions": [],
    }


def opp(oid, evidence):
    return {"id": oid, "parent": "OUT-1", "need": "n", "framing": "opportunity",
            "confidence": "high", "evidence": evidence}


def sol(sid, opportunity, evidence, depth="sketch"):
    return {"id": sid, "opportunity": opportunity, "summary": "s", "depth": depth,
            "feasibility": "high", "effort": "M", "evidence": evidence}


class StratifiedSampleTests(unittest.TestCase):
    """Gate-2 sample: tests the instrument, so every source must be represented."""

    def test_every_source_gets_at_least_one_even_when_tiny(self):
        recs = ledger(("jira", 100), ("productboard", 1))
        got = sample.stratified(recs, total=5, seed="run:gate-2")
        sources = {r["source"] for r in got}
        self.assertEqual(sources, {"jira", "productboard"})

    def test_returns_the_requested_total(self):
        recs = ledger(("jira", 40), ("web", 30), ("confluence", 20), ("productboard", 10))
        self.assertEqual(len(sample.stratified(recs, total=5, seed="s")), 5)

    def test_is_reproducible_for_the_same_seed(self):
        recs = ledger(("jira", 40), ("web", 30))
        a = [r["id"] for r in sample.stratified(recs, total=5, seed="run:gate-2")]
        b = [r["id"] for r in sample.stratified(recs, total=5, seed="run:gate-2")]
        self.assertEqual(a, b)

    def test_differs_for_a_different_seed(self):
        # A sample that cannot vary would let one lucky audit stand in for every later one.
        recs = ledger(("jira", 60))
        a = [r["id"] for r in sample.stratified(recs, total=5, seed="run:gate-2")]
        b = [r["id"] for r in sample.stratified(recs, total=5, seed="run:summary")]
        self.assertNotEqual(a, b)

    def test_excludes_records_marked_duplicate(self):
        recs = ledger(("jira", 4))
        recs[0]["duplicate_of"] = "EV-2"
        got = sample.stratified(recs, total=4, seed="s")
        self.assertNotIn("EV-1", [r["id"] for r in got])

    def test_total_larger_than_the_ledger_returns_everything_not_an_error(self):
        recs = ledger(("jira", 2))
        self.assertEqual(len(sample.stratified(recs, total=5, seed="s")), 2)

    def test_empty_ledger_returns_empty(self):
        self.assertEqual(sample.stratified([], total=5, seed="s"), [])

    def test_more_sources_than_slots_still_never_silently_drops_a_source(self):
        # Six sources, five slots: the caller must be told, not quietly handed five of six.
        recs = ledger(("a", 1), ("b", 1), ("c", 1), ("d", 1), ("e", 1), ("f", 1))
        with self.assertRaises(ValueError):
            sample.stratified(recs, total=5, seed="s")


class CoverageTests(unittest.TestCase):
    """A sample that hides what it could not check is a check that cannot fail."""

    # These three predate 2026-08-13, when verifiability moved from the source name to
    # access_mode. Each said "productboard" or "gong" and meant "collected from an export",
    # which was the same thing while no source was both. Now stated on the axis that
    # carries it, so they keep testing what they were written to test.

    def test_reports_which_sampled_records_no_agent_can_open(self):
        recs = [record("EV-1", source="jira", access_mode="mcp"),
                record("EV-2", source="productboard", access_mode="file")]
        cov = sample.coverage(recs)
        self.assertEqual(cov["agent_verifiable"], ["EV-1"])
        self.assertEqual(cov["human_only"], ["EV-2"])

    def test_names_the_reason_a_source_is_human_only(self):
        cov = sample.coverage([record("EV-1", source="productboard", access_mode="file")])
        self.assertIn("connector", cov["reasons"]["productboard"].lower())

    def test_unknown_sources_are_human_only_rather_than_assumed_reachable(self):
        cov = sample.coverage([record("EV-1", source="gong", access_mode="file")])
        self.assertEqual(cov["human_only"], ["EV-1"])


class DecisionSampleTests(unittest.TestCase):
    """Pre-summary sample: tests the conclusion, and must reach the declined-only blind spot."""

    def setUp(self):
        self.recs = ledger(("jira", 10))
        self.tree = tree(
            opportunities=[opp("OPP-1", ["EV-1", "EV-2"]), opp("OPP-2", ["EV-5", "EV-6"])],
            solutions=[
                sol("SOL-1", "OPP-1", ["EV-3", "EV-4"], depth="design"),
                sol("SOL-2", "OPP-2", ["EV-7", "EV-8"]),
            ],
        )

    def test_finds_evidence_cited_only_by_declined_nodes(self):
        # EV-5..EV-8 hang off OPP-2/SOL-2, neither of which is on the shortlisted path.
        orphans = sample.declined_only(self.recs, self.tree, shortlist=["SOL-1"])
        self.assertEqual([r["id"] for r in orphans], ["EV-5", "EV-6", "EV-7", "EV-8"])

    def test_evidence_shared_with_the_live_path_is_not_declined_only(self):
        self.tree["solutions"][1]["evidence"] = ["EV-3", "EV-8"]
        orphans = [r["id"] for r in sample.declined_only(self.recs, self.tree, shortlist=["SOL-1"])]
        self.assertNotIn("EV-3", orphans)
        self.assertIn("EV-8", orphans)

    def test_uncited_records_are_not_declined_only(self):
        # EV-9 and EV-10 are cited by nothing at all; that is a different finding.
        orphans = [r["id"] for r in sample.declined_only(self.recs, self.tree, shortlist=["SOL-1"])]
        self.assertNotIn("EV-9", orphans)
        self.assertNotIn("EV-10", orphans)

    def test_sample_draws_only_from_the_live_path(self):
        # Precision asks whether the source says what the record claims, and it matters most
        # where the decision rests. The declined-only set is scanned in full instead, below.
        got = {r["id"] for r in sample.decision(self.recs, self.tree, shortlist=["SOL-1"], total=4, seed="s")}
        self.assertEqual(got, {"EV-1", "EV-2", "EV-3", "EV-4"})

    def test_uncited_and_declined_only_records_never_enter_the_precision_sample(self):
        got = {r["id"] for r in sample.decision(self.recs, self.tree, shortlist=["SOL-1"], total=4, seed="s")}
        self.assertFalse(got & {"EV-5", "EV-6", "EV-7", "EV-8", "EV-9", "EV-10"})

    def test_empty_shortlist_raises_rather_than_calling_everything_declined(self):
        with self.assertRaises(ValueError):
            sample.decision(self.recs, self.tree, shortlist=[], total=3, seed="s")

    def test_is_reproducible_for_the_same_seed(self):
        a = [r["id"] for r in sample.decision(self.recs, self.tree, ["SOL-1"], total=3, seed="x")]
        b = [r["id"] for r in sample.decision(self.recs, self.tree, ["SOL-1"], total=3, seed="x")]
        self.assertEqual(a, b)


class ScanListTests(unittest.TestCase):
    """Declined-only evidence is read in full, not sampled — the signal is semantic.

    What made that blind spot matter was not that the records were declined-only
    (154 of 204 cited records were) but that two of them contradicted the recommended
    plan's mechanism. No sampler can see that, and a 2-of-154 draw would miss it.
    """

    def setUp(self):
        self.recs = ledger(("jira", 10))
        self.tree = tree(
            opportunities=[opp("OPP-1", ["EV-1"]), opp("OPP-2", ["EV-5"])],
            solutions=[sol("SOL-1", "OPP-1", ["EV-2"], depth="design"),
                       sol("SOL-2", "OPP-2", ["EV-6", "EV-7"])],
        )

    def test_returns_every_declined_only_record_when_under_the_cap(self):
        items, dropped = sample.scan_list(self.recs, self.tree, ["SOL-1"], cap=100)
        self.assertEqual([r["id"] for r in items], ["EV-5", "EV-6", "EV-7"])
        self.assertEqual(dropped, 0)

    def test_reports_how_many_it_dropped_rather_than_truncating_silently(self):
        items, dropped = sample.scan_list(self.recs, self.tree, ["SOL-1"], cap=2)
        self.assertEqual(len(items), 2)
        self.assertEqual(dropped, 1)

    def test_no_declined_nodes_means_nothing_to_scan(self):
        items, dropped = sample.scan_list(self.recs, self.tree, ["SOL-1", "SOL-2"], cap=100)
        self.assertEqual(items, [])
        self.assertEqual(dropped, 0)


class VerifiabilityFollowsTheRecord(unittest.TestCase):
    """Verifiability is a property of how a record was obtained, not of its source's name.

    Measured on one past workspace: Productboard's official MCP connector
    reaches triaged notes, so the same source is now verifiable or not per record. Keying
    on the source name would mark all 52 reachable the moment the connector landed,
    including the ones no agent can open.
    """

    def test_a_source_collected_live_is_agent_verifiable(self):
        cov = sample.coverage([record("EV-1", source="productboard", access_mode="mcp")])
        self.assertEqual(cov["agent_verifiable"], ["EV-1"])
        self.assertEqual(cov["human_only"], [])

    def test_a_file_record_is_human_only_whatever_its_source(self):
        cov = sample.coverage([record("EV-1", source="jira", access_mode="file")])
        self.assertEqual(cov["human_only"], ["EV-1"])
        self.assertEqual(cov["agent_verifiable"], [])

    def test_rest_counts_as_verifiable(self):
        cov = sample.coverage([record("EV-1", source="web", access_mode="rest")])
        self.assertEqual(cov["agent_verifiable"], ["EV-1"])

    def test_one_source_can_split_both_ways(self):
        cov = sample.coverage([
            record("EV-1", source="productboard", access_mode="mcp"),
            record("EV-2", source="productboard", access_mode="file"),
        ])
        self.assertEqual(cov["agent_verifiable"], ["EV-1"])
        self.assertEqual(cov["human_only"], ["EV-2"])

    def test_a_human_only_record_carries_a_reason(self):
        cov = sample.coverage([record("EV-1", source="productboard", access_mode="file")])
        self.assertIn("productboard", cov["reasons"])
        self.assertTrue(cov["reasons"]["productboard"].strip())

    def test_an_unknown_access_mode_is_not_assumed_reachable(self):
        cov = sample.coverage([record("EV-1", source="jira", access_mode=None)])
        self.assertEqual(cov["human_only"], ["EV-1"])


def unverifiable_record(rid, **over):
    fields = {"source": "local", "access_mode": "file", "url": None,
              "local_ref": "interviews-q2.pdf"}
    fields.update(over)          # so a caller can hand this one a url and get a verifiable record
    return record(rid, **fields)


class UnverifiableTests(unittest.TestCase):
    """Keyed on the record, never on the source name."""

    def test_a_local_file_with_no_url_is_unverifiable(self):
        self.assertTrue(sample.unverifiable(unverifiable_record("EV-1")))

    def test_a_local_file_with_a_url_is_verifiable(self):
        # An export of something online. Excluding it by source name would spend the
        # audit's coverage on the wrong axis.
        rec = unverifiable_record("EV-1", url="https://example.com/doc")
        self.assertFalse(sample.unverifiable(rec))

    def test_an_ordinary_record_is_verifiable(self):
        self.assertFalse(sample.unverifiable(record("EV-1")))

    def test_a_whitespace_local_ref_does_not_make_a_record_unverifiable(self):
        self.assertFalse(sample.unverifiable(record("EV-1", url=None, local_ref="  ")))

    def test_a_whitespace_url_does_not_rescue_a_file_record(self):
        # The mirror of the case above. Both sides are stripped or neither should be:
        # a url of "  " is not something a human can open either.
        self.assertTrue(sample.unverifiable(unverifiable_record("EV-1", url="   ")))


class StratifiedExcludesUnverifiableTests(unittest.TestCase):
    def test_unverifiable_records_are_never_sampled(self):
        records = ledger(("jira", 3)) + [unverifiable_record("EV-90")]
        picked = sample.stratified(records, total=4, seed="s")
        self.assertNotIn("EV-90", [r["id"] for r in picked])

    def test_local_does_not_claim_a_guaranteed_slot(self):
        # stratified guarantees every source a slot. An unverifiable-only source would spend
        # one every run on a record that returns unreachable by construction. Asserted on
        # where the slots went, not on how many were filled: with two sources and two slots
        # the count is 2 either way, so a length assertion here passes before the fix.
        records = ledger(("jira", 3)) + [unverifiable_record("EV-90")]
        picked = sample.stratified(records, total=2, seed="s")
        self.assertEqual([r["source"] for r in picked], ["jira", "jira"])

    def test_an_all_unverifiable_ledger_draws_nothing_rather_than_raising(self):
        # The CLI is what has to disclose this; sample.py's job is to not invent a draw.
        self.assertEqual(sample.stratified([unverifiable_record("EV-1")], total=5, seed="s"), [])

    def test_excluding_them_can_drop_a_source_below_the_slot_floor(self):
        # stratified raises when sources outnumber slots. The pool it counts is the filtered
        # one, so an unverifiable-only source must not push a run over that edge.
        records = ledger(("jira", 2), ("web", 2)) + [unverifiable_record("EV-90")]
        self.assertEqual(len(sample.stratified(records, total=2, seed="s")), 2)

    def test_the_count_is_available_at_run_level(self):
        records = ledger(("jira", 3)) + [unverifiable_record("EV-90")]
        self.assertEqual(sample.unverifiable_count(records), 1)

    def test_duplicates_do_not_inflate_the_count(self):
        records = [unverifiable_record("EV-1"),
                   unverifiable_record("EV-2", duplicate_of="EV-1")]
        self.assertEqual(sample.unverifiable_count(records), 1)


class NobodyBucketTests(unittest.TestCase):
    def test_an_unverifiable_record_lands_in_nobody(self):
        out = sample.coverage([unverifiable_record("EV-90")])
        self.assertEqual(out["nobody"], ["EV-90"])
        self.assertEqual(out["human_only"], [])

    def test_a_file_record_with_a_url_is_still_human_only(self):
        # The distinction the third bucket exists to draw: a human CAN open this one.
        rec = record("EV-5", source="gdrive", access_mode="file",
                     url="https://drive.example/doc", local_ref="notes.pdf")
        out = sample.coverage([rec])
        self.assertEqual(out["human_only"], ["EV-5"])
        self.assertEqual(out["nobody"], [])

    def test_the_nobody_reason_says_the_file_is_not_retained(self):
        out = sample.coverage([unverifiable_record("EV-90")])
        self.assertIn("not retained", out["nobody_reason"])

    def test_the_nobody_reason_is_absent_when_the_bucket_is(self):
        # Reported like `reasons`, which is empty when nothing is human-only. A standing
        # explanation for an empty bucket reads as a finding.
        self.assertEqual(sample.coverage([record("EV-1")])["nobody_reason"], "")

    def test_a_nobody_record_does_not_leak_into_the_human_only_reasons(self):
        # `reasons` is keyed by source and printed under a "hand these to the PM" header.
        # A nobody-reason landing there sends the PM after a file that no longer exists.
        out = sample.coverage([unverifiable_record("EV-90")])
        self.assertEqual(out["reasons"], {})

    def test_agent_verifiable_records_are_untouched(self):
        out = sample.coverage([record("EV-1")])
        self.assertEqual(out["agent_verifiable"], ["EV-1"])
        self.assertEqual(out["nobody"], [])


class ShortlistShapeTests(unittest.TestCase):
    """A shortlist is a list of node ids. Anything else is rejected loudly.

    On 2026-09-02 a run wrote `state.json.shortlist` as a rich object. `set()` over a dict
    yields its keys, so no solution id matched: the summary-stage sample drew zero records
    and exited 0, and the declined-only scan swelled to include the recommendation's own
    evidence. An empty result with a clean exit code is the failure this instrument exists
    to prevent, so the shape is now a hard error rather than a silent miss.
    """

    def setUp(self):
        self.recs = ledger(("jira", 8))
        self.tree = tree(
            opportunities=[opp("OPP-1", ["EV-1", "EV-2"]), opp("OPP-2", ["EV-5"])],
            solutions=[
                sol("SOL-1", "OPP-1", ["EV-3", "EV-4"], depth="design"),
                sol("SOL-2", "OPP-2", ["EV-6"]),
            ],
        )

    def test_a_dict_shortlist_raises_rather_than_matching_its_keys(self):
        rich = {"decided_by": "PM", "solutions": ["SOL-1"], "note": "why"}
        with self.assertRaises(ValueError) as caught:
            sample.decision(self.recs, self.tree, rich, total=3, seed="s")
        self.assertIn("dict", str(caught.exception))

    def test_the_dict_message_says_where_to_put_the_ids(self):
        rich = {"decided_by": "PM", "solutions": ["SOL-1"]}
        with self.assertRaises(ValueError) as caught:
            sample.decision(self.recs, self.tree, rich, total=3, seed="s")
        self.assertIn("state.json.shortlist", str(caught.exception))

    def test_declined_only_rejects_the_same_shape(self):
        # The second half of the defect: with no live set, every node reads as declined and
        # the scan swells to include the recommendation's own evidence.
        with self.assertRaises(ValueError):
            sample.declined_only(self.recs, self.tree, {"solutions": ["SOL-1"]})

    def test_scan_list_rejects_the_same_shape(self):
        with self.assertRaises(ValueError):
            sample.scan_list(self.recs, self.tree, {"solutions": ["SOL-1"]})

    def test_a_bare_string_raises_rather_than_iterating_its_characters(self):
        with self.assertRaises(ValueError) as caught:
            sample.decision(self.recs, self.tree, "SOL-1", total=3, seed="s")
        self.assertIn("str", str(caught.exception))

    def test_a_non_string_element_names_the_offending_value(self):
        with self.assertRaises(ValueError) as caught:
            sample.decision(self.recs, self.tree, ["SOL-1", 2], total=3, seed="s")
        self.assertIn("2", str(caught.exception))

    def test_a_tuple_of_ids_is_accepted(self):
        got = {r["id"] for r in sample.decision(
            self.recs, self.tree, ("SOL-1",), total=4, seed="s")}
        self.assertEqual(got, {"EV-1", "EV-2", "EV-3", "EV-4"})

    def test_a_list_of_ids_still_works(self):
        got = {r["id"] for r in sample.decision(
            self.recs, self.tree, ["SOL-1"], total=4, seed="s")}
        self.assertEqual(got, {"EV-1", "EV-2", "EV-3", "EV-4"})


if __name__ == "__main__":
    unittest.main()
