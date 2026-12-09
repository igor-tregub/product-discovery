"""Citations inside the hand-written synthesis prose."""
import unittest

from scripts.discovery_lib import citations, validate


class IdsInTests(unittest.TestCase):
    """What counts as a citation in a markdown document.

    De-duplicated in order of first appearance, on purpose. EV-238 is cited five times in one
    run A document; five identical warnings about it is how a reader learns to skip
    the warnings.
    """

    def test_a_bare_id_is_found(self):
        self.assertEqual(citations.ids_in("as recorded in EV-12 above"), ["EV-12"])

    def test_parenthesised_ids_are_found(self):
        self.assertEqual(
            citations.ids_in("both halves hold (EV-346, EV-349)."),
            ["EV-346", "EV-349"])

    def test_inference_ids_are_found(self):
        # The synthesis documents cite INF- ids by hand; check_inference's docstring says so.
        # A quarantined id is still a citation and still has to resolve.
        self.assertEqual(citations.ids_in("weaker than it reads (INF-54)"), ["INF-54"])

    def test_ids_are_deduplicated_in_first_appearance_order(self):
        text = "EV-9 says one thing (EV-3). EV-9 again, and EV-3 once more."
        self.assertEqual(citations.ids_in(text), ["EV-9", "EV-3"])

    def test_a_longer_id_is_not_split_into_a_shorter_one(self):
        self.assertEqual(citations.ids_in("see EV-1234"), ["EV-1234"])

    def test_ids_are_found_inside_a_markdown_table_cell(self):
        row = "| undated | Shop Pay opened to any brand | EV-298, EV-439 |"
        self.assertEqual(citations.ids_in(row), ["EV-298", "EV-439"])

    def test_ids_wrapped_across_a_line_break_are_still_found(self):
        # The synthesis prose is hard-wrapped at about 100 characters, so a citation list
        # routinely straddles a newline.
        self.assertEqual(citations.ids_in("(EV-27,\nEV-302)"), ["EV-27", "EV-302"])

    def test_a_document_with_no_citations_yields_nothing(self):
        self.assertEqual(citations.ids_in("no sources named here at all"), [])

    def test_empty_text_yields_nothing(self):
        self.assertEqual(citations.ids_in(""), [])

    def test_lowercase_is_not_a_citation(self):
        # Ledger ids are uppercase. Matching case-insensitively would also match prose that is
        # not a citation, and this pass errors on what it matches.
        self.assertEqual(citations.ids_in("ev-12 is not a citation"), [])

    def test_an_unrelated_hyphenated_token_is_not_a_citation(self):
        self.assertEqual(citations.ids_in("SOL-3 and OPP-2 are tree nodes"), [])

    def test_non_ascii_digits_are_not_a_citation(self):
        # `\d` is Unicode-aware and matches Arabic-Indic digits, which no ledger id uses. A
        # false match here raises DANGLING_PROSE_CITATION and blocks a gate, so the pattern
        # matches the intent its own comment states.
        self.assertEqual(citations.ids_in("cited as EV-٣٤ here"), [])


def ledger(*records, inference=()):
    return {"records": list(records), "inference": list(inference)}


def record(rid, **fields):
    base = {
        "id": rid, "source": "jira", "access_mode": "mcp", "source_ref": "PROJ-1",
        "url": "https://jira.example.com/browse/PROJ-1", "date": "2026-03-04",
        "retrieved": "2026-08-11", "excerpt": "it broke", "kind": "verbatim",
        "speaker_role": "wholesale ops lead",
    }
    base.update(fields)
    return base


