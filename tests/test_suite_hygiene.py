"""Properties of the test suite itself, checked because a broken test is a silent one.

Every other check in this repo guards the tool. This one guards the guards: a test that is never
collected reports nothing, fails nothing, and leaves a green suite that means less than it looks
like it means. That is the project's signature defect turned on its own instruments.
"""
import ast
import re
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
MAIN_BLOCK = re.compile(r"^if __name__ == \"__main__\":$", re.M)


def _test_files():
    return sorted(p for p in TESTS.glob("*.py") if p.name != "__init__.py")


class MainBlockIsLastTests(unittest.TestCase):
    """`if __name__ == "__main__":` must be the last thing in a test file.

    Not style. On 2026-09-04 three tests were appended to `tests/test_clis.py`, which carried its
    block 800 lines from the end, and landed indented directly beneath `unittest.main()` — so
    they became part of the `if` body, were defined only when the module runs as main, and were
    never collected by `unittest discover`. The suite stayed green and reported the same number
    of tests as before. It was found by parsing the file, not by reading the result.

    Six files carried a mid-file block, every one of them from classes appended over time. A
    class appended at column 0 escapes the trap; an indented method does not, and appending is
    how this suite has grown all along.
    """

    def test_every_main_block_is_the_last_statement_in_its_file(self):
        trailing = {}
        for path in _test_files():
            source = path.read_text(encoding="utf-8")
            match = MAIN_BLOCK.search(source)
            if not match:
                continue
            # Non-blank lines after the `if` line, minus the block's own one-line body. Sliced
            # after filtering rather than before: `match.end()` sits before the newline, so the
            # first element is the empty remainder of the matched line and counting it as code
            # made this fire on every file in the suite.
            after = [ln for ln in source[match.end():].splitlines() if ln.strip()]
            extra = after[1:]
            if extra:
                trailing[path.name] = len(extra)
        self.assertEqual(
            {}, trailing,
            "these files carry code after their __main__ block, so anything appended to them "
            f"can be indented into it and silently never run: {trailing}")

    def test_nothing_defines_a_test_inside_a_main_block(self):
        """The failure itself, caught directly rather than through its precondition.

        The rule above is the one that is easy to keep. This is the one that matters: a `def
        test_*` or a `class Test*` nested inside `if __name__` is invisible to discovery no
        matter where in the file it sits.
        """
        hidden = {}
        for path in _test_files():
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in tree.body:
                if not isinstance(node, ast.If):
                    continue
                for inner in ast.walk(node):
                    name = getattr(inner, "name", "")
                    if isinstance(inner, (ast.FunctionDef, ast.ClassDef)) and (
                            name.startswith("test_") or name.startswith("Test")):
                        hidden.setdefault(path.name, []).append(name)
        self.assertEqual({}, hidden,
                         f"defined inside an `if` at module level, so never collected: {hidden}")

    def test_no_two_classes_in_one_file_share_a_name(self):
        """The other way a test file goes quiet: the second definition replaces the first.

        `tests/test_clis.py` is 2,000 lines and a duplicate class name silently retires every
        test in the earlier one. This has been a near miss twice — both caught by grepping for
        the name before writing, which is a habit rather than a check.
        """
        collisions = {}
        for path in _test_files():
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            seen = set()
            for node in tree.body:
                if isinstance(node, ast.ClassDef):
                    if node.name in seen:
                        collisions.setdefault(path.name, []).append(node.name)
                    seen.add(node.name)
        self.assertEqual({}, collisions, f"duplicate class names: {collisions}")

    def test_the_guard_is_looking_at_the_files_it_thinks_it_is(self):
        """Nine of these checks would pass over an empty list. This is what stops that."""
        names = [p.name for p in _test_files()]
        self.assertIn("test_clis.py", names)
        self.assertIn("test_validate.py", names)
        self.assertGreater(len(names), 10)


REPO = TESTS.parent
CHANGE_HISTORY = re.compile(
    r"(?i)corrected:? \d{4}-\d\d-\d\d|\*\*corrected\.\*\*|corrected away from"
    r"|\bpreviously\b|\bused to (say|be|read)\b|\breplaced a\b"
    r"|\bearlier version\b|\bold rule\b|\bno longer a\b|\bearlier draft\b|\bthe old (text|step)\b"
)


class SkillsCarryNoChangeHistoryTests(unittest.TestCase):
    """Skill files are instructions to a model mid-run, not a changelog.

    "Corrected on <date>" and "this used to say" make the reader weigh two versions of a rule
    instead of following one. State the rule and its reason; the history lives in git. The
    pattern catches the recurring phrasings only (dated corrections, "previously", "used to say",
    "earlier version", "old rule", "no longer a"), and stays narrow on purpose so ordinary uses
    of "corrected" or "no longer" stay legal. It is a floor, not proof the files are clean;
    review still has to catch new phrasings.
    """

    def test_no_skill_file_narrates_its_own_corrections(self):
        files = sorted((REPO / "skills").rglob("*.md"))
        self.assertGreater(len(files), 10, "the scan is not looking at the skill files")
        hits = []
        for path in files:
            lines = path.read_text(encoding="utf-8").splitlines()
            for number, line in enumerate(lines, 1):
                if CHANGE_HISTORY.search(line):
                    hits.append(f"{path.relative_to(REPO)}:{number}")
        self.assertEqual([], hits, f"change-history phrasing in skill files: {hits}")


if __name__ == "__main__":
    unittest.main()
