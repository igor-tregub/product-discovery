import unittest

from scripts.discovery_lib import summary


def tree(**over):
    base = {
        "run": "demo",
        "outcome": {"id": "OUT-1", "statement": "Raise the thing", "metric": "% of instances",
                    "baseline": "12%", "target": "30%"},
        "opportunities": [
            {"id": "OPP-1", "parent": "OUT-1", "need": "a real need", "framing": "need",
             "confidence": "high", "evidence": ["EV-1"], "disposition": "shortlisted"},
            {"id": "OPP-2", "parent": "OUT-1", "need": "another need", "framing": "pain",
             "confidence": "low", "evidence": [], "disposition": "not_shortlisted"},
        ],
        "solutions": [
            {"id": "SOL-1", "opportunity": "OPP-1", "summary": "do the thing", "depth": "design",
             "feasibility": "high", "effort": "M", "evidence": ["EV-1"], "rationale": "verified"},
        ],
        "assumptions": [],
    }
    base.update(over)
    return base


def solution(sid, depth="sketch", **over):
    """A solution of the shape `validate.check_tree` accepts: depth is `sketch` or `design`."""
    base = {"id": sid, "opportunity": "OPP-1", "summary": f"summary of {sid}", "depth": depth,
            "feasibility": "high", "effort": "M", "evidence": ["EV-1"], "rationale": "r"}
    base.update(over)
    return base


def assumption(aid, **over):
    base = {"id": aid, "parent": "SOL-1", "statement": f"statement of {aid}",
            "type": "viability", "test": "a cheap test"}
    base.update(over)
    return base


class GeneratedRegionTests(unittest.TestCase):
    """Sections 1-3 come from ost.json so they cannot disagree with it."""

    def test_the_outcome_statement_and_metric_are_generated(self):
        out = summary.render_frame(tree())
        self.assertIn("Raise the thing", out)
        self.assertIn("% of instances", out)
        self.assertIn("12%", out)
        self.assertIn("30%", out)

    def test_the_disposition_table_lists_every_opportunity(self):
        out = summary.render_frame(tree())
        self.assertIn("OPP-1", out)
        self.assertIn("OPP-2", out)
        self.assertIn("shortlisted", out)
        self.assertIn("not_shortlisted", out)

    def test_selected_section_names_only_shortlisted_opportunities(self):
        section = summary.render_frame(tree()).split("generated:selected")[1]
        self.assertIn("OPP-1", section)
        self.assertNotIn("another need", section)

    def test_the_tree_diagram_is_embedded(self):
        self.assertIn("```mermaid", summary.render_frame(tree()))

    def test_every_generated_region_is_closed(self):
        out = summary.render_frame(tree())
        for name in summary.REGIONS:
            self.assertEqual(out.count(f"<!-- generated:{name} -->"), 1, name)
            self.assertEqual(out.count(f"<!-- /generated:{name} -->"), 1, name)

    def test_the_agent_sections_are_present_as_headings(self):
        out = summary.render_frame(tree())
        for heading in ("## 4. Why this, and not the others",
                        "## 5. Top three alternative solutions",
                        "## 6. Risks", "## 7. Tasks to validate and mitigate",
                        "## 8. Method and what it rests on"):
            self.assertIn(heading, out)

    def test_counts_read_as_english(self):
        # The complaint that started this work was about wording. A generated line reading
        # "1 solutions" in the document being fixed for prose quality is not defensible.
        out = summary.render_frame(tree(), ledger={"records": [{"source": "jira"}]})
        self.assertIn("2 opportunities, 1 solution.", out)
        self.assertIn("1 record.", out)

    def test_plural_counts_still_read_as_english(self):
        out = summary.render_frame(tree(), ledger={"records": [{"source": "jira"}] * 3})
        self.assertIn("3 records.", out)

    def test_nothing_shortlisted_says_so_rather_than_rendering_an_empty_section(self):
        t = tree(opportunities=[{"id": "OPP-1", "parent": "OUT-1", "need": "a real need",
                                 "framing": "need", "confidence": "high", "evidence": ["EV-1"],
                                 "disposition": "declined"}])
        self.assertIn("_Nothing shortlisted._", summary.render_frame(t))


class SourcesFailedTests(unittest.TestCase):
    """`sources_failed` lives in state.json, where the master writes it.

    It was read off the evidence ledger, which never carries it, so the region asserted
    "not recorded" on a run that had recorded 55 of them. Three states are still kept:
    named, none, and not recorded — an absent key and an empty list are different findings.
    """

    def test_state_supplied_failures_are_named(self):
        out = summary.render_frame(
            tree(), ledger={"records": []},
            state={"sources_failed": [{"source": "gong", "reason": "no connector"}]})
        self.assertIn("gong", out)

    def test_state_entries_render_as_bullets_not_stringified_dicts(self):
        out = summary.render_frame(
            tree(), ledger={"records": []},
            state={"sources_failed": [{"source": "gong", "reason": "no connector"}]})
        self.assertIn("- gong", out)
        self.assertNotIn("{'source'", out)

    def test_the_count_is_stated_so_a_long_list_is_still_weighable(self):
        failures = [{"source": f"src-{n}", "reason": "r"} for n in range(55)]
        out = summary.render_frame(tree(), ledger={"records": []},
                                   state={"sources_failed": failures})
        self.assertIn("55", out)

    def test_a_plain_string_entry_is_rendered_as_given(self):
        out = summary.render_frame(tree(), ledger={"records": []},
                                   state={"sources_failed": ["hubspot: no connector"]})
        self.assertIn("- hubspot: no connector", out)

    def test_state_takes_precedence_over_the_ledger(self):
        out = summary.render_frame(
            tree(),
            ledger={"records": [], "sources_failed": [{"source": "stale", "reason": "r"}]},
            state={"sources_failed": [{"source": "current", "reason": "r"}]})
        self.assertIn("current", out)
        self.assertNotIn("stale", out)

    def test_the_ledger_is_still_used_when_state_has_no_key(self):
        out = summary.render_frame(
            tree(),
            ledger={"records": [], "sources_failed": [{"source": "gong", "reason": "r"}]},
            state={})
        self.assertIn("gong", out)

    def test_an_empty_state_list_reports_none(self):
        out = summary.render_frame(tree(), ledger={"records": []},
                                   state={"sources_failed": []})
        self.assertIn("none reported", out)

    def test_neither_source_having_the_key_still_says_not_recorded(self):
        out = summary.render_frame(tree(), ledger={"records": []}, state={})
        self.assertIn("not recorded", out)

    def test_the_not_recorded_message_names_both_files(self):
        out = summary.render_frame(tree(), ledger={"records": []}, state={})
        self.assertIn("state.json", out)

    def test_recorded_failures_are_named(self):
        out = summary.render_frame(tree(), ledger={
            "records": [], "sources_failed": [{"source": "gong", "reason": "no connector"}]})
        self.assertIn("gong", out)

    def test_an_empty_list_reports_none(self):
        out = summary.render_frame(tree(), ledger={"records": [], "sources_failed": []})
        self.assertIn("none reported", out)

    def test_an_absent_key_is_not_reported_as_none(self):
        out = summary.render_frame(tree(), ledger={"records": []})
        self.assertNotIn("none reported", out)
        self.assertIn("not recorded", out)

    def test_no_ledger_at_all_is_not_reported_as_none(self):
        self.assertNotIn("none reported", summary.render_frame(tree()))


