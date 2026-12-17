"""`render_page.py`: a page only from a run that is finished, checked and fully written."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DEMO = REPO / "examples" / "demo-run"


class PageHarness(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runs = Path(self.tmp.name)
        self.run_dir = self.runs / "demo-run"
        shutil.copytree(DEMO, self.run_dir)
        self.page = self.run_dir / "page.md"
        self.summary = self.run_dir / "summary.md"
        self.env = {"DISCOVERY_RUNS_DIR": str(self.runs), "PATH": "/usr/bin:/bin"}

    def cli(self, script, *args):
        return subprocess.run([sys.executable, str(REPO / "scripts" / script), *args],
                              capture_output=True, text=True, env=self.env, cwd=str(REPO))

    def render(self, *args):
        return self.cli("render_page.py", "demo-run", *args)

    def set_phase(self, phase, slug="demo-run"):
        path = self.runs / slug / "state.json"
        state = json.loads(path.read_text(encoding="utf-8"))
        state["phase"] = phase
        path.write_text(json.dumps(state), encoding="utf-8")

    def edit(self, old, new):
        text = self.summary.read_text(encoding="utf-8")
        self.assertIn(old, text)
        self.summary.write_text(text.replace(old, new, 1), encoding="utf-8")

    def refused(self, res, code):
        self.assertEqual(1, res.returncode, res.stdout + res.stderr)
        self.assertIn(f"ERROR   {code}: ", res.stdout)


class TestRenderPage(PageHarness):
    def test_the_demo_run_becomes_a_page(self):
        res = self.render()
        self.assertEqual(0, res.returncode, res.stdout + res.stderr)
        text = self.page.read_text(encoding="utf-8")
        rows = len(re.findall(r"^\| \d+ \|", text.split("## Sources", 1)[1], re.M))
        self.assertIn(f"OK — page.md written, {rows} sources", res.stdout)
        self.assertIn("Product discovery: Demo run", res.stdout)

    def test_the_title_can_be_set(self):
        self.render("--title", "Reorders in\npre-order windows")
        self.assertEqual("# Reorders in pre-order windows",
                         self.page.read_text(encoding="utf-8").splitlines()[0])

    def test_running_twice_writes_the_same_bytes(self):
        self.render()
        first = self.page.read_bytes()
        self.render()
        self.assertEqual(first, self.page.read_bytes())

    def test_an_unfinished_run_is_refused(self):
        for phase in ("interview", "research", "solutioning", "critique", None, "nonsense"):
            with self.subTest(phase=phase):
                self.set_phase(phase)
                self.refused(self.render(), "RUN_NOT_FINISHED")
                self.assertFalse(self.page.exists())

    def test_a_run_in_publishing_is_accepted(self):
        self.set_phase("publishing")
        self.assertEqual(0, self.render().returncode)

    def test_a_failed_summary_check_is_refused(self):
        self.edit("- **Metric:** Share", "- **Metric:** Number")
        self.refused(self.render(), "SUMMARY_DRIFT")

    def test_a_full_run_without_its_second_audit_is_refused(self):
        (self.run_dir / "audit-summary.json").unlink()
        self.refused(self.render(), "SUMMARY_AUDIT_MISSING")

    def test_an_unanswered_item_is_refused(self):
        text = self.summary.read_text(encoding="utf-8")
        text = re.sub(r"\*\*SOL-2, the live stock counter\*\*[^\n]*\n", "", text)
        self.summary.write_text(text, encoding="utf-8")
        self.assertEqual(0, self.cli("render_summary.py", "demo-run").returncode)
        self.assertEqual(0, self.cli("render_summary.py", "demo-run", "--check").returncode)
        res = self.render()
        self.refused(res, "SUMMARY_UNFINISHED")
        self.assertIn("SOL-2 (section 5)", res.stdout)
        self.assertNotIn("SOL-3 (section 5)", res.stdout)

    def test_an_empty_section_4_is_refused(self):
        text = self.summary.read_text(encoding="utf-8")
        text = re.sub(r"(## 4\. Why this, and not the others\n).*?(<!-- generated:alternatives)",
                      r"\1\n\n\2", text, flags=re.S)
        self.summary.write_text(text, encoding="utf-8")
        res = self.render()
        self.refused(res, "SUMMARY_UNFINISHED")
        self.assertIn("section 4", res.stdout)

    def test_a_section_the_tree_lists_nothing_for_still_needs_a_sentence(self):
        """The generated note that says so is dropped from the page, so nothing would show the gap."""
        path = self.run_dir / "ost.json"
        tree = json.loads(path.read_text(encoding="utf-8"))
        tree["assumptions"] = []
        path.write_text(json.dumps(tree), encoding="utf-8")
        text = self.summary.read_text(encoding="utf-8")
        for written, code in (("", 1), ("<!-- later -->", 1), ("The design pass named none.", 0)):
            with self.subTest(written=written):
                self.summary.write_text(
                    re.sub(r"(<!-- /generated:tasks -->).*?(\n---\n)",
                           lambda m: f"{m[1]}\n\n{written}\n{m[2]}", text, flags=re.S),
                    encoding="utf-8")
                self.assertEqual(0, self.cli("render_summary.py", "demo-run").returncode)
                res = self.render()
                self.assertEqual(code, res.returncode, res.stdout)
                if code:
                    self.refused(res, "SUMMARY_UNFINISHED")
                    self.assertIn("section 7", res.stdout)

    def test_a_lost_part_2_heading_is_refused(self):
        """Without it nobody can tell where the argument ends and the method section begins."""
        heading = "## Part 2 — How this conclusion was reached"
        kept = self.summary.read_text(encoding="utf-8")
        for other in ("", "## Part 2 - How this conclusion was reached"):
            with self.subTest(other=other):
                self.summary.write_text(kept.replace(heading, other), encoding="utf-8")
                self.assertEqual(0, self.cli("render_summary.py", "demo-run", "--check").returncode)
                res = self.render()
                self.assertEqual(1, res.returncode, res.stdout)
                self.assertIn(heading, res.stdout)
                self.assertFalse(self.page.exists())

    def test_a_range_of_ids_is_refused(self):
        kept = self.summary.read_text(encoding="utf-8")
        for cited in ("EV-3 to EV-11", "EV-3–EV-11", "EV-3 - EV-11", "EV-3–11", "EV-16/29",
                      "EV-16, 29"):
            with self.subTest(cited=cited):
                self.summary.write_text(kept.replace("(EV-27)", f"({cited})", 1), encoding="utf-8")
                res = self.render()
                self.refused(res, "PAGE_CITES_RANGE")
                self.assertIn(cited, res.stdout)

    def test_an_unclosed_region_is_refused(self):
        self.edit("<!-- /generated:risks -->", "")
        self.refused(self.render(), "SUMMARY_UNPARSEABLE")

    def test_an_unknown_id_is_refused_and_the_old_page_survives(self):
        self.page.write_text("old", encoding="utf-8")
        self.edit("(EV-27)", "(EV-999)")
        res = self.render()
        self.refused(res, "PAGE_CITES_UNKNOWN_RECORD")
        self.assertIn("EV-999", res.stdout)
        self.assertEqual("old", self.page.read_text(encoding="utf-8"))

    def test_ready_names_the_run_in_the_way(self):
        shutil.copytree(self.run_dir, self.runs / "other-topic")
        for phase in ("solutioning", "done"):
            self.set_phase(phase, "other-topic")
            self.assertEqual(0, self.render("--ready").returncode, phase)
        self.set_phase("research", "other-topic")
        res = self.render("--ready")
        self.refused(res, "PUBLISH_BLOCKED")
        self.assertIn("other-topic", res.stdout)
        self.assertIn("research", res.stdout)
        self.assertEqual(0, self.render().returncode, "a page can still be written")

    def test_ready_writes_nothing(self):
        res = self.render("--ready")
        self.assertEqual(0, res.returncode, res.stdout + res.stderr)
        self.assertIn("OK — ready to publish", res.stdout)
        self.assertFalse(self.page.exists())

    def test_what_cannot_be_read_is_exit_2(self):
        self.assertEqual(2, self.cli("render_page.py", "no-such-run").returncode)
        for name in ("summary.md", "evidence.json", "ost.json"):
            with self.subTest(name=name):
                path = self.run_dir / name
                kept = path.read_bytes()
                path.unlink()
                res = self.render()
                self.assertEqual(2, res.returncode, res.stdout)
                self.assertIn(name, res.stderr)
                path.write_bytes(kept)


if __name__ == "__main__":
    unittest.main()
