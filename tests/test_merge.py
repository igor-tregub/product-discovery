import unittest

from scripts.discovery_lib import merge


def rec(**over):
    r = {"source": "jira", "source_ref": "PROJ-1", "excerpt": "the sync stopped"}
    r.update(over)
    return r


class TestMerge(unittest.TestCase):
    def test_sequential_ids_from_empty(self):
        merged, report = merge.merge_fragments(
            {"records": [], "inference": []}, [[rec(), rec(source_ref="PROJ-2")]])
        self.assertEqual([r["id"] for r in merged["records"]], ["EV-1", "EV-2"])
        self.assertEqual(report["added"], 2)

    def test_numbering_continues_past_highest_existing(self):
        ledger = {"records": [{"id": "EV-7", **rec(source_ref="OLD")}], "inference": []}
        merged, _ = merge.merge_fragments(ledger, [[rec()]])
        self.assertEqual(merged["records"][-1]["id"], "EV-8")

    def test_existing_ids_never_renumbered(self):
        ledger = {"records": [{"id": "EV-3", **rec(source_ref="OLD")}], "inference": []}
        merged, _ = merge.merge_fragments(ledger, [[rec()]])
        self.assertEqual(merged["records"][0]["id"], "EV-3")

    def test_dedup_identical_excerpt_same_ref(self):
        merged, report = merge.merge_fragments({"records": [], "inference": []}, [[rec()], [rec()]])
        self.assertEqual(len(merged["records"]), 1)
        self.assertEqual(report["duplicates_skipped"], 1)

    def test_dedup_ignores_whitespace_and_case(self):
        merged, _ = merge.merge_fragments(
            {"records": [], "inference": []},
            [[rec(excerpt="The   Sync\n stopped")], [rec(excerpt="the sync stopped")]])
        self.assertEqual(len(merged["records"]), 1)

    def test_same_excerpt_different_source_is_kept(self):
        merged, _ = merge.merge_fragments(
            {"records": [], "inference": []}, [[rec(), rec(source="confluence")]])
        self.assertEqual(len(merged["records"]), 2)

    def test_dedup_against_records_already_in_ledger(self):
        ledger = {"records": [{"id": "EV-1", **rec()}], "inference": []}
        merged, report = merge.merge_fragments(ledger, [[rec()]])
        self.assertEqual(len(merged["records"]), 1)
        self.assertEqual(report["duplicates_skipped"], 1)

    def test_per_source_counts(self):
        merged, report = merge.merge_fragments(
            {"records": [], "inference": []},
            [[rec(), rec(source_ref="PROJ-2"), rec(source="web", source_ref="W")]])
        self.assertEqual(report["per_source"], {"jira": 2, "web": 1})

    def test_inference_gets_inf_ids(self):
        merged, _ = merge.merge_fragments(
            {"records": [], "inference": []}, [], inference=[{"claim": "c", "basis": "b"}])
        self.assertEqual(merged["inference"][0]["id"], "INF-1")

    def test_inference_numbering_continues(self):
        ledger = {"records": [], "inference": [{"id": "INF-2", "claim": "x", "basis": "y"}]}
        merged, _ = merge.merge_fragments(ledger, [], inference=[{"claim": "c", "basis": "b"}])
        self.assertEqual(merged["inference"][-1]["id"], "INF-3")

    def test_inference_is_deduped_across_repeated_merges(self):
        """merge_evidence.py re-reads every fragment on each run, and merge-and-check.md says
        re-reading is safe because dedup catches it. That was true for records and false for
        inference, which appended unconditionally: four merges of the same fragments produced
        4x the inference. Quarantine kept it out of the tree, so nothing failed loudly."""
        inf = [{"claim": "table stakes in this market", "basis": "analyst judgement"}]
        ledger = {"records": [], "inference": []}
        ledger, _ = merge.merge_fragments(ledger, [], inference=inf)
        ledger, report = merge.merge_fragments(ledger, [], inference=inf)
        self.assertEqual(len(ledger["inference"]), 1)
        self.assertEqual(ledger["inference"][0]["id"], "INF-1")
        self.assertEqual(report["inference_duplicates_skipped"], 1)

    def test_inference_dedup_ignores_whitespace_and_case(self):
        a = [{"claim": "Table  Stakes\nhere", "basis": "judgement"}]
        b = [{"claim": "table stakes here", "basis": "Judgement"}]
        ledger, _ = merge.merge_fragments({"records": [], "inference": []}, [], inference=a)
        ledger, _ = merge.merge_fragments(ledger, [], inference=b)
        self.assertEqual(len(ledger["inference"]), 1)

    def test_distinct_inference_still_accumulates(self):
        ledger, _ = merge.merge_fragments(
            {"records": [], "inference": []}, [],
            inference=[{"claim": "one", "basis": "b"}, {"claim": "two", "basis": "b"}])
        self.assertEqual([i["id"] for i in ledger["inference"]], ["INF-1", "INF-2"])

    def test_existing_inference_ids_are_never_renumbered(self):
        ledger = {"records": [], "inference": [{"id": "INF-4", "claim": "old", "basis": "b"}]}
        ledger, _ = merge.merge_fragments(ledger, [], inference=[{"claim": "new", "basis": "b"}])
        self.assertEqual(ledger["inference"][0]["id"], "INF-4")
        self.assertEqual(ledger["inference"][1]["id"], "INF-5")

    def test_fragment_record_carrying_an_id_raises(self):
        with self.assertRaises(ValueError) as ctx:
            merge.merge_fragments({"records": [], "inference": []}, [[{"id": "EV-1", **rec()}]])
        self.assertIn("must not assign ids", str(ctx.exception))

    def test_report_total(self):
        _, report = merge.merge_fragments({"records": [], "inference": []}, [[rec()]])
        self.assertEqual(report["total"], 1)


