import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
