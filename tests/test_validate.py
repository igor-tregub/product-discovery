import json
import unicodedata
import unittest
from datetime import date
from pathlib import Path

from scripts.discovery_lib import citations, validate

REPO = Path(__file__).resolve().parents[1]
TODAY = date(2026, 8, 11)


def record(**over):
    rec = {
        "id": "EV-1",
        "source": "jira",
        "access_mode": "mcp",
        "source_ref": "PROJ-1",
        "url": "https://jira.example.com/browse/PROJ-1",
        "date": "2026-03-04",
        "retrieved": "2026-08-11",
        "excerpt": "the sync stopped and nobody told us",
        "kind": "verbatim",
        # A verbatim record needs a speaker (MISSING_PROVENANCE). The default belongs here
        # rather than in each test, so a test that cares about provenance says so explicitly
        # by passing speaker_role=None.
        "speaker_role": "wholesale ops lead",
        "voice": "customer",
    }
    rec.update(over)
    return rec


def ledger(records=None, inference=None):
    return {"records": records or [], "inference": inference or []}


def tree(**over):
    base = {
        "run": "demo",
        "outcome": {"id": "OUT-1", "statement": "s", "metric": "m", "baseline": "unknown", "target": None},
        "opportunities": [],
        "solutions": [],
        "assumptions": [],
    }
    base.update(over)
    return base


def codes(problems):
    return {p.code for p in problems}


class TestLedger(unittest.TestCase):
    def test_valid_record_is_silent(self):
        errors, warnings = validate.check_ledger(ledger([record()]), today=TODAY)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    # Five of the record contract's eight required fields were caught only incidentally, by the
    # enum and format rules below rejecting an absent value. `retrieved` and `source_ref` have
    # no such rule and passed the whole of check_run — no error, no warning — while a tree node
    # cited them. source_ref is also the merge's dedup key and the handle the auditor re-opens a
    # record by, so an absent one is drawn into the sample as verifiable and then cannot be
    # verified. Requiredness is now checked as itself rather than as a side effect.
    def test_a_record_missing_retrieved_is_an_error(self):
        rec = record()
        del rec["retrieved"]
        errors, _ = validate.check_ledger(ledger([rec]), today=TODAY)
        self.assertIn("MISSING_REQUIRED_FIELD", codes(errors))

    def test_a_record_missing_source_ref_is_an_error(self):
        rec = record()
        del rec["source_ref"]
        errors, _ = validate.check_ledger(ledger([rec]), today=TODAY)
        self.assertIn("MISSING_REQUIRED_FIELD", codes(errors))

    def test_a_required_field_present_but_blank_is_an_error(self):
        # A field somebody set to "" satisfies the letter of presence and leaves the record as
        # unusable as an absent one. Same rule as NON_ROLES takes with speaker_role.
        errors, _ = validate.check_ledger(ledger([record(source_ref="   ")]), today=TODAY)
        self.assertIn("MISSING_REQUIRED_FIELD", codes(errors))

    def test_the_missing_field_is_named_in_the_message(self):
        # A code without the field name sends the reader back to the schema to find out which
        # of the eight it was.
        rec = record()
        del rec["retrieved"]
        errors, _ = validate.check_ledger(ledger([rec]), today=TODAY)
        message = next(p.message for p in errors if p.code == "MISSING_REQUIRED_FIELD")
        self.assertIn("retrieved", message)

    def test_duplicate_id(self):
        errors, _ = validate.check_ledger(ledger([record(), record()]), today=TODAY)
        self.assertIn("DUPLICATE_EVIDENCE_ID", codes(errors))

    def test_missing_url(self):
        errors, _ = validate.check_ledger(ledger([record(url=None)]), today=TODAY)
        self.assertIn("MISSING_URL", codes(errors))

    def test_non_http_url(self):
        errors, _ = validate.check_ledger(ledger([record(url="ftp://x/y")]), today=TODAY)
        self.assertIn("MISSING_URL", codes(errors))

    def test_unparseable_date(self):
        errors, _ = validate.check_ledger(ledger([record(date="Jul 21, 2026")]), today=TODAY)
        self.assertIn("BAD_DATE", codes(errors))

    def test_empty_excerpt(self):
        errors, _ = validate.check_ledger(ledger([record(excerpt="   ")]), today=TODAY)
        self.assertIn("EMPTY_EXCERPT", codes(errors))

    def test_unknown_source(self):
        errors, _ = validate.check_ledger(ledger([record(source="slack")]), today=TODAY)
        self.assertIn("UNKNOWN_SOURCE", codes(errors))

    def test_mcp_is_a_known_source_for_an_unguided_connector(self):
        errors, _ = validate.check_ledger(ledger([record(
            source="mcp", access_mode="mcp", source_ref="notion:page/abc123",
            url="https://notion.example.com/abc123")]), today=TODAY)
        self.assertEqual(set(), codes(errors))

    def test_mcp_source_ref_must_start_with_the_server_name(self):
        errors, _ = validate.check_ledger(ledger([record(
            source="mcp", access_mode="mcp", source_ref="page/abc123")]), today=TODAY)
        self.assertIn("MCP_SOURCE_REF", codes(errors))

    def test_mcp_source_must_be_collected_in_mcp_mode(self):
        errors, _ = validate.check_ledger(ledger([record(
            source="mcp", access_mode="file", source_ref="notion:page/abc123")]), today=TODAY)
        self.assertIn("MCP_SOURCE_ACCESS_MODE", codes(errors))

    def test_a_guided_source_is_not_held_to_the_mcp_ref_shape(self):
        errors, _ = validate.check_ledger(ledger([record(source_ref="PROJ-1")]), today=TODAY)
        self.assertNotIn("MCP_SOURCE_REF", codes(errors))

    def test_unknown_kind(self):
        errors, _ = validate.check_ledger(ledger([record(kind="anecdote")]), today=TODAY)
        self.assertIn("UNKNOWN_KIND", codes(errors))

    def test_file_mode_without_export_date(self):
        errors, _ = validate.check_ledger(ledger([record(access_mode="file")]), today=TODAY)
        self.assertIn("MISSING_EXPORT_DATE", codes(errors))

    def test_file_mode_with_export_date_passes(self):
        errors, warnings = validate.check_ledger(
            ledger([record(access_mode="file", export_date="2026-08-01")]), today=TODAY)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_forbidden_pii_key(self):
        errors, _ = validate.check_ledger(ledger([record(email="a@b.com")]), today=TODAY)
        self.assertIn("PII_FIELD", codes(errors))

    def test_stale_export_warns_but_does_not_error(self):
        errors, warnings = validate.check_ledger(
            ledger([record(access_mode="file", export_date="2026-01-01")]), today=TODAY)
        self.assertEqual(errors, [])
        self.assertIn("STALE_EXPORT", codes(warnings))

    def test_message_names_the_record_id(self):
        errors, _ = validate.check_ledger(ledger([record(id="EV-42", url="")]), today=TODAY)
        self.assertTrue(any("EV-42" in p.message for p in errors))

    def test_record_without_voice_is_an_error(self):
        rec = record(id="EV-1")
        rec.pop("voice", None)
        errors, _ = validate.check_ledger(ledger([rec]), today=TODAY)
        self.assertIn("MISSING_REQUIRED_FIELD", codes(errors))
        self.assertTrue(any("voice" in e.message for e in errors))

    def test_record_with_unknown_voice_is_an_error(self):
        errors, _ = validate.check_ledger(
            ledger([record(id="EV-1", voice="stakeholder")]), today=TODAY)
        self.assertIn("BAD_VOICE", codes(errors))

    def test_a_whitespace_only_voice_is_missing_not_bad(self):
        # The guard is on non-empty, same reasoning as every other required field: a value
        # that strips to nothing is absence wearing a costume, not an unrecognised voice.
        errors, _ = validate.check_ledger(
            ledger([record(id="EV-1", voice="   ")]), today=TODAY)
        self.assertIn("MISSING_REQUIRED_FIELD", codes(errors))
        self.assertNotIn("BAD_VOICE", codes(errors))

    def test_retired_voice_rejected(self):
        # The former employer-specific value is gone; it is an unknown voice like any other.
        errors, _ = validate.check_ledger(
            ledger([record(id="EV-1", voice="company")]), today=TODAY)
        self.assertIn("BAD_VOICE", codes(errors))

    def test_each_known_voice_is_accepted(self):
        # Written independently of validate.VOICES on purpose: looping over the set under test
        # to check membership in itself cannot fail, whatever the set contains.
        for value in ("internal", "customer", "partner", "published", "vendor"):
            errors, _ = validate.check_ledger(
                ledger([record(id="EV-1", voice=value)]), today=TODAY)
            self.assertNotIn("BAD_VOICE", codes(errors), value)

    def test_voices_is_exactly_the_five_named_values(self):
        # Pins membership rather than agreeing with it. Without this, adding a sixth value to
        # VOICES would pass test_each_known_voice_is_accepted silently — the value was never in
        # the literal above, so nothing exercises it, and the enum could grow uncounted.
        self.assertEqual(
            {"internal", "customer", "partner", "published", "vendor"}, validate.VOICES)


class TestInference(unittest.TestCase):
    """The quarantine was never validated at all, which is why merge_evidence.py multiplied it
    21 -> 46 -> 71 -> 100 across four merges without anything failing. Quarantining inference
    keeps it out of the tree; it does not make it exempt from being well-formed."""

    def infer(self, **over):
        item = {"id": "INF-1", "claim": "table stakes in this market", "basis": "analyst judgement"}
        item.update(over)
        return item

    def test_valid_inference_is_silent(self):
        errors, warnings = validate.check_ledger(ledger([], [self.infer()]), today=TODAY)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_duplicate_inference_id(self):
        errors, _ = validate.check_ledger(
            ledger([], [self.infer(), self.infer(claim="something else")]), today=TODAY)
        self.assertIn("DUPLICATE_INFERENCE_ID", codes(errors))

    def test_same_claim_and_basis_twice_is_an_error(self):
        """Two ids for one claim double its apparent weight to any reader counting the
        quarantine, and the only way it arises is a merge that appended without deduping."""
        errors, _ = validate.check_ledger(
            ledger([], [self.infer(), self.infer(id="INF-2")]), today=TODAY)
        self.assertIn("DUPLICATE_INFERENCE", codes(errors))

    def test_duplicate_detection_ignores_whitespace_and_case(self):
        errors, _ = validate.check_ledger(
            ledger([], [self.infer(claim="Table  Stakes\nhere"),
                        self.infer(id="INF-2", claim="table stakes here")]), today=TODAY)
        self.assertIn("DUPLICATE_INFERENCE", codes(errors))

    def test_duplicate_message_names_both_ids(self):
        errors, _ = validate.check_ledger(
            ledger([], [self.infer(), self.infer(id="INF-9")]), today=TODAY)
        message = next(p.message for p in errors if p.code == "DUPLICATE_INFERENCE")
        self.assertIn("INF-1", message)
        self.assertIn("INF-9", message)

    def test_same_claim_under_a_different_basis_is_kept(self):
        """One conclusion reached two independent ways is two claims, not a repeat — and the
        pair is more interesting than either alone."""
        errors, _ = validate.check_ledger(
            ledger([], [self.infer(), self.infer(id="INF-2", basis="a competitor's changelog")]),
            today=TODAY)
        self.assertEqual(errors, [])

    def test_empty_claim_or_basis(self):
        errors, _ = validate.check_ledger(ledger([], [self.infer(basis="  ")]), today=TODAY)
        self.assertIn("INFERENCE_WITHOUT_BASIS", codes(errors))

    def test_inference_id_must_use_the_inf_prefix(self):
        """An EV-prefixed id in the quarantine would read as evidence to every downstream
        consumer, and the tree's citation check would then accept it."""
        errors, _ = validate.check_ledger(ledger([], [self.infer(id="EV-1")]), today=TODAY)
        self.assertIn("BAD_INFERENCE_ID", codes(errors))

    def test_gaps_in_inference_numbering_are_fine(self):
        """After a repair, ids are deliberately non-contiguous: renumbering would silently
        repoint every INF- citation already written into feedback.md and market-research.md."""
        errors, warnings = validate.check_ledger(
            ledger([], [self.infer(id="INF-7"), self.infer(id="INF-85", claim="other")]),
            today=TODAY)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])