class TestAmendedRecordsAreNotReimported(unittest.TestCase):
    """amend_record.py rewrites the ledger's excerpt and never touches the fragment, and every
    merge re-reads every fragment. Keyed on the current excerpt alone, the original fragment
    record stopped matching and came back as a new record carrying the text the audit had
    just corrected: run C's EV-732 returned as EV-928 at the round-3 merge, citable,
    with nothing marking it stale."""

    ORIGINAL = "double charges recurred after the v3.116 fix"
    AMENDED = "double charges occurred again; the reporter says a fix was 'supposedly' deployed"

    def amended_ledger(self, **over):
        r = {"id": "EV-1", **rec(excerpt=self.AMENDED),
             "amended": "2026-10-07", "amendment_reason": "audit drift",
             "excerpt_before_amendment": self.ORIGINAL}
        r.update(over)
        return {"records": [r], "inference": []}

    def test_the_original_fragment_record_is_a_duplicate(self):
        merged, report = merge.merge_fragments(self.amended_ledger(), [[rec(excerpt=self.ORIGINAL)]])
        self.assertEqual(len(merged["records"]), 1)
        self.assertEqual(report["added"], 0)
        self.assertEqual(report["duplicates_skipped"], 1)

    def test_a_second_amendment_still_matches_the_text_as_collected(self):
        # excerpt_before_amendment holds only the previous text; after two amendments it is the
        # first amendment, not what the fragment says. excerpt_as_collected is never overwritten.
        ledger = self.amended_ledger(excerpt="third wording",
                                     excerpt_before_amendment=self.AMENDED,
                                     excerpt_as_collected=self.ORIGINAL)
        merged, report = merge.merge_fragments(ledger, [[rec(excerpt=self.ORIGINAL)]])
        self.assertEqual(report["added"], 0)
        self.assertEqual(len(merged["records"]), 1)

    def test_an_amended_source_ref_is_not_reimported_either(self):
        ledger = {"records": [{"id": "EV-1", **rec(source_ref="PROJ-2"),
                               "amended": "2026-10-07", "amendment_reason": "wrong ticket",
                               "source_ref_before_amendment": "PROJ-1"}], "inference": []}
        _, report = merge.merge_fragments(ledger, [[rec()]])
        self.assertEqual(report["added"], 0)

    def test_a_genuinely_new_record_from_the_same_ticket_is_still_added(self):
        merged, report = merge.merge_fragments(
            self.amended_ledger(), [[rec(excerpt="a different point raised in the same ticket")]])
        self.assertEqual(report["added"], 1)
        self.assertEqual(merged["records"][-1]["id"], "EV-2")