class AgentTextTests(unittest.TestCase):
    """Everything outside a generated region is the agent's, and only that is budgeted."""

    def test_generated_regions_are_excluded(self):
        doc = "before\n<!-- generated:outcome -->\nGENERATED\n<!-- /generated:outcome -->\nafter"
        self.assertEqual(summary.agent_text(doc).split(), ["before", "after"])

    def test_an_unclosed_region_swallows_nothing_and_is_reported(self):
        # Failing open would let an agent hide 4,000 words behind an unclosed comment.
        doc = "before\n<!-- generated:outcome -->\nGENERATED\nafter"
        with self.assertRaises(ValueError):
            summary.agent_text(doc)

    def test_a_document_with_no_regions_is_all_agent_text(self):
        self.assertEqual(summary.agent_text("just prose here").split(),
                         ["just", "prose", "here"])

    def test_argument_text_reads_a_document_of_the_current_shape(self):
        # The everyday branch. `argument_text` is `agent_text` plus a refusal, and a refusal
        # that also swallowed the ordinary case would be worth less than nothing.
        document = summary.render_frame(tree()) + "\n\nThe argument, at length.\n"
        self.assertIn("The argument, at length.", summary.argument_text(document))
        for banner in ("Write one paragraph", "regenerated from `ost.json`"):
            self.assertNotIn(banner, summary.argument_text(document))

    def test_argument_text_refuses_a_document_that_predates_the_frame(self):
        # The defect: the citation pass read a half-framed summary as an argument, reported
        # exit 0, and filed the frame's own question sheet under UNCITED PARAGRAPHS as the
        # author's prose. `refresh` had refused the same document for the same reason since
        # the split; this reader had not.
        document = summary.render_frame(tree())
        for name in ("alternatives", "risks", "tasks"):
            inner = summary._extract(document, name)
            document = document.replace(
                summary._open(name) + inner + summary._close(name), inner)
        with self.assertRaises(summary.DocumentPredatesFrame) as caught:
            summary.argument_text(document)
        for name in ("alternatives", "risks", "tasks"):
            self.assertIn(name, str(caught.exception))

    def test_argument_text_still_reads_a_document_with_no_regions_at_all(self):
        # Not the same case, and the distinction is the whole rule. A draft carrying no
        # sentinel anywhere was never rendered, so none of the tool's writing can be sitting in
        # it unmarked: it is the author's words end to end and every citation in it is checked.
        # Refusing it would trade a real dangling-citation error for a warning.
        self.assertEqual(summary.argument_text("The case rests on EV-999.").split(),
                         ["The", "case", "rests", "on", "EV-999."])

    def test_a_rendered_frame_costs_the_agent_almost_nothing(self):
        # The budget is words outside the sentinels. If the frame's own headings ate the
        # budget, an agent would be penalised for the parts it did not write. The number rose
        # from 40 when the document split in two: the part banners and the two part headings
        # sit outside every region, because no region spans them.
        self.assertLess(summary.word_count(summary.render_frame(tree())), 80)


class BudgetTests(unittest.TestCase):
    """The 'two pages' rule shipped at 5,807 words because nothing could observe it."""

    def _doc(self, words, t=None):
        """A document whose agent-side word count is exactly `words`.

        The frame's own title and the part banners sit outside the sentinels and so are
        counted. Padding blindly would put every boundary test off by that amount and make
        'exactly at budget' quietly mean 'fifty-odd over'.
        """
        t = tree() if t is None else t
        frame = summary.render_frame(t)
        return frame + "\n\n" + " ".join(["word"] * (words - summary.word_count(frame)))

    def test_the_helper_produces_the_word_count_it_claims(self):
        # Every boundary case below is only as good as this.
        self.assertEqual(summary.word_count(self._doc(1500)), 1500)

    def test_a_document_within_budget_passes(self):
        errors, _ = summary.check_budget(self._doc(100), tree())
        self.assertEqual(errors, [])

    def test_over_budget_is_an_error_not_a_warning(self):
        limit = summary.budget_words(tree())
        errors, warnings = summary.check_budget(self._doc(limit + 1), tree())
        self.assertEqual([e.code for e in errors], ["SUMMARY_TOO_LONG"])
        self.assertEqual(warnings, [])

    def test_the_error_states_both_numbers(self):
        limit = summary.budget_words(tree())
        errors, _ = summary.check_budget(self._doc(limit + 500), tree())
        self.assertIn(str(limit), errors[0].message)
        self.assertIn(str(limit + 500), errors[0].message)

    def test_generated_content_does_not_consume_the_budget(self):
        # Otherwise a large tree would eat the argument's allowance.
        big = tree(opportunities=[
            {"id": f"OPP-{n}", "parent": "OUT-1", "need": "a need " * 40, "framing": "need",
             "confidence": "high", "evidence": [], "disposition": "not_shortlisted"}
            for n in range(1, 30)])
        errors, _ = summary.check_budget(summary.render_frame(big), big)
        self.assertEqual(errors, [])

    def test_exactly_at_budget_passes(self):
        limit = summary.budget_words(tree())
        errors, _ = summary.check_budget(self._doc(limit), tree())
        self.assertEqual(errors, [])

    def test_the_frame_alone_leaves_the_budget_effectively_intact(self):
        # The agent is charged for the title, the two part banners and the two part headings
        # it did not write. That is acceptable only while it stays small against the smallest
        # budget any tree can buy; this is the tripwire if it stops.
        overhead = summary.word_count(summary.render_frame(tree()))
        self.assertLess(overhead, summary.BUDGET_BASE * 0.2)