class TestTree(unittest.TestCase):
    def test_valid_tree_is_silent(self):
        led = ledger([record()])
        t = tree(opportunities=[{"id": "OPP-1", "need": "n", "framing": "pain",
                                 "parent": "OUT-1", "evidence": ["EV-1"], "confidence": "low"}])
        errors, warnings = validate.check_tree(t, led)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_outcome_without_metric(self):
        t = tree()
        t["outcome"]["metric"] = ""
        errors, _ = validate.check_tree(t, ledger())
        self.assertIn("OUTCOME_NOT_MEASURABLE", codes(errors))

    def test_outcome_without_a_statement_errors(self):
        # The metric was the only thing ever asked of an outcome. An empty statement renders as
        # `****` in ost.md and an empty box in the diagram the gate presents, and validated clean.
        for value in ("", "   ", None):
            with self.subTest(statement=value):
                t = tree()
                t["outcome"]["statement"] = value
                errors, _ = validate.check_tree(t, ledger())
                self.assertIn("OUTCOME_WITHOUT_STATEMENT", codes(errors))

    def test_an_outcome_missing_the_statement_key_errors(self):
        # Absent and empty are the same fact here, and the `or ""` is what makes them so. A read
        # that skipped it would raise AttributeError on the absent case instead of reporting it.
        t = tree()
        del t["outcome"]["statement"]
        errors, _ = validate.check_tree(t, ledger())
        self.assertIn("OUTCOME_WITHOUT_STATEMENT", codes(errors))

    def test_a_stated_outcome_is_silent(self):
        # The other half of the pair: this rule must not fire on the runs that satisfy it, or the
        # assertion above passes against a rule that fires on everything.
        errors, _ = validate.check_tree(tree(), ledger())
        self.assertNotIn("OUTCOME_WITHOUT_STATEMENT", codes(errors))

    def test_the_outcome_may_cite_nothing(self):
        # Deliberate, and the reason check_citations takes a parameter. The outcome is framed at
        # Gate 1, before the research that would supply a citation, so requiring one would make
        # Gate 1 unpassable or teach the agent to write a placeholder.
        errors, warnings = validate.check_tree(tree(), ledger())
        self.assertNotIn("UNCITED_NODE", codes(errors))
        self.assertNotIn("UNSUPPORTED_NODE", codes(warnings))

    def test_an_outcome_citing_a_record_the_ledger_lacks_errors(self):
        # The blind spot this closed: check_tree never looked at the outcome's evidence array,
        # and citations.tree_prose skips `evidence` arrays by name because this function owns
        # them. So EV-404 on the outcome passed clean while the identical array on an
        # opportunity was DANGLING_EVIDENCE.
        t = tree()
        t["outcome"]["evidence"] = ["EV-404"]
        errors, _ = validate.check_tree(t, ledger(records=[record(id="EV-1")]))
        self.assertIn("DANGLING_EVIDENCE", codes(errors))

    def test_an_outcome_citing_quarantined_inference_errors(self):
        t = tree()
        t["outcome"]["evidence"] = ["INF-1"]
        led = ledger(records=[record(id="EV-1")], inference=[{"id": "INF-1"}])
        errors, _ = validate.check_tree(t, led)
        self.assertIn("INFERENCE_CITED", codes(errors))

    def test_an_outcome_citing_a_real_record_is_silent(self):
        t = tree()
        t["outcome"]["evidence"] = ["EV-1"]
        errors, _ = validate.check_tree(t, ledger(records=[record(id="EV-1")]))
        self.assertEqual(set(), codes(errors))

    def test_opportunity_with_no_evidence_errors(self):
        t = tree(opportunities=[{"id": "OPP-1", "need": "n", "framing": "pain",
                                 "parent": "OUT-1", "evidence": [], "confidence": "low"}])
        errors, _ = validate.check_tree(t, ledger())
        self.assertIn("UNCITED_NODE", codes(errors))

    def test_unsupported_flag_downgrades_to_warning(self):
        t = tree(opportunities=[{"id": "OPP-1", "need": "n", "framing": "pain", "parent": "OUT-1",
                                 "evidence": [], "unsupported": True, "confidence": "low"}])
        errors, warnings = validate.check_tree(t, ledger())
        self.assertEqual(errors, [])
        self.assertIn("UNSUPPORTED_NODE", codes(warnings))

    def test_dangling_evidence_ref(self):
        t = tree(opportunities=[{"id": "OPP-1", "need": "n", "framing": "pain",
                                 "parent": "OUT-1", "evidence": ["EV-99"], "confidence": "low"}])
        errors, _ = validate.check_tree(t, ledger([record()]))
        self.assertIn("DANGLING_EVIDENCE", codes(errors))

    def test_citing_inference_is_an_error(self):
        led = ledger([record()], [{"id": "INF-1", "claim": "c", "basis": "b"}])
        t = tree(opportunities=[{"id": "OPP-1", "need": "n", "framing": "pain",
                                 "parent": "OUT-1", "evidence": ["INF-1"], "confidence": "low"}])
        errors, _ = validate.check_tree(t, led)
        self.assertIn("INFERENCE_CITED", codes(errors))

    def test_dangling_parent(self):
        t = tree(opportunities=[{"id": "OPP-1", "need": "n", "framing": "pain",
                                 "parent": "OUT-9", "evidence": ["EV-1"], "confidence": "low"}])
        errors, _ = validate.check_tree(t, ledger([record()]))
        self.assertIn("DANGLING_PARENT", codes(errors))

    def test_opportunity_may_parent_another_opportunity(self):
        led = ledger([record()])
        t = tree(opportunities=[
            {"id": "OPP-1", "need": "n", "framing": "pain", "parent": "OUT-1",
             "evidence": ["EV-1"], "confidence": "low"},
            {"id": "OPP-2", "need": "n", "framing": "pain", "parent": "OPP-1",
             "evidence": ["EV-1"], "confidence": "low"},
        ])
        errors, _ = validate.check_tree(t, led)
        self.assertEqual(errors, [])

    def test_duplicate_node_id(self):
        led = ledger([record()])
        opp = {"id": "OPP-1", "need": "n", "framing": "pain", "parent": "OUT-1",
               "evidence": ["EV-1"], "confidence": "low"}
        errors, _ = validate.check_tree(tree(opportunities=[opp, dict(opp)]), led)
        self.assertIn("DUPLICATE_NODE_ID", codes(errors))

    def test_hierarchical_id_rejected(self):
        t = tree(opportunities=[{"id": "OPP-1.2.1", "need": "n", "framing": "pain",
                                 "parent": "OUT-1", "evidence": ["EV-1"], "confidence": "low"}])
        errors, _ = validate.check_tree(t, ledger([record()]))
        self.assertIn("BAD_ID_FORMAT", codes(errors))

    def test_solution_pointing_at_missing_opportunity(self):
        t = tree(solutions=[{"id": "SOL-1", "opportunity": "OPP-9", "summary": "s",
                             "depth": "sketch", "feasibility": "unknown", "effort": "M",
                             "evidence": ["EV-1"]}])
        errors, _ = validate.check_tree(t, ledger([record()]))
        self.assertIn("DANGLING_PARENT", codes(errors))

    def test_design_depth_without_assumption_warns(self):
        led = ledger([record()])
        t = tree(
            opportunities=[{"id": "OPP-1", "need": "n", "framing": "pain", "parent": "OUT-1",
                            "evidence": ["EV-1"], "confidence": "low"}],
            solutions=[{"id": "SOL-1", "opportunity": "OPP-1", "summary": "s", "depth": "design",
                        "feasibility": "high", "effort": "M", "evidence": ["EV-1"]}])
        errors, warnings = validate.check_tree(t, led)
        self.assertEqual(errors, [])
        self.assertIn("DESIGN_WITHOUT_ASSUMPTION", codes(warnings))

    def test_assumptions_are_exempt_from_citation_by_design(self):
        # Opportunities and solutions must cite or declare unsupported; assumptions must not have
        # to. An assumption is a claim proposed FOR TESTING, so requiring it to rest on existing
        # evidence would invert its purpose and select for the assumptions least worth testing.
        # This reads like a schema gap on first contact, so it is locked here rather than left to
        # a comment somebody deletes. Guard test — it passed the moment it was written.
        led = ledger([record()])
        t = tree(
            opportunities=[{"id": "OPP-1", "need": "n", "framing": "pain", "parent": "OUT-1",
                            "evidence": ["EV-1"], "confidence": "low"}],
            solutions=[{"id": "SOL-1", "opportunity": "OPP-1", "summary": "s", "depth": "design",
                        "feasibility": "high", "effort": "M", "evidence": ["EV-1"]}],
            assumptions=[{"id": "ASM-1", "parent": "SOL-1", "type": "viability",
                          "statement": "worth doing at all", "test": "one week of desk research",
                          "riskiest": True}])
        errors, warnings = validate.check_tree(t, led)
        self.assertEqual(errors, [])
        self.assertNotIn("UNCITED_NODE", codes(warnings))

    def test_an_opportunity_without_evidence_still_errors(self):
        # The other half of the pair: the exemption is for assumptions only, and a future change
        # that widened it would make this fail rather than pass silently.
        t = tree(opportunities=[{"id": "OPP-1", "need": "n", "framing": "pain", "parent": "OUT-1",
                                 "evidence": [], "confidence": "low"}])
        errors, _ = validate.check_tree(t, ledger([record()]))
        self.assertIn("UNCITED_NODE", codes(errors))

    def test_more_than_one_riskiest_warns(self):
        led = ledger([record()])
        t = tree(
            opportunities=[{"id": "OPP-1", "need": "n", "framing": "pain", "parent": "OUT-1",
                            "evidence": ["EV-1"], "confidence": "low"}],
            solutions=[{"id": "SOL-1", "opportunity": "OPP-1", "summary": "s", "depth": "sketch",
                        "feasibility": "high", "effort": "M", "evidence": ["EV-1"]}],
            assumptions=[
                {"id": "ASM-1", "parent": "SOL-1", "statement": "a", "type": "desirability",
                 "riskiest": True, "test": "t"},
                {"id": "ASM-2", "parent": "SOL-1", "statement": "b", "type": "viability",
                 "riskiest": True, "test": "t"},
            ])
        _, warnings = validate.check_tree(t, led)
        self.assertIn("MULTIPLE_RISKIEST", codes(warnings))

    def test_no_riskiest_warns(self):
        # The mirror of MULTIPLE_RISKIEST. "Exactly one" has two ways to fail and only one of
        # them was reported, so a design pass that named ten assumptions and ranked none of
        # them passed clean — the same shape as the inference blind spot.
        led = ledger([record()])
        t = tree(
            opportunities=[{"id": "OPP-1", "need": "n", "framing": "pain", "parent": "OUT-1",
                            "evidence": ["EV-1"], "confidence": "low"}],
            solutions=[{"id": "SOL-1", "opportunity": "OPP-1", "summary": "s", "depth": "design",
                        "feasibility": "high", "effort": "M", "evidence": ["EV-1"]}],
            assumptions=[
                {"id": "ASM-1", "parent": "SOL-1", "statement": "a", "type": "desirability",
                 "test": "t"},
                {"id": "ASM-2", "parent": "SOL-1", "statement": "b", "type": "viability",
                 "test": "t"},
            ])
        _, warnings = validate.check_tree(t, led)
        self.assertIn("NO_RISKIEST", codes(warnings))

    def test_no_riskiest_silent_when_there_are_no_assumptions(self):
        # A sketch-stage tree has no assumptions yet. Warning there would cry wolf at every run
        # before Gate 3 and train the reader to ignore the code that matters after it.
        led = ledger([record()])
        t = tree(
            opportunities=[{"id": "OPP-1", "need": "n", "framing": "pain", "parent": "OUT-1",
                            "evidence": ["EV-1"], "confidence": "low"}],
            solutions=[{"id": "SOL-1", "opportunity": "OPP-1", "summary": "s", "depth": "sketch",
                        "feasibility": "high", "effort": "M", "evidence": ["EV-1"]}])
        _, warnings = validate.check_tree(t, led)
        self.assertNotIn("NO_RISKIEST", codes(warnings))

    def test_exactly_one_riskiest_is_silent(self):
        led = ledger([record()])
        t = tree(
            opportunities=[{"id": "OPP-1", "need": "n", "framing": "pain", "parent": "OUT-1",
                            "evidence": ["EV-1"], "confidence": "low"}],
            solutions=[{"id": "SOL-1", "opportunity": "OPP-1", "summary": "s", "depth": "design",
                        "feasibility": "high", "effort": "M", "evidence": ["EV-1"]}],
            assumptions=[
                {"id": "ASM-1", "parent": "SOL-1", "statement": "a", "type": "desirability",
                 "riskiest": True, "test": "t"},
                {"id": "ASM-2", "parent": "SOL-1", "statement": "b", "type": "viability",
                 "test": "t"},
            ])
        _, warnings = validate.check_tree(t, led)
        self.assertNotIn("NO_RISKIEST", codes(warnings))
        self.assertNotIn("MULTIPLE_RISKIEST", codes(warnings))

    def test_bad_enum_value(self):
        t = tree(opportunities=[{"id": "OPP-1", "need": "n", "framing": "frustration",
                                 "parent": "OUT-1", "evidence": ["EV-1"], "confidence": "low"}])
        errors, _ = validate.check_tree(t, ledger([record()]))
        self.assertIn("BAD_ENUM", codes(errors))


