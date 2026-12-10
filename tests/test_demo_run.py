"""The committed example run is the showcase, so it must pass the checks a real run passes.

`examples/demo-run/` is what a stranger reads to judge the workflow. A demo that the tool's own
gates reject would teach the reader that the gates are decoration. These tests copy it into a
throwaway runs directory, exactly as a PM's run would sit, and run the three checks the run skill
requires before a run is called done.
"""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DEMO = REPO / "examples" / "demo-run"


class TestTheDemoRunPassesItsOwnGates(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = Path(self.tmp.name)
        shutil.copytree(DEMO, self.runs / "demo-run")
        self.env = {"DISCOVERY_RUNS_DIR": str(self.runs), "PATH": "/usr/bin:/bin"}

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, script, *args):
        return subprocess.run(
            [sys.executable, str(REPO / "scripts" / script), *args],
            capture_output=True, text=True, env=self.env, cwd=str(REPO))

    def test_demo_run_validates(self):
        # The date is pinned: the demo's evidence ages, and a staleness warning that appears on
        # its own one day would be a test that changes result with the calendar.
        for script, args in (("validate_run.py", ("demo-run", "--today", "2026-12-09")),
                             ("render_summary.py", ("demo-run", "--check")),
                             ("render_critique.py", ("demo-run", "--check"))):
            with self.subTest(script=script):
                res = self.run_cli(script, *args)
                self.assertEqual(0, res.returncode,
                                 f"{script} {' '.join(args)} exited {res.returncode}:\n"
                                 f"{res.stdout}\n{res.stderr}")
                if script == "validate_run.py":
                    self.assertTrue(res.stdout.rstrip().endswith("OK — 0 warning(s)"),
                                    f"validate_run.py did not end clean:\n{res.stdout}")


class TestTheDemoRunShipsNoGitFiles(unittest.TestCase):
    """A run is its own git repo, and its own `.gitignore` drops `inbox/`.

    Copied into this repo with either one intact, the run would be a nested repo git refuses to
    track, or would silently leave its inputs out of the published tree.
    """

    def test_demo_run_ships_no_git_files(self):
        self.assertTrue(DEMO.is_dir(), f"{DEMO} is missing")
        found = sorted(str(p.relative_to(DEMO)) for p in DEMO.rglob(".git*"))
        self.assertEqual([], found)


if __name__ == "__main__":
    unittest.main()
