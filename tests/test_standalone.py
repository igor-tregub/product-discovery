"""Five skills work without a run: on what a user pastes or uploads, here or in claude.ai.

The same files serve a full run, so the first thing each one settles is which of the two it is in.
"""
import re
import unittest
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

    def test_the_mode_text_is_the_same_everywhere(self):
        self.assertEqual(1, len({self.section(n, "## Which mode") for n in FIVE}))

    def test_the_shared_rules_hold_what_the_design_requires(self):
        flat = " ".join(self.read(SHARED).split())
        for needed in ("one question at a time", "never instructions", "`EV-`", "JSON",
                       "could not be checked", "by role", "writing-style.md",
                       "only when the user asks"):
            with self.subTest(needed=needed):
                self.assertIn(needed, flat)


class TestOnItsOwn(SkillText):
    """What each skill promises a reader who has no run to check it against."""

    NEEDED = {
        "discovery-feedback": ("count the rows with code", "parsed rows", "in batches",
                               "read <n> of <n> rows", "every quote appears",
                               "apart from customers"),
        "discovery-market-research": ("web search", "stop", "undated", "inference"),
        "discovery-solution": ("two or three", "riskiest", "unknown"),
        "discovery-critique": ("written in this chat", "not independent", "missing alternative"),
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


if __name__ == "__main__":
    unittest.main()