class LabelTests(unittest.TestCase):
    """The diagram box is the only title the gate is shown, and it has never held one.

    All 65 nodes across the two runs in this repo's history exceed LABEL_MAX, so every node in
    every ost.md the PM has approved against ended in an ellipsis. The rule is the one place
    that can be noticed before the render.
    """

    def test_long_need_without_a_label_is_an_error(self):
        t = tree(opportunities=[{"id": "OPP-1", "need": "x" * 80, "framing": "need",
                                 "parent": "OUT-1", "confidence": "high", "evidence": ["EV-1"]}])
        errors, _ = validate.check_tree(t, ledger([record()]))
        self.assertIn("MISSING_SHORT_LABEL", codes(errors))

    def test_long_need_with_a_short_label_is_accepted(self):
        t = tree(opportunities=[{"id": "OPP-1", "need": "x" * 80, "label": "Short one",
                                 "framing": "need", "parent": "OUT-1", "confidence": "high",
                                 "evidence": ["EV-1"]}])
        errors, _ = validate.check_tree(t, ledger([record()]))
        self.assertNotIn("MISSING_SHORT_LABEL", codes(errors))

    def test_a_label_longer_than_the_limit_is_its_own_error(self):
        # Two codes, not one. A label that is itself truncated is a different mistake from an
        # absent one, and reporting it as MISSING_SHORT_LABEL would tell the author to add the
        # field they already added.
        t = tree(opportunities=[{"id": "OPP-1", "need": "x" * 80, "label": "y" * 80,
                                 "framing": "need", "parent": "OUT-1", "confidence": "high",
                                 "evidence": ["EV-1"]}])
        errors, _ = validate.check_tree(t, ledger([record()]))
        self.assertIn("LABEL_TOO_LONG", codes(errors))
        self.assertNotIn("MISSING_SHORT_LABEL", codes(errors))

    def test_a_short_need_needs_no_label(self):
        t = tree(opportunities=[{"id": "OPP-1", "need": "Short need", "framing": "need",
                                 "parent": "OUT-1", "confidence": "high", "evidence": ["EV-1"]}])
        errors, _ = validate.check_tree(t, ledger([record()]))
        self.assertNotIn("MISSING_SHORT_LABEL", codes(errors))

    def test_a_whitespace_only_label_counts_as_no_label(self):
        # The validator and the renderer each strip independently. They agree today; nothing
        # said so, and a label of spaces satisfying the rule while rendering as an ellipsis is
        # the same silent disagreement the shared LABEL_MAX exists to prevent.
        t = tree(opportunities=[{"id": "OPP-1", "need": "x" * 80, "label": "   ",
                                 "framing": "need", "parent": "OUT-1", "confidence": "high",
                                 "evidence": ["EV-1"]}])
        errors, _ = validate.check_tree(t, ledger([record()]))
        self.assertIn("MISSING_SHORT_LABEL", codes(errors))

    def test_a_flagged_node_is_charged_for_the_marker_in_its_box(self):
        # lines_for_graph draws "[!] " inside the box, after _label has already truncated. A
        # 60-character label on a flagged node therefore renders 64 characters wide — the
        # validator accepting a label the renderer will not draw whole.
        t = tree(opportunities=[{"id": "OPP-1", "need": "x" * 80, "label": "y" * 60,
                                 "framing": "need", "parent": "OUT-1", "confidence": "high",
                                 "evidence": [], "unsupported": True}])
        errors, _ = validate.check_tree(t, ledger())
        self.assertIn("LABEL_TOO_LONG", codes(errors))
        message = [e.message for e in errors if e.code == "LABEL_TOO_LONG"][0]
        self.assertIn("limit of 56", message)

    def test_an_unflagged_node_still_gets_the_whole_box(self):
        # The rejected alternative was to subtract the marker from LABEL_MAX for everybody,
        # which charges every unflagged node for a prefix it never gets and stops the constant
        # meaning the width of the box.
        t = tree(opportunities=[{"id": "OPP-1", "need": "x" * 80, "label": "y" * 60,
                                 "framing": "need", "parent": "OUT-1", "confidence": "high",
                                 "evidence": ["EV-1"]}])
        errors, _ = validate.check_tree(t, ledger([record()]))
        self.assertNotIn("LABEL_TOO_LONG", codes(errors))

    def test_the_missing_label_message_quotes_the_limit_that_applied(self):
        # An error quoting a limit the renderer did not use is worse than no error: it sends
        # the author to write a 60-character label that will still not fit.
        t = tree(opportunities=[{"id": "OPP-1", "need": "x" * 58, "framing": "need",
                                 "parent": "OUT-1", "confidence": "high", "evidence": [],
                                 "unsupported": True}])
        errors, _ = validate.check_tree(t, ledger())
        message = [e.message for e in errors if e.code == "MISSING_SHORT_LABEL"][0]
        self.assertIn("truncates at 56", message)
        self.assertNotIn("60", message)

    def test_a_long_outcome_statement_needs_a_label_too(self):
        # The outcome is the root box of the same diagram. Its call site is pinned here because
        # a rule wired to the children only would leave the most prominent node truncated.
        t = tree()
        t["outcome"]["statement"] = "s" * 80
        errors, _ = validate.check_tree(t, ledger())
        self.assertIn("MISSING_SHORT_LABEL", codes(errors))

    def test_a_long_solution_summary_needs_a_label_too(self):
        t = tree(opportunities=[{"id": "OPP-1", "need": "n", "framing": "pain", "parent": "OUT-1",
                                 "evidence": ["EV-1"], "confidence": "low"}],
                 solutions=[{"id": "SOL-1", "opportunity": "OPP-1", "summary": "s" * 80,
                             "depth": "sketch", "feasibility": "high", "effort": "M",
                             "evidence": ["EV-1"]}])
        errors, _ = validate.check_tree(t, ledger([record()]))
        self.assertIn("MISSING_SHORT_LABEL", codes(errors))


class TestCheckRun(unittest.TestCase):
    def test_combines_both(self):
        errors, _ = validate.check_run(tree(), ledger([record(url="")]), today=TODAY)
        self.assertIn("MISSING_URL", codes(errors))


class PiiInValues(unittest.TestCase):
    """The roles-only rule was enforced on field *names*. MCP sources deliver PII in values.

    Productboard's connector returns `customer` as
    "<email> @ <Company> (<domain>)" — one string fusing an external client's address to
    the account name. Dropped into `account` it passes FORBIDDEN_KEYS untouched, which is
    the same shape as every other check this project has found that could not fail: the
    rule guards the axis the previous source happened to use.
    """

    def test_email_in_a_value_is_an_error(self):
        errors, _ = validate.check_ledger(
            ledger([record(account="anna.lindqvist@example.com @ Brand A (brand-a.example)")]),
            TODAY)
        self.assertTrue(any(p.code == "PII_VALUE" for p in errors), errors)

    def test_account_without_an_email_passes(self):
        errors, _ = validate.check_ledger(
            ledger([record(account="Brand A (brand-a.example)")]), TODAY)
        self.assertFalse(any(p.code == "PII_VALUE" for p in errors), errors)

    def test_email_hidden_in_an_excerpt_is_caught(self):
        errors, _ = validate.check_ledger(
            ledger([record(excerpt="erik.nilsson@example.com asked for warehouse id")]), TODAY)
        self.assertTrue(any(p.code == "PII_VALUE" for p in errors), errors)

    def test_the_problem_names_the_field(self):
        errors, _ = validate.check_ledger(ledger([record(account="a@b.se @ B (b.se)")]), TODAY)
        msg = next(p.message for p in errors if p.code == "PII_VALUE")
        self.assertIn("account", msg)


class ProvenanceIsRequired(unittest.TestCase):
    """A verbatim or summary record must say who was speaking.

    `speaker_role` sat in the schema but not in its required list, so a record naming no
    speaker validated cleanly. In run B that was 51 records, 12 of them direct
    quotations with no indication whose words they were.
    """

    def test_verbatim_without_a_role_is_an_error(self):
        errors, _ = validate.check_ledger(
            ledger([record(kind="verbatim", speaker_role=None)]), today=TODAY)
        self.assertIn("MISSING_PROVENANCE", codes(errors))

    def test_summary_without_a_role_is_an_error(self):
        errors, _ = validate.check_ledger(
            ledger([record(kind="summary", speaker_role=None)]), today=TODAY)
        self.assertIn("MISSING_PROVENANCE", codes(errors))

    def test_artifact_has_no_speaker(self):
        errors, _ = validate.check_ledger(
            ledger([record(kind="artifact", speaker_role=None)]), today=TODAY)
        self.assertEqual(errors, [])

    def test_metric_has_no_speaker(self):
        errors, _ = validate.check_ledger(
            ledger([record(kind="metric", speaker_role=None)]), today=TODAY)
        self.assertEqual(errors, [])

    def test_a_role_present_is_silent(self):
        errors, _ = validate.check_ledger(
            ledger([record(kind="summary",
                           speaker_role="support engineer relaying client report")]),
            today=TODAY)
        self.assertEqual(errors, [])

    def test_whitespace_is_not_a_role(self):
        errors, _ = validate.check_ledger(
            ledger([record(kind="summary", speaker_role="   ")]), today=TODAY)
        self.assertIn("MISSING_PROVENANCE", codes(errors))

    def test_an_absent_key_reads_the_same_as_null(self):
        rec = record(kind="verbatim")
        rec.pop("speaker_role", None)
        errors, _ = validate.check_ledger(ledger([rec]), today=TODAY)
        self.assertIn("MISSING_PROVENANCE", codes(errors))

    def test_web_is_not_exempt(self):
        """The first draft of the design exempted market research. It would have left one
        source that could never fail this check — the shape the rule exists to remove."""
        errors, _ = validate.check_ledger(
            ledger([record(source="web", url="https://example.com/post",
                           kind="summary", speaker_role=None)]), today=TODAY)
        self.assertIn("MISSING_PROVENANCE", codes(errors))

    def test_an_unknown_kind_reports_only_the_kind(self):
        """A typo'd kind is one problem, not two. The exemption is an allowlist so a record
        whose kind is already being rejected does not also collect a provenance error."""
        errors, _ = validate.check_ledger(
            ledger([record(kind="anecdote", speaker_role=None)]), today=TODAY)
        self.assertIn("UNKNOWN_KIND", codes(errors))
        self.assertNotIn("MISSING_PROVENANCE", codes(errors))

    def test_unknown_is_not_a_role(self):
        errors, _ = validate.check_ledger(
            ledger([record(kind="verbatim", speaker_role="unknown")]), today=TODAY)
        self.assertIn("MISSING_PROVENANCE", codes(errors))

    def test_na_is_not_a_role_regardless_of_case(self):
        errors, _ = validate.check_ledger(
            ledger([record(kind="verbatim", speaker_role="N/A")]), today=TODAY)
        self.assertIn("MISSING_PROVENANCE", codes(errors))

    def test_tbd_is_not_a_role_even_with_padding(self):
        errors, _ = validate.check_ledger(
            ledger([record(kind="verbatim", speaker_role=" TBD ")]), today=TODAY)
        self.assertIn("MISSING_PROVENANCE", codes(errors))

    def test_a_real_role_is_not_caught_by_the_placeholder_list(self):
        """`na` and `-` are placeholders on their own and nothing more. Matched as substrings
        they would reject most of the role vocabulary — "account manager", "e-commerce lead"."""
        errors, _ = validate.check_ledger(
            ledger([record(kind="verbatim", speaker_role="e-commerce account manager")]),
            today=TODAY)
        self.assertEqual(errors, [])

    def test_the_message_echoes_the_rejected_value(self):
        errors, _ = validate.check_ledger(
            ledger([record(kind="verbatim", speaker_role="unknown")]), today=TODAY)
        msg = next(p.message for p in errors if p.code == "MISSING_PROVENANCE")
        self.assertIn("unknown", msg)


class Grandfathering(unittest.TestCase):
    """A run may declare rules it predates. It may never do so quietly.

    A silent exemption is the same defect MISSING_PROVENANCE was written to fix: something
    that looks clean because nothing was asked of it.
    """

    def problems(self):
        return [validate.Problem("MISSING_PROVENANCE", "EV-1: no speaker"),
                validate.Problem("MISSING_PROVENANCE", "EV-2: no speaker"),
                validate.Problem("MISSING_URL", "EV-3: no url")]

    def test_a_listed_code_moves_out_of_errors(self):
        errors, _, _, _ = validate.grandfather(self.problems(), [], ["MISSING_PROVENANCE"])
        self.assertEqual(codes(errors), {"MISSING_URL"})

    def test_a_listed_code_arrives_in_warnings(self):
        _, warnings, _, _ = validate.grandfather(self.problems(), [], ["MISSING_PROVENANCE"])
        self.assertEqual(len(warnings), 2)
        # Problem carries only code and message — code is the caller's only machine-readable
        # handle on which rule got exempted. A constant like Problem("GRANDFATHERED", ...)
        # would pass the count check above while destroying that.
        self.assertEqual([w.code for w in warnings], ["MISSING_PROVENANCE"] * 2)

    def test_only_the_downgraded_problems_are_tagged(self):
        """The tag marks an exemption. Put it on a warning nobody exempted and the output
        claims a decision that was never taken.

        The previous version of this test passed no prior warnings, so `all(...)` ranged over
        exactly the problems it was checking and could not tell "downgraded problems are
        tagged" from "everything in the output is tagged".
        """
        prior = [validate.Problem("STALE_EXPORT", "EV-9: old")]
        _, warnings, _, _ = validate.grandfather(self.problems(), prior, ["MISSING_PROVENANCE"])
        tagged = [w for w in warnings if "[grandfathered]" in w.message]
        self.assertEqual(len(tagged), 2)
        self.assertEqual([w.code for w in tagged], ["MISSING_PROVENANCE"] * 2)
        self.assertNotIn("[grandfathered]", warnings[0].message)
        self.assertTrue(all(w.message.endswith(" [grandfathered]") for w in tagged))

    def test_the_suppressed_count_is_reported(self):
        _, _, suppressed, _ = validate.grandfather(self.problems(), [], ["MISSING_PROVENANCE"])
        self.assertEqual(suppressed, {"MISSING_PROVENANCE": 2})

    def test_an_unlisted_code_is_untouched(self):
        errors, warnings, suppressed, _ = validate.grandfather(self.problems(), [], ["BAD_DATE"])
        self.assertEqual(len(errors), 3)
        self.assertEqual(warnings, [])
        self.assertEqual(suppressed, {})

    def test_no_rules_changes_nothing(self):
        errors, warnings, suppressed, _ = validate.grandfather(self.problems(), [], [])
        self.assertEqual(len(errors), 3)
        self.assertEqual(suppressed, {})

    def test_none_is_treated_as_empty(self):
        errors, _, suppressed, _ = validate.grandfather(self.problems(), [], None)
        self.assertEqual(len(errors), 3)
        self.assertEqual(suppressed, {})

    def test_existing_warnings_are_kept(self):
        prior = [validate.Problem("STALE_EXPORT", "EV-9: old")]
        _, warnings, _, _ = validate.grandfather(self.problems(), prior, ["MISSING_PROVENANCE"])
        self.assertIn("STALE_EXPORT", codes(warnings))
        self.assertEqual(len(warnings), 3)
        # Pins position, not just membership: `downgraded + warnings` would pass the two
        # assertions above just as well.
        self.assertEqual(warnings[0].code, "STALE_EXPORT")

    def test_caller_owned_lists_are_not_mutated(self):
        # errors and warnings belong to the caller (check_run's return value). An in-place
        # append or removal — `warnings.extend(downgraded)` instead of `warnings + downgraded`
        # reads identically in every test above but corrupts whatever the caller held a
        # reference to.
        errors_in = self.problems()
        errors_before = list(errors_in)
        warnings_in = [validate.Problem("STALE_EXPORT", "EV-9: old")]
        warnings_before = list(warnings_in)

        returned_errors, returned_warnings, _, _ = validate.grandfather(
            errors_in, warnings_in, ["MISSING_PROVENANCE"])

        self.assertEqual(errors_in, errors_before)
        self.assertEqual(warnings_in, warnings_before)
        # Freshness, not just non-mutation: an early `return errors, warnings, {}` on the
        # no-rules path would leave the caller's lists untouched (passing the two checks
        # above) while handing back aliases to them instead of new lists.
        self.assertIsNot(returned_errors, errors_in)
        self.assertIsNot(returned_warnings, warnings_in)

    def test_caller_owned_lists_are_fresh_on_the_no_rules_path(self):
        # The no-rules path is exactly where a short-circuit ("nothing to do, hand back what
        # I was given") is tempting and where it would silently start aliasing.
        errors_in = self.problems()
        warnings_in = [validate.Problem("STALE_EXPORT", "EV-9: old")]

        returned_errors, returned_warnings, _, _ = validate.grandfather(errors_in, warnings_in, [])

        self.assertIsNot(returned_errors, errors_in)
        self.assertIsNot(returned_warnings, warnings_in)

    def test_pii_value_cannot_be_grandfathered(self):
        """A run may honestly predate a quality rule. It has no standing to waive a
        customer's privacy on that customer's behalf."""
        problems = [validate.Problem("PII_VALUE", "EV-1: contains an email address")]
        errors, _, _, _ = validate.grandfather(problems, [], ["PII_VALUE"])
        self.assertEqual(codes(errors), {"PII_VALUE"})

    def test_pii_value_exemption_attempt_is_reported_as_refused(self):
        problems = [validate.Problem("PII_VALUE", "EV-1: contains an email address")]
        _, _, _, refused = validate.grandfather(problems, [], ["PII_VALUE"])
        self.assertEqual(refused, ["PII_VALUE"])

    def test_forbidden_code_alongside_a_legitimate_one_still_exempts_the_latter(self):
        problems = self.problems() + [
            validate.Problem("PII_VALUE", "EV-4: contains an email address")]
        errors, warnings, suppressed, refused = validate.grandfather(
            problems, [], ["PII_VALUE", "MISSING_PROVENANCE"])
        self.assertEqual(codes(errors), {"PII_VALUE", "MISSING_URL"})
        self.assertEqual(suppressed, {"MISSING_PROVENANCE": 2})
        self.assertEqual(refused, ["PII_VALUE"])

    def test_refused_is_empty_when_nothing_forbidden_was_listed(self):
        _, _, _, refused = validate.grandfather(self.problems(), [], ["MISSING_PROVENANCE"])
        self.assertEqual(refused, [])

    def test_a_run_listing_only_forbidden_codes_suppresses_nothing(self):
        problems = [validate.Problem("PII_FIELD", "EV-1: field 'email' may name an individual"),
                    validate.Problem("PII_VALUE", "EV-2: contains an email address")]
        errors, warnings, suppressed, refused = validate.grandfather(
            problems, [], ["PII_FIELD", "PII_VALUE"])
        self.assertEqual(len(errors), 2)
        self.assertEqual(suppressed, {})
        self.assertEqual(refused, ["PII_FIELD", "PII_VALUE"])


