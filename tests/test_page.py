"""The page a finished run publishes: part 1 of the summary, with sources a stranger can follow."""
import json
import re
import unittest
from pathlib import Path

from scripts.discovery_lib import page, summary

DEMO = Path(__file__).resolve().parents[1] / "examples" / "demo-run"

TREE = {
    "outcome": {"id": "OUT-1", "statement": "outcome words"},
    "opportunities": [
        {"id": "OPP-1", "need": "top need", "parent": "OUT-1"},
        {"id": "OPP-2", "need": "child need", "parent": "OPP-1"},
        {"id": "OPP-3", "need": "orphan need", "parent": "OPP-99"},
        {"id": "OPP-4", "need": "loop a", "parent": "OPP-5"},
        {"id": "OPP-5", "need": "loop b", "parent": "OPP-4", "unsupported": True},
    ],
    "solutions": [{"id": "SOL-1", "summary": "a fix", "opportunity": "OPP-2"},
                  {"id": "SOL-2", "summary": "a lost fix", "opportunity": "OPP-99"}],
}


class TestThePieces(unittest.TestCase):
    def test_title_comes_from_the_slug(self):
        self.assertEqual("Product discovery: Klaviyo gaps", page.title_for("klaviyo-gaps"))

    def test_ids_are_numbered_by_first_appearance(self):
        text, ids = page.number_citations("A (EV-6, EV-24). B (EV-6). C EV-3 and SEV-1.")
        self.assertEqual("A [1], [2]. B [1]. C [3] and SEV-1.", text)
        self.assertEqual(["EV-6", "EV-24", "EV-3"], ids)

    def test_a_source_row_holds_only_what_the_pm_allowed(self):
        rec = {"id": "EV-1", "source": "jira", "url": "https://x.test/T-1", "date": "2026-09-08",
               "account": "Acme", "source_ref": "T-1 Acme", "local_ref": "acme.csv",
               "speaker_role": "store owner", "voice": "customer", "excerpt": "secret words"}
        self.assertEqual(
            ["| | Type | Date | Who | Link |", "|---|---|---|---|---|",
             "| 1 | Jira issue | 2026-09-08 | store owner (customer) "
             "| [Open](https://x.test/T-1) |"],
            page.source_rows(["EV-1"], {"records": [rec]}))

    def test_a_record_without_a_link_or_a_role_says_so(self):
        rec = {"id": "EV-1", "source": "local", "url": None, "date": None, "kind": "metric",
               "speaker_role": None, "voice": "internal"}
        self.assertEqual("| 1 | Supplied file | undated | internal | no online original |",
                         page.source_rows(["EV-1"], {"records": [rec]})[2])

    def test_a_role_cannot_break_the_table(self):
        rec = {"id": "EV-1", "source": "web", "speaker_role": "a | b\nc", "voice": "vendor"}
        self.assertEqual("| 1 | Web page | undated | a \\| b c (vendor) | no online original |",
                         page.source_rows(["EV-1"], {"records": [rec]})[2])

    def test_a_role_that_names_the_customer_is_reduced_to_the_voice(self):
        rec = {"id": "EV-1", "source": "gong", "date": "2026-09-08", "account": "Halden Goods",
               "speaker_role": "halden goods owner and buyer", "voice": "customer"}
        self.assertEqual("| 1 | Gong call | 2026-09-08 | customer | no online original |",
                         page.source_rows(["EV-1"], {"records": [rec]})[2])

    def test_prose_that_only_looks_like_a_range_is_left_alone(self):
        for text in ("(EV-6, EV-24)", "EV-3/EV-4", "EV-3 — 12 of 30 retailers agree",
                     "(EV-6), 24 brands", "EV-3 and EV-11", "(EV-6, 24 brands)"):
            with self.subTest(text=text):
                self.assertEqual([], page.ranges(text))

    def test_an_awkward_link_cannot_break_the_table(self):
        self.assertEqual("[Open](https://x.test/a%20b%28c%29%7Cd)",
                         page.link("https://x.test/a b(c)|d"))
        for url in ("file:///etc/hosts", "javascript:alert(1)", "", None, 7):
            with self.subTest(url=url):
                self.assertEqual("no online original", page.link(url))

    def test_an_unknown_id_stops_the_page(self):
        with self.assertRaises(page.UnknownCitation) as caught:
            page.source_rows(["EV-9"], {"records": []})
        self.assertEqual(["EV-9"], caught.exception.ids)

    def test_every_node_is_listed_once_whatever_its_parent(self):
        lines = page.tree_list(TREE)
        for node in ("OUT-1", "OPP-1", "OPP-2", "OPP-3", "OPP-4", "OPP-5", "SOL-1", "SOL-2"):
            with self.subTest(node=node):
                self.assertEqual(1, sum(f"**{node}**" in line for line in lines), lines)
        self.assertEqual("- **OUT-1** — outcome words", lines[0])
        self.assertIn("  - **OPP-1** — top need", lines)
        self.assertIn("    - **OPP-2** — child need", lines)
        self.assertIn("      - **SOL-1** — a fix", lines)


class TestTheDemoPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.document = (DEMO / "summary.md").read_text(encoding="utf-8")
        cls.tree = json.loads((DEMO / "ost.json").read_text(encoding="utf-8"))
        cls.ledger = json.loads((DEMO / "evidence.json").read_text(encoding="utf-8"))
        cls.page = page.build(cls.document, cls.tree, cls.ledger, "Product discovery: Demo run")

    def test_the_demo_page(self):
        self.assertTrue(self.page.startswith("# Product discovery: Demo run\n"))
        headings = [l for l in self.page.splitlines() if l.startswith("## ")]
        self.assertEqual(
            ["## 1. Outcome", "## 2. The tree", "## 3. Selected opportunities and solutions",
             "## 4. Why this, and not the others", "## 5. Top three alternative solutions",
             "## 6. Risks", "## 7. Tasks to validate and mitigate", "## Sources"], headings)
        for gone in ("<!--", "```mermaid", "ost.md", "Part 1", "Part 2", "EV-",
                     "Precision audit", "No knowledge of the discovery tool", "\n\n\n", "\n---\n"):
            with self.subTest(gone=gone):
                self.assertNotIn(gone, self.page)

    def test_the_tree_keeps_its_count_and_table_beside_the_list(self):
        section = self.page.split("## 2. The tree", 1)[1].split("## 3.", 1)[0]
        self.assertIn("5 opportunities, 7 solutions.", section)
        self.assertIn("- **OUT-1** — ", section)
        self.assertIn("| | Opportunity | Records | Confidence | Disposition |", section)

    def test_no_excerpt_account_or_file_reaches_the_source_list(self):
        sources = self.page.split("## Sources", 1)[1]
        for rec in self.ledger["records"]:
            for field in ("excerpt", "account", "local_ref", "source_ref"):
                if rec.get(field):
                    self.assertNotIn(rec[field], sources, f"{rec['id']} {field}")

    def test_every_number_used_has_exactly_one_row(self):
        body, sources = self.page.split("## Sources", 1)
        used = set(re.findall(r"\[(\d+)\]", body))
        rows = re.findall(r"^\| (\d+) \|", sources, re.M)
        self.assertTrue(rows)
        self.assertEqual(sorted(used, key=int), rows)

    def test_the_argument_is_copied_word_for_word(self):
        """Every prose paragraph of part 1, once ids and the brackets round them are set aside."""
        def plain(text):
            return re.sub(r"\(?(?:\bEV-\d+|\[\d+\])(?:, (?:EV-\d+|\[\d+\]))*\)?", "#", text)
        part1 = summary.agent_text(self.document).split("## Part 2", 1)[0]
        paragraphs = [p.strip() for p in part1.split("\n\n") if len(p.split()) > 15]
        self.assertGreater(len(paragraphs), 10)
        for paragraph in paragraphs:
            with self.subTest(paragraph=paragraph[:40]):
                self.assertIn(plain(paragraph), plain(self.page))

    def test_a_comment_in_the_prose_stays_in_the_run(self):
        noted = self.document.replace("Ship availability bands",
                                      "<!-- ask Anna,\nEV-1 -->Ship availability bands", 1)
        built = page.build(noted, self.tree, self.ledger, "Product discovery: Demo run")
        self.assertEqual(self.page, built)

    def test_a_quick_run_keeps_its_notice_above_the_outcome(self):
        quick = summary.refresh(self.tree, self.document, self.ledger, {"mode": "quick"})
        built = page.build(quick, self.tree, self.ledger, "T")
        self.assertLess(built.index("Quick run: a first look"), built.index("## 1. Outcome"))


if __name__ == "__main__":
    unittest.main()