class DriftTests(unittest.TestCase):
    """Same guarantee ost.md has: a generated region that stopped matching its source is visible."""

    def test_an_untouched_document_does_not_drift(self):
        t = tree()
        self.assertIsNone(summary.drift(t, summary.render_frame(t)))

    def test_an_edited_generated_region_is_caught(self):
        t = tree()
        doc = summary.render_frame(t).replace("Raise the thing", "Raise something else")
        problem = summary.drift(t, doc)
        self.assertIsNotNone(problem)
        self.assertEqual(problem.code, "SUMMARY_DRIFT")

    def test_editing_agent_prose_does_not_count_as_drift(self):
        t = tree()
        doc = summary.render_frame(t) + "\n\nThe argument goes here, at length.\n"
        self.assertIsNone(summary.drift(t, doc))

    def test_a_deleted_region_is_caught_rather_than_passing_vacuously(self):
        t = tree()
        doc = summary.render_frame(t)
        start = doc.index("<!-- generated:outcome -->")
        end = doc.index("<!-- /generated:outcome -->") + len("<!-- /generated:outcome -->")
        problem = summary.drift(t, doc[:start] + doc[end:])
        self.assertIsNotNone(problem)
        self.assertEqual(problem.code, "SUMMARY_DRIFT")

    def test_a_changed_disposition_drifts_the_table(self):
        # The disposition table is why sections 1-3 are generated at all. A summary that kept
        # saying shortlisted after the tree said declined would be the hand-typed column again.
        t = tree()
        stale = summary.render_frame(t)
        t["opportunities"][0]["disposition"] = "declined"
        self.assertEqual(summary.drift(t, stale).code, "SUMMARY_DRIFT")

    def test_the_ledger_is_part_of_what_can_drift(self):
        t = tree()
        doc = summary.render_frame(t, ledger={"records": [{"source": "jira"}]})
        self.assertEqual(
            summary.drift(t, doc, ledger={"records": [{"source": "jira"}, {"source": "gong"}]}).code,
            "SUMMARY_DRIFT")

    def test_state_is_part_of_what_can_drift(self):
        state = {"sources_failed": [{"source": "gong", "reason": "no connector"}]}
        document = summary.render_frame(tree(), ledger={"records": []}, state=state)
        self.assertIsNone(summary.drift(tree(), document, {"records": []}, state))

    def test_a_document_rendered_with_state_drifts_when_state_is_withheld(self):
        state = {"sources_failed": [{"source": "gong", "reason": "no connector"}]}
        document = summary.render_frame(tree(), ledger={"records": []}, state=state)
        self.assertIsNotNone(summary.drift(tree(), document, {"records": []}, None))

    def test_a_new_failure_in_state_drifts_the_document(self):
        state = {"sources_failed": [{"source": "gong", "reason": "no connector"}]}
        document = summary.render_frame(tree(), ledger={"records": []}, state=state)
        state["sources_failed"].append({"source": "hubspot", "reason": "no connector"})
        self.assertIsNotNone(summary.drift(tree(), document, {"records": []}, state))

    def test_refresh_does_not_overwrite_a_correct_region_with_not_recorded(self):
        # refresh is the path every re-render after the first takes. Without state it would
        # reintroduce the defect on the next render of a correct document.
        state = {"sources_failed": [{"source": "gong", "reason": "no connector"}]}
        document = summary.render_frame(tree(), ledger={"records": []}, state=state)
        again = summary.refresh(tree(), document, {"records": []}, state)
        self.assertIn("- gong", again)
        self.assertNotIn("not recorded", again)

    def test_refresh_is_idempotent_with_state(self):
        state = {"sources_failed": [{"source": "gong", "reason": "no connector"}]}
        document = summary.render_frame(tree(), ledger={"records": []}, state=state)
        once = summary.refresh(tree(), document, {"records": []}, state)
        twice = summary.refresh(tree(), once, {"records": []}, state)
        self.assertEqual(once, twice)


class RefreshTests(unittest.TestCase):
    def test_agent_prose_survives_a_re_render(self):
        t = tree()
        doc = summary.render_frame(t) + "\n\nThe argument, at length.\n"
        t["outcome"]["target"] = "45%"
        out = summary.refresh(t, doc)
        self.assertIn("The argument, at length.", out)
        self.assertIn("45%", out)
        self.assertIsNone(summary.drift(t, out))

    def test_a_document_produced_by_the_current_frame_still_refreshes(self):
        # The case refresh exists for, kept explicit beside the two refusals below: every
        # region present, one of them stale, everything else preserved.
        t = tree()
        doc = summary.render_frame(t) + "\n\nThe argument, at length.\n"
        t["outcome"]["target"] = "45%"
        out = summary.refresh(t, doc)
        self.assertIsNone(summary.drift(t, out))
        self.assertIn("The argument, at length.", out)

    def test_a_missing_region_is_refused_rather_than_appended(self):
        # Appending it produced a document that passed --check while reading out of order:
        # the region landed after the appendices, below whatever heading it was meant to
        # replace. Enforcement first — the tool refuses, rather than a comment asking nobody
        # to refresh an old summary.
        t = tree()
        doc = summary.render_frame(t)
        start = doc.index(summary._open("reproduce"))
        with self.assertRaises(summary.DocumentPredatesFrame):
            summary.refresh(t, doc[:start])

    def test_the_refusal_names_the_missing_regions_and_says_what_to_do(self):
        t = tree()
        doc = summary.render_frame(t)
        start = doc.index(summary._open("outcome"))
        end = doc.index(summary._close("outcome")) + len(summary._close("outcome"))
        with self.assertRaises(summary.DocumentPredatesFrame) as caught:
            summary.refresh(t, doc[:start] + doc[end:])
        # Both halves of the instruction: where the old file goes, and that the argument has to
        # be carried across by hand. Half of it would leave somebody deleting 1,500 words.
        self.assertIn("outcome", str(caught.exception))
        self.assertIn("Move summary.md aside", str(caught.exception))
        self.assertIn("move your argument into the new sections", str(caught.exception))

    def test_the_refusal_leaves_the_document_untouched(self):
        # A refusal that had already rewritten four regions before it fired would be the
        # half-written file the unclosed-sentinel guard exists to prevent.
        t = tree()
        doc = summary.render_frame(t)
        start = doc.index(summary._open("reproduce"))
        broken = doc[:start]
        t["outcome"]["target"] = "45%"
        with self.assertRaises(summary.DocumentPredatesFrame):
            summary.refresh(t, broken)
        self.assertNotIn("45%", broken)

    def test_the_refusal_is_a_value_error_so_the_cli_path_already_catches_it(self):
        self.assertTrue(issubclass(summary.DocumentPredatesFrame, ValueError))

    def test_refreshing_an_unclosed_document_raises_rather_than_half_rewriting_it(self):
        t = tree()
        doc = summary.render_frame(t).replace(summary._close("outcome"), "")
        with self.assertRaises(ValueError):
            summary.refresh(t, doc)

    def test_a_second_refresh_changes_nothing(self):
        # Idempotence is what makes it safe to run on every gate.
        t = tree()
        once = summary.refresh(t, summary.render_frame(t) + "\n\nProse.\n")
        self.assertEqual(summary.refresh(t, once), once)


