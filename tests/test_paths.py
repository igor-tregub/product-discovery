import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.discovery_lib import paths


class TestPaths(unittest.TestCase):
    def test_default_is_cwd_discovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            here = os.getcwd()
            os.chdir(tmp)
            try:
                with mock.patch.dict(os.environ, {}, clear=True):
                    self.assertEqual(paths.runs_dir(), Path.cwd() / "discovery")
                    self.assertEqual(paths.runs_dir(), Path(tmp).resolve() / "discovery")
            finally:
                os.chdir(here)

    def test_the_hook_and_the_clis_share_one_rule(self):
        # The write-guard hook cannot call runs_dir(): it is handed a cwd on stdin rather than
        # running in it. Both must still answer the same question the same way.
        from scripts.discovery_lib import guard
        with mock.patch.dict(os.environ, {"DISCOVERY_RUNS_DIR": "~/r"}):
            self.assertEqual(paths.runs_dir(), guard.runs_dir_for(Path.cwd()))
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(paths.runs_dir(), guard.runs_dir_for(Path.cwd()))

    def test_no_default_constant_survives(self):
        self.assertFalse(hasattr(paths, "DEFAULT_RUNS_DIR"))

    def test_env_override(self):
        with mock.patch.dict(os.environ, {"DISCOVERY_RUNS_DIR": "/tmp/elsewhere"}):
            self.assertEqual(paths.runs_dir(), Path("/tmp/elsewhere"))

    def test_tilde_is_expanded(self):
        with mock.patch.dict(os.environ, {"DISCOVERY_RUNS_DIR": "~/somewhere"}):
            self.assertEqual(paths.runs_dir(), Path.home() / "somewhere")

    def test_run_dir_appends_slug(self):
        with mock.patch.dict(os.environ, {"DISCOVERY_RUNS_DIR": "/tmp/r"}):
            self.assertEqual(paths.run_dir("demo"), Path("/tmp/r/demo"))

    def test_artifact_helpers(self):
        with mock.patch.dict(os.environ, {"DISCOVERY_RUNS_DIR": "/tmp/r"}):
            self.assertEqual(paths.ost_path("d"), Path("/tmp/r/d/ost.json"))
            self.assertEqual(paths.evidence_path("d"), Path("/tmp/r/d/evidence.json"))
            self.assertEqual(paths.state_path("d"), Path("/tmp/r/d/state.json"))
            self.assertEqual(paths.fragments_dir("d"), Path("/tmp/r/d/evidence-fragments"))
            self.assertEqual(paths.inbox_dir("d", "gong"), Path("/tmp/r/d/inbox/gong"))


class TestLook(unittest.TestCase):
    """`look` is the one call that keeps "nothing is there" apart from "I could not tell".

    exists(), lexists(), is_dir() and is_file() all swallow OSError and answer False, so a
    dangling symlink and a path under a directory that lost its execute bit both report as
    never created. Every caller that passes an absent file over in silence needs the third
    state, and only errno supplies it.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_nothing_at_the_path_is_absent_and_not_a_failure(self):
        self.assertEqual(paths.look(self.dir / "gone.json"), (None, None))

    def test_a_readable_file_returns_its_stat(self):
        path = self.dir / "there.json"
        path.write_text("{}", encoding="utf-8")
        node, why = paths.look(path)
        self.assertIsNone(why)
        self.assertEqual(node.st_size, 2)

    def test_a_path_under_a_regular_file_is_absent(self):
        # ENOTDIR is the other genuinely-absent errno: nothing can be at a path whose parent
        # is a file, so this is not news to report.
        (self.dir / "file").write_text("x", encoding="utf-8")
        self.assertEqual(paths.look(self.dir / "file" / "state.json"), (None, None))

    def test_a_dangling_symlink_is_something_rather_than_nothing(self):
        link = self.dir / "link.json"
        link.symlink_to(self.dir / "gone.json")
        # The whole reason lstat is the default: exists() follows the link and answers False.
        self.assertFalse(link.exists())
        node, why = paths.look(link)
        self.assertIsNone(why)
        self.assertTrue(stat.S_ISLNK(node.st_mode))

    def test_following_a_dangling_symlink_reports_the_target_as_absent(self):
        link = self.dir / "link.json"
        link.symlink_to(self.dir / "gone.json")
        self.assertEqual(paths.look(link, follow=True), (None, None))

    def test_a_path_under_an_unreadable_directory_is_reported_not_called_absent(self):
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            self.skipTest("root reads an unreadable directory anyway")
        closed = self.dir / "closed"
        closed.mkdir()
        target = closed / "state.json"
        target.write_text("{}", encoding="utf-8")
        closed.chmod(0o000)
        try:
            # A file that is on disk, holding content, and invisible to a convenience check.
            # Path.exists() is no use here: it raises PermissionError before 3.14 and answers
            # False from 3.14, so os.access carries the same "looks absent" claim on every version.
            self.assertFalse(os.access(target, os.F_OK))
            node, why = paths.look(target)
        finally:
            closed.chmod(0o755)
        self.assertIsNone(node)
        self.assertIsNotNone(why)
        self.assertIn("cannot be read", why)


if __name__ == "__main__":
    unittest.main()
