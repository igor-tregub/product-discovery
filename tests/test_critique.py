import json
import unittest
from pathlib import Path

from scripts.discovery_lib import critique

REPO = Path(__file__).resolve().parents[1]


def obj(**over):
    base = {"target": "SOL-1", "objection": "the mechanism does not follow",
            "survives_scrutiny": True, "what_would_make_it_wrong": "a merchant confirming it"}
    base.update(over)
    return base


def doc(**over):
    base = {
        "objections": [obj()],
        "sampling_bias": {"concentration": "two accounts hold 60% of cited records",
                          "survives_dropping_top_accounts": True,
                          "assessment": "holds"},
        "verdict": {"recommendation_holds": True, "reason": "nothing changed the decision"},
    }
    base.update(over)
    return base


class RenderTests(unittest.TestCase):
    """Same treatment that makes ost.md consistent: structure imposed, not invented."""

    def test_a_surviving_objection_is_rendered(self):
        out = critique.render(doc())
        self.assertIn("the mechanism does not follow", out)
        self.assertIn("SOL-1", out)
        self.assertIn("a merchant confirming it", out)

    def test_killed_objections_are_separated_not_dropped(self):
        # The critic killing its own objection is a result, and the audit trail is the value.
        d = doc(objections=[obj(), obj(objection="a doubt that did not hold",
                                       survives_scrutiny=False)])
        out = critique.render(d)
        self.assertIn("a doubt that did not hold", out)
        surviving, killed = out.split("## Objections the critic killed itself")
        self.assertIn("the mechanism does not follow", surviving)
        self.assertIn("a doubt that did not hold", killed)

    def test_the_sampling_figure_is_always_stated(self):
        out = critique.render(doc())
        self.assertIn("two accounts hold 60% of cited records", out)

    def test_a_verdict_that_overturns_the_recommendation_is_prominent(self):
        d = doc(verdict={"recommendation_holds": False, "reason": "the premise is false"})
        out = critique.render(d)
        self.assertIn("DOES NOT HOLD", out)
        self.assertIn("the premise is false", out)

    def test_no_objections_renders_a_stated_absence_not_an_empty_section(self):
        out = critique.render(doc(objections=[]))
        self.assertIn("No objections survived", out)

    def test_every_surviving_objection_states_what_would_make_it_wrong(self):
        d = doc(objections=[obj(what_would_make_it_wrong="")])
        out = critique.render(d)
        self.assertIn("not stated", out)

    def test_no_killed_objections_says_none_rather_than_leaving_a_bare_heading(self):
        self.assertIn("_None._", critique.render(doc()))

    def test_the_do_not_edit_banner_is_present(self):
        self.assertIn("_Generated from critique.json. Do not edit by hand._",
                      critique.render(doc()))


class BooleanRenderingTests(unittest.TestCase):
    """A document a PM reads should not surface Python's repr of a boolean."""

    def test_a_true_flag_reads_as_yes(self):
        out = critique.render(doc())
        self.assertIn("**Survives dropping the top accounts:** yes", out)
        self.assertNotIn("True", out)

    def test_a_false_flag_reads_as_no(self):
        d = doc(sampling_bias={"concentration": "c", "survives_dropping_top_accounts": False,
                               "assessment": "a"})
        out = critique.render(d)
        self.assertIn("**Survives dropping the top accounts:** no", out)
        self.assertNotIn("False", out)

    def test_a_missing_flag_is_not_reported_as_a_no(self):
        # "no" is a finding. An absent field is not one, and conflating them would let a
        # critique that never ran the check read as a critique that ran it and failed.
        d = doc(sampling_bias={"concentration": "c", "assessment": "a"})
        out = critique.render(d)
        self.assertIn("**Survives dropping the top accounts:** not reported", out)
        self.assertNotIn("**Survives dropping the top accounts:** no\n", out)
        self.assertNotIn("**Survives dropping the top accounts:** None", out)