class DispositionTests(unittest.TestCase):
    """Once design-depth solutioning has run, every opportunity must say what happened to it."""

    def _tree(self, disposition=None, depth="design"):
        o = {"id": "OPP-1", "parent": "OUT-1", "need": "n", "framing": "need",
             "confidence": "high", "evidence": ["EV-1"]}
        if disposition is not None:
            o["disposition"] = disposition
        return {
            "run": "demo",
            "outcome": {"id": "OUT-1", "statement": "s", "metric": "m"},
            "opportunities": [o],
            "solutions": [{"id": "SOL-1", "opportunity": "OPP-1", "summary": "s",
                           "depth": depth, "feasibility": "high", "effort": "M",
                           "evidence": ["EV-1"]}],
            "assumptions": [],
        }

    def test_a_sketch_only_tree_needs_no_disposition(self):
        errors, _ = validate.check_dispositions(self._tree(depth="sketch"))
        self.assertEqual(errors, [])

    def test_design_depth_without_a_disposition_is_an_error(self):
        errors, _ = validate.check_dispositions(self._tree())
        self.assertEqual([e.code for e in errors], ["MISSING_DISPOSITION"])

    def test_the_error_names_the_opportunity(self):
        errors, _ = validate.check_dispositions(self._tree())
        self.assertIn("OPP-1", errors[0].message)

    def test_a_valid_disposition_is_silent(self):
        errors, _ = validate.check_dispositions(self._tree(disposition="shortlisted"))
        self.assertEqual(errors, [])

    def test_an_unknown_disposition_is_rejected(self):
        errors, _ = validate.check_dispositions(self._tree(disposition="maybe"))
        self.assertEqual([e.code for e in errors], ["UNKNOWN_DISPOSITION"])

    def test_a_blank_disposition_does_not_satisfy_the_rule(self):
        # A required field is a field somebody will fill with anything.
        errors, _ = validate.check_dispositions(self._tree(disposition="   "))
        self.assertEqual([e.code for e in errors], ["MISSING_DISPOSITION"])

    def test_a_design_tree_with_nothing_shortlisted_is_an_error(self):
        errors, _ = validate.check_dispositions(self._tree(disposition="declined"))
        self.assertEqual([e.code for e in errors], ["NOTHING_SHORTLISTED"])

    def test_check_run_calls_it(self):
        # A rule nothing dispatches is the defect this project keeps finding. validate_run.py
        # calls check_run and nothing else, so an unwired rule would pass its own tests forever.
        errors, _ = validate.check_run(self._tree(), ledger([record()]), today=TODAY)
        self.assertIn("MISSING_DISPOSITION", codes(errors))


class GapDispositionTests(unittest.TestCase):
    """A research finding that reached no opportunity, and nothing noticed."""

    TREE = {"run": "demo", "outcome": {"id": "OUT-1", "statement": "s", "metric": "m"},
            "opportunities": [{"id": "OPP-1", "parent": "OUT-1", "need": "n",
                               "framing": "need", "confidence": "high", "evidence": ["EV-1"]}],
            "solutions": [], "assumptions": []}

    def _gaps(self, **over):
        g = {"id": "GAP-1", "statement": "no onsite event stream", "evidence": ["EV-88"]}
        g.update(over)
        return {"gaps": [g]}

    def test_a_gap_mapped_to_an_opportunity_is_silent(self):
        errors, _ = validate.check_gaps(self._gaps(opportunity="OPP-1"), self.TREE)
        self.assertEqual(errors, [])

    def test_a_gap_with_a_declined_reason_is_silent(self):
        errors, _ = validate.check_gaps(
            self._gaps(declined_reason="out of the brief's scope"), self.TREE)
        self.assertEqual(errors, [])

    def test_a_gap_with_neither_is_an_error(self):
        errors, _ = validate.check_gaps(self._gaps(), self.TREE)
        self.assertEqual([e.code for e in errors], ["UNDISPOSED_GAP"])

    def test_the_error_quotes_the_gap_statement(self):
        errors, _ = validate.check_gaps(self._gaps(), self.TREE)
        self.assertIn("no onsite event stream", errors[0].message)

    def test_a_gap_pointing_at_a_missing_opportunity_is_an_error(self):
        errors, _ = validate.check_gaps(self._gaps(opportunity="OPP-99"), self.TREE)
        self.assertEqual([e.code for e in errors], ["UNKNOWN_GAP_OPPORTUNITY"])

    def test_a_blank_declined_reason_does_not_dispose_of_a_gap(self):
        errors, _ = validate.check_gaps(self._gaps(declined_reason="  "), self.TREE)
        self.assertEqual([e.code for e in errors], ["UNDISPOSED_GAP"])

    def test_no_gaps_file_is_not_an_error(self):
        # Absent research is a different finding, reported elsewhere.
        errors, _ = validate.check_gaps(None, self.TREE)
        self.assertEqual(errors, [])

    def test_every_undisposed_gap_is_named_not_just_the_first(self):
        # Reporting one at a time turns a six-gap review into six round trips.
        gaps = {"gaps": [{"id": "GAP-1", "statement": "a", "evidence": ["EV-1"]},
                         {"id": "GAP-2", "statement": "b", "evidence": ["EV-2"]}]}
        errors, _ = validate.check_gaps(gaps, self.TREE)
        self.assertEqual([e.code for e in errors], ["UNDISPOSED_GAP", "UNDISPOSED_GAP"])

    def test_check_run_calls_it(self):
        # Task 12 gates this with a checklist line. A checklist item an agent ticks is not a
        # check; validate_run.py calls check_run, so the rule has to be reachable from there.
        gaps = {"gaps": [{"id": "GAP-1", "statement": "no onsite event stream",
                          "evidence": ["EV-1"]}]}
        errors, _ = validate.check_run(self.TREE, ledger([record()]), today=TODAY, gaps=gaps)
        self.assertIn("UNDISPOSED_GAP", codes(errors))

    def test_check_run_without_gaps_is_unchanged(self):
        errors, _ = validate.check_run(self.TREE, ledger([record()]), today=TODAY)
        self.assertNotIn("UNDISPOSED_GAP", codes(errors))


class LocalRefTests(unittest.TestCase):
    """A record may cite an online original or a dropped file. Never neither.

    And a `local_ref` belongs only on a record that was read from a file. Without that
    coupling the field is an unconstrained opt-out from MISSING_URL: any collector that
    cannot build a resolvable url sets `url: null`, names a file it never opened, and
    validates clean.
    """

    def local(self, **over):
        base = dict(source="local", access_mode="file", export_date="2026-08-10",
                    url=None, local_ref="interviews-q2.pdf")
        base.update(over)
        return record(**base)

    def test_a_canonical_local_record_is_completely_clean(self):
        # Zero problems, not merely no MISSING_URL — what test_valid_record_is_silent asserts
        # for the ordinary shape. A future rule that incidentally rejects source "local" would
        # otherwise slip past every code-specific assertion in this class.
        errors, warnings = validate.check_ledger(ledger([self.local()]), today=TODAY)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_a_known_source_read_from_a_file_is_clean(self):
        # Decision 4: a manifest entry may name a known source, and that source's own adapter
        # still governs its field mapping. Such a record legitimately carries source "gdrive",
        # access_mode "file" and a local_ref, so the coupling rule keys on access_mode alone.
        errors, warnings = validate.check_ledger(
            ledger([self.local(source="gdrive")]), today=TODAY)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_local_ref_alone_satisfies_the_citation_requirement(self):
        self.assertNotIn("MISSING_URL", codes(validate.check_ledger(
            ledger([self.local()]), today=TODAY)[0]))

    def test_a_local_ref_outside_file_mode_is_an_error(self):
        # The hole this closes: an mcp record with url null and any local_ref collected zero
        # problems, and Task 5 would then excuse it from the audit sample for being url-less.
        self.assertIn("LOCAL_REF_WITHOUT_FILE_MODE", codes(validate.check_ledger(
            ledger([record(url=None, local_ref="x")]), today=TODAY)[0]))

    def test_a_stray_local_ref_is_an_error_even_when_the_url_resolves(self):
        # Nothing read a file, so there is no file to name — the field is wrong for the record
        # whether or not the citation happens to resolve.
        self.assertIn("LOCAL_REF_WITHOUT_FILE_MODE", codes(validate.check_ledger(
            ledger([record(local_ref="x")]), today=TODAY)[0]))

    def test_a_whitespace_only_local_ref_is_not_a_local_ref_at_all(self):
        self.assertNotIn("LOCAL_REF_WITHOUT_FILE_MODE", codes(validate.check_ledger(
            ledger([record(local_ref="   ")]), today=TODAY)[0]))

    def test_a_malformed_url_still_fails_even_with_a_local_ref(self):
        # Otherwise local_ref becomes a way to smuggle a broken citation past the check:
        # set both, and the url stops being read at all.
        self.assertIn("MISSING_URL", codes(validate.check_ledger(
            ledger([self.local(url="interviews-q2.pdf")]), today=TODAY)[0]))

    def test_a_whitespace_only_local_ref_does_not_count(self):
        self.assertIn("MISSING_URL", codes(validate.check_ledger(
            ledger([self.local(local_ref="   ")]), today=TODAY)[0]))

    def test_both_url_and_local_ref_is_legitimate(self):
        # An export of something online: local_ref is the file read, url is what a reader opens.
        self.assertNotIn("MISSING_URL", codes(validate.check_ledger(
            ledger([self.local(url="https://example.com/doc")]), today=TODAY)[0]))

    def test_local_is_a_known_source(self):
        self.assertNotIn("UNKNOWN_SOURCE", codes(validate.check_ledger(
            ledger([self.local()]), today=TODAY)[0]))


