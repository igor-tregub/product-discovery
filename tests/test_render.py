import unittest

from scripts.discovery_lib import render


def tree(**over):
    base = {
        "run": "demo",
        "outcome": {"id": "OUT-1", "statement": "Raise the thing", "metric": "% of instances",
                    "baseline": "unknown", "target": None},
        "opportunities": [],
        "solutions": [],
        "assumptions": [],
    }
    base.update(over)
    return base


def opp(oid="OPP-1", need="a need", **over):
    base = {"id": oid, "need": need, "framing": "need", "parent": "OUT-1",
            "confidence": "high", "evidence": ["EV-1"]}
    base.update(over)
    return base


def sol(sid="SOL-1", summary="a solution", **over):
    base = {"id": sid, "opportunity": "OPP-1", "summary": summary, "depth": "sketch",
            "feasibility": "high", "effort": "M", "evidence": ["EV-1"]}
    base.update(over)
    return base


def asm(aid="ASM-1", **over):
    base = {"id": aid, "parent": "SOL-1", "type": "feasibility",
            "statement": "it can be built", "test": "one week on QA"}
    base.update(over)
    return base


class StructureTests(unittest.TestCase):
    def test_carries_the_do_not_edit_banner(self):
        # ost.md is a view. Anyone hand-editing it loses the edit at the next render.
        self.assertIn("_Generated from ost.json. Do not edit by hand._", render.render_tree(tree()))

    def test_contains_a_mermaid_block(self):
        self.assertIn("```mermaid", render.render_tree(tree()))
        self.assertIn("graph TD", render.render_tree(tree()))

    def test_renders_outcome_metric_baseline_and_target(self):
        out = render.render_tree(tree())
        self.assertIn("% of instances", out)
        self.assertIn("unknown", out)
        self.assertIn("not set", out)

    def test_edges_follow_parent_references(self):
        out = render.render_tree(tree(opportunities=[opp()], solutions=[sol()]))
        self.assertIn("OUT-1 --> OPP-1", out)
        self.assertIn("OPP-1 --> SOL-1", out)


class LabelTests(unittest.TestCase):
    def test_long_labels_truncate_to_sixty_plus_ellipsis(self):
        out = render.render_tree(tree(opportunities=[opp(need="x" * 200)]))
        self.assertIn('OPP-1["' + "x" * 60 + '…"]', out)

    def test_short_labels_are_not_padded_or_ellipsised(self):
        out = render.render_tree(tree(opportunities=[opp(need="short need")]))
        self.assertIn('OPP-1["short need"]', out)

    def test_exactly_sixty_characters_is_not_truncated(self):
        # Off-by-one here would put an ellipsis on a label that fits, which reads as data loss.
        out = render.render_tree(tree(opportunities=[opp(need="y" * 60)]))
        self.assertIn('OPP-1["' + "y" * 60 + '"]', out)

    def test_the_diagram_uses_the_label_when_there_is_one(self):
        block = "\n".join(render.lines_for_graph(
            tree(opportunities=[opp(need="n" * 80, label="Short label")])))
        self.assertIn('OPP-1["Short label"]', block)
        self.assertNotIn("…", block)

    def test_the_diagram_still_truncates_when_there_is_no_label(self):
        # MISSING_SHORT_LABEL is where an unlabelled node is reported. The renderer must still
        # draw it: the fastest way to see which nodes need a label is to look at the diagram,
        # and a renderer that refused would hide the tree at exactly that moment.
        block = "\n".join(render.lines_for_graph(tree(opportunities=[opp(need="n" * 80)])))
        self.assertIn("…", block)

    def test_a_whitespace_only_label_falls_through_to_the_field(self):
        # The other half of the validator's rule that a blank label is no label. Drawing "   "
        # as the title would leave a box that is empty on screen and valid on paper.
        block = "\n".join(render.lines_for_graph(
            tree(opportunities=[opp(need="n" * 80, label="   ")])))
        self.assertIn("…", block)
        self.assertNotIn('OPP-1["   ', block)

    def test_double_quotes_become_single_so_the_mermaid_block_stays_parseable(self):
        out = render.render_tree(tree(opportunities=[opp(need='the "special" case')]))
        self.assertIn("the 'special' case", out)
        self.assertNotIn('OPP-1["the "special"', out)


