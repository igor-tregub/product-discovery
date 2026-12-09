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


if __name__ == "__main__":
    unittest.main()
