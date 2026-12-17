"""The repo is a Claude Code plugin; its skills must find their tools from the plugin root."""
import json
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKILLS = REPO / "skills"
ROOT_VAR = "${CLAUDE_PLUGIN_ROOT}"
PREAPPROVE = 'allowed-tools: Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/*")'


def skill_dirs():
    return sorted(p for p in SKILLS.iterdir() if p.is_dir() and not p.name.startswith("."))


def skill_files():
    out = []
    for d in skill_dirs():
        out += sorted(p for p in d.rglob("*.md") if p.is_file())
    return out


def shipped_files():
    out = skill_files()
    out += sorted(p for p in (REPO / "scripts").rglob("*") if p.suffix in {".py", ".md", ".json"})
    hooks = REPO / "hooks"
    if hooks.is_dir():
        out += sorted(p for p in hooks.rglob("*") if p.is_file())
    for name in ("workflow.md", "design-decisions.md"):
        doc = REPO / "docs" / name
        if doc.is_file():
            out.append(doc)
    return out


class TestManifests(unittest.TestCase):
    def test_manifests_parse_and_name_matches(self):
        plugin = json.loads((REPO / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        market = json.loads((REPO / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
        self.assertEqual("product-discovery", plugin["name"])
        self.assertEqual("product-discovery", market["name"])
        self.assertEqual(["product-discovery"], [p["name"] for p in market["plugins"]])
        self.assertEqual("./", market["plugins"][0]["source"])
        self.assertEqual(plugin["description"], market["plugins"][0]["description"])


class TestSkills(unittest.TestCase):
    def test_every_skill_has_frontmatter_name_equal_to_dir(self):
        for d in skill_dirs():
            text = (d / "SKILL.md").read_text(encoding="utf-8")
            m = re.search(r"^name:\s*(\S+)\s*$", text.split("---")[1], re.M)
            self.assertIsNotNone(m, d.name)
            self.assertEqual(d.name, m.group(1))

    def test_no_discovery_home_anywhere(self):
        offenders = [str(p.relative_to(REPO)) for p in shipped_files()
                     if "DISCOVERY_HOME" in p.read_text(encoding="utf-8")]
        self.assertEqual([], offenders)

    def test_every_referenced_script_exists(self):
        missing = []
        for p in skill_files():
            for name in re.findall(r"scripts/([A-Za-z0-9_]+\.py)", p.read_text(encoding="utf-8")):
                if not (REPO / "scripts" / name).is_file():
                    missing.append((p.name, name))
        self.assertEqual([], missing)

    def test_every_referenced_schema_exists(self):
        missing = []
        for p in skill_files():
            for name in re.findall(r"schema/([A-Za-z0-9_.\-]+\.json)", p.read_text(encoding="utf-8")):
                if not (REPO / "schema" / name).is_file():
                    missing.append((p.name, name))
        self.assertEqual([], missing)

    def test_script_calls_use_plugin_root(self):
        bad = []
        for p in skill_files():
            for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
                for m in re.finditer(r"python3\s+\S*scripts/", line):
                    if not line[m.start():].startswith('python3 "' + ROOT_VAR + '/scripts/'):
                        bad.append(f"{p.relative_to(REPO)}:{n}")
        self.assertEqual([], bad)

    def test_script_running_skills_preapprove_python(self):
        for d in skill_dirs():
            texts = [p.read_text(encoding="utf-8") for p in d.rglob("*.md")]
            if any(re.search(r"python3\s+\S*scripts/", t) for t in texts):
                frontmatter = (d / "SKILL.md").read_text(encoding="utf-8").split("---")[1]
                self.assertIn(PREAPPROVE, frontmatter, d.name)

    def test_run_skill_hands_subagents_the_resolved_root(self):
        text = (SKILLS / "discovery-run" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("absolute path", text)
        self.assertRegex(text, r"read `\$\{CLAUDE_PLUGIN_ROOT\}` in references")
        self.assertRegex(text, r"read\s+`\$\{CLAUDE_PLUGIN_ROOT\}` in any reference file as that absolute path")

    def test_gate_1_still_presents_sources_in_scope_and_terms(self):
        text = (SKILLS / "discovery-run" / "references" / "gates.md").read_text(encoding="utf-8")
        gate1 = text.split("## Gate 1")[1].split("## Gate 2")[0]
        self.assertIn("- Which sources are in scope, and the search terms\n\nAsk:", gate1)


class TestQuickModeInstructions(unittest.TestCase):
    """The skill text names commands, files and one printed line; each must be the real one."""

    LINE = "demo run verified: it may confirm its own gates"

    def skill(self, path):
        return (SKILLS / path).read_text(encoding="utf-8")

    def test_quick_mode_names_every_command_and_mark(self):
        text = self.skill("discovery-run/references/quick-mode.md")
        for needed in ('scaffold_run.py" <slug> --quick', 'scaffold_run.py" --demo',
                       'continue_full.py" <slug>', '"decided_by": "demo"', self.LINE):
            with self.subTest(needed=needed):
                self.assertIn(needed, text)

    def test_the_line_the_skill_waits_for_is_the_one_the_validator_prints(self):
        self.assertIn(f'print("{self.LINE}")',
                      (REPO / "scripts" / "validate_run.py").read_text(encoding="utf-8"))

    def test_the_run_skill_and_the_gates_point_to_quick_mode(self):
        self.assertIn("references/quick-mode.md", self.skill("discovery-run/SKILL.md"))
        self.assertIn("quick-mode.md", self.skill("discovery-run/references/gates.md"))

    def test_asking_for_the_demo_always_starts_a_new_run(self):
        # Step 1 of the run skill resumes a folder that matches the topic, and a finished demo
        # sits in `tallyloom`: without this the second "run the demo" reports the first.
        text = " ".join(self.skill("discovery-run/references/quick-mode.md").split())
        self.assertIn("Asking for the demo always starts a new one", text)
        step_1 = self.skill("discovery-run/SKILL.md").split("## Start or resume")[1].split("\n2. ")[0]
        self.assertIn("quick-mode.md", step_1)

    def test_every_demo_dispatch_carries_the_five_file_limit(self):
        text = " ".join(self.skill("discovery-run/references/quick-mode.md").split())
        self.assertIn("Say so in every dispatch", text)

    def test_the_short_brief_asks_once_per_section_gate_1_requires(self):
        # A required section nobody asks about reaches Gate 1 as "unknown" without the PM ever
        # having been given the chance to answer it.
        from scripts.brief_check import REQUIRED_SECTIONS
        text = self.skill("discovery-run/references/quick-mode.md")
        table = text.split("## The short brief")[1].split("\n## ")[0]
        rows = re.findall(r"^\| \d \| ([^|]+?) \| [^|]+\? \|$", table, re.M)
        self.assertEqual(sorted(REQUIRED_SECTIONS), sorted(rows))

    def test_the_interview_step_points_quick_runs_to_the_short_brief(self):
        phase_1 = self.skill("discovery-run/SKILL.md").split("## Phase 1")[1].split("\n2. ")[0]
        self.assertIn("quick-mode.md", phase_1)

    def test_continuing_offers_to_fill_the_brief(self):
        text = self.skill("discovery-run/references/quick-mode.md")
        self.assertIn("brief.md", text.split("## Continuing as a full run")[1])

    def test_the_run_skill_saves_both_audits(self):
        text = self.skill("discovery-run/SKILL.md")
        self.assertIn("$RUN/audit-gate-2.json", text)
        self.assertIn("$RUN/audit-summary.json", text)

    def test_the_summary_skill_allows_for_a_quick_run(self):
        self.assertIn('"mode": "quick"', self.skill("discovery-summary/SKILL.md"))


class TestPublishingInstructions(unittest.TestCase):
    """The publish step is the one place a run writes outside its folder, so its order matters."""

    def skill(self, path):
        return (SKILLS / path).read_text(encoding="utf-8")

    def setUp(self):
        self.text = self.skill("discovery-run/references/publishing.md")
        self.flat = " ".join(self.text.split())

    def test_the_run_skill_and_the_gates_point_to_it(self):
        self.assertIn("references/publishing.md", self.skill("discovery-run/SKILL.md"))
        self.assertIn("publishing.md", self.skill("discovery-run/references/gates.md"))
        phase_4 = self.skill("discovery-run/SKILL.md").split("## Phase 4")[1].split("\n## ")[0]
        self.assertIn("publishing.md", phase_4)

    def test_it_names_every_command_and_mark(self):
        for needed in ('render_page.py" <slug> --ready', 'render_page.py" <slug>\n', "--title",
                       '"publishing"', '"done"', '"published"', '"version"'):
            with self.subTest(needed=needed):
                self.assertIn(needed, self.text)

    def test_the_steps_come_in_the_order_that_keeps_the_pm_in_charge(self):
        steps = ["--ready", "## 2. Ask where", "## 3. Preview", '`phase: "publishing"`',
                 "## 5. Check", "## 6. Finish"]
        places = [self.text.find(step) for step in steps]
        self.assertNotIn(-1, places, steps)
        self.assertEqual(sorted(places), places)

    def test_every_ending_returns_the_run_to_done(self):
        finish = " ".join(self.text.split("## 6. Finish")[1].split("\n## ")[0].split())
        for ending in ("posted", "cancelled", "failed"):
            with self.subTest(ending=ending):
                self.assertIn(ending, finish)
        self.assertIn('`phase: "done"`', finish)

    def test_a_run_resumed_in_publishing_looks_for_the_page_first(self):
        resume = self.text.split("## Resuming")[1]
        self.assertIn("already", resume)
        self.assertIn("before posting", " ".join(resume.split()))

    def test_an_interrupted_update_is_not_mistaken_for_a_finished_one(self):
        """On an update the old page is always there, so finding a page proves nothing."""
        resume = " ".join(self.text.split("## Resuming")[1].split())
        self.assertIn("page_id", resume)
        self.assertIn("the update did not happen", resume)
        check = " ".join(self.text.split("## 5. Check")[1].split("\n## ")[0].split())
        self.assertIn("text of each section", check)

    def test_where_it_is_going_is_saved_before_the_post(self):
        post = self.text.split("## 4. Post")[1].split("\n## ")[0]
        self.assertIn('"publishing_to"', post)
        self.assertIn("publishing_to", self.text.split("## 6. Finish")[1].split("## Resuming")[0])

    def test_publishing_again_keeps_the_title(self):
        preview = " ".join(self.text.split("## 3. Preview")[1].split("\n## ")[0].split())
        self.assertIn("title under `published`", preview)

    def test_a_quick_run_offers_it(self):
        finishing = self.skill("discovery-run/references/quick-mode.md").split("## Finishing")[1]
        self.assertIn("publishing.md", finishing.split("**On the demo:**")[0])

    def test_the_demo_does_not_offer_it(self):
        self.assertIn("Never offer to publish the demo",
                      " ".join(self.skill("discovery-run/references/quick-mode.md").split()))

    def test_no_subagent_posts(self):
        self.assertIn("never from a subagent", self.flat)


if __name__ == "__main__":
    unittest.main()
