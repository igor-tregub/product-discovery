import unittest

from scripts.discovery_lib import capability


def q(question="can it?", would_change="OPP-1 sketch A. Something would change.", source="breadth"):
    return {"question": question, "would_change": would_change, "source": source}


def tree(solutions):
    return {"run": "demo", "outcome": {"id": "OUT-1"}, "opportunities": [],
            "solutions": solutions, "assumptions": []}


def sol(sid, opportunity, feasibility="high"):
    return {"id": sid, "opportunity": opportunity, "summary": "s", "depth": "sketch",
            "feasibility": feasibility, "effort": "M", "evidence": ["EV-1"]}


class BearingOnTests(unittest.TestCase):
    def setUp(self):
        self.t = tree([sol("SOL-1", "OPP-1"), sol("SOL-2", "OPP-2"),
                       sol("SOL-3", "OPP-3", feasibility="unknown")])

    def test_finds_questions_naming_the_candidate_opportunity(self):
        qs = [q(would_change="OPP-1 sketch A"), q(would_change="OPP-2 sketch B")]
        got = capability.bearing_on(qs, self.t, ["SOL-1"])
        self.assertEqual([x["would_change"] for x in got], ["OPP-1 sketch A"])

    def test_a_question_naming_several_opportunities_matches_any_of_them(self):
        qs = [q(would_change="OPP-1 and OPP-4 both depend on this")]
        self.assertEqual(len(capability.bearing_on(qs, self.t, ["SOL-2"])), 0)
        self.assertEqual(len(capability.bearing_on(qs, self.t, ["SOL-1"])), 1)

    def test_feasibility_rating_does_not_filter_anything(self):
        # The whole point. The old gate rule showed only questions that left feasibility
        # 'unknown', which surfaces the sketcher's admitted doubt and hides the belief it
        # resolved wrongly — and a wrong resolution reads as 'high'.
        qs = [q(would_change="OPP-1 sketch A")]
        got = capability.bearing_on(qs, self.t, ["SOL-1"])
        self.assertEqual(len(got), 1)
        self.assertEqual(self.t["solutions"][0]["feasibility"], "high")

    def test_several_candidates_are_unioned_not_intersected(self):
        qs = [q(would_change="OPP-1 x"), q(would_change="OPP-2 y")]
        self.assertEqual(len(capability.bearing_on(qs, self.t, ["SOL-1", "SOL-2"])), 2)

    def test_unknown_solution_id_raises_rather_than_returning_nothing(self):
        # Silently returning zero questions for a typo'd id would read as "nothing to worry
        # about" at the one gate where that is most expensive to believe.
        with self.assertRaises(ValueError):
            capability.bearing_on([q()], self.t, ["SOL-99"])

    def test_empty_candidates_raises(self):
        with self.assertRaises(ValueError):
            capability.bearing_on([q()], self.t, [])


class UnmappedTests(unittest.TestCase):
    """Questions naming no opportunity would vanish from every candidate's list."""

    def test_reports_questions_that_name_no_opportunity(self):
        qs = [q(would_change="OPP-1 fine"), q(would_change="this names nothing")]
        got = capability.unmapped(qs)
        self.assertEqual([x["would_change"] for x in got], ["this names nothing"])

    def test_none_unmapped_is_an_empty_list(self):
        self.assertEqual(capability.unmapped([q(would_change="OPP-3 ok")]), [])




class QuestionShapeTests(unittest.TestCase):
    """`capability-questions.json` is read by a CLI and validated by nothing.

    `gate3_questions.py` printed `q['question']` and `q['would_change']` by subscript while this
    module read the same keys with `.get()`. Both are `required` in solution-sketch.schema.json,
    so conforming input was safe — but nothing checks that file against the schema at runtime,
    and a missing key left the CLI raising KeyError as an uncaught traceback: exit 1 with a
    stack trace, in a tool where 1 means an invariant was violated and 2 means unreadable.

    Raised as ValueError, which is what `bearing_on` already raises and what the CLI already
    turns into exit 2.
    """

    def ok(self, *questions):
        capability.check_questions(list(questions))

    def bad(self, questions):
        with self.assertRaises(ValueError) as caught:
            capability.check_questions(questions)
        return str(caught.exception)

    def test_a_conforming_document_passes(self):
        self.ok({"question": "does the stock pool allocate per account?",
                 "would_change": "OPP-2"})

    def test_a_document_that_is_not_a_list(self):
        self.assertIn("list", self.bad({"question": "q", "would_change": "OPP-1"}))

    def test_an_entry_that_is_not_an_object(self):
        self.assertIn("object", self.bad(["just a string"]))

    def test_an_entry_missing_the_question(self):
        self.assertIn("question", self.bad([{"would_change": "OPP-1"}]))

    def test_an_entry_missing_would_change(self):
        self.assertIn("would_change", self.bad([{"question": "q"}]))

    def test_the_message_locates_the_entry(self):
        # "a key is missing" sends the reader through the whole file. The position and the text
        # are what let them open it at the right line.
        message = self.bad([{"question": "q1", "would_change": "OPP-1"}, {"question": "q2"}])
        self.assertIn("[1]", message)

    def test_a_blank_would_change_is_accepted(self):
        # The schema requires the key, not a value, and this module must not be stricter than
        # the contract it reads — that is the same drift the parity tests exist to stop, in the
        # other direction. A blank one names no opportunity, so `unmapped` reports it.
        self.ok({"question": "q", "would_change": ""})
        self.assertEqual(1, len(capability.unmapped([{"question": "q", "would_change": ""}])))

    def test_a_non_string_value_is_rejected(self):
        self.assertIn("string", self.bad([{"question": "q", "would_change": ["OPP-1"]}]))


class SolutionWithoutAnIdTests(unittest.TestCase):
    """`bearing_on` built its index with `s["id"]`, the same subscript in the same module.

    Nothing calls `check_tree` before `gate3_questions.py` runs, so a solution with no id
    reached this line and raised KeyError rather than the ValueError the CLI knows how to turn
    into an exit code.
    """

    def test_a_solution_with_no_id_does_not_crash_the_filter(self):
        tree = {"solutions": [{"opportunity": "OPP-1"},
                              {"id": "SOL-1", "opportunity": "OPP-1"}]}
        questions = [{"question": "q", "would_change": "OPP-1"}]
        self.assertEqual(questions, capability.bearing_on(questions, tree, ["SOL-1"]))

    def test_asking_for_an_id_less_solution_is_a_value_error(self):
        # It cannot be named, so it cannot be requested; the existing "unknown solution id"
        # refusal is the right answer and the CLI already maps it to exit 2.
        with self.assertRaises(ValueError):
            capability.bearing_on([], {"solutions": [{"opportunity": "OPP-1"}]}, ["SOL-1"])


if __name__ == "__main__":
    unittest.main()
