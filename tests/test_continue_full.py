"""Turning a quick run into a full one: back at Gate 2, nothing lost, nothing old passing as new."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.discovery_lib import guard

REPO = Path(__file__).resolve().parents[1]
RENAMED = {"summary.md": "summary-quick.md", "critique.md": "critique-quick.md",
           "critique.json": "critique-quick.json",
           "audit-summary.json": "audit-summary-quick.json"}


class TestContinueFull(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = Path(self.tmp.name)
        self.env = {"DISCOVERY_RUNS_DIR": str(self.runs), "PATH": "/usr/bin:/bin"}

    def tearDown(self):
        self.tmp.cleanup()

    def seed(self, slug="topic", **state):
        self.slug, self.run = slug, self.runs / slug
        self.run.mkdir()
        self.write("ost.json", {"run": slug, "outcome": {"id": "OUT-1", "statement": "s",
                                                         "metric": "m"},
                                "opportunities": [], "solutions": [], "assumptions": []})
        self.write("evidence.json", {"records": [], "inference": []})
        base = {"phase": "done", "awaiting": None, "iterations_used": 0, "iterations_max": 0,
                "mode": "quick", "shortlist": ["SOL-1"],
                "outcome_confirmed": {"statement": "s", "metric": "m", "round": 0}}
        base.update(state)
        self.write("state.json", base)
        return base

    def write(self, name, data):
        (self.run / name).write_text(json.dumps(data), encoding="utf-8")

    def state(self):
        return json.loads((self.run / "state.json").read_text(encoding="utf-8"))

    def cli(self, script, *args):
        return subprocess.run([sys.executable, str(REPO / "scripts" / script), self.slug, *args],
                              capture_output=True, text=True, env=self.env, cwd=str(REPO))

    def contents(self):
        return {p.name: p.read_bytes() for p in self.run.iterdir()}

    def test_a_finished_quick_run_returns_to_gate_2(self):
        before_state = self.seed()
        for name in RENAMED:
            (self.run / name).write_text(f"old {name}", encoding="utf-8")
        before = self.contents()

        res = self.cli("continue_full.py", "--today", "2026-12-20")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(1, len(res.stdout.splitlines()), res.stdout)
        self.assertIn("Gate 2", res.stdout)

        self.assertEqual(self.state(), {**before_state, "phase": "research",
                                        "awaiting": "gate-2", "mode": "full",
                                        "iterations_max": 2,
                                        "continued_from_quick": "2026-12-20"})
        after = self.contents()
        for old, new in RENAMED.items():
            self.assertNotIn(old, after)
            self.assertEqual(before[old], after[new])
        for name in ("ost.json", "evidence.json"):
            self.assertEqual(before[name], after[name])

    def test_each_later_phase_returns_to_gate_2(self):
        for phase in ("solutioning", "critique"):
            with self.subTest(phase=phase):
                self.seed(phase, phase=phase)
                res = self.cli("continue_full.py")
                self.assertEqual(res.returncode, 0, res.stderr)
                state = self.state()
                self.assertEqual((state["phase"], state["awaiting"]), ("research", "gate-2"))

    def test_an_early_run_keeps_its_place(self):
        for phase, awaiting in (("interview", "gate-1"), ("research", None),
                                ("research", "gate-2")):
            with self.subTest(phase=phase, awaiting=awaiting):
                self.seed(f"{phase}-{awaiting}".lower(), phase=phase, awaiting=awaiting)
                res = self.cli("continue_full.py")
                self.assertEqual(res.returncode, 0, res.stderr)
                self.assertIn(phase, res.stdout)
                state = self.state()
                self.assertEqual((state["phase"], state["awaiting"]), (phase, awaiting))
                self.assertEqual((state["mode"], state["iterations_max"]), ("full", 2))

    def test_an_old_audit_cannot_satisfy_the_new_check(self):
        self.seed()
        self.write("audit-summary.json", {"stage": "summary"})
        self.assertEqual(self.cli("continue_full.py").returncode, 0)
        self.assertEqual(self.cli("render_summary.py").returncode, 0)
        res = self.cli("render_summary.py", "--check")
        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("SUMMARY_AUDIT_MISSING", res.stdout)

    def test_refusals_change_nothing(self):
        def taken():
            (self.run / "summary.md").write_text("new", encoding="utf-8")
            (self.run / "summary-quick.md").write_text("old", encoding="utf-8")

        cases = {
            "demo": (dict(demo=True), None),
            "no-mode": (dict(mode=None), None),
            "full": (dict(mode="full"), None),
            "odd-phase": (dict(phase="merge"), None),
            "no-state": ({}, lambda: (self.run / "state.json").unlink()),
            "broken-state": ({}, lambda: (self.run / "state.json").write_text("{ no")),
            "taken": ({}, taken),
        }
        for name, (state, change) in cases.items():
            with self.subTest(case=name):
                self.seed(name, **state)
                if change:
                    change()
                before = self.contents()
                res = self.cli("continue_full.py")
                self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
                self.assertEqual(1, len(res.stderr.strip().splitlines()), res.stderr)
                self.assertEqual(before, self.contents())

    def test_a_failed_save_puts_every_file_back(self):
        self.seed()
        for name in RENAMED:
            (self.run / name).write_text(f"old {name}", encoding="utf-8")
        (self.run / "state.json").chmod(0o444)
        before = self.contents()
        res = self.cli("continue_full.py")
        self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
        self.assertNotIn("Traceback", res.stderr)
        self.assertEqual(before, self.contents())

    def test_the_write_guard_applies_again(self):
        self.seed()
        self.assertIsNone(guard.decide("mcp__x__create_issue", self.runs))
        self.assertEqual(self.cli("continue_full.py").returncode, 0)
        self.assertEqual("deny", guard.decide("mcp__x__create_issue", self.runs)[0])


if __name__ == "__main__":
    unittest.main()
