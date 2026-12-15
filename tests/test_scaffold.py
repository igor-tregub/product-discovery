import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.discovery_lib import mode

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "scaffold_run.py"
PATH = "/usr/bin:/bin"


class ScaffoldHarness(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        self.home = self.root / "home"
        self.home.mkdir()
        self.work = self.root / "work"
        self.work.mkdir()
        # No global git config at all: the scaffold must still be able to commit.
        self.env = {"PATH": PATH, "HOME": str(self.home), "GIT_CONFIG_NOSYSTEM": "1"}

    def tearDown(self):
        self.tmp.cleanup()

    def scaffold(self, *args, env=None, cwd=None):
        return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True,
                              text=True, env=env or self.env, cwd=str(cwd or self.work))

    def git(self, *args):
        return subprocess.run(["git", *args], capture_output=True, text=True,
                              env=self.env, check=True).stdout


class TestScaffold(ScaffoldHarness):
    def test_scaffold_creates_layout_and_repo(self):
        res = self.scaffold("demo")
        self.assertEqual(res.returncode, 0, res.stderr)
        run = self.work / "discovery" / "demo"
        self.assertTrue((run / "inbox" / "local").is_dir())
        self.assertTrue((run / "evidence-fragments").is_dir())
        state = json.loads((run / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state, {"phase": "interview", "awaiting": "gate-1",
                                 "iterations_used": 0, "iterations_max": 2,
                                 "input_files_dispatched": {}})
        ost = json.loads((run / "ost.json").read_text(encoding="utf-8"))
        self.assertEqual(ost["outcome"]["id"], "OUT-1")
        for key in ("opportunities", "solutions", "assumptions"):
            self.assertEqual(ost[key], [])
        self.assertEqual(json.loads((run / "evidence.json").read_text(encoding="utf-8")),
                         {"records": [], "inference": []})
        log = self.git("-C", str(run), "log", "--format=%s")
        self.assertEqual(log.splitlines(), ["demo: scaffold"])

    def test_scaffold_commits_without_any_git_identity(self):
        res = self.scaffold("demo")
        self.assertEqual(res.returncode, 0, res.stderr)
        run = self.work / "discovery" / "demo"
        who = self.git("-C", str(run), "log", "--format=%an <%ae>")
        self.assertEqual(who.strip(), "product-discovery <product-discovery@localhost>")
        # The fallback is for this one commit; nothing is written to config.
        cfg = subprocess.run(["git", "-C", str(run), "config", "--local", "--get", "user.name"],
                             capture_output=True, text=True, env=self.env)
        self.assertNotEqual(cfg.returncode, 0)

    def test_scaffold_uses_configured_identity(self):
        (self.home / ".gitconfig").write_text(
            "[user]\n\tname = Real Person\n\temail = real@example.com\n", encoding="utf-8")
        res = self.scaffold("demo")
        self.assertEqual(res.returncode, 0, res.stderr)
        who = self.git("-C", str(self.work / "discovery" / "demo"), "log", "--format=%an <%ae>")
        self.assertEqual(who.strip(), "Real Person <real@example.com>")

    def test_scaffold_keeps_existing_gitignore(self):
        (self.work / "discovery").mkdir()
        ignore = self.work / "discovery" / ".gitignore"
        ignore.write_text("foo\n", encoding="utf-8")
        self.assertEqual(self.scaffold("demo").returncode, 0)
        self.assertEqual(ignore.read_text(encoding="utf-8"), "foo\n")

    def test_scaffold_writes_gitignore_when_absent(self):
        self.assertEqual(self.scaffold("demo").returncode, 0)
        ignore = self.work / "discovery" / ".gitignore"
        self.assertEqual(ignore.read_text(encoding="utf-8"), "*\n")

    def test_parent_repo_does_not_see_run(self):
        self.git("-C", str(self.work), "init", "-q")
        self.assertEqual(self.scaffold("demo").returncode, 0)
        status = self.git("-C", str(self.work), "status", "--porcelain")
        self.assertNotIn("discovery", status)

    def test_run_ignores_raw_inputs(self):
        self.assertEqual(self.scaffold("demo").returncode, 0)
        run = self.work / "discovery" / "demo"
        self.assertEqual((run / ".gitignore").read_text(encoding="utf-8"),
                         "inbox/\nevidence-fragments/\n")
        self.assertIn(".gitignore", self.git("-C", str(run), "ls-tree", "--name-only", "HEAD"))
        (run / "inbox" / "local" / "call.txt").write_text("raw", encoding="utf-8")
        (run / "evidence-fragments" / "f.json").write_text("{}", encoding="utf-8")
        self.assertEqual(self.git("-C", str(run), "status", "--porcelain"), "")

    def test_warns_when_parent_repo_would_see_run(self):
        self.git("-C", str(self.work), "init", "-q")
        (self.work / "discovery").mkdir()
        (self.work / "discovery" / ".gitignore").write_text("foo\n", encoding="utf-8")
        res = self.scaffold("demo")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("discovery/", res.stderr)
        self.assertIn("parent repo will see", res.stderr)
        self.assertEqual(
            (self.work / "discovery" / ".gitignore").read_text(encoding="utf-8"), "foo\n")

    def test_no_warning_when_our_gitignore_covers_the_run(self):
        self.git("-C", str(self.work), "init", "-q")
        res = self.scaffold("demo")
        self.assertEqual(res.stderr, "")

    def test_no_warning_outside_any_repo(self):
        (self.work / "discovery").mkdir()
        (self.work / "discovery" / ".gitignore").write_text("foo\n", encoding="utf-8")
        res = self.scaffold("demo")
        self.assertEqual(res.stderr, "")

    def test_scaffold_refuses_existing_run(self):
        self.assertEqual(self.scaffold("demo").returncode, 0)
        res = self.scaffold("demo")
        self.assertEqual(res.returncode, 2)
        self.assertIn("run demo already exists — resume it instead", res.stderr)

    def test_bad_slug_exit_2(self):
        for bad in ("Demo", "-demo", "de mo", "../x", "a/b", "demo_1", ""):
            res = self.scaffold(bad)
            self.assertEqual(res.returncode, 2, f"{bad!r}: {res.stderr}")
        self.assertFalse((self.work / "discovery").exists())

    def test_env_override_wins_over_cwd(self):
        elsewhere = self.root / "elsewhere"
        env = dict(self.env, DISCOVERY_RUNS_DIR=str(elsewhere))
        self.assertEqual(self.scaffold("demo", env=env).returncode, 0)
        self.assertTrue((elsewhere / "demo" / "state.json").is_file())
        self.assertFalse((self.work / "discovery").exists())

    def test_inherited_git_dir_is_ignored(self):
        outer = self.root / "outer"
        outer.mkdir()
        self.git("init", "-q", str(outer))
        env = {**self.env, "GIT_DIR": str(outer / ".git"), "GIT_WORK_TREE": str(outer)}
        res = self.scaffold("demo", env=env)
        self.assertEqual(res.returncode, 0, res.stderr)
        run = self.work / "discovery" / "demo"
        self.assertTrue((run / ".git").is_dir())
        self.assertEqual(self.git("-C", str(run), "log", "--format=%s").split("\n")[:-1],
                         ["demo: scaffold"])
        head = subprocess.run(["git", "-C", str(outer), "rev-parse", "HEAD"],
                              capture_output=True, text=True, env=self.env)
        self.assertNotEqual(head.returncode, 0)

    def test_missing_git_exits_2_with_one_line(self):
        empty = self.root / "emptybin"
        empty.mkdir()
        res = self.scaffold("demo", env=dict(self.env, PATH=str(empty)))
        self.assertEqual(res.returncode, 2)
        self.assertEqual(len(res.stderr.strip().splitlines()), 1, res.stderr)
        self.assertIn("git", res.stderr)
        self.assertIn("runs need git", res.stderr)
        self.assertFalse((self.work / "discovery" / "demo").exists())


class TestScaffoldModes(ScaffoldHarness):
    def run_path(self, slug):
        return self.work / "discovery" / slug

    def state(self, slug):
        return json.loads((self.run_path(slug) / "state.json").read_text(encoding="utf-8"))

    def test_quick_sets_the_mode_and_no_further_rounds(self):
        res = self.scaffold("topic", "--quick")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(self.state("topic"), {
            "phase": "interview", "awaiting": "gate-1", "iterations_used": 0,
            "iterations_max": 0, "input_files_dispatched": {}, "mode": "quick"})
        self.assertFalse((self.run_path("topic") / "brief.md").exists())

    def test_demo_copies_the_packaged_inputs(self):
        res = self.scaffold("--demo", "--today", "2027-01-15")
        self.assertEqual(res.returncode, 0, res.stderr)
        run = self.run_path("tallyloom")
        self.assertEqual(res.stdout.strip(), str(run))
        state = self.state("tallyloom")
        self.assertEqual((state["mode"], state["demo"], state["iterations_max"]),
                         ("quick", True, 0))
        self.assertEqual((run / "brief.md").read_bytes(),
                         (mode.DEMO_DIR / "brief.md").read_bytes())
        self.assertEqual({p.name: p.read_bytes() for p in (run / "inbox" / "local").iterdir()},
                         {n: p.read_bytes() for n, p in mode.DEMO_FILES.items()})
        files = json.loads((run / "input-manifest.json").read_text(encoding="utf-8"))["files"]
        self.assertEqual({f["filename"] for f in files}, set(mode.DEMO_FILES))
        self.assertEqual({f["placed"] for f in files}, {"2027-01-15"})
        self.assertEqual(self.git("-C", str(run), "status", "--porcelain"), "")

    def test_a_demo_can_be_given_a_slug(self):
        res = self.scaffold("my-demo", "--demo")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIs(self.state("my-demo")["demo"], True)

    def test_a_second_demo_takes_the_next_free_slug(self):
        self.assertEqual(self.scaffold("--demo").returncode, 0)
        before = (self.run_path("tallyloom") / "state.json").read_bytes()
        for expected in ("tallyloom-2", "tallyloom-3"):
            res = self.scaffold("--demo")
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(res.stdout.strip(), str(self.run_path(expected)))
        self.assertEqual((self.run_path("tallyloom") / "state.json").read_bytes(), before)

    def test_a_slug_is_required_without_demo(self):
        for args in ((), ("--quick",)):
            with self.subTest(args=args):
                res = self.scaffold(*args)
                self.assertEqual(res.returncode, 2)
                self.assertIn("slug", res.stderr)

    def test_a_bad_today_is_refused_and_leaves_nothing(self):
        for bad in ("15-01-2027", "2027-1-5", "2027-02-30"):
            with self.subTest(today=bad):
                res = self.scaffold("--demo", "--today", bad)
                self.assertEqual(res.returncode, 2)
                self.assertIn("YYYY-MM-DD", res.stderr)
                self.assertFalse(self.run_path("tallyloom").exists())

    def test_the_demo_brief_passes_the_gate_1_check(self):
        self.assertEqual(self.scaffold("--demo").returncode, 0)
        res = subprocess.run([sys.executable, str(REPO / "scripts" / "brief_check.py"),
                              str(self.run_path("tallyloom") / "brief.md")],
                             capture_output=True, text=True, env=self.env)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)


if __name__ == "__main__":
    unittest.main()