class FencedCodeIsNotACitationTests(unittest.TestCase):
    """An id inside a code fence is content, not a citation, for every reader of `ids_in`.

    `uncited_paragraphs` skipped fences from the day it shipped and `ids_in` did not, so one
    module read one document two ways. The half that mattered is the one that errors:
    `check_citations` raises DANGLING_PROSE_CITATION on an unresolvable id, so a solution
    document pasting sample output that happens to hold EV-9 failed a gate at exit 1 on text
    nobody wrote as a citation. `solutions.md` joined the citation pass in the same change that
    added the paragraph counter, and solution documents are exactly where snippets live.
    """

    SNIPPET = '```json\n{"evidence": ["EV-404"]}\n```'

    def test_an_id_inside_a_backtick_fence_is_not_a_citation(self):
        self.assertEqual(citations.ids_in(self.SNIPPET), [])

    def test_an_id_inside_a_tilde_fence_is_not_a_citation(self):
        self.assertEqual(citations.ids_in('~~~\n{"evidence": ["EV-404"]}\n~~~'), [])

    def test_prose_on_both_sides_of_a_fence_is_still_read(self):
        text = f"before, see EV-1\n\n{self.SNIPPET}\n\nafter, see EV-2"
        self.assertEqual(citations.ids_in(text), ["EV-1", "EV-2"])

    def test_an_inline_backtick_span_is_not_a_fence(self):
        # Ids are routinely written in inline code in this prose. Only a LINE opening with three
        # or more markers is a fence, so `EV-1` is still the citation it reads as.
        self.assertEqual(citations.ids_in("as recorded in `EV-1` above"), ["EV-1"])

    def test_a_sentence_mentioning_the_marker_does_not_open_a_fence(self):
        # The failure that made line scanning necessary rather than marker counting: one stray
        # ``` inside a sentence left a fence open and silenced every citation below it.
        text = "wrap it in ``` to quote it, and see EV-1"
        self.assertEqual(citations.ids_in(text), ["EV-1"])

    def test_an_unterminated_fence_keeps_the_citations_above_it(self):
        self.assertEqual(citations.ids_in('see EV-1\n\n```\n{"id": "EV-404"}\n'), ["EV-1"])

    def test_a_fenced_id_is_not_a_dangling_prose_citation(self):
        # The defect, at the gate. EV-404 is in no ledger; before this it blocked the run.
        errors, warnings = citations.check_citations(
            {"solutions.md": f"sample payload:\n\n{self.SNIPPET}\n"}, ledger(record("EV-1")))
        self.assertEqual([], errors)
        self.assertEqual([], warnings)

    def test_a_fenced_id_does_not_count_as_prose_reach(self):
        # The same reading, reported the other way round. A record named only in sample output
        # is not reached by the argument, and counting it as prose coverage would say it was.
        reach = citations.reach(
            {}, {"solutions.md": '```\n["EV-1"]\n```'}, ledger(record("EV-1")))
        self.assertEqual(0, reach["prose"])
        self.assertEqual(["EV-1"], reach["neither"])


class DanglingProseCitationTests(unittest.TestCase):
    """Prose that cites an id the ledger does not hold is a claim with no source.

    The tree already has this rule as DANGLING_EVIDENCE. The synthesis documents never did,
    and they carry more citations than the tree does.
    """

    def test_a_citation_with_no_record_is_an_error(self):
        errors, _ = citations.check_citations(
            {"feedback.md": "as recorded (EV-99)"}, ledger(record("EV-1")))
        self.assertEqual([e.code for e in errors], ["DANGLING_PROSE_CITATION"])

    def test_the_message_names_the_document_and_the_id(self):
        errors, _ = citations.check_citations(
            {"feedback.md": "as recorded (EV-99)"}, ledger(record("EV-1")))
        self.assertIn("feedback.md", errors[0].message)
        self.assertIn("EV-99", errors[0].message)

    def test_a_citation_that_resolves_is_silent(self):
        errors, warnings = citations.check_citations(
            {"feedback.md": "as recorded (EV-1)"}, ledger(record("EV-1")))
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_an_inference_id_resolves_against_the_inference_list(self):
        errors, _ = citations.check_citations(
            {"feedback.md": "weaker than it reads (INF-54)"},
            ledger(record("EV-1"), inference=[{"id": "INF-54", "claim": "c", "basis": "b"}]))
        self.assertEqual(errors, [])

    def test_an_inference_id_with_no_entry_is_an_error(self):
        errors, _ = citations.check_citations(
            {"feedback.md": "(INF-54)"}, ledger(record("EV-1")))
        self.assertEqual([e.code for e in errors], ["DANGLING_PROSE_CITATION"])

    def test_one_error_per_id_per_document_however_often_it_is_cited(self):
        errors, _ = citations.check_citations(
            {"feedback.md": "(EV-99) and again (EV-99) and once more (EV-99)"},
            ledger(record("EV-1")))
        self.assertEqual(len(errors), 1)

    def test_the_same_bad_id_in_two_documents_is_reported_for_each(self):
        # Two documents is two places a reader has to go and fix something.
        errors, _ = citations.check_citations(
            {"feedback.md": "(EV-99)", "market-research.md": "(EV-99)"},
            ledger(record("EV-1")))
        self.assertEqual(len(errors), 2)

    def test_documents_are_reported_in_a_stable_order(self):
        errors, _ = citations.check_citations(
            {"market-research.md": "(EV-98)", "feedback.md": "(EV-99)"},
            ledger(record("EV-1")))
        self.assertIn("feedback.md", errors[0].message)
        self.assertIn("market-research.md", errors[1].message)

    def test_no_documents_is_not_an_error(self):
        self.assertEqual(citations.check_citations({}, ledger(record("EV-1"))), ([], []))

    def test_an_empty_ledger_makes_every_citation_dangle(self):
        errors, _ = citations.check_citations(
            {"feedback.md": "(EV-1) (EV-2)"}, {"records": [], "inference": []})
        self.assertEqual(len(errors), 2)

    def test_a_record_with_no_id_does_not_crash_the_check(self):
        errors, _ = citations.check_citations(
            {"feedback.md": "(EV-1)"}, ledger(record("EV-1"), {"excerpt": "no id"}))
        self.assertEqual(errors, [])