class UnverifiableInEvidenceBaseTests(unittest.TestCase):
    """The last of the three disclosures. The audit sample excludes these records, so without
    this line the summary's evidence base counts them and nothing says nobody can open them."""

    LEAD = "**Records nobody can re-open:**"

    def ledger_with(self, n, **over):
        recs = [{"id": f"EV-{i}", "source": "local", "local_ref": "a.pdf", "url": None}
                for i in range(1, n + 1)]
        return {"records": recs, "inference": [], **over}

    def line(self, *args, **kwargs):
        """The one line, not the whole document.

        `assertIn("3", out)` was the plan's assertion and could not fail: the frame already
        contains `## 3. Selected opportunities and solutions`.
        """
        out = summary.render_frame(*args, **kwargs)
        matches = [ln for ln in out.splitlines() if ln.startswith(self.LEAD)]
        self.assertEqual(len(matches), 1, f"expected exactly one {self.LEAD} line, got {matches}")
        return matches[0]

    def test_the_count_appears_in_the_evidence_base(self):
        self.assertEqual(self.line(tree(), ledger=self.ledger_with(3)),
                         f"{self.LEAD} 3 — cited to a dropped file with no online original, "
                         "not retained after the run")

    def test_zero_is_stated_rather_than_omitted(self):
        # An absent line and a zero count look identical, and one of them is a disclosure.
        self.assertEqual(self.line(tree(), ledger={"records": [], "inference": []}),
                         f"{self.LEAD} none")

    def test_no_ledger_at_all_says_not_recorded(self):
        # Distinct from "none": nobody counted, versus somebody counted and found zero.
        self.assertIn("not recorded", self.line(tree()))

    def test_an_unreadable_ledger_does_not_report_a_confident_none(self):
        # render_summary._load_ledger returns {} for an evidence.json that is missing or
        # will not parse. {}.get("records") is empty, so a count keyed on `is None` alone
        # would turn an unreadable file into a clean disclosure.
        self.assertIn("not recorded", self.line(tree(), ledger={}))

    def test_a_local_record_carrying_a_url_is_not_counted(self):
        # Keyed on the record, as sample.unverifiable is. A drop that exports something
        # online stays verifiable and must not inflate this number.
        led = self.ledger_with(2)
        led["records"][0]["url"] = "https://example.com/doc"
        self.assertEqual(self.line(tree(), ledger=led), f"{self.LEAD} 1 — cited to a dropped "
                         "file with no online original, not retained after the run")

    def test_duplicates_do_not_inflate_the_count(self):
        # The same rule the ledger count in audit_sample.py uses; the two numbers are quoted
        # side by side at the gate and must not disagree.
        led = self.ledger_with(2)
        led["records"][1]["duplicate_of"] = "EV-1"
        self.assertIn(f"{self.LEAD} 1 ", self.line(tree(), ledger=led))

    def test_the_line_sits_inside_a_generated_region(self):
        # Outside the sentinels it would be charged to the agent's word budget and, worse,
        # be hand-editable without the drift check noticing.
        out = summary.render_frame(tree(), ledger=self.ledger_with(3))
        self.assertIn(self.LEAD, out)
        self.assertNotIn(self.LEAD, summary.agent_text(out))

    def test_the_count_changes_the_frame_and_so_is_drift(self):
        # Both ledgers hold two `local` records, so the record total and the per-source
        # breakdown are identical and only the unverifiable count differs. Ledgers of
        # different sizes would drift on `_count(len(records))` alone, which is the existing
        # line and would have made this pass before the new one was written.
        two_open = self.ledger_with(2)
        two_open["records"][0]["url"] = "https://example.com/doc"
        doc = summary.render_frame(tree(), ledger=two_open)
        self.assertIsNotNone(summary.drift(tree(), doc, ledger=self.ledger_with(2)))




class AttributionSurfaceInEvidenceBaseTests(unittest.TestCase):
    """The fourth disclosure. `artifact` and `metric` are not asked for a speaker_role, and the
    record's author picks the kind — so the exemption is reachable from the collector's side and
    nothing said how much of a ledger had gone through it. In run A, 66 of 443."""

    LEAD = "**Records the validator does not ask to attribute:**"

    def ledger(self, *records):
        return {"records": list(records), "inference": []}

    def rec(self, rid, kind, role=None):
        return {"id": rid, "kind": kind, "speaker_role": role}

    def line(self, *args, **kwargs):
        out = summary.render_frame(*args, **kwargs)
        matches = [ln for ln in out.splitlines() if ln.startswith(self.LEAD)]
        self.assertEqual(len(matches), 1, f"expected exactly one {self.LEAD} line, got {matches}")
        return matches[0]

    def test_the_count_appears_in_the_evidence_base(self):
        line = self.line(tree(), ledger=self.ledger(
            self.rec("EV-1", "artifact"), self.rec("EV-2", "verbatim", "ops lead")))
        self.assertIn("1 of 2", line)

    def test_zero_is_stated_rather_than_omitted(self):
        # An absent line and a zero count look identical, and only one of them is a disclosure.
        line = self.line(tree(), ledger=self.ledger(self.rec("EV-1", "verbatim", "ops lead")))
        self.assertIn("none", line)

    def test_no_ledger_is_not_recorded_rather_than_none(self):
        # "none" claims somebody counted. Rendering without a ledger, nobody did.
        self.assertIn("not recorded", self.line(tree()))

    def test_it_names_the_records_attributed_despite_the_exemption(self):
        line = self.line(tree(), ledger=self.ledger(
            self.rec("EV-1", "artifact"), self.rec("EV-2", "metric", "Shopify docs")))
        self.assertIn("A further 1", line)

    def test_it_says_nothing_further_when_there_are_none(self):
        self.assertNotIn("A further", self.line(tree(), ledger=self.ledger(
            self.rec("EV-1", "artifact"))))

    def test_it_does_not_read_as_a_defect(self):
        # The line reports a surface no rule covers, which is not a rule that failed —
        # MISSING_PROVENANCE reports those. Wording that implied otherwise would have a reader
        # chasing 66 records that are each individually fine.
        line = self.line(tree(), ledger=self.ledger(self.rec("EV-1", "artifact")))
        self.assertIn("an artefact has no speaker", line)
        for alarm in ("error", "invalid", "must", "fix"):
            self.assertNotIn(alarm, line.lower())

    def test_it_agrees_with_the_number_the_validator_prints(self):
        # Quoted side by side at a gate. Two derivations of one number is how they diverge.
        from scripts.discovery_lib import validate
        led = self.ledger(self.rec("EV-1", "artifact"), self.rec("EV-2", "metric", "docs"),
                          self.rec("EV-3", "verbatim", "ops lead"))
        unattributed, _, total = validate.attribution_surface(led)
        self.assertIn(f"{unattributed} of {total}", self.line(tree(), ledger=led))


