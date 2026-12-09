import json
import tempfile
import unittest
from pathlib import Path

from scripts.discovery_lib import model


class TestModel(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_round_trip_preserves_non_ascii(self):
        path = self.root / "a.json"
        data = {"excerpt": "kunden säger att flödet är trasigt — och så vidare"}
        model.save(path, data)
        self.assertEqual(model.load(path), data)

    def test_non_ascii_not_escaped_on_disk(self):
        path = self.root / "a.json"
        model.save(path, {"x": "ä"})
        self.assertIn("ä", path.read_text(encoding="utf-8"))

    def test_creates_parent_dirs(self):
        path = self.root / "deep" / "deeper" / "a.json"
        model.save(path, {"x": 1})
        self.assertTrue(path.exists())

    def test_output_is_indented_and_newline_terminated(self):
        path = self.root / "a.json"
        model.save(path, {"x": {"y": 1}})
        text = path.read_text(encoding="utf-8")
        self.assertTrue(text.endswith("\n"))
        self.assertIn("\n  ", text)

    def test_missing_file_raises_naming_the_path(self):
        path = self.root / "nope.json"
        with self.assertRaises(FileNotFoundError) as ctx:
            model.load(path)
        self.assertIn("nope.json", str(ctx.exception))

    def test_malformed_json_raises_value_error_naming_the_path(self):
        path = self.root / "bad.json"
        path.write_text("{not json", encoding="utf-8")
        with self.assertRaises(ValueError) as ctx:
            model.load(path)
        self.assertIn("bad.json", str(ctx.exception))

    def test_empty_tree_shape(self):
        tree = model.empty_tree("demo")
        self.assertEqual(tree["run"], "demo")
        self.assertEqual(tree["outcome"]["id"], "OUT-1")
        self.assertEqual(tree["opportunities"], [])
        self.assertEqual(tree["solutions"], [])
        self.assertEqual(tree["assumptions"], [])

    def test_empty_ledger_shape(self):
        self.assertEqual(model.empty_ledger(), {"records": [], "inference": []})


if __name__ == "__main__":
    unittest.main()
