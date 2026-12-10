"""The 3.9 floor: every CLI must refuse an old interpreter with a message, not a traceback."""
import ast
import io
import sys
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
REQUIRES = REPO / "scripts" / "discovery_lib" / "requires.py"
LIB = "scripts.discovery_lib"
CLIS = [p for p in sorted(REPO.glob("scripts/*.py")) if p.name != "__init__.py"]


class RequirePythonTests(unittest.TestCase):
    def test_old_python_exits_2_with_message(self):
        from scripts.discovery_lib import requires
        err = io.StringIO()
        fake = (3, 8, 10, "final", 0)
        with mock.patch.object(sys, "version_info", fake), redirect_stderr(err):
            with self.assertRaises(SystemExit) as caught:
                requires.require_python()
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("needs Python 3.9 or newer", err.getvalue())
        self.assertIn("this is 3.8", err.getvalue())

    def test_stock_macos_python_39_passes_silently(self):
        from scripts.discovery_lib import requires
        err = io.StringIO()
        with mock.patch.object(sys, "version_info", (3, 9, 6, "final", 0)), redirect_stderr(err):
            requires.require_python()
        self.assertEqual(err.getvalue(), "")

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
                lib_imports = []  # (lineno, module, names) for every library import, nested too
                for n in ast.walk(tree):
                    if isinstance(n, ast.ImportFrom) and (n.module or "").startswith(LIB):
                        lib_imports.append((n.lineno, n.module, [a.name for a in n.names]))
                    elif isinstance(n, ast.Import):
                        for a in n.names:
                            if a.name.startswith(LIB):
                                lib_imports.append((n.lineno, a.name, None))
                lib_imports.sort(key=lambda t: t[0])
                self.assertTrue(lib_imports)
                first = lib_imports[0]
                self.assertEqual(first[1], "scripts.discovery_lib.requires")
                self.assertEqual(first[2], ["require_python"])
                call_line = next((n.lineno for n in tree.body
                                  if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call)
                                  and getattr(n.value.func, "id", None) == "require_python"), None)
                self.assertIsNotNone(call_line, "require_python() is never called at module level")
                for lineno, module, _ in lib_imports[1:]:
                    self.assertLess(call_line, lineno,
                                    f"{module} is imported at line {lineno}, before require_python()")

    def test_every_cli_parses_as_py38(self):
        # On an old interpreter newer syntax is a SyntaxError before the friendly check runs.
        for path in CLIS:
            with self.subTest(cli=path.name):
                ast.parse(path.read_text(encoding="utf-8"), filename=str(path),
                          feature_version=(3, 8))

    def test_every_module_postpones_annotations(self):
        # The 3.9 floor: `str | None` in a signature is evaluated at import time on 3.9 and
        # raises TypeError, unless the module postpones annotations. requires.py is exempt: it
        # must parse on 3.6, which has no `from __future__ import annotations`.
        modules = [p for p in sorted(REPO.glob("scripts/**/*.py"))
                   if p.name != "__init__.py" and p != REQUIRES]
        self.assertTrue(modules)
        for path in modules:
            with self.subTest(module=str(path.relative_to(REPO))):
                tree = ast.parse(path.read_text(encoding="utf-8"))
                future = [n for n in tree.body if isinstance(n, ast.ImportFrom)
                          and n.module == "__future__"
                          and "annotations" in [a.name for a in n.names]]
                self.assertTrue(future, "add `from __future__ import annotations`")


if __name__ == "__main__":
    unittest.main()