class DerivedBudgetTests(unittest.TestCase):
    """A flat 1,500 words compressed section 6 to 23 words per risk, which is where the review's
    'jargon and shortcuts' came from: at 23 words you write a noun stack, not a sentence. The
    budget now scales with how much the tree says there is to write."""

    def small(self):
        return tree(solutions=[solution("SOL-1", "design")], assumptions=[])

    def large(self):
        return tree(
            solutions=[solution("SOL-1", "design"), solution("SOL-2", "design")]
            + [solution(f"SOL-{n}") for n in range(3, 8)],
            assumptions=[assumption(f"ASM-{n}") for n in range(1, 5)])

    def test_the_budget_grows_with_the_number_of_items(self):
        self.assertGreater(summary.budget_words(self.large()),
                           summary.budget_words(self.small()))

    def test_the_budget_is_a_known_number_for_a_known_tree(self):
        # Pinned, not restated from the constants: a test that recomputes BASE + PER_ITEM *
        # item_count passes for any values of them, so changing a constant by accident would
        # cost nothing. One design solution is three risks and nothing else.
        self.assertEqual(summary.item_count(self.small()), 3)
        self.assertEqual(summary.budget_words(self.small()), 1180)

    def test_a_larger_tree_is_pinned_too(self):
        # Two designs (six risks), five sketches (three paid alternatives), four assumptions.
        self.assertEqual(summary.item_count(self.large()), 13)
        self.assertEqual(summary.budget_words(self.large()), 1780)

    def test_the_budget_pays_for_three_alternatives_however_many_were_sketched(self):
        many = tree(solutions=[solution("SOL-1", "design")]
                    + [solution(f"SOL-{n}") for n in range(2, 11)], assumptions=[])
        self.assertEqual(summary.item_count(many), 3 + 3)

    def test_the_budget_and_the_frame_agree_on_how_many_alternatives(self):
        # The drift this shared-code project exists to prevent: a budget that pays for three
        # while the frame renders nine. Counted from the rendered section, not from a constant.
        many = tree(solutions=[solution("SOL-1", "design")]
                    + [solution(f"SOL-{n}") for n in range(2, 11)], assumptions=[])
        section = summary.render_frame(many).split("## 5.")[1].split("## 6.")[0]
        rendered = [s["id"] for s in many["solutions"] if f'**{s["id"]}**' in section]
        self.assertEqual(len(rendered), summary.ALTERNATIVES_SHOWN)
        self.assertEqual(
            summary.item_count(many),
            len(rendered) + 1 * len(summary.RISK_CATEGORIES))

    def test_the_three_alternatives_are_the_first_sketched_in_tree_order(self):
        many = tree(solutions=[solution("SOL-1", "design")]
                    + [solution(f"SOL-{n}") for n in range(2, 11)], assumptions=[])
        section = summary.render_frame(many).split("## 5.")[1].split("## 6.")[0]
        for sid in ("SOL-2", "SOL-3", "SOL-4"):
            self.assertIn(sid, section)
        self.assertNotIn("SOL-5", section)

    def test_a_solution_of_neither_depth_is_named_rather_than_filed_as_an_alternative(self):
        # `depth` is an enum of sketch|design and validate errors on anything else, so a third
        # value is a broken record, not a kind of option. Filing it under alternatives would
        # buy it 60 words and present it as something somebody considered and rejected.
        odd = tree(solutions=[solution("SOL-1", "design"), solution("SOL-2", depth="wireframe")],
                   assumptions=[])
        self.assertEqual(summary.item_count(odd), summary.item_count(self.small()))
        out = summary.render_frame(odd)
        self.assertIn("SOL-2", out.split("## 5.")[1].split("## 6.")[0])
        self.assertIn("wireframe", out)
        # The complaint that started this work was about wording; "1 solutions carry" in the
        # document being fixed for prose quality is not defensible, here or in section 2.
        self.assertIn("1 solution carries", out)
        self.assertNotIn("1 solutions", out)

    def test_the_counts_in_the_new_sections_read_as_english(self):
        many = tree(solutions=[solution("SOL-1", "design")]  # five sketched, three shown
                    + [solution(f"SOL-{n}") for n in range(2, 7)], assumptions=[])
        one_over = tree(solutions=[solution("SOL-1", "design")]  # four sketched, three shown
                        + [solution(f"SOL-{n}") for n in range(2, 6)], assumptions=[])
        self.assertIn("Not listed here: 1 further sketched solution.",
                      summary.render_frame(one_over))
        self.assertIn("Not listed here: 2 further sketched solutions.",
                      summary.render_frame(many))

    def test_over_budget_reports_the_derived_number_not_a_constant(self):
        t = self.small()
        document = summary.render_frame(t) + "\n" + ("word " * 9000)
        errors, _ = summary.check_budget(document, t)
        self.assertEqual([e.code for e in errors], ["SUMMARY_TOO_LONG"])
        self.assertIn(str(summary.budget_words(t)), errors[0].message)
        self.assertNotIn("1500", errors[0].message)

    def test_the_message_says_how_the_number_was_derived(self):
        # A limit a reader cannot reconstruct is one they argue with rather than act on.
        t = self.large()
        errors, _ = summary.check_budget(summary.render_frame(t) + " word" * 9000, t)
        message = errors[0].message
        # Each number tied to the role it plays, not merely present: BASE and TECHNICAL are
        # both 500, so asserting that "500" appears would pass with the two of them swapped.
        self.assertIn(f"{summary.BUDGET_BASE} for section 4", message)
        self.assertIn(f"{summary.BUDGET_PER_ITEM} words for each of 13 items", message)
        self.assertIn(f"{summary.BUDGET_TECHNICAL} for part 2", message)
        self.assertIn("3 alternatives", message)
        self.assertIn("2 pursued solutions × 3 risk categories", message)
        self.assertIn("4 assumptions", message)

    def test_a_document_that_fits_the_large_tree_does_not_fit_the_small_one(self):
        # The behaviour the whole change is for, stated once without reference to a constant.
        small, large = self.small(), self.large()
        words = summary.budget_words(small) + 100
        document = (summary.render_frame(large) + "\n\n"
                    + " ".join(["word"] * (words - summary.word_count(
                        summary.render_frame(large)))))
        self.assertEqual(summary.check_budget(document, large)[0], [])
        self.assertEqual([e.code for e in summary.check_budget(document, small)[0]],
                         ["SUMMARY_TOO_LONG"])