class LocalRefsAgainstManifestTests(unittest.TestCase):
    """A citation naming a file the run never declared is a fabrication."""

    def rec(self, name):
        return record(source="local", access_mode="file", export_date="2026-08-10",
                      url=None, local_ref=name)

    def test_a_declared_file_is_clean(self):
        errors, _ = validate.check_local_refs(ledger([self.rec("a.pdf")]), {"a.pdf"})
        self.assertEqual(errors, [])

    def test_an_undeclared_file_is_an_error(self):
        errors, _ = validate.check_local_refs(ledger([self.rec("ghost.pdf")]), set())
        self.assertIn("UNKNOWN_LOCAL_REF", codes(errors))

    def test_no_manifest_at_all_does_not_excuse_a_local_ref(self):
        # The run that dropped no files is exactly the run where a fabricated local_ref
        # would appear — so "there is no manifest" cannot mean "check nothing".
        errors, _ = validate.check_local_refs(ledger([self.rec("ghost.pdf")]), None)
        self.assertIn("UNKNOWN_LOCAL_REF", codes(errors))
        self.assertIn("no input manifest at all", errors[0].message)

    def test_an_unreadable_manifest_is_not_reported_as_an_absent_one(self):
        # Both states leave `declared` None, and the message for the absent one is a lie about
        # the unreadable one: it tells a PM who declared the file and typo'd a comma that
        # nothing ever declared it, sending them to re-drop files rather than to the syntax
        # error one line down. Failing is right; that sentence is not.
        errors, _ = validate.check_local_refs(
            ledger([self.rec("a.pdf")]), None, manifest_unreadable=True)
        self.assertIn("UNKNOWN_LOCAL_REF", codes(errors))
        self.assertNotIn("no input manifest at all", errors[0].message)
        self.assertIn("could not be read", errors[0].message)

    # One filename, two spellings: NFC carries the e-acute as a single code point, NFD as
    # "e" plus a combining accent. Built rather than typed, because the difference between
    # them is invisible in a rendered source file -- which is why the bug reached a PM.
    NFC = unicodedata.normalize("NFC", "caf\u00e9.pdf")
    NFD = unicodedata.normalize("NFD", "caf\u00e9.pdf")

    def test_the_two_spellings_really_are_different_strings(self):
        # Without this, a mistake that made both constants identical would leave the two tests
        # below passing while comparing a name against itself.
        self.assertNotEqual(self.NFC, self.NFD)

    def test_a_decomposed_citation_matches_a_composed_declaration(self):
        # macOS normalises filenames on the filesystem and a hand-edited JSON carries whatever
        # the editor produced. The file opens fine under the cited name while the gate says the
        # manifest does not declare it, so the PM sees two identical strings and no way in.
        errors, _ = validate.check_local_refs(ledger([self.rec(self.NFD)]), {self.NFC})
        self.assertEqual(errors, [])

    def test_a_composed_citation_matches_a_decomposed_declaration(self):
        errors, _ = validate.check_local_refs(ledger([self.rec(self.NFC)]), {self.NFD})
        self.assertEqual(errors, [])

    def test_normalising_is_not_case_folding(self):
        # A real trade-off, deliberately not taken: two spellings of one character are the same
        # file, and A.pdf and a.pdf are two names the PM may have meant to keep apart.
        errors, _ = validate.check_local_refs(ledger([self.rec("A.pdf")]), {"a.pdf"})
        self.assertIn("UNKNOWN_LOCAL_REF", codes(errors))

    def test_a_run_with_no_manifest_and_no_local_refs_is_clean(self):
        # The ordinary run must not start failing because a feature it does not use has
        # no file on disk.
        errors, _ = validate.check_local_refs(ledger([record()]), None)
        self.assertEqual(errors, [])

    def test_a_record_without_a_local_ref_is_not_checked(self):
        errors, _ = validate.check_local_refs(ledger([record()]), set())
        self.assertEqual(errors, [])

    def test_check_run_calls_it(self):
        # The same hazard the two classes above guard: validate_run.py calls check_run and
        # nothing else, so a rule left undispatched would pass its own tests forever.
        errors, _ = validate.check_run(
            tree(), ledger([self.rec("ghost.pdf")]), today=TODAY, declared_files=set())
        self.assertIn("UNKNOWN_LOCAL_REF", codes(errors))


class DispatchRecordTests(unittest.TestCase):
    """Two ledgers know which input files were read; they must agree.

    `state.json.input_files_dispatched` is what a later round reads to decide which dropped
    files still need collecting. The skill has always said to write it after each collector
    returns, and nothing read it — so in run A round 1 all eight files were collected,
    156 records carried a `local_ref`, and the record stayed `{}`. A round 2 would have
    re-read every file at full cost with nothing to notice.

    Only one direction is checkable here, and the uncheckable one is the worse of the two.
    Records-without-a-record wastes money and is visible below. A file wrongly marked
    dispatched — a collector that failed, recorded anyway — is never retried, and cannot be
    told apart from a collector that legitimately found nothing. That half stays with the
    skill's "write the record after the collector returns, not before".
    """

    def rec(self, name):
        return record(source="local", access_mode="file", export_date="2026-08-10",
                      url=None, local_ref=name)

    def dispatched(self, *names):
        return {n: {"rounds": [1], "entry": {"filename": n}} for n in names}

    def test_a_collected_file_recorded_as_dispatched_is_clean(self):
        errors, _ = validate.check_dispatch_record(
            ledger([self.rec("a.pdf")]), self.dispatched("a.pdf"))
        self.assertEqual(errors, [])

    def test_a_collected_file_missing_from_the_record_is_an_error(self):
        errors, _ = validate.check_dispatch_record(ledger([self.rec("a.pdf")]), {})
        self.assertIn("DISPATCH_RECORD_MISSING", codes(errors))
        self.assertIn("a.pdf", errors[0].message)

    def test_the_frontend_tco_shape_fails(self):
        # The exact state this rule was written for: several files collected, record empty.
        errors, _ = validate.check_dispatch_record(
            ledger([self.rec("a.pdf"), self.rec("b.txt"), self.rec("c.md")]), {})
        self.assertEqual(len(errors), 3)

    def test_one_file_is_reported_once_however_many_records_cite_it(self):
        # 156 records over 8 files must not produce 156 lines. The unit of the failure is the
        # file nobody recorded, not each record that proves it was read.
        errors, _ = validate.check_dispatch_record(
            ledger([self.rec("a.pdf"), self.rec("a.pdf"), self.rec("a.pdf")]), {})
        self.assertEqual(len(errors), 1)

    def test_a_dispatched_file_that_produced_no_records_is_clean(self):
        # A collector may legitimately find nothing. This is the direction the check cannot
        # police, and asserting it stays silent is what keeps the check from growing into the
        # half it has no evidence for.
        errors, _ = validate.check_dispatch_record(ledger([record()]), self.dispatched("a.pdf"))
        self.assertEqual(errors, [])

    def test_a_record_without_a_local_ref_is_not_checked(self):
        errors, _ = validate.check_dispatch_record(ledger([record()]), {})
        self.assertEqual(errors, [])

    def test_an_absent_state_is_silent_rather_than_double_reported(self):
        # `None` means no state.json, or one that would not parse. validate_run.py already
        # reports that, and it is the cause of this symptom — repeating it per file would bury
        # the one line that explains the wall.
        errors, _ = validate.check_dispatch_record(ledger([self.rec("a.pdf")]), None)
        self.assertEqual(errors, [])

    # Same NFC hazard as the manifest check: macOS composes on the filesystem while a
    # hand-edited state.json carries whatever the editor produced. Built rather than typed,
    # because the difference is invisible in a rendered source file.
    NFC = unicodedata.normalize("NFC", "café.pdf")
    NFD = unicodedata.normalize("NFD", "café.pdf")

    def test_the_two_spellings_really_are_different_strings(self):
        # Without this, a mistake collapsing the constants would leave both tests below
        # passing while comparing a name against itself.
        self.assertNotEqual(self.NFC, self.NFD)

    def test_a_decomposed_citation_matches_a_composed_dispatch_record(self):
        errors, _ = validate.check_dispatch_record(
            ledger([self.rec(self.NFD)]), self.dispatched(self.NFC))
        self.assertEqual(errors, [])

    def test_a_composed_citation_matches_a_decomposed_dispatch_record(self):
        # The mirror, and the one that matters: normalising only the ledger side passes the
        # test above and fails this one. A mutation run found exactly that hole.
        errors, _ = validate.check_dispatch_record(
            ledger([self.rec(self.NFC)]), self.dispatched(self.NFD))
        self.assertEqual(errors, [])

    def test_check_run_calls_it(self):
        # validate_run.py calls check_run and nothing else, so a rule left undispatched would
        # pass every test above forever while checking nothing in any real run.
        errors, _ = validate.check_run(
            tree(), ledger([self.rec("a.pdf")]), today=TODAY,
            declared_files={"a.pdf"}, dispatched={})
        self.assertIn("DISPATCH_RECORD_MISSING", codes(errors))

    def test_check_run_defaults_to_silent_when_no_state_is_passed(self):
        # Every existing caller omits the argument; none of them may start failing.
        errors, _ = validate.check_run(
            tree(), ledger([self.rec("a.pdf")]), today=TODAY, declared_files={"a.pdf"})
        self.assertNotIn("DISPATCH_RECORD_MISSING", codes(errors))




class RecordSchemaParityTests(unittest.TestCase):
    """`RECORD_REQUIRED` must be exactly what the record contract requires.

    `evidence-record.schema.json` is the collectors' structured-output contract, and nothing in
    this repo validates against it at runtime — the standard-library rule keeps a JSON Schema
    implementation out, deliberately. That leaves this validator as the only backstop, and a
    backstop that has drifted from the contract it backs up is precisely the defect this project
    keeps finding: a check that cannot fail. Read here and never at runtime.

    Add a required field to the schema and this test fails until the validator enforces it.
    """

    def setUp(self):
        self.schema = json.loads(
            (REPO / "schema" / "evidence-record.schema.json").read_text(encoding="utf-8"))

    def test_record_required_is_the_schemas_required_list(self):
        required = set(self.schema["properties"]["records"]["items"]["required"])
        self.assertEqual(set(validate.RECORD_REQUIRED), required)

    def test_every_required_field_is_a_declared_property(self):
        # A required field the schema does not define would be unfillable by a conforming
        # collector: the validator would demand what the contract forbids.
        properties = set(self.schema["properties"]["records"]["items"]["properties"])
        self.assertLessEqual(set(validate.RECORD_REQUIRED), properties)

    def test_voices_is_the_schemas_voice_enum(self):
        # Same defect as an unenforced RECORD_REQUIRED, one field over: VOICES and the schema's
        # voice.enum are two hand-typed lists of the same five values, free to drift apart the
        # first time one of them gains a sixth without the other.
        enum = self.schema["properties"]["records"]["items"]["properties"]["voice"]["enum"]
        self.assertEqual(validate.VOICES, set(enum))


class SketchSchemaParityTests(unittest.TestCase):
    """The sketch contract must not forbid the field `check_label` demands.

    `solution-sketch.schema.json` is the sketcher's structured-output contract and sets
    `additionalProperties: false`, so a field it does not declare is a field the subagent cannot
    return. `label` was enforced on every solution before the contract carried it — 65 errors
    across the two runs, on a field the tool layer rejected — which is enforcement *instead of*
    instruction, the inversion this whole branch exists to correct.

    Bound to the validator's behaviour rather than to `LABEL_MAX`. The number the schema may
    promise is the limit `check_label` applies to a **solution**, and that equals `LABEL_MAX`
    only for as long as `lines_for_graph` draws its `[!] ` marker on opportunity boxes alone. A
    test that echoed the constant would still pass on the day a solution starts sharing its box
    with the marker — the day the contract would begin accepting labels the validator rejects.
    """

    def setUp(self):
        self.item = json.loads(
            (REPO / "schema" / "solution-sketch.schema.json").read_text(encoding="utf-8")
        )["properties"]["sketches"]["items"]

    def solution(self, label):
        """A sketch merged into the tree as the run skill says to merge it, label and all."""
        return tree(solutions=[{"id": "SOL-1", "opportunity": "OPP-1", "summary": "s" * 300,
                                "label": label, "depth": "sketch", "feasibility": "high",
                                "effort": "M", "evidence": ["EV-1"]}],
                    opportunities=[{"id": "OPP-1", "need": "n", "label": "Reorder blind",
                                    "framing": "pain", "parent": "OUT-1", "confidence": "high",
                                    "evidence": ["EV-1"]}])

    def check(self, label):
        errors, _ = validate.check_tree(self.solution(label), ledger([record()]))
        return codes(errors)

    def test_the_contract_declares_a_label_at_all(self):
        # The defect itself: additionalProperties is false, so an undeclared `label` is one a
        # conforming sketcher may not send, while MISSING_SHORT_LABEL fails the run without it.
        self.assertIn("label", self.item["properties"])

    def test_a_label_is_optional(self):
        # A short summary needs none, and requiring one would make the contract stricter than
        # the rule — the same drift as this class's subject, pointing the other way.
        self.assertNotIn("label", self.item["required"])

    def test_a_label_at_the_contracts_maximum_survives_the_validator(self):
        # The direction that matters: everything the schema accepts, check_tree must accept.
        self.assertNotIn("LABEL_TOO_LONG",
                         self.check("y" * self.item["properties"]["label"]["maxLength"]))

    def test_one_character_more_is_refused_by_the_validator(self):
        # And the other direction, so the maximum is the exact ceiling rather than any number
        # below it. Without this, a maxLength of 1 would pass the test above.
        self.assertIn("LABEL_TOO_LONG",
                      self.check("y" * (self.item["properties"]["label"]["maxLength"] + 1)))


