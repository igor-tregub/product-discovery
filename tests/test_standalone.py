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


if __name__ == "__main__":
    unittest.main()