class SynthesisDocumentsTests(unittest.TestCase):
    """Which documents this pass reads, and which it deliberately does not.

    `solutions.md` was left out on the reasoning that applies to `ost.md` — generated, therefore
    already drift-checked — and it is not generated at all. It held 93 unchecked citations in
    run A and 125 in run B.
    """

    def test_solutions_md_is_a_synthesis_document(self):
        self.assertIn("solutions.md", citations.SYNTHESIS_DOCUMENTS)

    def test_a_dangling_citation_in_solutions_md_is_an_error(self):
        errors, _ = citations.check_citations(
            {"solutions.md": "SOL-1 rests on EV-999."},
            {"records": [{"id": "EV-1"}], "inference": []})
        self.assertEqual([e.code for e in errors], ["DANGLING_PROSE_CITATION"])

    def test_summary_md_is_not_a_synthesis_document(self):
        """Adding it would report every citation in the argument twice.

        `validate_run._summary_argument` already passes the hand-typed half in under its own
        label, so naming the file here would hand `check_citations` the same sentences a second
        time — once as `summary.md` and once as `summary.md (argument)` — and a reader who sees
        one defect counted twice stops trusting the count. The generated regions would come with
        it, which is the renderer's output checked against the ledger it was built from.

        A cheap tripwire rather than a rule: the mistake is a one-word edit to the tuple above,
        and this is what makes it loud instead of silent.
        """
        self.assertNotIn("summary.md", citations.SYNTHESIS_DOCUMENTS)


class CitesAmendedRecordTests(unittest.TestCase):
    """A record whose excerpt moved after the prose was written.

    Not an error: the sentence is not thereby wrong, it is unverified. On 2026-09-03, EV-277
    was found quoted in market-research.md with its conclusion reproduced, while the record
    sat on an amendment list from round 1 that was never actioned; and EV-238 was cited in
    feedback.md for a finding that has since been withdrawn outright. Both would have been
    caught here on the day they were written.
    """

    def test_citing_an_amended_record_warns(self):
        errors, warnings = citations.check_citations(
            {"market-research.md": "no line item at all (EV-277)"},
            ledger(record("EV-277", amended="2026-09-03")))
        self.assertEqual(errors, [])
        self.assertEqual([w.code for w in warnings], ["CITES_AMENDED_RECORD"])

    def test_the_warning_names_the_document_the_id_and_the_date(self):
        _, warnings = citations.check_citations(
            {"market-research.md": "(EV-277)"},
            ledger(record("EV-277", amended="2026-09-03")))
        self.assertIn("market-research.md", warnings[0].message)
        self.assertIn("EV-277", warnings[0].message)
        self.assertIn("2026-09-03", warnings[0].message)

    def test_an_unamended_record_does_not_warn(self):
        _, warnings = citations.check_citations(
            {"market-research.md": "(EV-1)"}, ledger(record("EV-1")))
        self.assertEqual(warnings, [])

    def test_an_empty_amended_field_does_not_warn(self):
        # An absent field and a present-but-empty one are the same fact here: nobody recorded
        # an amendment. Warning on the second would fire on every record a merge touched.
        _, warnings = citations.check_citations(
            {"market-research.md": "(EV-1)"}, ledger(record("EV-1", amended="")))
        self.assertEqual(warnings, [])

    def test_one_warning_per_id_per_document(self):
        _, warnings = citations.check_citations(
            {"market-research.md": "(EV-277) and again (EV-277)"},
            ledger(record("EV-277", amended="2026-09-03")))
        self.assertEqual(len(warnings), 1)

    def test_a_dangling_citation_does_not_also_warn(self):
        # It cannot be amended if it does not exist. One problem per defect.
        errors, warnings = citations.check_citations(
            {"feedback.md": "(EV-99)"}, ledger(record("EV-1", amended="2026-09-03")))
        self.assertEqual(len(errors), 1)
        self.assertEqual(warnings, [])

    def test_errors_and_warnings_are_returned_together(self):
        errors, warnings = citations.check_citations(
            {"feedback.md": "(EV-99) and (EV-277)"},
            ledger(record("EV-277", amended="2026-09-03")))
        self.assertEqual([e.code for e in errors], ["DANGLING_PROSE_CITATION"])
        self.assertEqual([w.code for w in warnings], ["CITES_AMENDED_RECORD"])