class AmendmentCompletenessTests(unittest.TestCase):
    """`amended` alone is an unauditable claim.

    It says the excerpt was rewritten and gives the reader no way to see what it was rewritten
    from, or why. Ten records were amended by hand in one run before any tool existed to do it;
    this is the invariant that stops the next hand-edit landing half-done.
    """

    def record(self, **fields):
        base = {
            "id": "EV-1", "source": "jira", "access_mode": "mcp", "source_ref": "PROJ-1",
            "url": "https://jira.example.com/browse/PROJ-1", "date": "2026-03-04",
            "retrieved": "2026-08-11", "excerpt": "it broke", "kind": "verbatim",
            "speaker_role": "wholesale ops lead", "voice": "customer",
        }
        base.update(fields)
        return base

    def check(self, rec):
        return validate.check_ledger({"records": [rec], "inference": []},
                                     today=date(2026, 8, 11))

    def codes(self, rec):
        errors, _ = self.check(rec)
        return [e.code for e in errors]

    def test_an_unamended_record_is_silent(self):
        self.assertEqual(self.codes(self.record()), [])

    def test_amended_without_a_reason_is_an_error(self):
        codes = self.codes(self.record(
            amended="2026-09-03", excerpt_before_amendment="it broke badly"))
        self.assertIn("INCOMPLETE_AMENDMENT", codes)

    def test_amended_without_the_previous_excerpt_is_an_error(self):
        codes = self.codes(self.record(
            amended="2026-09-03", amendment_reason="paraphrase drift, audit seed x"))
        self.assertIn("INCOMPLETE_AMENDMENT", codes)

    def test_a_complete_amendment_is_silent(self):
        self.assertEqual(self.codes(self.record(
            amended="2026-09-03",
            amendment_reason="paraphrase drift found at the summary-stage audit",
            excerpt_before_amendment="it broke badly")), [])

    def test_a_blank_reason_counts_as_absent(self):
        # Same rule as MISSING_REQUIRED_FIELD above: a field somebody filled with nothing
        # leaves the record exactly as unauditable as one they left out.
        codes = self.codes(self.record(
            amended="2026-09-03", amendment_reason="   ",
            excerpt_before_amendment="it broke badly"))
        self.assertIn("INCOMPLETE_AMENDMENT", codes)

    def test_a_blank_previous_excerpt_counts_as_absent(self):
        codes = self.codes(self.record(
            amended="2026-09-03", amendment_reason="drift",
            excerpt_before_amendment=""))
        self.assertIn("INCOMPLETE_AMENDMENT", codes)

    def test_a_malformed_amended_date_is_an_error(self):
        codes = self.codes(self.record(
            amended="3rd September", amendment_reason="drift",
            excerpt_before_amendment="it broke badly"))
        self.assertIn("MALFORMED_AMENDED_DATE", codes)

    def test_a_field_other_than_the_excerpt_may_carry_the_previous_value(self):
        # The ledger's convention is one `<field>_before_amendment` per field corrected, and
        # Run A carries date_, kind_ and speaker_role_ variants alongside excerpt_.
        # Written to demand `excerpt_before_amendment` specifically, this rule errored on
        # EV-6 — a complete amendment of `kind`, recorded exactly as the run's convention says.
        self.assertEqual(self.codes(self.record(
            kind="summary", amended="2026-09-03",
            amendment_reason="filed as artifact, which is an escape hatch from attribution",
            kind_before_amendment="artifact")), [])

    def test_a_stamp_with_no_previous_value_at_all_is_still_an_error(self):
        # The half that must survive widening the rule: some record of what changed is
        # required, and "any field ending _before_amendment" must not decay into "nothing".
        codes = self.codes(self.record(
            amended="2026-09-03", amendment_reason="examined and kept as filed"))
        self.assertIn("INCOMPLETE_AMENDMENT", codes)

    def test_a_blank_previous_value_does_not_satisfy_the_rule(self):
        codes = self.codes(self.record(
            amended="2026-09-03", amendment_reason="drift", kind_before_amendment="  "))
        self.assertIn("INCOMPLETE_AMENDMENT", codes)

    def test_the_message_names_the_record_and_what_is_missing(self):
        errors, _ = self.check(self.record(
            amended="2026-09-03", excerpt_before_amendment="it broke badly"))
        message = next(e.message for e in errors if e.code == "INCOMPLETE_AMENDMENT")
        self.assertIn("EV-1", message)
        self.assertIn("amendment_reason", message)

    def test_the_companion_fields_alone_do_not_error(self):
        # Only `amended` triggers the rule. A record carrying a previous excerpt without the
        # stamp is odd but not a violated invariant, and erroring on it would fire on any
        # ledger somebody was midway through editing by hand.
        self.assertEqual(self.codes(self.record(
            excerpt_before_amendment="it broke badly")), [])

    def test_an_unamended_record_with_a_reason_is_silent(self):
        self.assertEqual(self.codes(self.record(amendment_reason="drift")), [])


class ReimportedAmendmentTests(unittest.TestCase):
    """A ledger merged before merge.py learned to recognise amended records can already hold
    the stale copy: the original fragment text, re-added under a new id beside the corrected
    record. It is citable and nothing marks it stale, so the ledger check names it."""

    def amended(self, **over):
        return record(id="EV-1", excerpt="it broke, but only after the release",
                      amended="2026-10-07", amendment_reason="audit drift",
                      excerpt_before_amendment="it broke", **over)

    def codes(self, records):
        errors, _ = validate.check_ledger(ledger(records), today=TODAY)
        return [e.code for e in errors]

    def test_the_stale_copy_is_an_error_naming_both_records(self):
        errors, _ = validate.check_ledger(
            ledger([self.amended(), record(id="EV-9", excerpt="it broke")]), today=TODAY)
        hits = [e for e in errors if e.code == "REIMPORTED_AMENDED_RECORD"]
        self.assertEqual(len(hits), 1)
        self.assertIn("EV-9", hits[0].message)
        self.assertIn("EV-1", hits[0].message)

    def test_the_text_as_collected_counts_after_a_second_amendment(self):
        twice = self.amended(excerpt_as_collected="it broke")
        twice["excerpt_before_amendment"] = "it broke, eventually"
        self.assertIn("REIMPORTED_AMENDED_RECORD",
                      self.codes([twice, record(id="EV-9", excerpt="it broke")]))

    def test_the_same_text_under_another_ticket_is_silent(self):
        self.assertNotIn("REIMPORTED_AMENDED_RECORD", self.codes(
            [self.amended(), record(id="EV-9", source_ref="PROJ-2", excerpt="it broke")]))

    def test_an_amended_record_alone_is_silent(self):
        self.assertNotIn("REIMPORTED_AMENDED_RECORD", self.codes([self.amended()]))


class TreeProseCitationTests(unittest.TestCase):
    """`ost.json`'s own prose cites evidence, and nothing read it.

    The tree's `evidence` arrays have been checked since the beginning. Its prose fields —
    `rationale`, `note`, `disposition_note` — have not, and they carry 200 citations in
    Run A against 278 in the arrays. That is where a false framing of EV-44 sat under a
    feasibility=high call for eight days after the ledger had been corrected.
    """

    def tree(self, **nodes):
        base = {"run": "demo",
                "outcome": {"id": "OUT-1", "statement": "s", "metric": "m"},
                "opportunities": [], "solutions": [], "assumptions": []}
        base.update(nodes)
        return base

    def test_it_finds_a_solutions_rationale(self):
        prose = citations.tree_prose(self.tree(
            solutions=[{"id": "SOL-6", "rationale": "root cause given as (EV-44)"}]))
        self.assertEqual(list(prose), ["ost.json SOL-6.rationale"])

    def test_it_labels_by_node_id_not_by_list_position(self):
        # "solutions[5].rationale" sends a reader counting array entries. The id is the thing
        # every other document in the run refers to the node by.
        prose = citations.tree_prose(self.tree(
            solutions=[{"id": "SOL-1", "rationale": "x"},
                       {"id": "SOL-6", "rationale": "see (EV-44)"}]))
        self.assertIn("ost.json SOL-6.rationale", prose)

    def test_it_skips_the_evidence_arrays(self):
        # Already checked, by name, in check_tree. Reporting them here would double every
        # dangling id in the run under two different codes.
        prose = citations.tree_prose(self.tree(
            opportunities=[{"id": "OPP-1", "evidence": ["EV-44"], "note": "plain"}]))
        self.assertEqual({}, prose)

    def test_it_skips_prose_with_no_citation_in_it(self):
        prose = citations.tree_prose(self.tree(
            opportunities=[{"id": "OPP-1", "note": "no ids here"}]))
        self.assertEqual({}, prose)

    def test_it_reaches_a_field_nobody_thought_to_enumerate(self):
        # The load-bearing property. A hand-maintained list of prose fields stops covering the
        # tree the first time somebody adds a field — and this run added rationale_corrected,
        # rewrite_reason and disposition_note after the fact, none of them in any list.
        prose = citations.tree_prose(self.tree(
            solutions=[{"id": "SOL-6", "a_field_invented_tomorrow": "per (EV-44)"}]))
        self.assertIn("ost.json SOL-6.a_field_invented_tomorrow", prose)

    def test_two_nodes_sharing_an_id_do_not_lose_prose(self):
        # check_tree raises on a duplicate id, but this must not silently drop one of the two
        # while it does — a dict keyed on the id alone would.
        prose = citations.tree_prose(self.tree(
            solutions=[{"id": "SOL-1", "rationale": "first (EV-1)"},
                       {"id": "SOL-1", "rationale": "second (EV-2)"}]))
        self.assertEqual(2, len(prose))
        self.assertEqual({"first (EV-1)", "second (EV-2)"}, set(prose.values()))

    def test_a_node_with_no_id_is_labelled_by_position(self):
        prose = citations.tree_prose(self.tree(
            opportunities=[{"note": "per (EV-1)"}]))
        self.assertEqual(["ost.json opportunities[0].note"], list(prose))

    def test_it_survives_a_tree_that_is_not_a_dict(self):
        self.assertEqual({}, citations.tree_prose(None))
        self.assertEqual({}, citations.tree_prose([]))

    def test_check_citations_reads_what_it_produces(self):
        # The two halves must meet. tree_prose builds the labels; check_citations reports them.
        prose = citations.tree_prose(self.tree(
            solutions=[{"id": "SOL-6", "rationale": "per (EV-99)"}]))
        errors, _ = citations.check_citations(prose, {"records": [], "inference": []})
        self.assertEqual(["DANGLING_PROSE_CITATION"], [e.code for e in errors])
        self.assertIn("ost.json SOL-6.rationale", errors[0].message)


class CitationRereadMemoryTests(unittest.TestCase):
    """CITES_AMENDED_RECORD had no notion of when a sentence was written.

    It fired on every citation of an amended record, forever, and could not tell prose that
    predates an amendment from prose written afterwards to describe it. In run A,
    adding one correct assumption raised the run's warning count from 15 to 19. A guard that
    accumulates noise is one readers stop reading.
    """

    LEDGER = {"records": [{"id": "EV-1", "amended": "2026-09-02",
                           "amendment_reason": "drift", "excerpt_before_amendment": "x"}],
              "inference": []}
    DOCS = {"feedback.md": "as recorded (EV-1)"}

    def codes(self, rereads):
        _, warnings = citations.check_citations(self.DOCS, self.LEDGER, rereads=rereads)
        return [w.code for w in warnings]

    def test_with_no_memory_it_warns_as_before(self):
        self.assertEqual(["CITES_AMENDED_RECORD"], self.codes(None))

    def test_a_reread_at_the_current_amendment_suppresses_the_warning(self):
        self.assertEqual(
            ["CITATION_REREAD_SUPPRESSED"],
            self.codes({"feedback.md": {"EV-1": {"amended": "2026-09-02",
                                                 "reread": "2026-09-04"}}}))

    def test_a_reread_at_an_older_amendment_does_not_suppress(self):
        # The whole point of storing the value rather than a boolean: the record moved again
        # after somebody read it, so the reading is spent and the sentence is unverified again.
        self.assertIn("CITES_AMENDED_RECORD",
                      self.codes({"feedback.md": {"EV-1": {"amended": "2026-08-31"}}}))

    def test_a_reread_of_a_different_record_does_not_suppress(self):
        self.assertIn("CITES_AMENDED_RECORD",
                      self.codes({"feedback.md": {"EV-2": {"amended": "2026-09-02"}}}))

    def test_a_reread_in_a_different_document_does_not_suppress(self):
        # Per document on purpose. A correction reaching one document is no evidence it reached
        # another: in run A EV-27's Gate-3 fix reached ost.json's SOL-6 rationale and
        # never reached feedback.md, and both cite the same record.
        self.assertIn("CITES_AMENDED_RECORD",
                      self.codes({"market-research.md": {"EV-1": {"amended": "2026-09-02"}}}))

    def test_the_suppression_is_disclosed_and_says_what_it_does_not_mean(self):
        _, warnings = citations.check_citations(
            self.DOCS, self.LEDGER,
            rereads={"feedback.md": {"EV-1": {"amended": "2026-09-02"}}})
        message = next(w.message for w in warnings if w.code == "CITATION_REREAD_SUPPRESSED")
        self.assertIn("1", message)
        self.assertIn("not", message.lower())

    def test_nothing_suppressed_means_no_disclosure_line(self):
        # It must not become a line that appears on every run. A check that always prints
        # something about itself is the success path this module refuses to grow.
        self.assertNotIn("CITATION_REREAD_SUPPRESSED", self.codes(None))

    def test_a_malformed_memory_suppresses_nothing(self):
        # Every wrong shape must fail towards the warning. A memory that cannot be read is not
        # a re-read, and reading it loosely is how a suppression map becomes a mute button.
        for bad in ("", [], {"feedback.md": "EV-1"}, {"feedback.md": ["EV-1"]},
                    {"feedback.md": {"EV-1": True}}, {"feedback.md": {"EV-1": {}}},
                    {"feedback.md": {"EV-1": "2026-09-02"}}):
            with self.subTest(bad=bad):
                self.assertIn("CITES_AMENDED_RECORD", self.codes(bad))

    def test_it_never_suppresses_a_dangling_citation(self):
        # Only the amendment warning is forgettable. A citation resolving to nothing is an
        # error about the ledger, and no record of having read it makes the id resolve.
        errors, _ = citations.check_citations(
            {"feedback.md": "per (EV-99)"}, self.LEDGER,
            rereads={"feedback.md": {"EV-99": {"amended": "2026-09-02"}}})
        self.assertEqual(["DANGLING_PROSE_CITATION"], [e.code for e in errors])


