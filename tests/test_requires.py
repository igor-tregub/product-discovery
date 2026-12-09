"""The 3.10 floor: every CLI must refuse an old interpreter with a message, not a traceback."""
import ast
import io
import sys
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
REQUIRES = REPO / "scripts" / "discovery_lib" / "requires.py"
CLIS = [p for p in sorted(REPO.glob("scripts/*.py")) if p.name != "__init__.py"]


class RequirePythonTests(unittest.TestCase):
    def test_old_python_exits_2_with_message(self):
        from scripts.discovery_lib import requires
        err = io.StringIO()
        fake = (3, 9, 6, "final", 0)
        with mock.patch.object(sys, "version_info", fake), redirect_stderr(err):
            with self.assertRaises(SystemExit) as caught:
                requires.require_python()
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("3.10", err.getvalue())
        self.assertIn("this is 3.9", err.getvalue())

    def test_a_new_enough_python_passes_silently(self):
        from scripts.discovery_lib import requires
        err = io.StringIO()
        with redirect_stderr(err):
            requires.require_python()
        self.assertEqual(err.getvalue(), "")

    def test_requires_module_is_py36_syntax(self):
        ast.parse(REQUIRES.read_text(encoding="utf-8"), feature_version=(3, 6))

    def test_every_cli_calls_require_python_first(self):
        self.assertTrue(CLIS)
        for path in CLIS:
            with self.subTest(cli=path.name):
                tree = ast.parse(path.read_text(encoding="utf-8"))
                lib_imports = [
                    n for n in tree.body
                    if isinstance(n, ast.ImportFrom) and (n.module or "").startswith("scripts.discovery_lib")
                ]
                self.assertTrue(lib_imports)
                first = lib_imports[0]
                self.assertEqual(first.module, "scripts.discovery_lib.requires")
                self.assertEqual([a.name for a in first.names], ["require_python"])
                call_line = next((n.lineno for n in tree.body
                                  if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call)
                                  and getattr(n.value.func, "id", None) == "require_python"), None)
                self.assertIsNotNone(call_line, "require_python() is never called at module level")
                self.assertLess(call_line, lib_imports[1].lineno)


if __name__ == "__main__":
    unittest.main()