class TwoPartFrameTests(unittest.TestCase):
    """The review asked for a general-audience and a technical part, and named sections 6 and 7
    unreadable. Both were the most compressed in the document, and neither was asked a question
    the tree could pose for the author."""

    def test_the_frame_has_two_parts_and_the_technical_one_holds_the_appendices(self):
        text = summary.render_frame(tree(solutions=[solution("SOL-1", "design")]))
        self.assertIn("## Part 1 — For everyone", text)
        self.assertIn("## Part 2 — How this conclusion was reached", text)
        self.assertLess(text.index("## Part 2"), text.index("Appendix — evidence base"))

    def test_part_one_holds_the_argument_and_part_two_does_not(self):
        text = summary.render_frame(tree(solutions=[solution("SOL-1", "design")]))
        for heading in ("## 4. Why this, and not the others", "## 5.", "## 6.", "## 7."):
            self.assertLess(text.index(heading), text.index("## Part 2"), heading)

    def test_the_risk_frame_names_every_pursued_solution(self):
        t = tree(solutions=[solution("SOL-1", "design"), solution("SOL-2", "design")])
        section = summary.render_frame(t).split("## 6.")[1].split("## 7.")[0]
        self.assertIn("SOL-1", section)
        self.assertIn("SOL-2", section)

    def test_the_three_risk_categories_are_the_ones_the_skill_asks_for(self):
        # Pinned literally. The test below iterates RISK_CATEGORIES, so it would pass happily
        # on a tuple somebody had quietly shortened — and the budget scales on its length.
        self.assertEqual(summary.RISK_CATEGORIES, ("delivery", "commercial", "platform"))

    def test_the_risk_frame_asks_each_pursued_solution_all_three_categories(self):
        # Three named categories is what 23 words per risk could not hold. Counted per
        # solution so a frame that named them once at the top would fail.
        t = tree(solutions=[solution("SOL-1", "design"), solution("SOL-2", "design")])
        section = summary.render_frame(t).split("## 6.")[1].split("## 7.")[0]
        for category in summary.RISK_CATEGORIES:
            self.assertEqual(section.count(f"**{category}**"), 2, category)

    def test_a_sketched_solution_gets_no_risk_rows(self):
        t = tree(solutions=[solution("SOL-1", "design"), solution("SOL-9")])
        section = summary.render_frame(t).split("## 6.")[1].split("## 7.")[0]
        self.assertNotIn("SOL-9", section)

    def test_the_task_frame_puts_the_riskiest_assumption_first(self):
        t = tree(solutions=[solution("SOL-1", "design")],
                 assumptions=[assumption("ASM-1"),
                              assumption("ASM-2", type="desirability", riskiest=True)])
        section = summary.render_frame(t).split("## 7.")[1]
        self.assertLess(section.index("ASM-2"), section.index("ASM-1"))

    def test_the_task_frame_keeps_tree_order_among_the_rest(self):
        t = tree(solutions=[solution("SOL-1", "design")],
                 assumptions=[assumption("ASM-1"), assumption("ASM-2"),
                              assumption("ASM-3", riskiest=True)])
        section = summary.render_frame(t).split("## 7.")[1]
        self.assertLess(section.index("ASM-3"), section.index("ASM-1"))
        self.assertLess(section.index("ASM-1"), section.index("ASM-2"))

    def test_the_task_frame_names_the_four_attributes_the_skill_demands(self):
        t = tree(solutions=[solution("SOL-1", "design")], assumptions=[assumption("ASM-1")])
        section = summary.render_frame(t).split("## 7.")[1]
        self.assertIn("statement of ASM-1", section)
        self.assertIn("viability", section)
        self.assertIn("falsified", section)
        self.assertIn("cheapest test", section)

    def test_a_task_says_whether_the_tree_records_a_test_without_quoting_it(self):
        # The recorded tests run to 100-150 words each in both real runs, and section 7 sits in
        # part 1, which a general audience reads. Quoting them would duplicate `ost.md` and make
        # the section unreadable the other way; saying nothing would hide an assumption nobody
        # has yet said how to test.
        t = tree(solutions=[solution("SOL-1", "design")],
                 assumptions=[assumption("ASM-1", test="a very distinctive recorded test"),
                              assumption("ASM-2", test="")])
        section = summary.render_frame(t).split("## 7.")[1]
        self.assertNotIn("a very distinctive recorded test", section)
        self.assertIn("records a test for this one", section)
        self.assertIn("ASSUMPTION_WITHOUT_TEST", section)

    def test_the_new_sections_are_generated_regions_that_drift_with_the_tree(self):
        for name in ("alternatives", "risks", "tasks"):
            self.assertIn(name, summary.REGIONS)
        t = tree(solutions=[solution("SOL-1", "design")], assumptions=[])
        stale = summary.render_frame(t)
        t["solutions"].append(solution("SOL-2", "design"))
        self.assertEqual(summary.drift(t, stale).code, "SUMMARY_DRIFT")

    def test_a_new_assumption_drifts_the_task_section(self):
        t = tree(solutions=[solution("SOL-1", "design")], assumptions=[assumption("ASM-1")])
        stale = summary.render_frame(t)
        t["assumptions"].append(assumption("ASM-2"))
        self.assertEqual(summary.drift(t, stale).code, "SUMMARY_DRIFT")

    def test_a_fresh_frame_is_drift_free_and_within_its_own_budget(self):
        t = tree(solutions=[solution("SOL-1", "design"), solution("SOL-2")],
                 assumptions=[assumption("ASM-1", riskiest=True)])
        document = summary.render_frame(t)
        self.assertIsNone(summary.drift(t, document))
        self.assertEqual(summary.check_budget(document, t)[0], [])