class AttributionSurfaceTests(unittest.TestCase):
    """The size of the surface no attribution rule covers, counted rather than judged.

    A record's kind decides whether the validator asks it to name a speaker_role, and the
    record's author picks the kind — so `artifact` and `metric` are an escape hatch from
    attribution, and EV-238 went through it: an interested party's positioning document, filed
    kind=artifact with speaker_role=null, validating clean and reaching the tree unweighable.

    Two rules were considered and rejected before this one. Requiring a role on every kind
    would force collectors to invent one, and invented roles are what NON_ROLES already exists
    to catch. Flagging exempt records whose excerpt reads as collector prose does not
    discriminate: EV-346, EV-348 and EV-349 are kind=metric, carry no quotation marks and run
    to several hundred words, and are entirely legitimate.

    So this counts and does not gate. It makes the hatch measurable without pretending it is
    decidable.
    """

    def rec(self, **fields):
        base = {"id": "EV-1", "kind": "verbatim", "speaker_role": "wholesale ops lead"}
        base.update(fields)
        return base

    def surface(self, *records):
        return validate.attribution_surface({"records": list(records)})

    def test_an_attributed_ledger_has_no_surface(self):
        self.assertEqual((0, 0, 2), self.surface(self.rec(), self.rec(id="EV-2")))

    def test_an_exempt_kind_with_no_role_is_the_surface(self):
        self.assertEqual((1, 1, 1), self.surface(self.rec(kind="artifact", speaker_role=None)))

    def test_an_exempt_kind_that_names_a_role_is_attributed(self):
        # The distinction that makes the number mean something: the kind exempts the record,
        # the collector attributed it anyway. Run B has ten of these, so the hatch is a
        # choice in practice rather than a property of the material.
        self.assertEqual((0, 1, 1),
                         self.surface(self.rec(kind="metric", speaker_role="Shopify docs")))

    def test_a_vacuous_role_does_not_count_as_attribution(self):
        # Same NON_ROLES the MISSING_PROVENANCE rule uses, so the count and the error cannot
        # disagree about what a role is.
        self.assertEqual((1, 1, 1),
                         self.surface(self.rec(kind="artifact", speaker_role="unknown")))

    def test_a_blank_role_does_not_count_as_attribution(self):
        self.assertEqual((1, 1, 1), self.surface(self.rec(kind="artifact", speaker_role="   ")))

    def test_a_kind_the_validator_does_not_recognise_counts_as_exempt(self):
        # UNKNOWN_KIND reports it separately. It belongs in this number too: whatever else is
        # wrong with the record, nothing asked it to name a speaker.
        self.assertEqual((1, 1, 1), self.surface(self.rec(kind="nonsense", speaker_role=None)))

    def test_a_verbatim_record_with_no_role_is_not_counted_here(self):
        # It is a MISSING_PROVENANCE error, which is a different statement: the rule covers it
        # and it failed. This number is the surface no rule covers.
        self.assertEqual((0, 0, 1), self.surface(self.rec(speaker_role=None)))

    def test_an_empty_ledger_counts_zero_of_zero(self):
        self.assertEqual((0, 0, 0), validate.attribution_surface({"records": []}))

    def test_a_ledger_with_no_records_key_counts_zero(self):
        self.assertEqual((0, 0, 0), validate.attribution_surface({}))
        self.assertEqual((0, 0, 0), validate.attribution_surface(None))

    def test_the_counts_match_the_rule_they_describe(self):
        # The load-bearing property. Every record this counts as unattributed must be one
        # check_ledger does NOT raise MISSING_PROVENANCE for — otherwise the disclosure is
        # describing records the rule already covers, and overstates the uncovered surface.
        records = [self.rec(id="EV-1", kind="artifact", speaker_role=None),
                   self.rec(id="EV-2", kind="metric", speaker_role="Shopify docs"),
                   self.rec(id="EV-3", kind="verbatim", speaker_role=None)]
        errors, _ = validate.check_ledger({"records": records, "inference": []},
                                          today=date(2026, 8, 11))
        flagged = {e.message.split(":")[0] for e in errors if e.code == "MISSING_PROVENANCE"}
        self.assertEqual({"EV-3"}, flagged)
        self.assertEqual((1, 2, 3), validate.attribution_surface({"records": records}))


class VoiceMixTests(unittest.TestCase):
    """Whose voice the ledger carries — a disclosure, never a rule. See voice_mix's docstring:
    there is no share at which a mix becomes a defect, so this class pins counts and the naming
    of the most concentrated node, never a pass/fail verdict."""

    def test_voice_mix_counts_the_ledger_and_finds_the_most_concentrated_node(self):
        led = ledger(records=[
            record(id="EV-1", voice="internal"), record(id="EV-2", voice="internal"),
            record(id="EV-3", voice="customer"), record(id="EV-4", voice="published"),
        ])
        t = tree(opportunities=[
            {"id": "OPP-1", "need": "n", "framing": "need", "confidence": "high",
             "evidence": ["EV-1", "EV-2"]},
            {"id": "OPP-2", "need": "n", "framing": "need", "confidence": "high",
             "evidence": ["EV-3", "EV-4"]},
        ])
        mix = validate.voice_mix(t, led)
        self.assertEqual(mix["overall"], {"internal": 2, "customer": 1, "published": 1})
        self.assertEqual(mix["records"], 4)
        self.assertEqual(mix["most_concentrated"], ("OPP-1", "internal", 2, 2))
        self.assertEqual(mix["by_node"]["OPP-2"], {"customer": 1, "published": 1})

    def test_voice_mix_on_an_empty_tree_names_no_node(self):
        mix = validate.voice_mix(tree(opportunities=[]), ledger())
        self.assertIsNone(mix["most_concentrated"])
        self.assertEqual(mix["overall"], {})

    def test_a_blank_voice_is_bucketed_as_unset_rather_than_dropped(self):
        # `voice` is required, so a record missing it already fails MISSING_REQUIRED_FIELD —
        # that is a different question from what this function does with the record it was
        # nonetheless handed. See the reachability test below for why this branch is live.
        led = ledger(records=[record(id="EV-1", voice="")])
        mix = validate.voice_mix(tree(), led)
        self.assertEqual(mix["overall"], {"unset": 1})

    def test_the_unset_bucket_is_reached_on_a_ledger_the_run_already_failed(self):
        # validate_run.py computes voice_mix unconditionally, before it knows whether check_run
        # found any errors — the same way it computes attribution_surface and reach. A record
        # missing voice fails the run (MISSING_REQUIRED_FIELD) and *still* reaches voice_mix,
        # which is what makes "unset" reachable rather than dead code guarding a field the
        # schema already forbids being absent.
        rec = record(id="EV-1", voice="")
        errors, _ = validate.check_ledger(ledger(records=[rec]), today=TODAY)
        self.assertIn("MISSING_REQUIRED_FIELD", [e.code for e in errors])
        mix = validate.voice_mix(tree(), ledger(records=[rec]))
        self.assertEqual(mix["overall"], {"unset": 1})

    def test_a_tie_between_voices_breaks_alphabetically_last(self):
        # Two voices, one record each: the share cannot break the tie, so the choice is
        # deterministic rather than meaningful. Pinned so a change in tie-break is a decision,
        # not silent drift — see the comment in voice_mix.
        led = ledger(records=[
            record(id="EV-1", voice="customer"), record(id="EV-2", voice="published"),
        ])
        t = tree(opportunities=[{"id": "OPP-1", "need": "n", "framing": "need",
                                 "confidence": "high", "evidence": ["EV-1", "EV-2"]}])
        mix = validate.voice_mix(t, led)
        self.assertEqual(mix["most_concentrated"], ("OPP-1", "published", 1, 2))

    def test_a_repeated_citation_in_one_node_does_not_fabricate_concentration(self):
        # evidence: ["EV-1", "EV-1"] cites one record, not two. Counted naively it clears the
        # two-record floor and reports a fabricated 100% from a single data point — exactly
        # what that floor exists to keep out of the title. Caught in review of f0e0289.
        led = ledger(records=[record(id="EV-1", voice="customer")])
        t = tree(opportunities=[{"id": "OPP-1", "need": "n", "framing": "need",
                                 "confidence": "high", "evidence": ["EV-1", "EV-1"]}])
        mix = validate.voice_mix(t, led)
        self.assertIsNone(mix["most_concentrated"])
        self.assertEqual(mix["by_node"]["OPP-1"], {"customer": 1})

    def test_records_matches_attribution_surface_on_a_ledger_with_a_duplicated_id(self):
        # A dict keyed by id collapses a duplicated id to its last occurrence, which would make
        # `records` (and the sum of `overall`) disagree with attribution_surface's count of the
        # same ledger — two disclosures contradicting each other about one number. Caught in
        # review of f0e0289. DUPLICATE_EVIDENCE_ID fails the run over this ledger separately;
        # this test is only about the two disclosures staying consistent about it regardless.
        records = [record(id="EV-1", voice="customer"), record(id="EV-1", voice="internal")]
        led = ledger(records=records)
        mix = validate.voice_mix(tree(), led)
        _, _, total = validate.attribution_surface(led)
        self.assertEqual(mix["records"], total)
        self.assertEqual(sum(mix["overall"].values()), mix["records"])

    def test_a_single_record_node_cannot_win_the_title_over_a_real_finding(self):
        # A node with one record is trivially 100% one voice — that is the absence of a second
        # data point, not a measurement of concentration. Left unguarded it would always beat a
        # real finding like the measured SOL-6 (6 of 8, 75%). This is a change from the plan's
        # code, which compared raw fractions and let 1-of-1 outrank 6-of-8.
        records = [record(id="EV-1", voice="internal")]
        records += [record(id=f"EV-{n}", voice="internal") for n in range(2, 8)]
        records += [record(id="EV-8", voice="customer"), record(id="EV-9", voice="customer")]
        led = ledger(records=records)
        t = tree(opportunities=[
            {"id": "OPP-1", "need": "n", "framing": "need", "confidence": "high",
             "evidence": ["EV-1"]},
            {"id": "OPP-2", "need": "n", "framing": "need", "confidence": "high",
             "evidence": [f"EV-{n}" for n in range(2, 10)]},
        ])
        mix = validate.voice_mix(t, led)
        self.assertEqual(mix["most_concentrated"], ("OPP-2", "internal", 6, 8))
        # The one-record node is still listed in full for --json; it is only excluded from the
        # title, not from the per-node table.
        self.assertEqual(mix["by_node"]["OPP-1"], {"internal": 1})

    def test_when_every_node_is_a_single_record_no_node_wins_the_title(self):
        # Distinct from the empty-tree case: these nodes DO cite evidence, so "most_concentrated"
        # being None here must not be read as "nothing was cited" — by_node says otherwise.
        led = ledger(records=[
            record(id="EV-1", voice="internal"), record(id="EV-2", voice="customer"),
        ])
        t = tree(opportunities=[
            {"id": "OPP-1", "need": "n", "framing": "need", "confidence": "high",
             "evidence": ["EV-1"]},
            {"id": "OPP-2", "need": "n", "framing": "need", "confidence": "high",
             "evidence": ["EV-2"]},
        ])
        mix = validate.voice_mix(t, led)
        self.assertIsNone(mix["most_concentrated"])
        self.assertEqual(mix["by_node"], {"OPP-1": {"internal": 1}, "OPP-2": {"customer": 1}})

    def test_a_node_citing_an_unknown_record_is_not_in_by_node(self):
        # Mirrors DANGLING_EVIDENCE: a ref that resolves to nothing contributes no count, and a
        # node whose only evidence is such a ref names no voice at all.
        mix = validate.voice_mix(
            tree(opportunities=[{"id": "OPP-1", "need": "n", "framing": "need",
                                 "confidence": "high", "evidence": ["EV-404"]}]),
            ledger())
        self.assertNotIn("OPP-1", mix["by_node"])

    def test_solutions_are_counted_alongside_opportunities(self):
        led = ledger(records=[record(id="EV-1", voice="vendor")])
        t = tree(solutions=[{"id": "SOL-1", "opportunity": "OPP-1", "summary": "s",
                             "depth": "sketch", "feasibility": "high", "effort": "M",
                             "evidence": ["EV-1"]}])
        mix = validate.voice_mix(t, led)
        self.assertEqual(mix["by_node"]["SOL-1"], {"vendor": 1})


def opp_node(nid="OPP-1", **over):
    base = {"id": nid, "need": "n", "framing": "need", "confidence": "high", "evidence": []}
    base.update(over)
    return base


def sol_node(nid="SOL-1", **over):
    base = {"id": nid, "opportunity": "OPP-1", "summary": "s", "depth": "sketch",
            "feasibility": "high", "effort": "M", "evidence": []}
    base.update(over)
    return base


def docs(*pairs):
    """One record per (source, source_ref) pair, ids assigned in order."""
    return [record(id=f"EV-{n}", source=s, source_ref=r)
            for n, (s, r) in enumerate(pairs, start=1)]


