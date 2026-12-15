"""Which runs are quick, which is the demo, and what reads as neither."""
import json
import tempfile
import unittest
from pathlib import Path

from scripts.discovery_lib import mode


class TestReadingTheMode(unittest.TestCase):
    def test_only_the_exact_quick_value_counts(self):
        self.assertTrue(mode.is_quick({"mode": "quick"}))
        for state in ({}, {"mode": "Quick"}, {"mode": "full"}, {"mode": True}, None, []):
            with self.subTest(state=state):
                self.assertFalse(mode.is_quick(state))

    def test_only_true_marks_a_demo(self):
        # The mark lets a run confirm its own gates, so anything short of `true` is not it.
        self.assertTrue(mode.is_demo({"demo": True}))
        for state in ({}, {"demo": "true"}, {"demo": 1}, {"demo": False}, None, []):
            with self.subTest(state=state):
                self.assertFalse(mode.is_demo(state))

    def test_an_unusable_state_reads_as_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            self.assertEqual({}, mode.read_state(run))
            for body in (b"{ not json", b"[]", b"\xff\xfe"):
                with self.subTest(body=body):
                    (run / "state.json").write_bytes(body)
                    self.assertEqual({}, mode.read_state(run))
            (run / "state.json").write_text('{"mode": "quick"}', encoding="utf-8")
            self.assertEqual({"mode": "quick"}, mode.read_state(run))


class TestThePackagedDemo(unittest.TestCase):
    def test_the_demo_files_exist_and_match_its_manifest(self):
        declared = json.loads((mode.DEMO_DIR / "inbox" / "input-manifest.json")
                              .read_text(encoding="utf-8"))
        self.assertEqual({f["filename"] for f in declared["files"]}, set(mode.DEMO_FILES))
        for name, path in mode.DEMO_FILES.items():
            self.assertEqual(name, path.name)
            self.assertTrue(path.is_file(), path)


if __name__ == "__main__":
    unittest.main()
