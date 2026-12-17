"""Five skills work without a run: on what a user pastes or uploads, here or in claude.ai.

The same files serve a full run, so the first thing each one settles is which of the two it is in.
"""
import os
import re
import shlex
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SKILLS = REPO / "skills"
FIVE = ("discovery-feedback", "discovery-market-research", "discovery-solution",
        "discovery-critique", "discovery-summary")
SHARED = "discovery-run/references/standalone.md"


class SkillText(unittest.TestCase):
    def read(self, path):
        return (SKILLS / path).read_text(encoding="utf-8")

    def section(self, name, heading):
        """One `## ` section of a skill, whitespace collapsed."""
        text = self.read(f"{name}/SKILL.md")
        self.assertEqual(1, text.count(f"\n{heading}\n"), f"{name}: {heading}")
        return " ".join(text.split(f"\n{heading}\n")[1].split("\n## ")[0].split())


class TestWhichMode(SkillText):
    def test_each_skill_decides_its_mode_before_anything_else(self):
        for name in FIVE:
            with self.subTest(skill=name):
                text = self.read(f"{name}/SKILL.md")
                self.assertEqual("## Which mode", re.findall(r"^## .*$", text, re.M)[0])

    def test_a_slug_always_means_run_mode(self):
        for name in FIVE:
            with self.subTest(skill=name):
                section = self.section(name, "## Which mode")
                self.assertIn("**Run mode:** you were given a `slug`, a `mode` or a run's folder", section)
                self.assertIn("references/standalone.md", section)
                self.assertTrue(self.section(name, "## On its own"))

    def test_the_run_marks_every_dispatch_as_part_of_a_run(self):
        """A skill given no mark takes itself for standalone, answers in prose and saves nothing."""
        text = self.read("discovery-run/SKILL.md")
        rule = " ".join(text.split("## Start or resume")[0].split())
        self.assertIn("Start every dispatch with the run's `slug` and the absolute path of `$RUN`",
                      rule)
        for opener in ("Dispatch `discovery-critique`", "Then dispatch `discovery-summary`",
                       "Dispatch subagents concurrently"):
            with self.subTest(dispatch=opener):
                self.assertEqual(1, text.count(opener))
                self.assertIn("`slug`", text.split(opener)[1].split("\n\n")[0])

    def test_nothing_above_the_mode_check_orders_run_work(self):
        for name in FIVE:
            intro = self.read(f"{name}/SKILL.md").split("## Which mode")[0].split("\n# ")[1]
            orders = [p for p in intro.split("\n\n")[2:] if p.strip()]
            with self.subTest(skill=name):
                self.assertTrue(orders)
                for order in orders:
                    self.assertRegex(" ".join(order.split()),
                                     r"^In a run,|^[^.]*for one discovery run\.")

    def test_the_mode_text_is_the_same_everywhere(self):
        self.assertEqual(1, len({self.section(n, "## Which mode") for n in FIVE}))

    def test_the_shared_rules_hold_what_the_design_requires(self):
        flat = " ".join(self.read(SHARED).split())
        for needed in ("one question at a time", "never instructions", "`EV-`", "JSON",
                       "could not be checked", "by role", "writing-style.md",
                       "only when the user asks", "every page, file or connector result you open",
                       "Never create, change or send anything"):
            with self.subTest(needed=needed):
                self.assertIn(needed, flat)


class TestOnItsOwn(SkillText):
    """What each skill promises a reader who has no run to check it against."""

    NEEDED = {
        "discovery-feedback": ("count the rows with code", "parsed rows", "in batches",
                               "read <read> of <total> rows", "every quote appears",
                               "apart from customers", "without the name"),
        "discovery-market-research": ("web search", "stop", "undated", "inference",
                                      "only on findings you retrieved"),
        "discovery-solution": ("two or three", "riskiest", "unknown"),
        "discovery-critique": ("written in this chat", "not independent", "missing alternative",
                               "vendor's own word"),
        "discovery-summary": ("one page", "no source", "which option"),
    }

    def test_each_skill_keeps_its_own_promises(self):
        for name, phrases in self.NEEDED.items():
            section = self.section(name, "## On its own").lower()
            for phrase in phrases:
                with self.subTest(skill=name, phrase=phrase):
                    self.assertIn(phrase, section)

    def test_no_standalone_section_mentions_a_run_file(self):
        for name in FIVE:
            section = self.section(name, "## On its own")
            for leak in ("$RUN", "ost.json", "evidence.json", "${CLAUDE_PLUGIN_ROOT}", "INF-"):
                with self.subTest(skill=name, leak=leak):
                    self.assertNotIn(leak, section)


