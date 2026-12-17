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
           "audit-summary.json": "audit-summary-quick.json",
           "page.md": "page-quick.md"}


class ContinueHarness(unittest.TestCase):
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
                "outcome_confirmed": {"statement": "s", "metric": "m", "round": 0,
                                      "decision": "kept"}}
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


class TestContinueFull(ContinueHarness):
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
        for phase in ("solutioning", "critique", "publishing"):
            with self.subTest(phase=phase):
                self.seed(phase, phase=phase)
                res = self.cli("continue_full.py")
                self.assertEqual(res.returncode, 0, res.stderr)
                state = self.state()
                self.assertEqual((state["phase"], state["awaiting"]), ("research", "gate-2"))

    def test_where_the_page_was_published_is_kept(self):
        """The full run's page replaces the quick one instead of appearing beside it."""
        published = [{"destination": "notion", "page_id": "p1", "url": "https://n.test/p1",
                      "title": "T", "date": "2026-12-17", "version": None}]
        self.seed(published=published)
        self.assertEqual(self.cli("continue_full.py").returncode, 0)
        self.assertEqual(published, self.state()["published"])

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


class TestTheContinuedRun(ContinueHarness):
    """What happens after continuing: the quick design must neither block Gate 2 nor survive a
    shortlist that dropped it."""

    def opp(self, n, **over):
        return dict({"id": f"OPP-{n}", "parent": "OUT-1", "need": f"need {n}", "framing": "pain",
                     "confidence": "low", "evidence": ["EV-1"]}, **over)

    def sol(self, n, depth):
        return {"id": f"SOL-{n}", "opportunity": "OPP-1", "summary": f"solution {n}",
                "depth": depth, "feasibility": "high", "effort": "M", "evidence": ["EV-1"]}

    def asm(self, n, parent, riskiest=False):
        return {"id": f"ASM-{n}", "parent": parent, "statement": f"assumption {n}",
                "type": "viability", "test": "a cheap test", "riskiest": riskiest}

    def seed_designed(self, slug="topic", **state):
        self.seed(slug, **state)
        self.write("evidence.json", {"records": [{
            "id": "EV-1", "source": "jira", "access_mode": "mcp", "source_ref": "P-1",
            "url": "https://jira.example.com/P-1", "date": "2026-12-01",
            "retrieved": "2026-12-10", "excerpt": "it broke", "kind": "verbatim",
            "speaker_role": "ops lead", "voice": "customer"}], "inference": []})
        self.tree(lambda t: t.update(
            opportunities=[self.opp(1, disposition="shortlisted")],
            solutions=[self.sol(1, "design"), self.sol(2, "sketch")],
            assumptions=[self.asm(1, "SOL-1", riskiest=True)]))

    def tree(self, change=None):
        data = json.loads((self.run / "ost.json").read_text(encoding="utf-8"))
        if change:
            change(data)
            self.write("ost.json", data)
        return data

    def set_state(self, **over):
        self.write("state.json", {**self.state(), **over})

    def validate(self):
        return self.cli("validate_run.py", "--today", "2026-12-20")

    def test_designed_solutions_become_sketches_again(self):
        self.seed_designed()
        before = self.tree()
        self.assertEqual(self.cli("continue_full.py").returncode, 0)
        after = self.tree()
        self.assertEqual(["sketch", "sketch"], [s["depth"] for s in after["solutions"]])
        self.assertEqual(["SOL-1"], self.state()["designed_in_quick_run"])
        for s in before["solutions"]:
            s["depth"] = "sketch"
        self.assertEqual(before, after)

    def test_an_unreadable_tree_is_refused(self):
        self.seed_designed()
        (self.run / "ost.json").write_text("{ no", encoding="utf-8")
        before = self.contents()
        res = self.cli("continue_full.py")
        self.assertEqual(res.returncode, 2, res.stdout)
        self.assertNotIn("Traceback", res.stderr)
        self.assertEqual(before, self.contents())

    def test_a_failed_save_restores_the_tree(self):
        self.seed_designed()
        (self.run / "state.json").chmod(0o444)
        before = self.contents()
        self.assertEqual(self.cli("continue_full.py").returncode, 2)
        self.assertEqual(before, self.contents())

    def test_another_round_does_not_demand_answers_before_gate_2(self):
        # The outcome question and the dispositions are the PM's, at Gates 2 and 3. A failure
        # here would push the agent to answer for them just to get the gate to open.
        self.seed_designed()
        self.assertEqual(self.cli("continue_full.py").returncode, 0)
        self.set_state(iterations_used=1)
        self.tree(lambda t: t["opportunities"].append(self.opp(2)))
        res = self.validate()
        self.assertEqual(res.returncode, 0, res.stdout)

    def test_the_outcome_must_be_confirmed_again_once_gate_2_is_passed(self):
        self.seed_designed()
        self.assertEqual(self.cli("continue_full.py").returncode, 0)
        self.set_state(iterations_used=1, phase="solutioning")
        res = self.validate()
        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("OUTCOME_NOT_CONFIRMED", res.stdout)

    def test_the_design_must_match_the_new_shortlist(self):
        def both(t):
            t["solutions"][0]["depth"] = t["solutions"][1]["depth"] = "design"

        def second_only(t):
            t["solutions"][1]["depth"] = "design"

        def clean(t):
            second_only(t)
            t["assumptions"] = [self.asm(2, "SOL-2", riskiest=True)]

        for phase in ("critique", "done"):
            for name, change, named in (("dropped-kept", both, "SOL-1"),
                                        ("new-not-designed", lambda t: None, "SOL-2"),
                                        ("old-assumption", second_only, "ASM-1"),
                                        ("clean", clean, None)):
                with self.subTest(phase=phase, case=name):
                    self.seed_designed(f"{phase}-{name}")
                    self.assertEqual(self.cli("continue_full.py").returncode, 0)
                    self.set_state(phase=phase, awaiting=None, shortlist=["SOL-2"])
                    self.tree(change)
                    res = self.validate()
                    problem = [ln for ln in res.stdout.splitlines() if "SHORTLIST_MISMATCH" in ln]
                    if named is None:
                        self.assertEqual((res.returncode, problem), (0, []), res.stdout)
                    else:
                        self.assertEqual(res.returncode, 1, res.stdout)
                        self.assertIn(named, problem[0])

    def test_an_ordinary_full_run_is_not_held_to_it(self):
        self.seed_designed(mode="full", phase="done", shortlist=["SOL-2"])
        self.assertNotIn("SHORTLIST_MISMATCH", self.validate().stdout)


if __name__ == "__main__":
    unittest.main()