class MarkerTests(unittest.TestCase):
    def test_unsupported_opportunities_are_marked_in_the_graph_and_the_body(self):
        out = render.render_tree(tree(opportunities=[opp(evidence=[], unsupported=True)]))
        self.assertIn('OPP-1["[!] ', out)
        self.assertIn("⚠ UNSUPPORTED", out)

    def test_an_unsupported_solution_carries_no_marker_anywhere(self):
        """The asymmetry, pinned because an instruction now describes it.

        `discovery-solution/SKILL.md` told the sketcher an unsupported solution "will be visibly
        flagged" for as long as that sentence stood, and it is not: `unsupported: true` raises an
        `UNSUPPORTED_NODE` warning at the gate, and `ost.md` — the document the gate presents —
        shows a solution as `Evidence: none`, indistinguishable from one nobody got round to
        citing. The sentence has been corrected to say so, and this holds the two together: a
        renderer extended to mark solutions fails here, which is the right place to be reminded
        that the instruction says the opposite and that `check_label` would then have to charge a
        solution for the marker, against `solution-sketch.schema.json`'s `maxLength: 60`.
        """
        out = render.render_tree(tree(
            opportunities=[opp()], solutions=[sol(evidence=[], unsupported=True)]))
        self.assertIn("- **Evidence:** none", out)
        self.assertNotIn("[!] ", out)
        self.assertNotIn("UNSUPPORTED", out)

    def test_riskiest_assumption_is_marked(self):
        out = render.render_tree(tree(
            opportunities=[opp()], solutions=[sol()], assumptions=[asm(riskiest=True)]))
        self.assertIn("**RISKIEST**", out)

    def test_non_riskiest_assumptions_carry_no_marker(self):
        out = render.render_tree(tree(
            opportunities=[opp()], solutions=[sol()], assumptions=[asm()]))
        self.assertNotIn("RISKIEST", out)

    def test_assumption_test_is_rendered_because_it_is_the_actionable_half(self):
        out = render.render_tree(tree(
            opportunities=[opp()], solutions=[sol()], assumptions=[asm(test="probe the API")]))
        self.assertIn("probe the API", out)

    def test_evidence_count_is_shown_for_opportunities(self):
        out = render.render_tree(tree(opportunities=[opp(evidence=["EV-1", "EV-2", "EV-3"])]))
        self.assertIn("**Evidence (3):**", out)


class DriftTests(unittest.TestCase):
    """The point of the module: a rendered view that can silently disagree with its source."""

    def test_no_drift_when_the_file_matches(self):
        t = tree(opportunities=[opp()])
        self.assertIsNone(render.drift(t, render.render_tree(t)))

    def test_drift_detected_when_the_file_is_stale(self):
        t = tree(opportunities=[opp()])
        stale = render.render_tree(tree())
        problem = render.drift(t, stale)
        self.assertIsNotNone(problem)
        self.assertEqual(problem.code, "OST_MD_DRIFT")

    def test_drift_message_names_the_first_differing_line(self):
        # "They differ" is not actionable at 372 lines; the line number is the whole value.
        t = tree(opportunities=[opp(need="the real need")])
        stale = render.render_tree(tree(opportunities=[opp(need="an outdated need")]))
        self.assertRegex(render.drift(t, stale).message, r"line \d+")

    def test_trailing_newline_alone_is_not_drift(self):
        # A file written with or without a final newline is the same view; flagging that would
        # cry wolf on every run and get the check switched off.
        t = tree(opportunities=[opp()])
        self.assertIsNone(render.drift(t, render.render_tree(t).rstrip("\n")))


class RationaleTests(unittest.TestCase):
    """A required field no renderer reads is the shape this project keeps finding."""

    def test_rationale_appears_under_its_solution(self):
        t = tree(opportunities=[opp()],
                 solutions=[sol(rationale="VERIFIED: the API exposes it (EV-9)")])
        self.assertIn("VERIFIED: the API exposes it (EV-9)", render.render_tree(t))

    def test_a_solution_without_rationale_says_so_rather_than_omitting_the_line(self):
        # An absent line and an absent rationale look identical; one is a defect.
        t = tree(opportunities=[opp()], solutions=[sol()])
        self.assertIn("**Rationale:** none recorded", render.render_tree(t))

    def test_rationale_is_not_truncated(self):
        long = "V" * 400
        t = tree(opportunities=[opp()], solutions=[sol(rationale=long)])
        self.assertIn(long, render.render_tree(t))


class DispositionRenderTests(unittest.TestCase):
    def test_disposition_appears_on_the_opportunity(self):
        t = tree(opportunities=[opp(disposition="shortlisted")], solutions=[])
        self.assertIn("**Disposition:** shortlisted", render.render_tree(t))

    def test_an_opportunity_without_one_reads_as_not_yet_decided(self):
        t = tree(opportunities=[opp()], solutions=[])
        self.assertIn("**Disposition:** not yet decided", render.render_tree(t))

    def test_a_disposition_note_is_rendered_when_present(self):
        t = tree(opportunities=[opp(disposition="declined",
                                    disposition_note="SOL-9 offered as a cheap fourth")],
                 solutions=[])
        self.assertIn("SOL-9 offered as a cheap fourth", render.render_tree(t))

    def test_changing_a_disposition_is_drift(self):
        # The disposition table is the reason this field exists. If ost.md could keep saying
        # shortlisted after the tree said declined, the field would be no better than the
        # hand-typed column it replaces.
        t = tree(opportunities=[opp(disposition="declined")])
        stale = render.render_tree(tree(opportunities=[opp(disposition="shortlisted")]))
        self.assertEqual(render.drift(t, stale).code, "OST_MD_DRIFT")


if __name__ == "__main__":
    unittest.main()