class WhereTheAuthorsWordsGoTests(unittest.TestCase):
    """The budget must measure the two sections the review called unreadable. It does that only
    if the prose the author writes for them lands outside the sentinels."""

    def frame(self):
        return summary.render_frame(tree(solutions=[solution("SOL-1", "design")],
                                         assumptions=[assumption("ASM-1", riskiest=True)]))

    def test_prose_written_under_the_risk_block_is_charged_to_the_budget(self):
        document = self.frame()
        after = document.index(summary._close("risks")) + len(summary._close("risks"))
        written = document[:after] + "\n\n" + " ".join(["word"] * 300) + document[after:]
        self.assertEqual(summary.word_count(written), summary.word_count(document) + 300)

    def test_prose_typed_inside_the_risk_block_is_neither_counted_nor_kept(self):
        # The known blind spot, pinned rather than fixed: agent_text strips generated regions,
        # so words typed inside one are invisible to the budget and to the citation check —
        # and refresh replaces the region wholesale, so they are also destroyed on the next
        # render. The frame's own instruction line is what keeps an author out of there.
        t = tree(solutions=[solution("SOL-1", "design")],
                 assumptions=[assumption("ASM-1", riskiest=True)])
        document = summary.render_frame(t)
        spoiled = document.replace(summary._close("risks"),
                                   "smuggled " * 300 + summary._close("risks"))
        self.assertEqual(summary.word_count(spoiled), summary.word_count(document))
        self.assertNotIn("smuggled", summary.refresh(t, spoiled))

    def test_the_frame_tells_the_author_where_to_write(self):
        for name in ("alternatives", "risks", "tasks"):
            self.assertIn("below this block", summary._extract(self.frame(), name))


class DocumentsWrittenBeforeTheSplitTests(unittest.TestCase):
    """Both real runs' summaries predate sections 5-7 becoming generated regions, and someone
    will point the tool at one. What happens then is pinned here rather than discovered."""

    def pre_split(self, t):
        """A summary of the shape this task replaces: the new regions cut out, headings typed."""
        document = summary.render_frame(t)
        for name in ("alternatives", "risks", "tasks"):
            start = document.index(summary._open(name))
            end = document.index(summary._close(name)) + len(summary._close(name))
            document = document[:start] + document[end:]
        return document + "\n## 6. Risks\n\nThe risks, as somebody once typed them.\n"

    def test_it_is_reported_as_drifted_rather_than_passing_or_crashing(self):
        t = tree(solutions=[solution("SOL-1", "design")], assumptions=[])
        problem = summary.drift(t, self.pre_split(t))
        self.assertIsNotNone(problem)
        self.assertEqual(problem.code, "SUMMARY_DRIFT")
        self.assertIn("alternatives", problem.message)

    def test_refresh_refuses_it_rather_than_repairing_it_into_nonsense(self):
        # It used to append the three regions after the appendices, leaving the hand-typed
        # section 6 above them and the whole document passing --check. A green check on a
        # document nobody would want to read is worse than a red one.
        t = tree(solutions=[solution("SOL-1", "design")], assumptions=[])
        with self.assertRaises(summary.DocumentPredatesFrame) as caught:
            summary.refresh(t, self.pre_split(t))
        message = str(caught.exception)
        for name in ("alternatives", "risks", "tasks"):
            self.assertIn(name, message)
        self.assertIn("older frame", message)

    def test_the_refusal_does_not_fire_on_a_document_of_the_current_shape(self):
        # The refusal is only worth anything if the everyday path still works.
        t = tree(solutions=[solution("SOL-1", "design")], assumptions=[])
        document = summary.render_frame(t) + "\n\nThe argument, at length.\n"
        out = summary.refresh(t, document)
        self.assertIsNone(summary.drift(t, out))
        self.assertIn("The argument, at length.", out)



class TestAnsweredScaffolding(unittest.TestCase):
    """Sections 5-7 are a question sheet while they are being written, and a finished document
    once they are. An `Owed:` prompt left under an item the prose below already answers reads as
    a task nobody did, so each prompt goes once the prose directly below the block names its ID,
    and the instruction and guidance go once every item in the block is answered."""

    def tree(self):
        return tree(solutions=[solution("SOL-1"), solution("SOL-2"), solution("SOL-3"),
                               solution("SOL-4", "design")],
                    assumptions=[assumption("ASM-1", parent="SOL-4", riskiest=True),
                                 assumption("ASM-2", parent="SOL-4")])

    @staticmethod
    def below(document, region, prose):
        """Put prose directly below a generated block, where the author is told to write."""
        return document.replace(summary._close(region),
                                summary._close(region) + "\n\n" + prose + "\n", 1)

    def alternatives_item(self, document, sid):
        """The lines of one item in the alternatives region, up to the next item."""
        region = summary._extract(document, "alternatives")
        start = region.index(f"- **{sid}**")
        nxt = region.find("\n- **", start + 1)
        return region[start:nxt if nxt != -1 else len(region)]

    def answer_everything(self, document):
        document = self.below(document, "alternatives", "**SOL-1**, **SOL-2** and **SOL-3** lost.")
        document = self.below(document, "risks", "**SOL-4** could fail three ways.")
        return self.below(document, "tasks", "**ASM-1** first, then **ASM-2**.")

    def test_no_document_frame_unchanged(self):
        t = self.tree()
        frame = summary.render_frame(t)
        self.assertEqual(frame, summary.render_frame(t, document=None))
        self.assertEqual(frame.count("Owed:"), 3 + 2)

    def test_owed_line_dropped_for_named_solution(self):
        t = self.tree()
        doc = self.below(summary.refresh(t, summary.render_frame(t)), "alternatives",
                         "**SOL-2** lost on evidence weight.")
        out = summary.refresh(t, doc)
        self.assertNotIn("Owed", self.alternatives_item(out, "SOL-2"))
        self.assertIn("Owed", self.alternatives_item(out, "SOL-1"))
        self.assertIn("Owed", self.alternatives_item(out, "SOL-3"))
        self.assertIn("_Write ", summary._extract(out, "alternatives"))

    def test_all_answered_drops_write_below_and_guidance(self):
        t = self.tree()
        out = summary.refresh(t, self.answer_everything(summary.render_frame(t)))
        for name in ("alternatives", "risks", "tasks"):
            region = summary._extract(out, name)
            self.assertNotIn("_Write ", region, name)
            self.assertNotIn("Owed:", region, name)
        # Only the scaffolding goes: the items and their facts stay.
        self.assertIn("- **SOL-2**", summary._extract(out, "alternatives"))
        self.assertIn("**delivery**", summary._extract(out, "risks"))
        self.assertIn("Type: viability", summary._extract(out, "tasks"))
        self.assertNotIn("_The first", summary._extract(out, "alternatives"))
        self.assertNotIn("_One row per", summary._extract(out, "risks"))
        self.assertNotIn("_Riskiest first", summary._extract(out, "tasks"))

    def test_prefix_id_does_not_answer(self):
        t = self.tree()
        out = summary.refresh(t, self.below(summary.render_frame(t), "alternatives",
                                            "**SOL-10** is a different solution."))
        self.assertIn("Owed", self.alternatives_item(out, "SOL-1"))

    def test_id_named_in_a_later_section_does_not_answer(self):
        t = self.tree()
        out = summary.refresh(t, self.below(summary.render_frame(t), "tasks",
                                            "SOL-2 comes up again here."))
        self.assertIn("Owed", self.alternatives_item(out, "SOL-2"))

    def test_empty_blocks_keep_their_text(self):
        t = tree(solutions=[], assumptions=[])
        doc = summary.render_frame(t)
        self.assertEqual(summary.refresh(t, doc), doc)
        self.assertIn("_Write ", summary._extract(doc, "tasks"))

    def test_answered_ids_reads_only_the_prose_below_the_block(self):
        t = self.tree()
        doc = self.below(summary.render_frame(t), "alternatives", "SOL-2 and ASM-1, not SOL-3a or XSOL-4.")
        self.assertEqual(summary.answered_ids(doc, "alternatives"), {"SOL-2", "ASM-1"})
        self.assertEqual(summary.answered_ids(doc, "risks"), set())
        self.assertEqual(summary.answered_ids("no regions at all", "risks"), set())

    def test_drift_flags_a_pre_release_render(self):
        t = self.tree()
        document = self.answer_everything(summary.render_frame(t))
        problem = summary.drift(t, document)
        self.assertIsNotNone(problem)
        self.assertEqual(problem.code, "SUMMARY_DRIFT")
        self.assertIsNone(summary.drift(t, summary.refresh(t, document)))

    def test_refresh_is_idempotent(self):
        t = self.tree()
        for doc in (summary.render_frame(t), self.answer_everything(summary.render_frame(t)),
                    self.below(summary.render_frame(t), "alternatives", "SOL-2 lost.")):
            once = summary.refresh(t, doc)
            self.assertEqual(summary.refresh(t, once), once)


