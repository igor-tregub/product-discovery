"""`docs/workflow.md` states counts about this repo, and every one it states is checked here.

`ost.md`, `critique.md` and `summary.md` are generated and all support `--check`, on the stated
principle that a generated section is capable of being wrong while a hand-typed table is not.
`docs/workflow.md` is hand-typed, and its numbers describe the very repo this suite runs in, so
they are capable of being wrong. Hand-typed counts in an earlier overview did drift before this
check existed.

Every count here is derived from the tree and compared against the sentence that states it. The
derivations are the definitions: if one of them stops matching what the prose means, the fix is to
change the derivation deliberately, which is an act somebody has to justify.

Two assertions per entry, never one. A regex that matches nothing would otherwise pass silently the
first time somebody rewrites a sentence: the check would read as coverage while nothing could trip
it.

Deliberately excluded:

- **The commit count.** It cannot be stated correctly inside the repo it counts: the commit that
  corrects it increments it. `test_no_commit_count_creeps_back` keeps it out.
- **The test count.** It changes with every test added, and a document is the wrong place to keep
  it. The suite reports it when it runs.
"""
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WORKFLOW = REPO / "docs" / "workflow.md"


def _library_modules():
    return [p for p in sorted(REPO.glob("scripts/discovery_lib/*.py")) if p.name != "__init__.py"]


def _cli_scripts():
    return [p for p in sorted(REPO.glob("scripts/*.py")) if p.name != "__init__.py"]


def _stdlib_imports():
    """Third-party dependencies are the claim; `scripts` is this package importing itself."""
    found = set()
    for path in sorted(REPO.glob("scripts/**/*.py")):
        text = path.read_text(encoding="utf-8")
        found |= set(re.findall(r"^(?:import|from) (\w+)", text, re.M))
    return found - {"scripts"}


def _all_problem_codes():
    """Every distinct code the tool can raise, across every module that raises one."""
    src = "".join(p.read_text(encoding="utf-8") for p in sorted(REPO.glob("scripts/**/*.py")))
    return set(re.findall(r'Problem\(\s*\n?\s*"([A-Z][A-Z0-9_]+)"', src))


def _record_fields():
    """How many fields an evidence record HAS, from the contract the collectors are given.

    The schema rather than `validate.py`: the validator only knows the fields it has a rule for,
    and a field nobody checks still counts as one a record carries. The required half is taken
    from `validate.RECORD_REQUIRED`, and the two are held together by the schema parity test in
    `test_validate.py`.
    """
    import json
    schema = json.loads(
        (REPO / "schema" / "evidence-record.schema.json").read_text(encoding="utf-8"))
    return schema["properties"]["records"]["items"]["properties"]


def _disclosure_lines():
    """The lines every gate prints whatever the run says: `NAME: …`, no code, no verdict.

    Matched on the printed label rather than on a list in the source, because the label is what
    the document names and what the PM reads out at the gate.
    """
    src = (REPO / "scripts" / "validate_run.py").read_text(encoding="utf-8")
    return set(re.findall(r'print\(\s*f?"([A-Z][A-Z ]+):', src))


def _scan_cap_default():
    """How many declined-only records the summary-stage audit reads, unless told otherwise."""
    src = (REPO / "scripts" / "audit_sample.py").read_text(encoding="utf-8")
    return int(re.search(r'"--scan-cap",\s*type=int,\s*default=(\d+)', src).group(1))


def _rounds_max():
    """The research-round cap a new run starts with, as `scaffold_run.py` writes it."""
    src = (REPO / "scripts" / "scaffold_run.py").read_text(encoding="utf-8")
    return int(re.search(r'"iterations_max":\s*(\d+)', src).group(1))