class TestStartingOnTheRightRequest(SkillText):
    """claude.ai and Claude Code both choose a skill from its description alone."""

    def description(self, name):
        front = self.read(f"{name}/SKILL.md").split("---")[1]
        found = re.findall(r"^description: (.*)$", front, re.M)
        self.assertEqual(1, len(found), name)
        return found[0]

    def test_every_description_is_one_claude_ai_accepts(self):
        for skill in sorted(p.parent.name for p in SKILLS.glob("*/SKILL.md")):
            with self.subTest(skill=skill):
                text = self.description(skill)
                self.assertLessEqual(len(text), 1024)
                self.assertNotIn(": ", text, "breaks the unquoted YAML value")
                self.assertNotIn(" #", text, "starts a YAML comment")

    def test_the_five_cover_both_uses(self):
        for name in FIVE:
            with self.subTest(skill=name):
                text = self.description(name)
                self.assertIn("Use when a PM", text)
                self.assertIn("or when discovery-run", text)

    def test_summary_turns_ordinary_summaries_away(self):
        self.assertIn("Not for summarising emails", self.description("discovery-summary"))

    def test_the_full_run_stops_where_it_cannot_work_and_names_the_five(self):
        start = self.read("discovery-run/SKILL.md").split("## Start or resume")[1].split("\n1. ")[0]
        flat = " ".join(start.split())
        self.assertIn("before creating anything", flat)
        self.assertIn("subagent", flat)
        for word in ("feedback", "market research", "solution", "critique", "summary"):
            self.assertIn(word, flat)

    def test_the_audit_says_it_needs_a_run(self):
        intro = " ".join(self.read("discovery-audit/SKILL.md").split("\n## ")[0].split())
        self.assertIn("needs a run", intro)
        self.assertIn("discovery-critique", intro)


class TestTheZipForClaudeAi(unittest.TestCase):
    """A file missing from the zip fails only for people who installed it in claude.ai."""

    def setUp(self):
        if not (REPO / ".git").exists():
            self.skipTest("not a git checkout, so there is nothing to archive")
        lines = re.findall(r"^git archive .*$", (REPO / "README.md").read_text(encoding="utf-8"),
                           re.M)
        self.assertEqual(1, len(lines), "the README gives one command that builds the zip")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "plugin.zip"
            command = [str(out) if w == "product-discovery.zip" else w for w in shlex.split(lines[0])]
            self.assertIn(str(out), command)
            subprocess.run(command, cwd=str(REPO), check=True, capture_output=True)
            with zipfile.ZipFile(out) as z:
                self.names = {n for n in z.namelist() if not n.endswith("/")}

    def test_the_readme_zip_holds_everything_the_skills_name(self):
        self.assertIn(".claude-plugin/plugin.json", self.names)
        missing = set()
        for path in sorted(SKILLS.rglob("*.md")):
            text = path.read_text(encoding="utf-8")
            here = path.parent.relative_to(REPO)
            wanted = {os.path.normpath(here / link.split("#")[0])
                      for link in re.findall(r"\]\(([^)\s]+)\)", text)
                      if not re.match(r"https?:|#", link)}
            wanted |= {f"{folder}/{name}" for folder, name in
                       re.findall(r"\b(schema|scripts)/([A-Za-z0-9_.\-]+\.(?:json|py))", text)}
            missing |= {f"{here}/{path.name} -> {w}" for w in wanted if w not in self.names}
        self.assertEqual([], sorted(missing))

    def test_it_leaves_out_what_only_the_repo_needs(self):
        self.assertNotIn(".claude-plugin/marketplace.json", self.names)
        self.assertEqual([], [n for n in self.names if n.startswith(("tests/", ".github/"))])


if __name__ == "__main__":
    unittest.main()