class TestQuickNotice(unittest.TestCase):
    """A quick result must not be mistaken for a full one, so the document says which it is.

    Generated rather than asked for: a sentence the author has to remember is one that goes
    missing from the copy somebody forwards.
    """

    QUICK = {"mode": "quick"}
    DEMO = {"mode": "quick", "demo": True}
    TEXT = ("> **Quick run: a first look, not a basis for a decision.** One research round, one "
            "bet designed. Evidence that was set aside was not re-checked against the "
            "recommendation.")
    NOBODY = "The demo confirmed its own gates; no person made these decisions."

    def frame(self, state):
        return summary.render_frame(tree(), {"records": []}, state)

    def refresh(self, document, state):
        return summary.refresh(tree(), document, {"records": []}, state)

    def drift(self, document, state):
        return summary.drift(tree(), document, {"records": []}, state)

    def without_notice(self, document):
        start = document.index("<!-- generated:quick_notice -->")
        close = "<!-- /generated:quick_notice -->"
        return document[:start] + document[document.index(close) + len(close):]

    def test_a_quick_frame_opens_with_the_notice(self):
        doc = self.frame(self.QUICK)
        self.assertEqual(doc.splitlines()[:5],
                         ["# Discovery Summary — demo", "", "<!-- generated:quick_notice -->",
                          self.TEXT, "<!-- /generated:quick_notice -->"])
        self.assertNotIn(self.NOBODY, doc)

    def test_the_demo_says_nobody_decided(self):
        self.assertIn(f"{self.TEXT} {self.NOBODY}\n", self.frame(self.DEMO))

    def test_a_full_frame_has_no_notice(self):
        for state in (None, {}, {"mode": "full"}, {"mode": "Quick"}):
            with self.subTest(state=state):
                self.assertNotIn(summary.QUICK_REGION, self.frame(state))

    def test_an_untouched_quick_document_does_not_drift(self):
        self.assertIsNone(self.drift(self.frame(self.QUICK), self.QUICK))

    def test_a_notice_that_is_gone_edited_moved_or_left_over_is_drift(self):
        quick = self.frame(self.QUICK)
        block = quick[quick.index("<!-- generated:quick_notice"):quick.index("## Part 1")]
        cases = {
            "gone": (self.without_notice(quick), self.QUICK),
            "edited": (quick.replace("not a basis for a decision", "ready to act on"),
                       self.QUICK),
            "moved": (self.without_notice(quick) + "\n" + block, self.QUICK),
            "left over": (quick, {"mode": "full"}),
        }
        for name, (document, state) in cases.items():
            with self.subTest(case=name):
                problem = self.drift(document, state)
                self.assertIsNotNone(problem)
                self.assertEqual("SUMMARY_DRIFT", problem.code)
                self.assertIn("quick_notice", problem.message)

    def test_refresh_puts_the_notice_back_and_keeps_the_prose(self):
        quick = self.frame(self.QUICK).replace(
            "## 4. Why this, and not the others\n",
            "## 4. Why this, and not the others\n\nThe argument, at length.\n")
        block = quick[quick.index("<!-- generated:quick_notice"):quick.index("## Part 1")]
        damaged = {"gone": self.without_notice(quick),
                   "edited": quick.replace("a first look", "a full look"),
                   "moved": self.without_notice(quick) + "\n" + block,
                   "title gone too": self.without_notice(quick).split("\n", 1)[1]}
        for name, document in damaged.items():
            with self.subTest(case=name):
                once = self.refresh(document, self.QUICK)
                self.assertEqual(1, once.count(self.TEXT))
                self.assertLess(once.index(self.TEXT), once.index("## Part 1"))
                self.assertIn("The argument, at length.", once)
                self.assertIsNone(self.drift(once, self.QUICK))
                self.assertEqual(once, self.refresh(once, self.QUICK))

    def test_refresh_leaves_an_intact_quick_document_alone(self):
        doc = self.frame(self.QUICK)
        self.assertEqual(doc, self.refresh(doc, self.QUICK))

    def test_refresh_removes_a_notice_from_a_full_run(self):
        doc = self.frame(self.QUICK).replace(
            "## 4. Why this, and not the others\n",
            "## 4. Why this, and not the others\n\nThe argument, at length.\n")
        once = self.refresh(doc, {"mode": "full"})
        self.assertNotIn("quick_notice", once)
        self.assertNotIn("Quick run", once)
        self.assertIn("The argument, at length.", once)
        self.assertIsNone(self.drift(once, {"mode": "full"}))

    def test_the_notice_costs_no_words(self):
        self.assertEqual(summary.word_count(self.frame(None)),
                         summary.word_count(self.frame(self.DEMO)))


if __name__ == "__main__":
    unittest.main()