# (label, pattern with exactly one capture group, expected value). `\s+` rather than a space
# wherever the sentence may wrap: the prose is hard-wrapped.
COUNTS = [
    ("skills", r"(\d+) skills,", 7),
    ("reference documents", r"(\d+) on-demand\s+reference\s+documents", 13),
    ("library modules", r"(\d+) library\s+modules", 16),
    ("command-line scripts", r"(\d+) command-line\s+scripts", 13),
    ("JSON schemas", r"(\d+) JSON\s+schemas", 6),
    ("standard-library modules", r"(\d+) standard-library\s+modules", 19),
    ("problem codes in the whole tool", r"(\d+) named\s+problem\s+codes", 63),
    ("fields on a record", r"Of a record's (\d+)\s+fields", 15),
    ("required fields on a record", r"fields, (\d+) are\s+required", 8),
    ("diagram label width", r"(\d+)-character\s+box", 60),
    ("paragraph floor", r"(\d+)\+\s+words", 20),
    ("generated summary regions", r"(\d+) generated\s+regions", 8),
    ("disclosure lines", r"(\d+) disclosure\s+lines", 6),
    ("stale export threshold", r"older\s+than\s+(\d+)\s+days", 30),
    ("research rounds", r"at\s+most\s+(\d+)\s+research\s+rounds", 2),
    ("audit scan cap", r"`--scan-cap`,\s+(\d+)\s+by\s+default", 200),
]


class TestTheWorkflowDocStatesTheCountsThisRepoActuallyHas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = WORKFLOW.read_text(encoding="utf-8")

    def derived(self):
        """Recomputed here so the table above and the tree cannot disagree silently.

        A list of (expected, actual) pairs, not a dict: several counts share a value, and a dict
        keyed by expected value would silently drop one of them.
        """
        from scripts.discovery_lib import citations, summary, validate

        return [
            (7, len(list(REPO.glob("skills/*/SKILL.md")))),
            (13, len(list(REPO.glob("skills/*/references/**/*.md")))),
            (16, len(_library_modules())),
            (13, len(_cli_scripts())),
            (6, len(list(REPO.glob("schema/*.json")))),
            (19, len(_stdlib_imports())),
            (63, len(_all_problem_codes())),
            (15, len(_record_fields())),
            (8, len(validate.RECORD_REQUIRED)),
            (60, validate.LABEL_MAX),
            (20, citations.PARAGRAPH_MIN_WORDS),
            (8, len(summary.REGIONS)),
            (6, len(_disclosure_lines())),
            (30, validate.STALE_EXPORT_DAYS),
            (2, _rounds_max()),
            (200, _scan_cap_default()),
        ]

    def test_the_table_and_the_derivations_line_up(self):
        """Every row of COUNTS has a derivation, in the same order."""
        self.assertEqual([expected for _, _, expected in COUNTS],
                         [expected for expected, _ in self.derived()])

    def test_every_pattern_still_matches_the_prose(self):
        """A sentence rewritten out from under a pattern must fail loudly, not pass vacuously."""
        unmatched = [label for label, pattern, _ in COUNTS
                     if not re.search(pattern, self.text)]
        self.assertEqual(
            [], unmatched,
            "these counts are no longer findable in docs/workflow.md; the prose moved and the "
            f"check went quiet: {unmatched}")

    def test_the_derivations_produce_the_values_this_table_expects(self):
        """The table is a second opinion on the tree, and worthless if it merely echoes it."""
        for expected, actual in self.derived():
            with self.subTest(expected=expected):
                self.assertEqual(expected, actual)

    def test_every_stated_count_matches_the_repo(self):
        wrong = []
        for label, pattern, expected in COUNTS:
            for stated in re.findall(pattern, self.text):
                value = int(stated.replace(",", ""))
                if value != expected:
                    wrong.append(f"{label}: workflow.md says {stated}, repo has {expected}")
        self.assertEqual([], wrong, "\n  " + "\n  ".join(wrong))

    def test_every_library_module_is_named_in_the_workflow_doc(self):
        """Counting the modules is not the same as documenting them.

        derived() checks how many modules exist, never which. A count that cannot notice a
        missing member is half a check.
        """
        missing = [p.name for p in _library_modules() if f"`{p.name}`" not in self.text]
        self.assertEqual([], missing,
                         f"library modules absent from docs/workflow.md: {missing}")

    def test_every_command_line_script_is_named_in_the_workflow_doc(self):
        missing = [p.name for p in _cli_scripts() if f"`{p.name}`" not in self.text]
        self.assertEqual([], missing,
                         f"command-line scripts absent from docs/workflow.md: {missing}")

    def test_no_commit_count_creeps_back(self):
        """No commit count can be right in the file it counts: the fix commit increments it."""
        found = re.findall(r"([\d,]+) commits", self.text)
        self.assertEqual(
            [], found,
            f"docs/workflow.md states a commit count ({found}); it cannot be kept true from "
            "inside the repo.")


if __name__ == "__main__":
    unittest.main()