class SourceConcentrationTests(unittest.TestCase):
    """How independent a node's evidence is — a disclosure, never a rule.

    See `source_concentration`'s docstring for the measurement that motivated it: the plan
    declined to build this on the premise that "no node in either run rests on fewer than three
    source systems", which is false. In run B four nodes rest on one system and nine on
    two, and SOL-28 rests on six records that are six excerpts of one Jira ticket.

    Nothing here asserts a verdict. One ticket can be perfectly good support for a claim, so
    these tests pin which nodes get NAMED and the arithmetic behind the naming, never a
    pass/fail.
    """

    def test_a_node_whose_evidence_is_all_one_system_is_named(self):
        # SOL-28's shape: several records, one system, one document.
        led = ledger(records=docs(("jira", "PROJ-102"), ("jira", "PROJ-102")))
        found = validate.source_concentration(
            tree(solutions=[sol_node(evidence=["EV-1", "EV-2"])]), led)
        self.assertEqual(1, found["nodes"])
        self.assertEqual(["SOL-1"], [f["id"] for f in found["flagged"]])
        entry = found["flagged"][0]
        self.assertEqual((2, 1, 1), (entry["records"], entry["systems"], entry["documents"]))
        self.assertEqual(("jira PROJ-102", 2), (entry["top_document"], entry["top_records"]))

    def test_a_node_spread_over_three_systems_is_not_named(self):
        led = ledger(records=docs(("jira", "A"), ("confluence", "B"), ("web", "C")))
        found = validate.source_concentration(
            tree(solutions=[sol_node(evidence=["EV-1", "EV-2", "EV-3"])]), led)
        self.assertEqual(1, found["nodes"])
        self.assertEqual([], found["flagged"])

    def test_two_systems_is_not_named_which_is_the_threshold_decision(self):
        # The setting chosen over the broader one: at two systems this names 16 of run B's
        # 42 evidenced nodes, more than a third of the run, including OPP-13 — eleven distinct
        # documents across Jira and Productboard, which is reasonable support. At one system it
        # names 8, and loses none of the three shapes the disclosure exists for.
        led = ledger(records=docs(("jira", "A"), ("jira", "B"), ("productboard", "C")))
        found = validate.source_concentration(
            tree(solutions=[sol_node(evidence=["EV-1", "EV-2", "EV-3"])]), led)
        self.assertEqual([], found["flagged"])

    def test_one_document_carrying_half_of_four_records_is_named_across_three_systems(self):
        # SOL-16's shape and the reason the systems count alone is not enough: 10 records over 3
        # systems, 5 of them one Jira ticket. Nothing about its spread looks thin.
        led = ledger(records=docs(("jira", "PROJ-101"), ("jira", "PROJ-101"),
                                  ("confluence", "B"), ("web", "C")))
        found = validate.source_concentration(
            tree(solutions=[sol_node(evidence=["EV-1", "EV-2", "EV-3", "EV-4"])]), led)
        entry = found["flagged"][0]
        self.assertEqual(3, entry["systems"])
        self.assertEqual(("jira PROJ-101", 2), (entry["top_document"], entry["top_records"]))

    def test_one_system_carrying_three_quarters_is_named_across_three_systems(self):
        # Run A's SOL-6 in miniature, and the reason this test exists at all: 6 of 8
        # records from Jira, three systems, no document cited twice. It is the reviewer's own
        # named example, it passes both other tests cleanly, and without this clause the whole
        # of run A printed 0 of 21.
        led = ledger(records=docs(*[("jira", c) for c in "ABCDEF"],
                                  *[("confluence", "G"), ("web", "H")]))
        found = validate.source_concentration(
            tree(solutions=[sol_node(evidence=[f"EV-{n}" for n in range(1, 9)])]), led)
        entry = found["flagged"][0]
        self.assertEqual((8, 3, 8), (entry["records"], entry["systems"], entry["documents"]))
        self.assertEqual(("jira", 6), (entry["top_system"], entry["top_system_records"]))

    def test_a_system_below_three_quarters_is_not_named(self):
        # The boundary in the direction that matters. 5 of 8 is 62%, and at the half this test
        # was nearly set to it would have named 10 of run A's 21 nodes and 31 of
        # Run B's 42 — most of both runs, which is a list nobody reads.
        led = ledger(records=docs(*[("jira", c) for c in "ABCDE"],
                                  *[("confluence", "F"), ("confluence", "G"), ("web", "H")]))
        found = validate.source_concentration(
            tree(solutions=[sol_node(evidence=[f"EV-{n}" for n in range(1, 9)])]), led)
        self.assertEqual([], found["flagged"])
        self.assertEqual(5, found["by_node"]["SOL-1"]["top_system_records"])

    def test_below_the_record_floor_a_dominant_document_is_not_named(self):
        # Two of three records from one document is 67%, and it is not concentration: with three
        # records a shared document is near-unavoidable. The floor keeps this rule measuring
        # concentration rather than thinness — see the docstring on why the floor is four.
        led = ledger(records=docs(("jira", "A"), ("jira", "A"), ("confluence", "B")))
        found = validate.source_concentration(
            tree(solutions=[sol_node(evidence=["EV-1", "EV-2", "EV-3"])]), led)
        self.assertEqual([], found["flagged"])
        # Still described in --json, where the reader can see the 2 of 3 for themselves.
        self.assertEqual(2, found["by_node"]["SOL-1"]["top_records"])

    def test_a_node_citing_one_record_is_named_for_its_one_system(self):
        # Unlike voice_mix, which excludes one-record nodes from its title because 100% of one
        # record is an absent second data point rather than a measurement. "Rests on one source
        # system" is not a share of a share — on one record it is the literal fact, and a node
        # resting on a single record is the thin case this disclosure is for.
        led = ledger(records=docs(("jira", "A")))
        found = validate.source_concentration(
            tree(solutions=[sol_node(evidence=["EV-1"])]), led)
        self.assertEqual(["SOL-1"], [f["id"] for f in found["flagged"]])

    def test_a_repeated_citation_is_one_record(self):
        # `evidence: ["EV-1", "EV-1"]` is one piece of support written down twice. Counting it
        # twice would manufacture a two-record node out of one, and inflate every share.
        led = ledger(records=docs(("jira", "A")))
        found = validate.source_concentration(
            tree(solutions=[sol_node(evidence=["EV-1", "EV-1"])]), led)
        self.assertEqual(1, found["flagged"][0]["records"])

    def test_a_citation_the_ledger_does_not_hold_is_not_counted(self):
        # DANGLING_EVIDENCE already fails that run. A disclosure counting the id anyway would
        # describe a node as resting on evidence that does not exist.
        led = ledger(records=docs(("jira", "A"), ("confluence", "B"), ("web", "C")))
        found = validate.source_concentration(
            tree(solutions=[sol_node(evidence=["EV-1", "EV-2", "EV-3", "EV-404"])]), led)
        self.assertEqual(3, found["by_node"]["SOL-1"]["records"])

    def test_a_node_whose_every_citation_dangles_is_not_counted_as_evidenced(self):
        found = validate.source_concentration(
            tree(solutions=[sol_node(evidence=["EV-404"])]), ledger(records=docs(("jira", "A"))))
        self.assertEqual(0, found["nodes"])
        self.assertEqual([], found["flagged"])

    def test_a_node_citing_nothing_is_not_counted_as_evidenced(self):
        # UNCITED_NODE and UNSUPPORTED_NODE are where an uncited node is reported. Counting it
        # here would put it in the denominator and make the flagged share look smaller.
        found = validate.source_concentration(
            tree(solutions=[sol_node()]), ledger(records=docs(("jira", "A"))))
        self.assertEqual(0, found["nodes"])

    def test_opportunities_and_solutions_are_both_counted_and_assumptions_are_not(self):
        # Assumptions are never given an `evidence` array (see check_tree and the solution
        # skill: an assumption is a claim proposed for testing, and requiring evidence would
        # select for the assumptions least worth testing).
        led = ledger(records=docs(("jira", "A")))
        t = tree(opportunities=[opp_node(evidence=["EV-1"])],
                 solutions=[sol_node(evidence=["EV-1"])],
                 assumptions=[{"id": "ASM-1", "parent": "SOL-1", "type": "feasibility",
                               "statement": "s", "test": "t", "evidence": ["EV-1"]}])
        found = validate.source_concentration(t, led)
        self.assertEqual(2, found["nodes"])
        self.assertEqual(["OPP-1", "SOL-1"], sorted(found["by_node"]))

    def test_the_order_is_fewest_systems_then_most_dominated_then_id(self):
        # Deterministic, and pinned so a change here is a decision rather than a drift. The
        # order is what a reader reads down, so the node with the least independent support
        # comes first.
        led = ledger(records=docs(
            ("jira", "A"), ("jira", "A"), ("jira", "A"), ("jira", "A"),      # EV-1..4
            ("jira", "B"), ("jira", "C"), ("jira", "D"), ("jira", "E"),      # EV-5..8
            ("confluence", "F"), ("web", "G")))                              # EV-9, EV-10
        t = tree(solutions=[
            # one system, four documents — flagged, least dominated of the one-system pair
            sol_node("SOL-1", evidence=["EV-5", "EV-6", "EV-7", "EV-8"]),
            # one system, one document — the most concentrated node in the tree
            sol_node("SOL-2", evidence=["EV-1", "EV-2", "EV-3", "EV-4"]),
            # three systems, half from one document — flagged on dominance, so listed last
            sol_node("SOL-3", evidence=["EV-1", "EV-2", "EV-9", "EV-10"]),
        ])
        found = validate.source_concentration(t, led)
        self.assertEqual(["SOL-2", "SOL-1", "SOL-3"], [f["id"] for f in found["flagged"]])

    def test_an_empty_tree_reports_zero_nodes_rather_than_failing(self):
        found = validate.source_concentration(tree(), ledger())
        self.assertEqual(0, found["nodes"])
        self.assertEqual([], found["flagged"])
        self.assertEqual({}, found["by_node"])

    def test_a_record_with_no_source_is_bucketed_rather_than_dropped(self):
        # `source` is required, so a record without one already fails MISSING_REQUIRED_FIELD.
        # This function still describes the ledger it was handed — the caller prints it before
        # it knows whether the run failed — and a dropped record would understate the node.
        led = ledger(records=[record(id="EV-1", source="", source_ref="")])
        found = validate.source_concentration(
            tree(solutions=[sol_node(evidence=["EV-1"])]), led)
        self.assertEqual(1, found["flagged"][0]["records"])
        self.assertEqual(1, found["flagged"][0]["systems"])


class TagCountsTests(unittest.TestCase):
    """How many records each tag carries — the weakest disclosure here on purpose.

    See tag_counts' docstring: the review this exists for found three comparison tables that
    were already fully collected and never rendered, 42 records deep for the largest of them —
    56 if you count the records that name the product without carrying the tag, which this
    disclosure cannot and does not claim to. Nothing here judges whether a tag deserved a table;
    it only counts, so these tests pin counts and edge behaviour, never a pass/fail verdict.
    """

    def test_tag_counts_ranks_by_records_and_breaks_ties_by_name(self):
        led = ledger(records=[
            record(id="EV-1", tags=["accelerator", "hydrogen"]),
            record(id="EV-2", tags=["accelerator"]),
            record(id="EV-3", tags=["zebra"]),
            record(id="EV-4", tags=["alpha"]),
        ])
        self.assertEqual(validate.tag_counts(led)[:3],
                         [("accelerator", 2), ("alpha", 1), ("hydrogen", 1)])

    def test_tag_counts_is_empty_when_nothing_is_tagged(self):
        # The fixture's default record carries no `tags` key at all.
        self.assertEqual(validate.tag_counts(ledger(records=[record(id="EV-1")])), [])

    def test_a_tag_repeated_on_one_record_counts_once(self):
        # ["adyen", "adyen"] is one record naming the tag twice, not two records naming it —
        # the same fabricated-count shape voice_mix was fixed for two commits ago (a repeated
        # evidence ref inflating a single citation into two).
        led = ledger(records=[record(id="EV-1", tags=["adyen", "adyen"])])
        self.assertEqual(validate.tag_counts(led), [("adyen", 1)])

    def test_a_single_record_tagged_with_both_cases_of_one_tag_counts_once(self):
        # The interaction the duplicate test and the cross-record case test above don't cover
        # separately: dedup within one record works on the *normalised* key, so "Adyen" and
        # "adyen" named on the same record are the same tag counted once, not two entries that
        # happen to collide. The label kept is the first spelling encountered on that record.
        led = ledger(records=[record(id="EV-1", tags=["Adyen", "adyen"])])
        self.assertEqual(validate.tag_counts(led), [("Adyen", 1)])

    def test_a_non_string_tag_normalises_and_a_falsy_one_is_dropped(self):
        # 5 normalises to "5" through the same `normalise` used for every string tag, and is
        # counted like any other label. None and 0 both normalise to the empty string — not
        # because they are the wrong type, but because `normalise`'s `str(value or "")` treats
        # anything falsy as absent, the same as a blank string tag already is.
        led = ledger(records=[record(id="EV-1", tags=[5, None, 0, "adyen"])])
        self.assertEqual(validate.tag_counts(led), [("5", 1), ("adyen", 1)])

    def test_case_and_whitespace_variants_of_a_tag_are_one_tag(self):
        # Splitting "Adyen" and " adyen " across two entries would understate exactly the
        # concentration this disclosure exists to surface — the review's finding was one
        # product at 42 records, not two products at 21 apiece under two spellings. Grouping is
        # case-insensitive, but the printed label is not: it is the first original spelling the
        # ledger used ("Adyen", from EV-1), not the lowercase key the two are grouped under.
        led = ledger(records=[
            record(id="EV-1", tags=["Adyen"]),
            record(id="EV-2", tags=[" adyen "]),
        ])
        self.assertEqual(validate.tag_counts(led), [("Adyen", 2)])

    def test_a_tags_field_that_is_a_string_rather_than_a_list_is_not_iterated(self):
        # Nothing in this repo validates a ledger against evidence-record.schema.json at
        # runtime (see RecordSchemaParityTests), so a hand-typed "tags": "adyen" is reachable.
        # Iterated naively that string yields five fabricated one-letter "tags"
        # ('a', 'd', 'y', 'e', 'n'); it must instead contribute nothing.
        led = ledger(records=[record(id="EV-1", tags="adyen")])
        self.assertEqual(validate.tag_counts(led), [])

    def test_a_record_that_is_not_a_dict_is_skipped_rather_than_raising(self):
        led = {"records": [record(id="EV-1", tags=["adyen"]), "not a record"], "inference": []}
        self.assertEqual(validate.tag_counts(led), [("adyen", 1)])


if __name__ == "__main__":
    unittest.main()