class ReachTests(unittest.TestCase):
    """Where a record is cited: by a tree node, in prose, both, or nowhere.

    Reported without a verdict, because none of the three is a defect. A record in prose that no
    node rests on may be context the argument needed; a record supporting a node that nothing
    explains may be one of forty corroborating a single point; a record cited by neither may be
    what the run looked at and correctly set aside. What none of them should be is invisible.

    The universe is the ledger's own record ids. An `INF-` id in prose is not a record, and a
    dangling id is DANGLING_PROSE_CITATION's business — neither belongs in a coverage count.
    """

    def ledger(self, *ids):
        return {"records": [{"id": i} for i in ids], "inference": []}

    def tree(self, **nodes):
        base = {"run": "demo", "outcome": {"id": "OUT-1"},
                "opportunities": [], "solutions": [], "assumptions": []}
        base.update(nodes)
        return base

    def test_a_record_cited_both_ways_is_in_neither_gap(self):
        reach = citations.reach(
            self.tree(opportunities=[{"id": "OPP-1", "evidence": ["EV-1"]}]),
            {"feedback.md": "as recorded (EV-1)"}, self.ledger("EV-1"))
        self.assertEqual([], reach["prose_only"])
        self.assertEqual([], reach["node_only"])
        self.assertEqual([], reach["neither"])

    def test_a_record_only_in_prose(self):
        reach = citations.reach(self.tree(), {"feedback.md": "as recorded (EV-1)"},
                                self.ledger("EV-1"))
        self.assertEqual(["EV-1"], reach["prose_only"])

    def test_a_record_only_under_a_node(self):
        reach = citations.reach(
            self.tree(opportunities=[{"id": "OPP-1", "evidence": ["EV-1"]}]), {},
            self.ledger("EV-1"))
        self.assertEqual(["EV-1"], reach["node_only"])

    def test_a_record_cited_by_nothing(self):
        self.assertEqual(["EV-1"], citations.reach(self.tree(), {}, self.ledger("EV-1"))["neither"])

    def test_solutions_count_as_nodes_too(self):
        reach = citations.reach(
            self.tree(solutions=[{"id": "SOL-1", "evidence": ["EV-1"]}]), {}, self.ledger("EV-1"))
        self.assertEqual(["EV-1"], reach["node_only"])

    def test_the_tree_prose_counts_as_prose(self):
        # A rationale is writing about a record. Counting it as unexplained because the writing
        # happens to live in ost.json rather than market-research.md would make the number a
        # fact about file layout.
        tree = self.tree(solutions=[{"id": "SOL-1", "evidence": ["EV-1"],
                                     "rationale": "verified in the ticket (EV-1)"}])
        reach = citations.reach(tree, citations.tree_prose(tree), self.ledger("EV-1"))
        self.assertEqual([], reach["node_only"])

    def test_an_id_that_is_not_a_record_is_not_counted_anywhere(self):
        # INF- ids are cited in prose by hand and are not records; EV-99 does not exist and is
        # already an error. Either one inflating a coverage count makes the count wrong.
        reach = citations.reach(self.tree(), {"feedback.md": "per (INF-1) and (EV-99)"},
                                self.ledger("EV-1"))
        self.assertEqual(["EV-1"], reach["neither"])
        self.assertEqual([], reach["prose_only"])

    def test_the_counts_add_up_to_the_ledger(self):
        # The property that makes the report readable: every record lands in exactly one of the
        # four buckets, so a reader can check the arithmetic against the record count.
        tree = self.tree(opportunities=[{"id": "OPP-1", "evidence": ["EV-1", "EV-2"]}])
        reach = citations.reach(tree, {"feedback.md": "(EV-2) and (EV-3)"},
                                self.ledger("EV-1", "EV-2", "EV-3", "EV-4"))
        self.assertEqual(["EV-3"], reach["prose_only"])
        self.assertEqual(["EV-1"], reach["node_only"])
        self.assertEqual(["EV-4"], reach["neither"])
        self.assertEqual(1, reach["both"])
        self.assertEqual(4, reach["records"])
        self.assertEqual(4, reach["distinct"])
        self.assertEqual(reach["distinct"],
                         len(reach["prose_only"]) + len(reach["node_only"])
                         + len(reach["neither"]) + reach["both"])

    def test_the_record_count_is_the_ledgers_size_and_not_the_id_count(self):
        # The two differ only on a ledger already failing DUPLICATE_EVIDENCE_ID, which is why
        # this went unseen — but `records` is what the gate reads out as "of N record(s)", and
        # two of the three lines that print that sentence count the list. A set of ids here made
        # the middle line disagree with the two around it about one ledger.
        led = self.ledger("EV-1", "EV-1", "EV-2")
        reach = citations.reach(self.tree(), {}, led)
        self.assertEqual(3, reach["records"])
        self.assertEqual(3, validate.ledger_size(led))
        self.assertEqual(2, reach["distinct"])
        self.assertEqual(["EV-1", "EV-2"], reach["neither"])

    def test_a_record_with_no_id_counts_towards_the_ledger_and_no_bucket(self):
        # The quieter half of the same split: the id set drops it, the ledger does not, and no
        # bucket can hold a record nothing is able to name.
        led = {"records": [{"id": "EV-1", "excerpt": "x"}, {"excerpt": "no id"}]}
        reach = citations.reach(self.tree(), {}, led)
        self.assertEqual(2, reach["records"])
        self.assertEqual(1, reach["distinct"])
        self.assertEqual(["EV-1"], reach["neither"])

    def test_a_record_the_outcome_alone_cites_counts_as_reached(self):
        # The outcome was not one of the nodes node_ids walked, so a record it alone cited landed
        # in `neither` and the gate printed that it was "cited by neither" — a false statement
        # rather than an omission. Neither run in this repo gives the outcome an evidence array,
        # which is why nothing could show it.
        tree = self.tree()
        tree["outcome"]["evidence"] = ["EV-1"]
        reach = citations.reach(tree, {}, self.ledger("EV-1"))
        self.assertEqual(1, reach["node"])
        self.assertEqual([], reach["neither"])
        self.assertEqual(["EV-1"], reach["node_only"])

    def test_it_is_sorted_by_number_not_by_string(self):
        # EV-10 before EV-9. A list a human is meant to scan against the ledger has to be in
        # the order the ledger is in.
        reach = citations.reach(self.tree(), {}, self.ledger("EV-9", "EV-10", "EV-1"))
        self.assertEqual(["EV-1", "EV-9", "EV-10"], reach["neither"])

    def test_an_empty_run_reports_zero_rather_than_failing(self):
        reach = citations.reach(self.tree(), {}, {"records": []})
        self.assertEqual(0, reach["records"])
        self.assertEqual([], reach["neither"])