class MissingFieldTests(unittest.TestCase):
    """The renderer runs on whatever the subagent returned, not on a validated object."""

    def test_an_empty_document_renders_without_raising(self):
        self.assertIn("# Red-team critique", critique.render({}))

    def test_a_missing_verdict_reads_as_absent_not_as_either_answer(self):
        # A critique that returned no verdict did not overturn the recommendation, and did
        # not uphold it. Rendering silence as either one puts words in the critic's mouth.
        out = critique.render(doc(verdict={}))
        self.assertIn("No verdict stated", out)
        self.assertNotIn("The recommendation holds", out)
        self.assertNotIn("DOES NOT HOLD", out)


class UnverifiableShareTests(unittest.TestCase):
    """Three guards were removed from unverifiable records by decision. This is what is left."""

    def doc(self, **over):
        base = {"verdict": {"recommendation_holds": True, "reason": "r"},
                "objections": [], "sampling_bias": {}}
        base.update(over)
        return base

    def section(self, **over):
        """Only this section's text.

        Asserting against the whole render is how the first draft of these tests was dead on
        arrival: `not reported` and `no` both already appear in the sampling block, so
        `assertIn` on the full document passed before this section existed at all.
        """
        out = critique.render(self.doc(**over))
        self.assertIn(critique.UNVERIFIABLE_HEADING, out)
        return out.split(critique.UNVERIFIABLE_HEADING, 1)[1].split("\n## ", 1)[0]

    def test_the_section_is_always_rendered(self):
        self.assertIn("Unverifiable evidence", critique.render(self.doc()))

    def test_an_absent_assessment_says_so_rather_than_reading_as_none(self):
        # "0 unverifiable records" and "the critic never looked" must not render alike.
        body = self.section()
        self.assertIn("not reported", body)
        self.assertNotIn("None", body)

    def test_the_share_is_rendered(self):
        body = self.section(unverifiable={
            "share": "6 of 14 load-bearing records", "survives_if_wrong": True,
            "assessment": "the two that matter are corroborated by Jira"})
        self.assertIn("6 of 14 load-bearing records", body)
        self.assertIn("corroborated by Jira", body)

    def test_survives_if_wrong_renders_in_three_states(self):
        held = self.section(unverifiable={"survives_if_wrong": True})
        self.assertIn("The recommendation survives if these records are wrong", held)
        self.assertNotIn("DOES NOT SURVIVE", held)

        fails = self.section(unverifiable={"survives_if_wrong": False})
        self.assertIn("DOES NOT SURVIVE", fails)

        # A stated share with no answer is the case that matters: the critic looked at the
        # count and did not answer the question, which is not the same as saying it survives.
        silent = self.section(unverifiable={"share": "0 records"})
        self.assertIn("Whether the recommendation survives is not reported", silent)
        self.assertNotIn("DOES NOT SURVIVE", silent)

    def test_a_recommendation_that_does_not_survive_is_stated_loudly(self):
        out = critique.render(self.doc(unverifiable={
            "share": "9 of 11", "survives_if_wrong": False}))
        self.assertIn("DOES NOT SURVIVE", out)

    def test_the_section_precedes_the_sampling_assessment(self):
        # Both are "how much should you trust this evidence base" and read as one thought.
        out = critique.render(self.doc())
        self.assertLess(out.index(critique.UNVERIFIABLE_HEADING),
                        out.index("## Sampling assessment"))


class SchemaParityTests(unittest.TestCase):
    """The block the CLI requires must be one the critic is allowed to return.

    `critique.schema.json` is the subagent's structured-output contract and sets
    `additionalProperties: false`. Requiring a block the schema forbids would build a gate
    that no conforming critique can pass — enforcement and contract have to move together.
    """

    def setUp(self):
        self.schema = json.loads(
            (REPO / "schema" / "critique.schema.json").read_text(encoding="utf-8"))

    def test_the_required_block_is_a_declared_property(self):
        self.assertIn(critique.REQUIRED_BLOCK, self.schema["properties"])

    def test_the_required_block_is_required_by_the_schema_too(self):
        self.assertIn(critique.REQUIRED_BLOCK, self.schema["required"])

    def test_the_blocks_own_fields_are_the_ones_the_renderer_reads(self):
        block = self.schema["properties"][critique.REQUIRED_BLOCK]
        self.assertEqual(set(block["properties"]),
                         {"share", "survives_if_wrong", "assessment"})
        self.assertEqual(set(block["required"]),
                         {"share", "survives_if_wrong", "assessment"})


if __name__ == "__main__":
    unittest.main()
