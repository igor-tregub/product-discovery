"""brief_check.py: the Gate 1 check that a PM's brief names what the run cannot start without."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "brief_check.py"
TEMPLATE = REPO / "skills" / "discovery-run" / "references" / "brief-template.md"

REQUIRED = ["Decision this informs", "Problem", "Product context",
            "Outcome you're aiming at", "Scope", "Evidence plan"]


def check(text, *args):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "brief.md"
        path.write_text(text, encoding="utf-8")
        return subprocess.run([sys.executable, str(SCRIPT), str(path), *args],
                              capture_output=True, text=True, cwd=str(REPO))


def brief_without(*dropped):
    return "\n".join(f"## {i}. {name}\nbody\n" for i, name in enumerate(REQUIRED, 1)
                     if name not in dropped)


class TestBriefCheck(unittest.TestCase):
    def test_template_passes_its_own_check(self):
        result = check(TEMPLATE.read_text(encoding="utf-8"))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("MISSING", result.stdout)

    def test_template_has_eleven_numbered_sections_with_product_context_second(self):
        headings = re.findall(r"^## (\d+)\. (.+)$", TEMPLATE.read_text(encoding="utf-8"), re.M)
        self.assertEqual(len(headings), 11)
        self.assertEqual(headings[1], ("2", "Product context"))

    def test_missing_product_context_reported(self):
        result = check(brief_without("Product context"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("MISSING: Product context", result.stdout)
        self.assertEqual(result.stdout.count("MISSING"), 1)

    def test_heading_match_ignores_numbering_and_case(self):
        text = "\n".join(f"## {name.upper()}\n" if i % 2 else f"### 9. {name.lower()}\n"
                         for i, name in enumerate(REQUIRED))
        result = check(text)
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_json_output_shape(self):
        result = check(brief_without("Scope"), "--json")
        self.assertEqual(result.returncode, 1)
        data = json.loads(result.stdout)
        self.assertEqual(data["missing"], ["Scope"])
        self.assertEqual(data["present"], [n for n in REQUIRED if n != "Scope"])

    def test_heading_variants_a_pm_might_write_still_match(self):
        variants = {
            "Outcome you're aiming at": [
                "## 5. Outcome you're aiming at (draft)", "## Outcome you're aiming at:",
                "## Outcome you\u2019re aiming at", "## **Outcome you're aiming at**"],
            "Problem": ["## **Problem**", "## Section 3: Problem", "## Section 3. Problem",
                        "## _Problem_:"],
        }
        for section, headings in variants.items():
            for heading in headings:
                with self.subTest(heading=heading):
                    data = json.loads(check(heading + "\nbody\n", "--json").stdout)
                    self.assertIn(section, data["present"])

    def test_a_longer_heading_does_not_satisfy_a_shorter_section(self):
        data = json.loads(check("## Problem statement and context\n", "--json").stdout)
        self.assertIn("Problem", data["missing"])

    def test_unreadable_file_exits_two(self):
        result = subprocess.run([sys.executable, str(SCRIPT), "/nonexistent/brief.md"],
                                capture_output=True, text=True, cwd=str(REPO))
        self.assertEqual(result.returncode, 2)

    def test_template_names_who_internal_means(self):
        text = TEMPLATE.read_text(encoding="utf-8")
        self.assertRegex(text, r"(?i)internal")

    def test_skill_offers_template_and_runs_check(self):
        text = (REPO / "skills" / "discovery-run" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("references/brief-template.md", text)
        self.assertIn("scripts/brief_check.py", text)


if __name__ == "__main__":
    unittest.main()