class UncitedParagraphsTests(unittest.TestCase):
    """Paragraphs that cite nothing, counted without judging which of them needed a citation.

    A review's item 2.5 attacked "These are not four bets. They are one programme with a missing
    release channel." — a sentence a citation checker sees nothing to check in, because it cites
    nothing. Deciding which paragraphs are load-bearing is a judgement no checker can make, so
    this counts them all and leaves the reading to a reader.
    """

    CITED = ("This paragraph makes a claim and names the record it rests on, EV-1, so it counts "
             "as cited and needs to be long enough to clear the minimum length this counter "
             "applies to a block of prose.")
    BARE = ("This paragraph makes an equally large claim and names nothing at all, which is the "
            "shape the counter exists to make visible to whoever reads the document next.")

    def test_uncited_paragraphs_counts_prose_and_ignores_furniture(self):
        text = (
            "# Heading\n\n"
            "This paragraph makes a claim and names the record it rests on, EV-1, so it counts "
            "as cited and needs to be long enough to clear the minimum length this counter "
            "applies to a block of prose.\n\n"
            "This paragraph makes an equally large claim and names nothing at all, which is the "
            "shape the counter exists to make visible to whoever reads the document next.\n\n"
            "| a | b |\n\n"
            "Short.\n"
        )
        self.assertEqual(citations.uncited_paragraphs(text), (1, 2))

    def test_an_empty_document_and_a_missing_one_are_both_nothing(self):
        # None is the half of this that can fail: a reader of `text` that skips the `or ""`
        # raises AttributeError on a document validate_run could not load. "" on its own is a
        # case no mutation of this function breaks, so it is asserted beside one that is.
        self.assertEqual(citations.uncited_paragraphs(""), (0, 0))
        self.assertEqual(citations.uncited_paragraphs(None), (0, 0))

    def test_a_block_quote_and_a_comment_are_not_prose(self):
        text = f"> {self.BARE}\n\n<!-- {self.BARE} -->\n"
        self.assertEqual(citations.uncited_paragraphs(text), (0, 0))

    def test_the_minimum_length_is_a_floor_not_a_gap(self):
        # The boundary in both directions. At nineteen words the block is a fragment and is not
        # counted; at twenty it is a paragraph and is.
        self.assertEqual(citations.uncited_paragraphs(" ".join(["word"] * 19)), (0, 0))
        self.assertEqual(citations.uncited_paragraphs(" ".join(["word"] * 20)), (1, 1))

    def test_a_fenced_snippet_inside_one_block_does_not_swallow_what_follows(self):
        # The fence state must come back the way it went in. A whole snippet opens and closes
        # without a blank line anywhere in it, and the paragraph underneath is prose, not code.
        text = f"```\n{self.BARE}\n```\n\n{self.BARE}\n"
        self.assertEqual(citations.uncited_paragraphs(text), (1, 1))

    def test_a_fence_broken_by_a_blank_line_closes_on_the_line_that_closes_it(self):
        # A snippet with a blank line in it ends in a block that only CLOSES the fence and does
        # not begin with the marker's own block. Tracking fences per block rather than per line
        # leaves the fence open and silences the rest of the document.
        text = ("```python\nprint('one')\n\n"
                f"print('two')\n```\n\n{self.BARE}\n")
        self.assertEqual(citations.uncited_paragraphs(text), (1, 1))

    def test_an_id_inside_fenced_code_does_not_make_a_paragraph_cited(self):
        # The reason code is skipped rather than read. A sample payload holding EV-7 is not the
        # support for the paragraph printed above it.
        text = f"{self.BARE}\n\n```\n{{\"evidence\": [\"EV-7\"]}}\n```\n"
        self.assertEqual(citations.uncited_paragraphs(text), (1, 1))

    def test_a_tilde_fence_is_a_fence_too(self):
        # The sibling syntax. Unrecognised, a tilde-fenced snippet reads as an ordinary paragraph
        # and the id inside it as a real citation — the exact failure fence-skipping exists to
        # prevent, arriving through the other spelling. Long enough to clear the floor, because a
        # snippet under it would be dropped for its length and prove nothing.
        snippet = "~~~\n" + " ".join(["payload"] * 22) + " EV-9\n~~~\n"
        self.assertEqual(citations.uncited_paragraphs(f"{self.BARE}\n\n{snippet}"), (1, 1))

    def test_a_tilde_fence_does_not_close_on_backticks(self):
        # Different characters are different fences. Closing on either would end the tilde block
        # at a line of backticks inside it and hand the rest of the snippet to the counter.
        text = "~~~\n```\n" + " ".join(["payload"] * 22) + " EV-9\n~~~\n\n" + self.BARE
        self.assertEqual(citations.uncited_paragraphs(text), (1, 1))

    def test_a_marker_mentioned_inside_a_sentence_opens_nothing(self):
        # The defect that made the disclosure able to report almost nothing in silence. An odd
        # count of the marker in ordinary prose opened a fence nothing closed, and every
        # paragraph after it was read as code: three paragraphs reported as 0 of 0, with no sign
        # that anything had gone wrong. A fence opens on a line, and this is mid-sentence.
        mid = f"Write ``` to open a fence, as {self.BARE}"
        self.assertEqual(citations.uncited_paragraphs(f"{mid}\n\n{self.BARE}\n\n{self.BARE}"),
                         (3, 3))

    def test_a_snippet_between_two_paragraphs_still_separates_them(self):
        # Fenced lines are blanked rather than deleted. Deleted, a snippet with no blank line
        # around it closes the two paragraphs up into one block, and the citation in the first
        # reports the second as cited.
        text = f"{self.CITED}\n```\ncode\n```\n{self.BARE}\n"
        self.assertEqual(citations.uncited_paragraphs(text), (1, 2))

    def test_an_unterminated_fence_keeps_the_prose_above_it(self):
        # A fence opened at the end of a file is a typo, and the paragraphs above it are not
        # retrospectively code. It swallows what follows and nothing before.
        text = f"{self.BARE}\n\n```\n{' '.join(['payload'] * 22)} EV-9\n"
        self.assertEqual(citations.uncited_paragraphs(text), (1, 1))

    def test_blocks_split_on_a_blank_line_that_carries_whitespace(self):
        # Two paragraphs, separated by a line holding two spaces. Split on a literal "\n\n" they
        # are one block, and one citation anywhere in it would report both as cited.
        text = f"{self.CITED}\n  \n{self.BARE}\n"
        self.assertEqual(citations.uncited_paragraphs(text), (1, 2))

    def test_blocks_split_in_a_crlf_document(self):
        # A hand-edited document off a Windows checkout. Unnormalised, the whole file is one
        # block: one paragraph, cited, and the disclosure reports a document that runs entirely
        # on citation when half of it runs on none.
        text = f"{self.CITED}\r\n\r\n{self.BARE}\r\n"
        self.assertEqual(citations.uncited_paragraphs(text), (1, 2))

    def test_each_list_item_is_counted_on_its_own(self):
        # The judgement that changes the number most. The shipped summary's risks and tasks
        # sections are almost entirely bullets, and to a blank-line splitter they are one block
        # — so one bullet citing one record would report the whole section as cited.
        text = f"- {self.CITED}\n- {self.BARE}\n"
        self.assertEqual(citations.uncited_paragraphs(text), (1, 2))

    def test_a_numbered_list_splits_the_same_way(self):
        text = f"1. {self.BARE}\n2. {self.CITED}\n"
        self.assertEqual(citations.uncited_paragraphs(text), (1, 2))

    def test_short_bullets_stay_fragments_however_long_the_list_is(self):
        # Four one-line bullets are a list, not four claims — and together they clear the floor,
        # which is what makes this the case that can fail: counting the block whole reports them
        # as one uncited paragraph of twenty-four words.
        text = ("- the first point, briefly made\n"
                "- the second point, briefly made\n"
                "- the third point, briefly made\n"
                "- the fourth point, briefly made\n")
        self.assertEqual(citations.uncited_paragraphs(text), (0, 0))

    def test_a_lead_in_line_is_not_swallowed_by_the_bullet_below_it(self):
        # The lead-in cites and the bullet does not, so the split is visible in the result:
        # counted whole, the block holds an id and the bullet's assertion disappears into it.
        text = f"{self.CITED}\n- {self.BARE}\n"
        self.assertEqual(citations.uncited_paragraphs(text), (1, 2))

    def test_a_list_inside_fenced_code_is_still_code(self):
        # YAML in a snippet is lines beginning with "-". Splitting it into items must not hand
        # the pieces to the paragraph counter.
        text = "```yaml\nevidence:\n  - EV-1\n  - EV-2\n```\n\n" + self.BARE
        self.assertEqual(citations.uncited_paragraphs(text), (1, 1))

    def test_a_hyphen_starting_a_sentence_is_not_a_list_marker(self):
        # "-- see below" and an em-dashed aside are prose. The marker needs the space after it.
        text = "-Not a bullet, " + self.BARE
        self.assertEqual(citations.uncited_paragraphs(text), (1, 1))

    def test_a_long_heading_and_a_long_table_row_are_still_furniture(self):
        # Long enough to clear the floor, which is the only way this exercises the skip: a
        # section heading of six words and a two-cell table row are dropped for their length
        # whether the skip is there or not. A wide evidence table is the real shape — the
        # synthesis documents carry rows of forty words listing sources — and it is a table, not
        # an argument, however many words are in it.
        text = f"# {self.BARE}\n\n| {self.BARE} | {self.CITED} |\n"
        self.assertEqual(citations.uncited_paragraphs(text), (0, 0))


if __name__ == "__main__":
    unittest.main()
