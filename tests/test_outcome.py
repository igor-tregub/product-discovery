"""The outcome as something somebody has to reconfirm once the research has come back.

`review` states facts and nothing else — no score, no verdict, no threshold — because whether an
outcome still fits its evidence is a judgement about the claim. So these tests pin the facts and
the arithmetic behind them, never a pass or a fail.

`stale_confirmation` is the enforced half, and what it enforces is not the PM's answer but that
somebody was asked. Its tests pin the three ways a confirmation stops holding, and — just as
importantly — the changes that must NOT re-open the gate, because a rule that fires on re-wrapped
prose is a rule people route around.
"""
import unittest

from scripts.discovery_lib import outcome


def tree(**over):
    base = {
        "run": "demo",
        "outcome": {"id": "OUT-1", "statement": "Reduce the thing", "metric": "% of instances"},
        "opportunities": [], "solutions": [], "assumptions": [],
    }
    base.update(over)
    return base


def opp(nid="OPP-1", **over):
    base = {"id": nid, "need": "n", "framing": "need", "confidence": "high", "evidence": []}
    base.update(over)
    return base


def ledger(*ids):
    return {"records": [{"id": i} for i in ids], "inference": []}


def confirmation(**over):
    base = {"statement": "Reduce the thing", "metric": "% of instances",
            "round": 1, "decision": "kept", "date": "2026-09-23"}
    base.update(over)
    return base


def solutioning():
    """A tree with a solution in it — the state in which the confirmation is required.

    A solution is a thing that happened, where a phase field is a claim the run makes about
    itself. `check_dispositions` reads its trigger off the tree for the same reason.
    """
    return tree(solutions=[{"id": "SOL-1", "opportunity": "OPP-1", "summary": "s",
                            "depth": "sketch", "feasibility": "high", "effort": "M"}])


class ReviewTests(unittest.TestCase):
    def test_it_reports_the_outcome_as_the_tree_holds_it(self):
        t = tree()
        t["outcome"]["baseline"] = "unknown — not derivable from round 1"
        found = outcome.review(t, ledger(), {})
        self.assertEqual("Reduce the thing", found["statement"])
        self.assertEqual("% of instances", found["metric"])
        # Verbatim, not flattened to set/not-set. Run B's baseline is a paragraph about why
        # no baseline is derivable, with citations — the most informative thing either run has
        # put in the field, and a summary of it would throw exactly that away.
        self.assertEqual("unknown — not derivable from round 1", found["baseline"])
        self.assertIsNone(found["target"])

    def test_it_counts_what_hangs_off_the_outcome(self):
        t = tree(opportunities=[
            opp("OPP-1", evidence=["EV-1", "EV-2"]),
            opp("OPP-2", confidence="medium", evidence=["EV-1"]),
            opp("OPP-3", confidence="medium", evidence=[], unsupported=True)])
        found = outcome.review(t, ledger("EV-1", "EV-2"), {})["opportunities"]
        self.assertEqual(3, found["total"])
        self.assertEqual(1, found["unsupported"])
        self.assertEqual({"high": 1, "medium": 2}, found["confidence"])
        self.assertEqual((0, 2), (found["evidence_min"], found["evidence_max"]))

    def test_it_counts_how_much_of_the_research_the_tree_uses(self):
        # The one figure this adds over EVIDENCE REACH, and the question being asked: of what the
        # research collected, how much hangs off this outcome at all.
        t = tree(opportunities=[opp(evidence=["EV-1", "EV-2"])])
        found = outcome.review(t, ledger("EV-1", "EV-2", "EV-3", "EV-4"), {})
        self.assertEqual(4, found["records"])
        self.assertEqual(2, found["supporting"])

    def test_a_dangling_citation_cannot_inflate_the_supporting_count(self):
        # Intersected with the ledger. Without that, a node citing a record that does not exist
        # would make the tree look like it rested on more research than was collected.
        t = tree(opportunities=[opp(evidence=["EV-1", "EV-404"])])
        found = outcome.review(t, ledger("EV-1"), {})
        self.assertEqual(1, found["supporting"])

    def test_the_outcomes_own_citations_count_as_supporting(self):
        t = tree()
        t["outcome"]["evidence"] = ["EV-1"]
        self.assertEqual(1, outcome.review(t, ledger("EV-1"), {})["supporting"])

    def test_it_carries_the_round_and_what_is_still_open(self):
        state = {"iterations_used": 2, "iterations_max": 2,
                 "sources_failed": [{"source": "confluence", "reason": "403"}],
                 "sources_deferred_to_round_2": ["productboard"]}
        found = outcome.review(tree(), ledger(), state)
        self.assertEqual((2, 2), (found["round"], found["rounds_max"]))
        self.assertEqual(1, len(found["sources_failed"]))
        self.assertEqual(["productboard"], found["sources_deferred"])

    def test_an_empty_run_reports_zeroes_rather_than_failing(self):
        found = outcome.review({}, {}, None)
        self.assertEqual(0, found["records"])
        self.assertEqual(0, found["supporting"])
        self.assertEqual(0, found["opportunities"]["total"])
        self.assertIsNone(found["round"])