class TestNearDuplicates(unittest.TestCase):
    """The dedup key compares only the first 120 chars, so a shared verbatim quote followed
    by differing commentary slips through. Two independent collectors over the same corpus
    produce exactly that. Detected and reported, never auto-skipped: most records sharing a
    source_ref are legitimately distinct points from one ticket."""

    QUOTE = "Please also advise whether a full product resync will be required after correction."

    def test_paraphrase_of_the_same_point_is_reported(self):
        a = rec(excerpt=f'"{self.QUOTE}" The client expects a manual re-sync as the remedy.')
        b = rec(excerpt=f'"{self.QUOTE}" - the client\'s own expectation is a manual re-sync.')
        merged, report = merge.merge_fragments({"records": [], "inference": []}, [[a], [b]])
        self.assertEqual(len(merged["records"]), 2, "detection must not drop the record")
        self.assertEqual(len(report["near_duplicates"]), 1)
        pair = report["near_duplicates"][0]
        self.assertEqual({pair["a"], pair["b"]}, {"EV-1", "EV-2"})
        self.assertEqual(pair["source_ref"], "PROJ-1")
        self.assertGreaterEqual(pair["similarity"], 0.55)

    def test_case_and_whitespace_do_not_hide_a_near_duplicate(self):
        """The one call site of the shared normaliser that nothing pinned.

        Both dedup paths already had a whitespace-and-case test; this one did not, so the
        normalisation inside `find_near_duplicates` could have been deleted with the suite
        staying green — and near-duplicate detection is the check that stops one artefact
        being counted twice in the evidence behind a recommendation.

        It decides the verdict rather than nudging it. The same pair scores 0.377 on the raw
        text, below the 0.55 threshold and so unreported, and 0.900 once normalised.
        """
        a = rec(excerpt=f'"{self.QUOTE}" The client expects a manual re-sync as the remedy.')
        b = rec(excerpt=f'"{self.QUOTE.upper()}"   the client\'s   own expectation\n\n'
                        f'is a manual re-sync.')
        _, report = merge.merge_fragments({"records": [], "inference": []}, [[a], [b]])
        self.assertEqual(len(report["near_duplicates"]), 1)

    def test_distinct_points_from_the_same_issue_are_not_reported(self):
        a = rec(excerpt="Back-in-stock fired for a size that was never restocked.")
        b = rec(excerpt="Categories are absent from the catalog payload entirely.")
        _, report = merge.merge_fragments({"records": [], "inference": []}, [[a, b]])
        self.assertEqual(report["near_duplicates"], [])

    def test_similar_text_under_different_source_refs_is_not_reported(self):
        a = rec(source_ref="PROJ-1", excerpt="the sync stopped without warning at the weekend")
        b = rec(source_ref="PROJ-2", excerpt="the sync stopped without warning at the weekend!")
        _, report = merge.merge_fragments({"records": [], "inference": []}, [[a], [b]])
        self.assertEqual(report["near_duplicates"], [])

    def test_report_key_always_present(self):
        _, report = merge.merge_fragments({"records": [], "inference": []}, [[rec()]])
        self.assertIn("near_duplicates", report)


if __name__ == "__main__":
    unittest.main()