class StaleConfirmationTests(unittest.TestCase):
    def test_it_is_silent_before_solutioning_has_started(self):
        # At Gate 1 the ledger is empty, so the question is not answerable and asking it would
        # only train agents to confirm a sentence against no evidence.
        self.assertIsNone(outcome.stale_confirmation(tree(), {}))

    def test_an_absent_confirmation_is_reported_once_solutioning_has_started(self):
        reason = outcome.stale_confirmation(solutioning(), {"iterations_used": 1})
        self.assertIn("no outcome confirmation is recorded", reason)

    def test_a_matching_confirmation_holds(self):
        state = {"iterations_used": 1, "outcome_confirmed": confirmation()}
        self.assertIsNone(outcome.stale_confirmation(solutioning(), state))

    def test_an_edited_statement_re_opens_the_gate(self):
        t = solutioning()
        t["outcome"]["statement"] = "Reduce something else entirely"
        state = {"iterations_used": 1, "outcome_confirmed": confirmation()}
        reason = outcome.stale_confirmation(t, state)
        self.assertIn("statement has changed", reason)
        self.assertIn("Reduce the thing", reason)

    def test_an_edited_metric_re_opens_the_gate(self):
        t = solutioning()
        t["outcome"]["metric"] = "a different measure"
        state = {"iterations_used": 1, "outcome_confirmed": confirmation()}
        self.assertIn("metric has changed", outcome.stale_confirmation(t, state))

    def test_a_later_research_round_re_opens_the_gate(self):
        # The answer was about what round 1 found. Round 2 found more.
        state = {"iterations_used": 2, "outcome_confirmed": confirmation(round=1)}
        reason = outcome.stale_confirmation(solutioning(), state)
        self.assertIn("confirmed after round 1", reason)
        self.assertIn("round 2", reason)

    def test_re_wrapping_or_re_casing_the_statement_is_not_an_edit(self):
        # The half that keeps this usable. The prose is hard-wrapped, so a reflow changes the
        # whitespace of every long statement, and re-opening the gate over that would make the
        # rule something people route around rather than answer.
        t = solutioning()
        t["outcome"]["statement"] = "  REDUCE   the\n  thing  "
        state = {"iterations_used": 1, "outcome_confirmed": confirmation()}
        self.assertIsNone(outcome.stale_confirmation(t, state))

    def test_a_confirmation_that_is_not_an_object_is_no_confirmation(self):
        # `"outcome_confirmed": true` is the shape somebody reaches for first, and it is exactly
        # the boolean this design refuses: it would go on saying somebody looked after the
        # outcome had been rewritten underneath it.
        for value in (True, "yes", ["kept"], None):
            with self.subTest(value=value):
                state = {"iterations_used": 1, "outcome_confirmed": value}
                self.assertIn("no outcome confirmation is recorded",
                              outcome.stale_confirmation(solutioning(), state))

    def test_an_unreadable_decision_is_reported_rather_than_accepted(self):
        state = {"iterations_used": 1, "outcome_confirmed": confirmation(decision="looked at it")}
        reason = outcome.stale_confirmation(solutioning(), state)
        self.assertIn("not one of", reason)

    def test_every_allowed_decision_is_accepted(self):
        # `kept` included. An outcome the research confirmed is the ordinary result, and if only
        # a change could satisfy the gate the gate would be pressure to change something.
        for decision in outcome.DECISIONS:
            with self.subTest(decision=decision):
                state = {"iterations_used": 1,
                         "outcome_confirmed": confirmation(decision=decision)}
                self.assertIsNone(outcome.stale_confirmation(solutioning(), state))

    def test_a_state_that_is_not_a_mapping_is_somebody_elses_report(self):
        # STATE_UNREADABLE is raised elsewhere for this. One file's fault reported twice from one
        # run reads to a PM as two faults.
        self.assertIsNone(outcome.stale_confirmation(solutioning(), ["not", "a", "mapping"]))


if __name__ == "__main__":
    unittest.main()
