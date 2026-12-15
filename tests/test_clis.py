"""CLI contract tests. Exit codes are the contract: 0 usable, 1 invariant violated, 2 unreadable."""
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.discovery_lib import cli, summary

REPO = Path(__file__).resolve().parents[1]

VALID_RECORD = {
    "id": "EV-1", "source": "jira", "access_mode": "mcp", "source_ref": "PROJ-1",
    "url": "https://jira.example.com/browse/PROJ-1", "date": "2026-03-04",
    "retrieved": "2026-08-11", "excerpt": "it broke", "kind": "verbatim",
    "speaker_role": "wholesale ops lead", "voice": "customer",
}


def tree_with(opps):
    return {
        "run": "demo",
        "outcome": {"id": "OUT-1", "statement": "s", "metric": "m",
                    "baseline": "unknown", "target": None},
        "opportunities": opps, "solutions": [], "assumptions": [],
    }


class CLIHarness(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = Path(self.tmp.name)
        self.run = self.runs / "demo"
        (self.run / "evidence-fragments").mkdir(parents=True)
        self.env = {"DISCOVERY_RUNS_DIR": str(self.runs), "PATH": "/usr/bin:/bin"}

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, data):
        (self.run / name).write_text(json.dumps(data), encoding="utf-8")

    def run_cli(self, script, *args):
        return subprocess.run(
            [sys.executable, str(REPO / "scripts" / script), *args],
            capture_output=True, text=True, env=self.env, cwd=str(REPO))


class TestValidateRunMarker(CLIHarness):
    def _complete_run(self):
        self.write("state.json", {})
        self.write("evidence.json", {"records": [], "inference": []})
        self.write("ost.json", tree_with([]))

    def _assert_names_marker(self, missing):
        self._complete_run()
        (self.run / missing).unlink()
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 2)
        self.assertIn("RUN_MARKER_INCOMPLETE", res.stderr)
        self.assertIn(missing, res.stderr)
        self.assertIn("checkout --", res.stderr)

    def test_missing_evidence_names_the_marker(self):
        self._assert_names_marker("evidence.json")

    def test_missing_ost_names_the_marker(self):
        self._assert_names_marker("ost.json")

    def test_missing_run_folder_keeps_old_message(self):
        res = self.run_cli("validate_run.py", "ghost", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 2)
        self.assertNotIn("RUN_MARKER_INCOMPLETE", res.stderr)


class TestValidateRunCLI(CLIHarness):
    def test_valid_run_exits_zero_and_prints_ok(self):
        self.write("evidence.json", {"records": [VALID_RECORD], "inference": []})
        self.write("ost.json", tree_with([{"id": "OPP-1", "need": "n", "framing": "pain",
                                           "parent": "OUT-1", "evidence": ["EV-1"],
                                           "confidence": "low"}]))
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("OK", res.stdout)

    def test_invalid_run_exits_one_and_prints_the_code(self):
        self.write("evidence.json", {"records": [], "inference": []})
        self.write("ost.json", tree_with([{"id": "OPP-1", "need": "n", "framing": "pain",
                                           "parent": "OUT-1", "evidence": [],
                                           "confidence": "low"}]))
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 1)
        self.assertIn("UNCITED_NODE", res.stdout)

    def test_warnings_alone_still_exit_zero(self):
        self.write("evidence.json", {"records": [], "inference": []})
        self.write("ost.json", tree_with([{"id": "OPP-1", "need": "n", "framing": "pain",
                                           "parent": "OUT-1", "evidence": [],
                                           "unsupported": True, "confidence": "low"}]))
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("UNSUPPORTED_NODE", res.stdout)

    def test_json_output_parses(self):
        self.write("evidence.json", {"records": [], "inference": []})
        self.write("ost.json", tree_with([]))
        res = self.run_cli("validate_run.py", "demo", "--json", "--today", "2026-08-11")
        payload = json.loads(res.stdout)
        self.assertIn("errors", payload)
        self.assertIn("warnings", payload)

    def test_missing_run_exits_two_with_message_on_stderr(self):
        res = self.run_cli("validate_run.py", "ghost", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 2)
        self.assertIn("ost.json", res.stderr)

    def unattributed_run(self):
        """A run whose single record trips MISSING_PROVENANCE and nothing else."""
        rec = dict(VALID_RECORD)
        rec["speaker_role"] = None
        self.write("evidence.json", {"records": [rec], "inference": []})
        self.write("ost.json", tree_with([{"id": "OPP-1", "need": "n", "framing": "pain",
                                           "parent": "OUT-1", "evidence": ["EV-1"],
                                           "confidence": "low"}]))

    def test_an_unattributed_record_fails_without_an_exemption(self):
        self.unattributed_run()
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("MISSING_PROVENANCE", res.stdout)

    def test_the_exemption_is_what_changes_the_exit_code(self):
        self.unattributed_run()
        self.write("state.json", {"grandfathered_rules": ["MISSING_PROVENANCE"]})
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 0, res.stdout)

    def test_a_grandfathered_run_says_what_it_suppressed(self):
        self.unattributed_run()
        self.write("state.json", {"grandfathered_rules": ["MISSING_PROVENANCE"]})
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertIn(
            "GRANDFATHERED MISSING_PROVENANCE: 1 problem(s) downgraded by state.json",
            res.stdout)

    def test_the_exemption_appears_in_json_output(self):
        self.unattributed_run()
        self.write("state.json", {"grandfathered_rules": ["MISSING_PROVENANCE"]})
        res = self.run_cli("validate_run.py", "demo", "--json", "--today", "2026-08-11")
        self.assertEqual(json.loads(res.stdout)["grandfathered"], {"MISSING_PROVENANCE": 1})

    def test_multiple_exemptions_print_in_a_stable_sorted_order(self):
        """Two codes, suppressed in an order that is NOT alphabetical by the time they land
        in `errors` (EV-1 trips MISSING_PROVENANCE, EV-2 trips BAD_DATE, in that order) — so
        this only passes if the CLI sorts the banner rather than printing accumulation order."""
        ev1 = dict(VALID_RECORD)
        ev1["speaker_role"] = None
        ev2 = dict(VALID_RECORD)
        ev2["id"] = "EV-2"
        ev2["source_ref"] = "PROJ-2"
        ev2["date"] = "not-a-date"
        self.write("evidence.json", {"records": [ev1, ev2], "inference": []})
        self.write("ost.json", tree_with([{"id": "OPP-1", "need": "n", "framing": "pain",
                                           "parent": "OUT-1", "evidence": ["EV-1"],
                                           "confidence": "low"}]))
        self.write("state.json", {"grandfathered_rules": ["MISSING_PROVENANCE", "BAD_DATE"]})

        # Pin the premise: the raw (unsorted) accumulation order must actually be
        # non-alphabetical, or the sort assertion below would pass vacuously even if the
        # CLI stopped sorting, simply because accumulation order happened to already match.
        json_res = self.run_cli("validate_run.py", "demo", "--json", "--today", "2026-08-11")
        self.assertEqual(
            list(json.loads(json_res.stdout)["grandfathered"]),
            ["MISSING_PROVENANCE", "BAD_DATE"],
            "fixture no longer produces a non-alphabetical accumulation order; the sort "
            "assertion below would pass vacuously")

        res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 0, res.stdout)
        self.assertLess(res.stdout.index("GRANDFATHERED BAD_DATE"),
                         res.stdout.index("GRANDFATHERED MISSING_PROVENANCE"), res.stdout)

    def test_a_stale_render_can_be_grandfathered_too(self):
        """OST_MD_DRIFT is appended after check_run, so this only passes if the downgrade
        runs after the render block rather than before it."""
        self.write("evidence.json", {"records": [VALID_RECORD], "inference": []})
        self.write("ost.json", tree_with([{"id": "OPP-1", "need": "n", "framing": "pain",
                                           "parent": "OUT-1", "evidence": ["EV-1"],
                                           "confidence": "low"}]))
        (self.run / "ost.md").write_text("# stale\n", encoding="utf-8")
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("OST_MD_DRIFT", res.stdout)

        self.write("state.json", {"grandfathered_rules": ["OST_MD_DRIFT"]})
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 0, res.stdout)
        self.assertIn("GRANDFATHERED OST_MD_DRIFT: 1", res.stdout)

    def test_a_non_object_state_file_produces_a_warning_and_no_exemption(self):
        self.unattributed_run()
        self.write("state.json", ["MISSING_PROVENANCE"])
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("MISSING_PROVENANCE", res.stdout)
        self.assertIn("STATE_UNREADABLE", res.stdout)
        self.assertNotIn("Traceback", res.stderr)

    def test_a_non_list_grandfathered_rules_produces_a_warning_and_no_exemption(self):
        self.unattributed_run()
        self.write("state.json", {"grandfathered_rules": {"MISSING_PROVENANCE": True}})
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("MISSING_PROVENANCE", res.stdout)
        self.assertIn("STATE_UNREADABLE", res.stdout)
        self.assertNotIn("Traceback", res.stderr)

    def test_an_unhashable_entry_in_grandfathered_rules_produces_a_warning_and_no_exemption(self):
        self.unattributed_run()
        self.write("state.json", {"grandfathered_rules": [["MISSING_PROVENANCE"]]})
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("MISSING_PROVENANCE", res.stdout)
        self.assertIn("STATE_UNREADABLE", res.stdout)
        self.assertNotIn("Traceback", res.stderr)

    def test_an_unused_exemption_is_reported(self):
        self.unattributed_run()
        self.write("state.json", {"grandfathered_rules": ["MISSING_PROVENANCE", "BAD_DATE"]})
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 0, res.stdout)
        self.assertIn("UNUSED_EXEMPTION", res.stdout)
        self.assertIn("BAD_DATE", res.stdout)

    def test_an_unrelated_rule_in_state_does_not_rescue_the_run(self):
        self.unattributed_run()
        self.write("state.json", {"grandfathered_rules": ["BAD_DATE"]})
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertNotIn("GRANDFATHERED", res.stdout)

    def test_a_malformed_state_file_does_not_grant_an_exemption(self):
        self.unattributed_run()
        (self.run / "state.json").write_text("{not json", encoding="utf-8")
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("MISSING_PROVENANCE", res.stdout)
        self.assertIn("STATE_UNREADABLE", res.stdout)
        self.assertNotIn("Traceback", res.stderr)

    def test_a_dangling_state_symlink_is_reported_rather_than_treated_as_absent(self):
        # exists() follows the link and answers False, so a state.json that is there and
        # cannot be read reported as a run that never declared an exemption — silently. The
        # direction is fail-safe, but a PM whose exemptions all stopped applying gets no
        # sentence anywhere saying the file they wrote them in could not be opened.
        self.write("evidence.json", {"records": [VALID_RECORD], "inference": []})
        self.write("ost.json", tree_with([]))
        (self.run / "state.json").symlink_to(self.run / "gone.json")
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 0, res.stdout)
        self.assertIn("STATE_UNREADABLE", res.stdout)
        self.assertNotIn("Traceback", res.stderr)

    def pii_value_run(self):
        """A run whose single record's source_ref carries an email address, tripping
        PII_VALUE and nothing else."""
        rec = dict(VALID_RECORD)
        rec["source_ref"] = "reported by jane@example.com"
        self.write("evidence.json", {"records": [rec], "inference": []})
        self.write("ost.json", tree_with([{"id": "OPP-1", "need": "n", "framing": "pain",
                                           "parent": "OUT-1", "evidence": ["EV-1"],
                                           "confidence": "low"}]))

    def test_pii_value_cannot_be_grandfathered_and_the_run_still_fails(self):
        self.pii_value_run()
        self.write("state.json", {"grandfathered_rules": ["PII_VALUE"]})
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("REFUSED EXEMPTION PII_VALUE", res.stdout)
        self.assertIn("ERROR   PII_VALUE", res.stdout)
        self.assertNotIn("GRANDFATHERED PII_VALUE", res.stdout)

    def test_pii_value_refusal_appears_in_json_output(self):
        self.pii_value_run()
        self.write("state.json", {"grandfathered_rules": ["PII_VALUE"]})
        res = self.run_cli("validate_run.py", "demo", "--json", "--today", "2026-08-11")
        payload = json.loads(res.stdout)
        self.assertEqual(payload["refused_exemptions"], ["PII_VALUE"])
        self.assertIn("PII_VALUE", [e["code"] for e in payload["errors"]])
        self.assertEqual(payload["grandfathered"], {})


class TestMarketGapsInValidateCLI(CLIHarness):
    """UNDISPOSED_GAP has to be an exit code. A checklist item an agent ticks is not a check."""

    def seed(self):
        self.write("evidence.json", {"records": [VALID_RECORD], "inference": []})
        self.write("ost.json", tree_with([{"id": "OPP-1", "need": "n", "framing": "pain",
                                           "parent": "OUT-1", "evidence": ["EV-1"],
                                           "confidence": "low"}]))

    def test_an_undisposed_gap_fails_the_run(self):
        self.seed()
        self.write("market-gaps.json", {"gaps": [
            {"id": "GAP-1", "statement": "no onsite event stream", "evidence": ["EV-1"]}]})
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("UNDISPOSED_GAP", res.stdout)
        self.assertIn("no onsite event stream", res.stdout)

    def test_a_disposed_gap_passes(self):
        self.seed()
        self.write("market-gaps.json", {"gaps": [
            {"id": "GAP-1", "statement": "no onsite event stream", "evidence": ["EV-1"],
             "opportunity": "OPP-1"}]})
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 0, res.stdout)

    def test_no_gaps_file_leaves_the_run_unchanged(self):
        self.seed()
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 0, res.stdout)
        self.assertNotIn("GAPS_UNREADABLE", res.stdout)

    def test_an_unreadable_gaps_file_is_reported_rather_than_treated_as_absent(self):
        # Otherwise "no gap list" and "a gap list nobody could read" both validate clean,
        # which is how a research finding vanished in the first place.
        self.seed()
        (self.run / "market-gaps.json").write_text("{not json", encoding="utf-8")
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertIn("GAPS_UNREADABLE", res.stdout)
        self.assertNotIn("Traceback", res.stderr)

    def test_a_non_object_gaps_file_is_reported(self):
        self.seed()
        self.write("market-gaps.json", ["GAP-1"])
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertIn("GAPS_UNREADABLE", res.stdout)
        self.assertNotIn("Traceback", res.stderr)

    def test_a_dangling_gaps_symlink_is_reported_rather_than_treated_as_absent(self):
        # A gap list that will not parse already warns. One behind a broken link did not:
        # exists() follows it, answers False, and the same undisposed gaps went unchecked at
        # exit 0 — the silence this whole file exists to forbid, reached by another route.
        self.seed()
        (self.run / "market-gaps.json").symlink_to(self.run / "gone.json")
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 0, res.stdout)
        self.assertIn("GAPS_UNREADABLE", res.stdout)
        self.assertNotIn("Traceback", res.stderr)

    def test_an_undisposed_gap_can_be_grandfathered_like_any_other_rule(self):
        self.seed()
        self.write("market-gaps.json", {"gaps": [
            {"id": "GAP-1", "statement": "no onsite event stream", "evidence": ["EV-1"]}]})
        self.write("state.json", {"grandfathered_rules": ["UNDISPOSED_GAP"]})
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 0, res.stdout)
        self.assertIn("GRANDFATHERED UNDISPOSED_GAP: 1", res.stdout)


class TestManifestInValidateCLI(CLIHarness):
    LOCAL = dict(VALID_RECORD, id="EV-1", source="local", access_mode="file",
                 export_date="2026-08-10", url=None, local_ref="a.pdf")

    def test_a_declared_local_ref_passes(self):
        self.write("evidence.json", {"records": [self.LOCAL], "inference": []})
        self.write("ost.json", tree_with([]))
        self.write("input-manifest.json", {"files": [{
            "filename": "a.pdf", "step": "feedback", "what_it_is": "call transcript",
            "date": "2026-05-14", "placed": "2026-08-10"}]})
        result = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_an_undeclared_local_ref_exits_one(self):
        self.write("evidence.json", {"records": [self.LOCAL], "inference": []})
        self.write("ost.json", tree_with([]))
        result = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(result.returncode, 1)
        self.assertIn("UNKNOWN_LOCAL_REF", result.stdout)
        # The sentence, not just the code. `declared` is None for a run with no manifest and a
        # set for one with an empty manifest, and the two say different things to the PM;
        # "simplifying" the None away survives every other assertion in this file.
        self.assertIn("no input manifest at all", result.stdout)

    def test_a_malformed_manifest_entry_fails_the_run(self):
        # The wiring for every manifest-content rule is one line in validate_run.py, and
        # tests/test_manifest.py exercises check() in isolation — so deleting that line left
        # the whole suite green, which is the unwired-rule hazard this repo keeps finding.
        self.write("evidence.json", {"records": [VALID_RECORD], "inference": []})
        self.write("ost.json", tree_with([]))
        self.write("input-manifest.json", {"files": [{
            "filename": "a.pdf", "step": "FILL_ME",
            "what_it_is": "call transcript", "date": "2026-05-14"}]})
        result = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("MANIFEST_BAD_ENTRY", result.stdout)

    def test_a_manifest_problem_prints_before_the_citations_it_explains(self):
        # An entry with no usable filename declares nothing, so every record citing that file
        # fails. With a 200-record ledger the reader otherwise gets a wall of consequence
        # before the single line naming the cause.
        self.write("evidence.json", {"records": [self.LOCAL], "inference": []})
        self.write("ost.json", tree_with([]))
        self.write("input-manifest.json", {"files": [{
            "filename": "", "step": "feedback",
            "what_it_is": "call transcript", "date": "2026-05-14"}]})
        result = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertLess(result.stdout.index("MANIFEST_BAD_ENTRY"),
                        result.stdout.index("UNKNOWN_LOCAL_REF"), result.stdout)

    def test_an_unreadable_manifest_warns_and_does_not_fail_the_run(self):
        self.write("evidence.json", {"records": [VALID_RECORD], "inference": []})
        self.write("ost.json", tree_with([]))
        (self.run / "input-manifest.json").write_text("{not json", encoding="utf-8")
        result = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(result.returncode, 0)
        self.assertIn("MANIFEST_UNREADABLE", result.stdout)

    def test_a_dangling_manifest_symlink_warns_rather_than_reading_as_absent(self):
        # exists() follows the link and answers False, so manifest.check() never ran against
        # a manifest that is sitting right there — a document still full of FILL_ME
        # placeholders passed at exit 0 with nothing printed. manifest_skeleton.py exits 2 on
        # this same link; this CLI said the run was clean.
        self.write("evidence.json", {"records": [VALID_RECORD], "inference": []})
        self.write("ost.json", tree_with([]))
        (self.run / "input-manifest.json").symlink_to(self.run / "gone.json")
        result = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("MANIFEST_UNREADABLE", result.stdout)
        self.assertNotIn("Traceback", result.stderr)

    def test_an_unreadable_manifest_does_not_say_the_file_was_never_declared(self):
        # Failing is right — the citations genuinely went unchecked. But a PM who dropped
        # a.pdf, declared it and typo'd a comma was told nothing ever declared that file, and
        # sent to re-drop files instead of to the syntax error one line down.
        self.write("evidence.json", {"records": [self.LOCAL], "inference": []})
        self.write("ost.json", tree_with([]))
        (self.run / "input-manifest.json").write_text(
            '{"files": [{"filename": "a.pdf",}]}', encoding="utf-8")
        result = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("UNKNOWN_LOCAL_REF", result.stdout)
        self.assertIn("MANIFEST_UNREADABLE", result.stdout)
        self.assertNotIn("no input manifest at all", result.stdout)
        self.assertIn("could not be read", result.stdout)


class TestOstMdInValidateCLI(CLIHarness):
    """The fourth sidecar. exists() answered for it long after the other three moved off it.

    The drift check is what stops the gate presenting a stale ost.md to a PM while every agent
    reads ost.json, so a branch that skips it in silence disables exactly that.
    """

    def seed(self):
        self.write("evidence.json", {"records": [VALID_RECORD], "inference": []})
        self.write("ost.json", tree_with([{"id": "OPP-1", "need": "n", "framing": "pain",
                                           "parent": "OUT-1", "evidence": ["EV-1"],
                                           "confidence": "low"}]))

    def test_a_genuinely_absent_render_is_still_only_reported_as_missing(self):
        # Unchanged behaviour, pinned: "not rendered yet" is a different fact from "rendered,
        # and nobody can read it", and only the first is OST_MD_MISSING.
        self.seed()
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 0, res.stdout)
        self.assertIn("OST_MD_MISSING", res.stdout)
        self.assertNotIn("OST_MD_UNREADABLE", res.stdout)

    def test_an_unreadable_render_warns_rather_than_tracebacking(self):
        # chmod 000 raised PermissionError out of read_text: empty stdout, a traceback on
        # stderr, and exit 1 — which tells the caller an invariant was violated and names none.
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            self.skipTest("root reads an unreadable file anyway")
        self.seed()
        md = self.run / "ost.md"
        md.write_text("# stale\n", encoding="utf-8")
        md.chmod(0o000)
        try:
            res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        finally:
            md.chmod(0o644)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("OST_MD_UNREADABLE", res.stdout)
        self.assertNotIn("Traceback", res.stderr)

    def test_a_directory_at_the_render_path_is_reported_rather_than_crashing(self):
        # IsADirectoryError out of the same read_text, same empty stdout and exit 1.
        self.seed()
        (self.run / "ost.md").mkdir()
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("OST_MD_UNREADABLE", res.stdout)
        self.assertNotIn("Traceback", res.stderr)

    def test_a_dangling_render_symlink_is_not_reported_as_no_render_at_all(self):
        # The silent one: exists() follows the link, answers False, and the run degrades to a
        # bare OST_MD_MISSING at exit 0 while a stale render sits at that path.
        self.seed()
        (self.run / "ost.md").symlink_to(self.run / "gone.md")
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 0, res.stdout)
        self.assertIn("OST_MD_UNREADABLE", res.stdout)
        self.assertNotIn("OST_MD_MISSING", res.stdout)
        self.assertNotIn("Traceback", res.stderr)


class TestMergeEvidenceCLI(CLIHarness):
    def frag(self, name, records, inference=None):
        (self.run / "evidence-fragments" / name).write_text(
            json.dumps({"records": records, "inference": inference or [],
                        "sources_failed": [], "coverage_note": "n"}), encoding="utf-8")

    def test_merges_fragments_and_assigns_ids(self):
        self.write("evidence.json", {"records": [], "inference": []})
        self.frag("jira-r1.json", [{"source": "jira", "source_ref": "S-1", "excerpt": "a"}])
        self.frag("web-r1.json", [{"source": "web", "source_ref": "W-1", "excerpt": "b"}])
        res = self.run_cli("merge_evidence.py", "demo")
        self.assertEqual(res.returncode, 0, res.stderr)
        ledger = json.loads((self.run / "evidence.json").read_text())
        self.assertEqual([r["id"] for r in ledger["records"]], ["EV-1", "EV-2"])
        self.assertEqual(json.loads(res.stdout)["added"], 2)

    def test_missing_fragments_dir_exits_two(self):
        (self.run / "evidence-fragments").rmdir()
        self.write("evidence.json", {"records": [], "inference": []})
        res = self.run_cli("merge_evidence.py", "demo")
        self.assertEqual(res.returncode, 2)

    def test_second_round_does_not_move_existing_ids(self):
        self.write("evidence.json", {"records": [], "inference": []})
        self.frag("jira-r1.json", [{"source": "jira", "source_ref": "S-1", "excerpt": "a"}])
        self.run_cli("merge_evidence.py", "demo")
        before = json.loads((self.run / "evidence.json").read_text())["records"][0]["id"]

        self.frag("jira-r2.json", [{"source": "jira", "source_ref": "S-1", "excerpt": "a"},
                                   {"source": "jira", "source_ref": "S-2", "excerpt": "c"}])
        res = self.run_cli("merge_evidence.py", "demo")
        after = json.loads((self.run / "evidence.json").read_text())
        self.assertEqual(after["records"][0]["id"], before)
        self.assertEqual(len(after["records"]), 2)

        # duplicates_skipped is 2, not 1: the merge re-reads *every* fragment including
        # round 1's, per merge-and-check.md, so S-1 is skipped once from jira-r1.json
        # (already in the ledger) and once from jira-r2.json. The count therefore
        # conflates "re-read from a prior round" with "genuinely found twice", and grows
        # each round. `added` and id-stability are the meaningful assertions.
        self.assertEqual(json.loads(res.stdout)["duplicates_skipped"], 2)
        self.assertEqual(json.loads(res.stdout)["added"], 1)


class TestAuditSampleCLI(CLIHarness):
    def test_the_sample_carries_speaker_role_and_kind_for_every_drawn_record(self):
        """The auditor's whole job is catching a vacuous-but-well-formed speaker_role
        (see the NON_ROLES comment in validate.py). It cannot do that job on a field it
        never receives — _brief() must forward speaker_role and kind, not just
        id/source/url/date/claim."""
        self.write("evidence.json", {"records": [VALID_RECORD], "inference": []})
        self.write("ost.json", tree_with([]))
        res = self.run_cli("audit_sample.py", "demo", "--stage", "gate-2",
                            "--total", "1", "--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        payload = json.loads(res.stdout)
        self.assertEqual(len(payload["sample"]), 1)
        drawn = payload["sample"][0]
        self.assertEqual(drawn["speaker_role"], VALID_RECORD["speaker_role"])
        self.assertEqual(drawn["kind"], VALID_RECORD["kind"])


LOCAL_RECORD = {
    "id": "EV-90", "source": "local", "access_mode": "file", "source_ref": "row-4",
    "url": None, "local_ref": "interviews-q2.pdf", "date": "2026-03-04",
    "retrieved": "2026-08-11", "export_date": "2026-08-11", "excerpt": "it broke",
    "kind": "verbatim", "speaker_role": "wholesale ops lead", "voice": "customer",
}


class TestAuditSampleNamesAnUnverifiableRecord(CLIHarness):
    """A record cited only by a dropped file must arrive at the auditor named and labelled.

    `stratified` excludes these, so the gate-2 frame never carries one. `decision` and the
    declined-only scan deliberately do not filter them — which is the whole reason the third
    bucket has to survive the trip through the report rather than existing only in the dict.
    """

    def summary_run(self, records, shortlist=("SOL-1",)):
        self.write("evidence.json", {"records": list(records), "inference": []})
        self.write("ost.json", {
            "run": "demo",
            "outcome": {"id": "OUT-1", "statement": "s", "metric": "m",
                        "baseline": "unknown", "target": None},
            "opportunities": [{"id": "OPP-1", "parent": "OUT-1", "need": "n",
                               "framing": "opportunity", "confidence": "high",
                               "evidence": [r["id"] for r in records]}],
            "solutions": [{"id": "SOL-1", "opportunity": "OPP-1", "summary": "s",
                           "depth": "sketch", "feasibility": "high", "effort": "M",
                           "evidence": [r["id"] for r in records]}],
            "assumptions": [],
        })
        self.write("state.json", {"shortlist": list(shortlist)})
        return self.run_cli("audit_sample.py", "demo", "--stage", "summary", "--total", "5")

    def test_the_brief_carries_the_filename_that_stands_in_for_a_url(self):
        # Without this the record reaches the auditor as `"url": null` with the filename
        # nowhere in the payload: named by nothing, and unauditable for that reason alone.
        self.write("evidence.json", {"records": [LOCAL_RECORD], "inference": []})
        self.write("ost.json", tree_with([]))
        res = self.run_cli("audit_sample.py", "demo", "--stage", "gate-2",
                           "--total", "1", "--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        payload = json.loads(res.stdout)
        self.assertEqual(payload["unverifiable_in_ledger"], 1)
        # Excluded from the draw, so the brief is exercised through the ledger count above
        # and through the summary frame below; asserted here so the exclusion is explicit.
        self.assertEqual(payload["sample"], [])

    def test_a_record_nobody_can_open_is_not_labelled_human_only(self):
        res = self.summary_run([LOCAL_RECORD])
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("NOBODY", res.stdout)
        self.assertNotIn("HUMAN ONLY", res.stdout)

    def test_the_listing_names_the_file_instead_of_printing_none(self):
        res = self.summary_run([LOCAL_RECORD])
        self.assertIn("interviews-q2.pdf", res.stdout)
        self.assertNotIn("None", res.stdout)

    def test_the_nobody_reason_is_not_offered_to_the_pm_as_a_click_list(self):
        res = self.summary_run([LOCAL_RECORD])
        self.assertIn("not retained", res.stdout)
        self.assertNotIn("click-list", res.stdout)

    def test_the_ledger_count_is_reported_even_when_the_draw_missed_them(self):
        # The number the summary quotes is a property of the run. Taken from the sample it
        # would read zero at gate-2 however much of the ledger rested on dropped files.
        self.write("evidence.json",
                   {"records": [VALID_RECORD, LOCAL_RECORD], "inference": []})
        self.write("ost.json", tree_with([]))
        res = self.run_cli("audit_sample.py", "demo", "--stage", "gate-2", "--total", "1")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("EV-1", res.stdout)
        self.assertNotIn("EV-90", res.stdout)
        self.assertIn("1 record", res.stdout)

    def test_a_ledger_of_nothing_but_dropped_files_does_not_report_a_clean_draw(self):
        # The defect this whole task guards against: every record excluded, an empty sample,
        # exit 0, and a reader who cannot tell that from a run with nothing to audit.
        self.write("evidence.json", {"records": [LOCAL_RECORD], "inference": []})
        self.write("ost.json", tree_with([]))
        res = self.run_cli("audit_sample.py", "demo", "--stage", "gate-2", "--total", "5")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("nothing was drawn", res.stdout)

    def test_an_empty_ledger_says_so_without_blaming_dropped_files(self):
        self.write("evidence.json", {"records": [], "inference": []})
        self.write("ost.json", tree_with([]))
        res = self.run_cli("audit_sample.py", "demo", "--stage", "gate-2", "--total", "5")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("nothing was drawn", res.stdout)
        self.assertNotIn("not retained", res.stdout)


class TestRenderSummaryCLI(CLIHarness):
    STATEMENT = "Raise sync reliability across markets"

    def seed(self):
        self.write("evidence.json", {"records": [VALID_RECORD], "inference": []})
        t = tree_with([{"id": "OPP-1", "need": "a real need", "framing": "pain",
                        "parent": "OUT-1", "evidence": ["EV-1"], "confidence": "low",
                        "disposition": "shortlisted"}])
        t["outcome"]["statement"] = self.STATEMENT
        self.write("ost.json", t)
        self.write("audit-summary.json", {"stage": "summary"})
        return self.run / "summary.md"

    def test_writes_the_frame_and_reports_the_path(self):
        path = self.seed()
        res = self.run_cli("render_summary.py", "demo")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("summary.md", res.stdout)
        self.assertIn(self.STATEMENT, path.read_text())

    def test_a_fresh_render_is_in_sync_and_within_budget(self):
        self.seed()
        self.run_cli("render_summary.py", "demo")
        res = self.run_cli("render_summary.py", "demo", "--check")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("OK", res.stdout)
        self.assertIn("words of argument", res.stdout)

    def test_check_mode_reports_drift_and_exits_one(self):
        path = self.seed()
        self.run_cli("render_summary.py", "demo")
        path.write_text(path.read_text().replace(self.STATEMENT, "Something else entirely"))
        res = self.run_cli("render_summary.py", "demo", "--check")
        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("SUMMARY_DRIFT", res.stdout)

    def test_check_mode_reports_an_over_budget_document(self):
        path = self.seed()
        self.run_cli("render_summary.py", "demo")
        path.write_text(path.read_text() + "\n" + " ".join(["word"] * 2000))
        res = self.run_cli("render_summary.py", "demo", "--check")
        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("SUMMARY_TOO_LONG", res.stdout)

    def test_re_rendering_does_not_overwrite_agent_prose(self):
        # Re-rendering must never be the thing that deletes the argument, or keeping the
        # summary current and keeping it written become mutually exclusive.
        path = self.seed()
        self.run_cli("render_summary.py", "demo")
        path.write_text(path.read_text() + "\n\nThe argument, at length.\n")
        self.run_cli("render_summary.py", "demo")
        self.assertIn("The argument, at length.", path.read_text())

    def test_re_rendering_updates_a_generated_region_that_went_stale(self):
        path = self.seed()
        self.run_cli("render_summary.py", "demo")
        path.write_text(path.read_text() + "\n\nThe argument, at length.\n")

        t = json.loads((self.run / "ost.json").read_text())
        t["outcome"]["target"] = "45%"
        self.write("ost.json", t)

        self.run_cli("render_summary.py", "demo")
        self.assertIn("45%", path.read_text())
        self.assertIn("The argument, at length.", path.read_text())
        self.assertEqual(self.run_cli("render_summary.py", "demo", "--check").returncode, 0)

    def test_check_mode_on_a_missing_document_exits_one(self):
        self.seed()
        res = self.run_cli("render_summary.py", "demo", "--check")
        self.assertEqual(res.returncode, 1)
        self.assertIn("summary.md", res.stderr)

    def test_a_missing_run_exits_two(self):
        res = self.run_cli("render_summary.py", "ghost")
        self.assertEqual(res.returncode, 2)
        self.assertIn("ost.json", res.stderr)

    def test_an_unclosed_sentinel_is_reported_by_check_rather_than_crashing(self):
        path = self.seed()
        self.run_cli("render_summary.py", "demo")
        path.write_text(path.read_text().replace("<!-- /generated:outcome -->", ""))
        res = self.run_cli("render_summary.py", "demo", "--check")
        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("SUMMARY_UNPARSEABLE", res.stdout)
        self.assertNotIn("Traceback", res.stderr)

    def test_a_summary_older_than_the_frame_is_refused_rather_than_repaired(self):
        # Both shipped runs' summaries are in this state: written before sections 5-7 became
        # generated regions. Appending the missing regions put them after the appendices and
        # still exited 0, which is a green check on a document nobody would want to read.
        path = self.seed()
        self.run_cli("render_summary.py", "demo")
        old = path.read_text()
        start = old.index("<!-- generated:risks -->")
        end = old.index("<!-- /generated:risks -->") + len("<!-- /generated:risks -->")
        old = old[:start] + "## 6. Risks\n\nThe risks, as somebody once typed them.\n" + old[end:]
        path.write_text(old)
        res = self.run_cli("render_summary.py", "demo")
        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("SUMMARY_PREDATES_FRAME", res.stdout)
        self.assertIn("risks", res.stdout)
        self.assertNotIn("Traceback", res.stderr)
        self.assertEqual(path.read_text(), old)

    def test_an_unclosed_sentinel_stops_the_write_rather_than_mangling_the_file(self):
        # The check path handled this; the write path would have raised mid-edit. Refusing
        # to write is the safe half — the alternative is a half-rewritten summary.
        path = self.seed()
        self.run_cli("render_summary.py", "demo")
        broken = path.read_text().replace("<!-- /generated:outcome -->", "")
        path.write_text(broken)
        res = self.run_cli("render_summary.py", "demo")
        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("SUMMARY_UNPARSEABLE", res.stdout)
        self.assertNotIn("Traceback", res.stderr)
        self.assertEqual(path.read_text(), broken)


class TestRenderCritiqueCLI(CLIHarness):
    CRITIQUE = {
        "objections": [{"target": "SOL-1", "objection": "the mechanism does not follow",
                        "survives_scrutiny": True,
                        "what_would_make_it_wrong": "a merchant confirming it"}],
        "sampling_bias": {"concentration": "two accounts hold 60%",
                          "survives_dropping_top_accounts": True, "assessment": "holds"},
        "verdict": {"recommendation_holds": True, "reason": "nothing changed the decision"},
        "unverifiable": {"share": "0 of 14 load-bearing records",
                         "survives_if_wrong": True, "assessment": "none rest on a dropped file"},
    }

    def test_writes_the_document_and_reports_the_path(self):
        self.write("critique.json", self.CRITIQUE)
        res = self.run_cli("render_critique.py", "demo")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("critique.md", res.stdout)
        self.assertIn("the mechanism does not follow", (self.run / "critique.md").read_text())

    def test_a_fresh_render_is_in_sync(self):
        self.write("critique.json", self.CRITIQUE)
        self.run_cli("render_critique.py", "demo")
        res = self.run_cli("render_critique.py", "demo", "--check")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("OK", res.stdout)

    def test_check_mode_catches_a_hand_edited_document(self):
        self.write("critique.json", self.CRITIQUE)
        self.run_cli("render_critique.py", "demo")
        path = self.run / "critique.md"
        path.write_text(path.read_text().replace("the mechanism does not follow", "never mind"))
        res = self.run_cli("render_critique.py", "demo", "--check")
        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("CRITIQUE_MD_DRIFT", res.stdout)

    def test_check_mode_on_a_missing_document_exits_one(self):
        self.write("critique.json", self.CRITIQUE)
        res = self.run_cli("render_critique.py", "demo", "--check")
        self.assertEqual(res.returncode, 1)
        self.assertIn("critique.md", res.stderr)

    def test_a_missing_critique_json_exits_two(self):
        res = self.run_cli("render_critique.py", "demo")
        self.assertEqual(res.returncode, 2)
        self.assertIn("critique.json", res.stderr)

    def test_a_malformed_critique_json_exits_two_without_a_traceback(self):
        (self.run / "critique.json").write_text("{not json", encoding="utf-8")
        res = self.run_cli("render_critique.py", "demo")
        self.assertEqual(res.returncode, 2)
        self.assertNotIn("Traceback", res.stderr)

    def without_unverifiable(self):
        doc = {k: v for k, v in self.CRITIQUE.items() if k != "unverifiable"}
        self.write("critique.json", doc)

    def test_a_critique_without_the_unverifiable_block_exits_one(self):
        self.without_unverifiable()
        res = self.run_cli("render_critique.py", "demo")
        self.assertEqual(res.returncode, 1)
        self.assertIn("CRITIQUE_MISSING_UNVERIFIABLE", res.stderr)

    def test_the_write_path_is_guarded_too_not_just_check(self):
        # Guarding only --check is the shape this repo shipped once already.
        self.without_unverifiable()
        self.run_cli("render_critique.py", "demo")
        self.assertFalse((self.run / "critique.md").exists())

    def test_check_mode_refuses_the_missing_block_as_well(self):
        self.write("critique.json", self.CRITIQUE)
        self.run_cli("render_critique.py", "demo")          # a valid critique.md on disk
        self.without_unverifiable()
        res = self.run_cli("render_critique.py", "demo", "--check")
        self.assertEqual(res.returncode, 1)
        self.assertIn("CRITIQUE_MISSING_UNVERIFIABLE", res.stderr)

    def test_a_non_object_unverifiable_block_is_refused_not_rendered_empty(self):
        # `"unverifiable": "yes"` would satisfy a presence check and render as three
        # `not reported` lines, which reads as a critic who looked and found nothing.
        self.write("critique.json", {**self.CRITIQUE, "unverifiable": "yes"})
        res = self.run_cli("render_critique.py", "demo")
        self.assertEqual(res.returncode, 1)
        self.assertIn("CRITIQUE_MISSING_UNVERIFIABLE", res.stderr)

    def test_the_rendered_document_carries_the_assessment(self):
        self.write("critique.json", {**self.CRITIQUE, "unverifiable": {
            "share": "6 of 14 load-bearing records", "survives_if_wrong": False,
            "assessment": "the ranking rests on two of them"}})
        res = self.run_cli("render_critique.py", "demo")
        self.assertEqual(res.returncode, 0, res.stderr)
        body = (self.run / "critique.md").read_text()
        self.assertIn("6 of 14 load-bearing records", body)
        self.assertIn("DOES NOT SURVIVE", body)


class TestManifestSkeletonCLI(CLIHarness):
    def local_dir(self):
        d = self.run / "inbox" / "local"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def test_stubs_every_file_in_the_folder(self):
        self.local_dir().joinpath("notes.md").write_text("x", encoding="utf-8")
        result = self.run_cli("manifest_skeleton.py", "demo")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("notes.md", result.stdout)
        self.assertIn("FILL_ME", result.stdout)

    def test_output_is_parseable_json(self):
        self.local_dir().joinpath("notes.md").write_text("x", encoding="utf-8")
        doc = json.loads(self.run_cli("manifest_skeleton.py", "demo").stdout)
        self.assertEqual(doc["files"][0]["filename"], "notes.md")

    def test_an_existing_manifest_is_preserved_and_extended(self):
        self.write("input-manifest.json", {"files": [{
            "filename": "old.md", "step": "feedback",
            "what_it_is": "call transcript", "date": "2026-05-14"}]})
        self.local_dir().joinpath("new.md").write_text("x", encoding="utf-8")
        doc = json.loads(self.run_cli("manifest_skeleton.py", "demo").stdout)
        self.assertEqual([f["filename"] for f in doc["files"]], ["old.md", "new.md"])
        self.assertEqual(doc["files"][0]["what_it_is"], "call transcript")

    def test_it_never_writes_the_manifest(self):
        # Overwriting a document the PM hand-edited is the destructive convenience this
        # project does not build. stdout only.
        self.local_dir().joinpath("notes.md").write_text("x", encoding="utf-8")
        self.run_cli("manifest_skeleton.py", "demo")
        self.assertFalse((self.run / "input-manifest.json").exists())

    def test_it_never_rewrites_an_existing_manifest(self):
        # The test above only covers having nothing to destroy, which is the case where a
        # write-back would do no harm. The property is that a hand-edited manifest — its
        # own spacing, its own key order, its own prose — comes back byte for byte.
        path = self.run / "input-manifest.json"
        before = ('{"files": [\n'
                  '    {"filename": "old.md", "step": "feedback",\n'
                  '     "what_it_is": "call transcript", "date": "2026-05-14"}\n'
                  ']}\n')
        path.write_text(before, encoding="utf-8")
        self.local_dir().joinpath("new.md").write_text("x", encoding="utf-8")
        res = self.run_cli("manifest_skeleton.py", "demo")
        self.assertEqual(res.returncode, 0, res.stderr)
        # The stub exists to be printed; a write-back would put exactly this on disk.
        self.assertIn("new.md", res.stdout)
        self.assertEqual(path.read_text(encoding="utf-8"), before)

    def test_no_folder_yields_an_empty_manifest_not_an_error(self):
        result = self.run_cli("manifest_skeleton.py", "demo")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"files": []})
        # A run nobody has dropped a file into is the ordinary case and says nothing.
        self.assertEqual(result.stderr, "")

    def test_a_missing_run_exits_two(self):
        # A typo'd slug. validate_run.py, merge_evidence.py and render_ost.py all exit 2
        # naming the missing path; reporting an empty manifest instead would report success
        # for a run that does not exist.
        res = self.run_cli("manifest_skeleton.py", "ghost")
        self.assertEqual(res.returncode, 2, res.stdout)
        self.assertIn("ghost", res.stderr)
        self.assertNotIn("Traceback", res.stderr)

    def test_a_local_path_that_is_not_a_directory_exits_two(self):
        # `cp interviews-q2.pdf $RUN/inbox/local` before local/ exists makes `local` the
        # copy. Reporting "nothing dropped" here is how the one file the PM dropped never
        # enters the run.
        (self.run / "inbox").mkdir(parents=True)
        (self.run / "inbox" / "local").write_text("x", encoding="utf-8")
        res = self.run_cli("manifest_skeleton.py", "demo")
        self.assertEqual(res.returncode, 2, res.stdout)
        self.assertIn("local", res.stderr)
        self.assertNotIn("Traceback", res.stderr)

    def test_a_dangling_symlink_at_local_exits_two(self):
        # exists() follows symlinks and answers False here, which would make a broken link
        # indistinguishable from "no folder". A link pointing nowhere is not an absent
        # folder: something is there and it cannot be read.
        (self.run / "inbox").mkdir(parents=True)
        (self.run / "inbox" / "local").symlink_to(self.run / "not-there")
        res = self.run_cli("manifest_skeleton.py", "demo")
        self.assertEqual(res.returncode, 2, res.stdout)
        self.assertIn("local", res.stderr)
        self.assertNotIn("Traceback", res.stderr)

    def test_an_unreadable_local_folder_exits_two_without_a_traceback(self):
        # 2 is unreadable; 1 is an invariant violated. A folder nobody can list is the one
        # thing it is not, and a raw traceback is not a message.
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            self.skipTest("root reads an unreadable directory anyway")
        d = self.local_dir()
        d.joinpath("notes.md").write_text("x", encoding="utf-8")
        d.chmod(0o000)
        try:
            res = self.run_cli("manifest_skeleton.py", "demo")
        finally:
            d.chmod(0o755)
        self.assertEqual(res.returncode, 2, res.stdout)
        self.assertIn("local", res.stderr)
        self.assertNotIn("Traceback", res.stderr)

    def test_a_symlink_at_local_pointing_at_a_file_is_not_called_a_broken_link(self):
        # The noun is chosen from is_symlink() alone, so a link whose target resolves
        # perfectly well still reports "resolving to nothing readable" — sending the PM to
        # hunt for a missing target that is not missing. Exit 2 is right; the word is not.
        (self.run / "inbox").mkdir(parents=True)
        (self.run / "target.txt").write_text("x", encoding="utf-8")
        (self.run / "inbox" / "local").symlink_to(self.run / "target.txt")
        res = self.run_cli("manifest_skeleton.py", "demo")
        self.assertEqual(res.returncode, 2, res.stdout)
        self.assertNotIn("resolving to nothing", res.stderr)
        self.assertIn("not a directory", res.stderr)
        self.assertNotIn("Traceback", res.stderr)

    def test_an_unreadable_run_directory_exits_two_and_does_not_say_missing(self):
        # A run directory that lost its execute bit — restrictive umask, restored backup,
        # synced volume — is not an absent run. lstat() on anything inside it fails with
        # EACCES, and every call that swallows that (exists(), lexists(), is_dir()) reports
        # "absent", so the CLI printed `{"files": []}` over a manifest that declares a file.
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            self.skipTest("root reads an unreadable directory anyway")
        self.write("input-manifest.json", {"files": [{
            "filename": "old-notes.md", "step": "feedback",
            "what_it_is": "call transcript", "date": "2026-05-14"}]})
        self.local_dir().joinpath("interviews-q2.pdf").write_text("p", encoding="utf-8")
        self.run.chmod(0o000)
        try:
            res = self.run_cli("manifest_skeleton.py", "demo")
        finally:
            self.run.chmod(0o755)
        self.assertEqual(res.returncode, 2, res.stdout)
        # "missing" would be a lie: the run is on disk, with a manifest inside it.
        self.assertNotIn("missing discovery artifact", res.stderr)
        # And the manifest is the news. Reporting only that inbox/local would not open still
        # exits 2, but leaves the PM believing the declarations they cannot see were read.
        self.assertIn("input-manifest.json", res.stderr)
        self.assertEqual(res.stdout, "")
        self.assertNotIn("Traceback", res.stderr)

    def test_an_unreadable_inbox_exits_two(self):
        # inbox/ readable-but-not-searchable hides inbox/local the same way, and the drop
        # inside it never reaches the manifest — silently, at exit 0.
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            self.skipTest("root reads an unreadable directory anyway")
        self.local_dir().joinpath("interviews-q2.pdf").write_text("p", encoding="utf-8")
        inbox = self.run / "inbox"
        inbox.chmod(0o000)
        try:
            res = self.run_cli("manifest_skeleton.py", "demo")
        finally:
            inbox.chmod(0o755)
        self.assertEqual(res.returncode, 2, res.stdout)
        self.assertIn("local", res.stderr)
        self.assertEqual(res.stdout, "")
        self.assertNotIn("Traceback", res.stderr)

    def test_a_dangling_symlink_manifest_exits_two(self):
        # exists() follows the link and answers False, so a broken manifest link read as "no
        # manifest yet" and printed a fresh skeleton — every prior declaration replaced by
        # FILL_ME, ready for the PM to pipe back over the real document.
        (self.run / "input-manifest.json").symlink_to(self.run / "gone.json")
        self.local_dir().joinpath("interviews-q2.pdf").write_text("p", encoding="utf-8")
        res = self.run_cli("manifest_skeleton.py", "demo")
        self.assertEqual(res.returncode, 2, res.stdout)
        self.assertIn("input-manifest.json", res.stderr)
        self.assertNotIn("FILL_ME", res.stdout)
        self.assertNotIn("Traceback", res.stderr)

    def test_an_unparseable_manifest_exits_two(self):
        (self.run / "input-manifest.json").write_text("{not json", encoding="utf-8")
        res = self.run_cli("manifest_skeleton.py", "demo")
        self.assertEqual(res.returncode, 2, res.stdout)
        self.assertNotIn("Traceback", res.stderr)

    def test_a_manifest_that_is_not_a_json_object_exits_two(self):
        # Deleting the `{"files": ` wrapper by hand leaves a bare list. Treating that as no
        # document would print fresh stubs for every file, which the PM may then save back
        # over the real manifest.
        (self.run / "input-manifest.json").write_text("[]", encoding="utf-8")
        res = self.run_cli("manifest_skeleton.py", "demo")
        self.assertEqual(res.returncode, 2, res.stdout)
        self.assertIn("not a JSON object", res.stderr)
        self.assertNotIn("Traceback", res.stderr)

    def test_a_scalar_manifest_exits_two(self):
        (self.run / "input-manifest.json").write_text("42", encoding="utf-8")
        res = self.run_cli("manifest_skeleton.py", "demo")
        self.assertEqual(res.returncode, 2, res.stdout)
        self.assertIn("not a JSON object", res.stderr)
        self.assertNotIn("Traceback", res.stderr)

    def test_directories_and_dotfiles_are_not_stubbed(self):
        d = self.local_dir()
        d.joinpath(".DS_Store").write_text("x", encoding="utf-8")
        d.joinpath("sub").mkdir()
        self.assertEqual(json.loads(self.run_cli("manifest_skeleton.py", "demo").stdout),
                         {"files": []})

    def test_skipped_dotfiles_are_counted_and_named_on_stderr(self):
        # A dotted drop is skipped for .DS_Store's sake, but a skip nobody is told about is
        # a file that never enters the run. stdout is the document, so the note goes to
        # stderr and stdout stays parseable.
        d = self.local_dir()
        d.joinpath(".DS_Store").write_text("x", encoding="utf-8")
        d.joinpath(".hidden-notes.md").write_text("x", encoding="utf-8")
        res = self.run_cli("manifest_skeleton.py", "demo")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(json.loads(res.stdout), {"files": []})
        self.assertIn(".DS_Store", res.stderr)
        self.assertIn(".hidden-notes.md", res.stderr)
        # The phrase, not the bare digit: "2" matches the tmpdir in the path as readily as
        # the count, so a message reporting the wrong number of skips would still pass.
        self.assertIn("skipped 2 drop(s)", res.stderr)

    def test_a_dangling_symlink_in_the_folder_is_named_on_stderr(self):
        # is_file() drops it without a word, so the PM sees a manifest that omits a name
        # they can see in the folder.
        d = self.local_dir()
        d.joinpath("interviews-q2.pdf").symlink_to(d / "not-there.pdf")
        d.joinpath("notes.md").write_text("x", encoding="utf-8")
        res = self.run_cli("manifest_skeleton.py", "demo")
        self.assertEqual(res.returncode, 0, res.stderr)
        doc = json.loads(res.stdout)
        self.assertEqual([f["filename"] for f in doc["files"]], ["notes.md"])
        self.assertIn("interviews-q2.pdf", res.stderr)

    def test_stdout_stays_pure_json_while_stderr_carries_the_skips(self):
        d = self.local_dir()
        d.joinpath(".DS_Store").write_text("x", encoding="utf-8")
        d.joinpath("notes.md").write_text("x", encoding="utf-8")
        res = self.run_cli("manifest_skeleton.py", "demo")
        # json.loads ignores surrounding whitespace, so comparing it against itself stripped
        # was the same call twice and could not fail. What has to hold is that stdout is the
        # document and nothing else: no skip note folded in, no prefix, no trailing prose.
        self.assertTrue(res.stdout.startswith("{"), res.stdout)
        self.assertTrue(res.stdout.endswith("}\n"), res.stdout)
        self.assertNotIn(".DS_Store", res.stdout)
        self.assertEqual([f["filename"] for f in json.loads(res.stdout)["files"]],
                         ["notes.md"])
        self.assertIn(".DS_Store", res.stderr)


# Loaded, then asked to print an em-dash. The CLI's own argv is not involved: what is under
# test is the state the entry point leaves stdout in, not any one script's wording.
STDOUT_PROBE = (
    "import importlib.util, sys\n"
    "spec = importlib.util.spec_from_file_location('entry_point', sys.argv[1])\n"
    "spec.loader.exec_module(importlib.util.module_from_spec(spec))\n"
    "print('verdict \\u2014 delivered')\n"
)


class TestOutputUnderAnAsciiStdout(CLIHarness):
    """A gate tool must deliver its verdict whatever stdout can encode.

    sys.stdout defaults to errors="strict", so a single em-dash in a Problem message replaces
    the diagnosis with a UnicodeEncodeError traceback, and for a run whose only finding is a
    warning it replaces exit 0 with exit 1. sys.stderr already defaults to backslashreplace,
    so stdout is the whole exposure.

    Getting here takes an explicit PYTHONIOENCODING=ascii -- PEP 538/540 coerce the C/POSIX
    locale to UTF-8, so no ordinary environment lands in it. Guarded anyway because the
    failure arrives precisely when the tool is being trusted to explain itself, and because
    the exposure is not confined to the em-dashes visible today: render.py emits U+2026 and
    U+26A0, three CLIs dump JSON with ensure_ascii=False, and several Problem messages
    interpolate repr() of whatever a customer wrote.
    """

    def ascii_cli(self, script, *args):
        return subprocess.run(
            [sys.executable, str(REPO / "scripts" / script), *args],
            capture_output=True, text=True, cwd=str(REPO),
            env={**self.env, "PYTHONIOENCODING": "ascii", "PYTHONDONTWRITEBYTECODE": "1"})

    def test_an_error_whose_message_carries_an_em_dash_is_still_reported(self):
        # MISSING_PROVENANCE's message contains one, and it is the only problem this run has,
        # so a crash while printing it leaves the operator with a traceback and nothing else.
        self.write("evidence.json",
                   {"records": [dict(VALID_RECORD, speaker_role=None)], "inference": []})
        self.write("ost.json", tree_with([{"id": "OPP-1", "need": "n", "framing": "pain",
                                           "parent": "OUT-1", "evidence": ["EV-1"],
                                           "confidence": "low"}]))
        res = self.ascii_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 1, res.stderr)
        self.assertIn("MISSING_PROVENANCE", res.stdout)
        self.assertNotIn("Traceback", res.stderr)

    def test_a_clean_run_still_exits_zero(self):
        # The OK line carries an em-dash of its own, which is what makes a clean run the case
        # where the crash corrupts the exit code rather than merely the message: 0 becomes 1.
        self.write("evidence.json", {"records": [VALID_RECORD], "inference": []})
        self.write("ost.json", tree_with([{"id": "OPP-1", "need": "n", "framing": "pain",
                                           "parent": "OUT-1", "evidence": ["EV-1"],
                                           "confidence": "low"}]))
        res = self.ascii_cli("validate_run.py", "demo", "--today", "2026-08-11")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("warning(s)", res.stdout)

    def test_json_output_stays_parseable(self):
        """The escape that rescues human output would quietly wreck machine output.

        Three CLIs dump JSON with ensure_ascii=False, so a customer's accented word reaches
        stdout as a real character. Escaping it for an ASCII stream yields "\\xe9", which is
        not a JSON escape sequence -- the consumer's json.loads raises instead. Trading a loud
        UnicodeEncodeError for silently malformed JSON is not a fix, so the streams are moved
        to UTF-8 rather than left to escape.
        """
        rec = dict(VALID_RECORD, excerpt="the sync just stops, no erreur signalé")
        self.write("evidence.json", {"records": [rec], "inference": []})
        self.write("ost.json", tree_with([]))
        res = self.ascii_cli("audit_sample.py", "demo", "--stage", "gate-2",
                             "--total", "1", "--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(json.loads(res.stdout)["sample"][0]["claim"], rec["excerpt"])

    def test_a_string_that_is_not_valid_utf8_does_not_kill_the_report(self):
        """Why the errors= half of the guard is not redundant once the encoding is UTF-8.

        Text decoded from bytes that are not valid UTF-8 -- a filename, an export -- carries a
        lone surrogate, and UTF-8 cannot encode a lone surrogate under strict either. So
        reconfiguring the encoding alone still leaves a print() that raises, regardless of
        anyone's locale. audit_sample.py --json prints excerpts with ensure_ascii=False, so the
        surrogate reaches stdout raw; with errors="strict" this exits 1 with a traceback.

        A path in DISCOVERY_RUNS_DIR cannot carry it here: APFS refuses to create a directory
        whose name is not valid UTF-8 (EILSEQ), and every CLI that would print such a path
        prints it to stderr or through repr().
        """
        rec = dict(VALID_RECORD, excerpt="sync stops on notes-\udcff.txt")
        self.write("evidence.json", {"records": [rec], "inference": []})
        self.write("ost.json", tree_with([]))
        res = self.ascii_cli("audit_sample.py", "demo", "--stage", "gate-2",
                             "--total", "1", "--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertNotIn("Traceback", res.stderr)
        self.assertEqual(json.loads(res.stdout)["sample"][0]["claim"], rec["excerpt"])

    def test_help_text_containing_an_em_dash_still_prints(self):
        # --help is a reporting path of its own: argparse writes the module docstring to
        # stdout and exits, touching none of this repo's print() calls. Two of those
        # docstrings carry em-dashes; render_ost.py's is one.
        res = self.ascii_cli("render_ost.py", "--help")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("Render ost.md", res.stdout)

    def test_loading_any_entry_point_leaves_stdout_unable_to_die(self):
        """The guard stated once, for every entry point there will ever be.

        merge_evidence.py and manifest_skeleton.py print only ensure_ascii JSON today and so
        cannot be driven into non-ASCII stdout from outside; a tenth script added next month
        could not be either, until it grew its first em-dash. Asserting the property the
        guard establishes -- after this module is loaded, a character the stream originally
        could not encode gets written rather than raised -- covers all of them without
        waiting for the bug.
        """
        entry_points = sorted(p for p in (REPO / "scripts").glob("*.py")
                              if p.name != "__init__.py")
        self.assertGreaterEqual(len(entry_points), 9, "the glob stopped finding the CLIs")
        for path in entry_points:
            with self.subTest(script=path.name):
                res = subprocess.run(
                    [sys.executable, "-c", STDOUT_PROBE, str(path)],
                    capture_output=True, text=True, cwd=str(REPO),
                    env={**self.env, "PYTHONIOENCODING": "ascii",
                         "PYTHONDONTWRITEBYTECODE": "1"})
                self.assertEqual(res.returncode, 0, res.stderr)
                self.assertIn("verdict", res.stdout)


class TestEscapeUnencodableOutput(unittest.TestCase):
    """The guard called directly, for the one case a spawned CLI cannot reach."""

    def test_a_stream_that_cannot_be_reconfigured_is_left_alone(self):
        # A subprocess always has real streams, so only an in-process caller meets this:
        # io.StringIO has no reconfigure(). Without the lookup being conditional, importing
        # an entry point under captured output -- which a future test in this file could
        # easily do -- would raise AttributeError out of the hardening step itself.
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            cli.escape_unencodable_output()


class TestGate3QuestionsCLI(CLIHarness):
    """The Gate 3 helper, driven end to end. Nothing drove it as a CLI before.

    `capability.bearing_on` and `unmapped` had unit coverage; the path from a run on disk to a
    listing did not. That is the path that was broken — the helper read
    `capability-questions.json` and no skill instructed writing it, so on a run built by the book
    it exited 2 and the corrected Gate 3 rule silently did not happen.
    """

    # The shape is `capability_questions` from solution-sketch.schema.json: question plus
    # would_change, whose prose names the OPP- ids the answer would move.
    QUESTIONS = [
        {"question": "Can allocation be scoped per account?",
         "would_change": "SOL-1's feasibility, and OPP-3 with it"},
        {"question": "Is there a per-item variant cap?",
         "would_change": "nothing we have sketched yet"},
    ]

    def setUp(self):
        super().setUp()
        self.write("ost.json", {
            "run": "demo",
            "outcome": {"id": "OUT-1", "statement": "s", "metric": "m"},
            "opportunities": [{"id": "OPP-3", "need": "n", "framing": "pain", "parent": "OUT-1",
                               "evidence": [], "unsupported": True, "confidence": "low"}],
            "solutions": [{"id": "SOL-1", "opportunity": "OPP-3", "summary": "s",
                           "depth": "sketch", "feasibility": "high", "effort": "M",
                           "evidence": [], "unsupported": True},
                          {"id": "SOL-2", "opportunity": "OPP-9", "summary": "s",
                           "depth": "sketch", "feasibility": "low", "effort": "S",
                           "evidence": [], "unsupported": True}],
            "assumptions": []})

    def test_a_run_carrying_the_file_lists_questions_per_candidate(self):
        self.write("capability-questions.json", self.QUESTIONS)
        res = self.run_cli("gate3_questions.py", "demo", "SOL-1", "--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        got = json.loads(res.stdout)
        self.assertEqual([q["question"] for q in got["per_candidate"]["SOL-1"]],
                         ["Can allocation be scoped per account?"])
        self.assertEqual(got["total_questions"], 2)

    def test_a_question_naming_no_opportunity_is_reported_not_dropped(self):
        # The whole point of `unmapped`: a question matching no candidate is invisible to every
        # per-candidate list, so silence here loses it for the rest of the run.
        self.write("capability-questions.json", self.QUESTIONS)
        res = self.run_cli("gate3_questions.py", "demo", "SOL-1", "--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual([q["question"] for q in json.loads(res.stdout)["unmapped"]],
                         ["Is there a per-item variant cap?"])

    def test_a_candidate_whose_opportunity_has_no_questions_says_none_rather_than_failing(self):
        self.write("capability-questions.json", self.QUESTIONS)
        res = self.run_cli("gate3_questions.py", "demo", "SOL-2", "--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(json.loads(res.stdout)["per_candidate"]["SOL-2"], [])

    def test_a_missing_file_is_unreadable_rather_than_silently_empty(self):
        # Guards the fix from the other side. If this ever exits 0 with an empty list, Gate 3
        # would report "no open questions" — the one thing it is most expensive to believe.
        res = self.run_cli("gate3_questions.py", "demo", "SOL-1", "--json")
        self.assertEqual(res.returncode, 2, res.stdout)
        self.assertIn("capability-questions.json", res.stderr)
    def test_a_question_missing_a_required_key_is_exit_two_not_a_traceback(self):
        # The human-output path prints both keys by subscript. A missing one used to raise
        # KeyError and exit 1 with a stack trace — the code reserved for an invariant this run
        # violated, on input this run could not read.
        (self.run / "capability-questions.json").write_text(
            json.dumps([{"question": "Can allocation be scoped per account?"}]),
            encoding="utf-8")
        res = self.run_cli("gate3_questions.py", "demo", "SOL-1")
        self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
        self.assertNotIn("Traceback", res.stderr)
        self.assertIn("would_change", res.stdout + res.stderr)

    def test_the_json_path_is_guarded_too(self):
        # It never subscripted, so it never crashed — it printed a listing built from a document
        # that does not match its schema, which is the quieter half of the same defect.
        (self.run / "capability-questions.json").write_text(
            json.dumps([{"question": "q"}]), encoding="utf-8")
        res = self.run_cli("gate3_questions.py", "demo", "SOL-1", "--json")
        self.assertEqual(res.returncode, 2, res.stdout + res.stderr)

    def test_a_solution_with_no_id_does_not_crash_the_listing(self):
        # `bearing_on` indexed the tree with `s["id"]`, and nothing calls check_tree before this
        # CLI runs — so an id-less solution raised KeyError rather than the ValueError the CLI
        # knows how to turn into an exit code. Same defect class, same module.
        (self.run / "capability-questions.json").write_text(
            json.dumps(self.QUESTIONS), encoding="utf-8")
        tree = json.loads((self.run / "ost.json").read_text(encoding="utf-8"))
        tree["solutions"].append({"opportunity": "OPP-3", "summary": "no id"})
        self.write("ost.json", tree)
        res = self.run_cli("gate3_questions.py", "demo", "SOL-1")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertNotIn("Traceback", res.stderr)


class TestAuditSampleEmptySummaryDraw(CLIHarness):
    """The summary frame is the recommendation's own evidence. Drawing nothing is a failure.

    An empty draw with exit 0 reads as a clean audit that checked nothing — which is what
    happened on 2026-09-02 when a malformed shortlist matched no solution id.

    Named for what it covers rather than for the CLI: `TestAuditSampleCLI` above is a
    different class, and a second one by that name would replace it silently.
    """

    def _run_with(self, shortlist, solution_evidence):
        self.write("evidence.json", {"records": [VALID_RECORD], "inference": []})
        self.write("ost.json", {
            "run": "demo",
            "outcome": {"id": "OUT-1", "statement": "s", "metric": "m",
                        "baseline": "unknown", "target": None},
            "opportunities": [{"id": "OPP-1", "need": "n", "framing": "pain",
                               "parent": "OUT-1", "evidence": [], "confidence": "low",
                               "disposition": "shortlisted"}],
            "solutions": [{"id": "SOL-1", "opportunity": "OPP-1", "summary": "s",
                           "depth": "design", "feasibility": "high", "effort": "M",
                           "evidence": solution_evidence}],
            "assumptions": [],
        })
        self.write("state.json", {"shortlist": shortlist})
        return self.run_cli("audit_sample.py", "demo", "--stage", "summary")

    def test_a_frame_that_draws_nothing_exits_one(self):
        res = self._run_with(["SOL-1"], [])
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)

    def test_the_empty_draw_names_its_code(self):
        res = self._run_with(["SOL-1"], [])
        self.assertIn("SUMMARY_SAMPLE_EMPTY", res.stdout + res.stderr)

    def test_a_frame_with_evidence_exits_zero(self):
        res = self._run_with(["SOL-1"], ["EV-1"])
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_a_dict_shortlist_exits_two_rather_than_drawing_nothing(self):
        res = self._run_with({"solutions": ["SOL-1"]}, ["EV-1"])
        self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
        self.assertIn("shortlist", res.stderr)

    def test_the_gate_2_frame_still_reports_an_empty_draw_as_a_clean_exit(self):
        # The guard is summary-only on purpose. At gate-2 an empty draw is a statement about
        # the ledger, not about a recommendation, and the existing "nothing was drawn" line
        # already says which empty it is. Asserted here so a later widening of the guard
        # cannot pass silently.
        self.write("evidence.json", {"records": [], "inference": []})
        self.write("ost.json", tree_with([]))
        res = self.run_cli("audit_sample.py", "demo", "--stage", "gate-2")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("nothing was drawn", res.stdout)


class TestRenderSummarySourcesFailed(CLIHarness):
    """The rule the discovery-run skill closes on: every sources_failed entry reaches the summary."""

    def _seed(self, state):
        self.write("evidence.json", {"records": [VALID_RECORD], "inference": []})
        self.write("ost.json", tree_with([{"id": "OPP-1", "need": "n", "framing": "pain",
                                           "parent": "OUT-1", "evidence": ["EV-1"],
                                           "confidence": "low"}]))
        self.write("state.json", state)
        self.write("audit-summary.json", {"stage": "summary"})

    def test_failures_recorded_in_state_reach_the_summary(self):
        self._seed({"sources_failed": [{"source": "gong", "reason": "no connector"}]})
        res = self.run_cli("render_summary.py", "demo")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("- gong", (self.run / "summary.md").read_text(encoding="utf-8"))

    def test_a_rendered_summary_passes_its_own_check(self):
        self._seed({"sources_failed": [{"source": "gong", "reason": "no connector"}]})
        self.run_cli("render_summary.py", "demo")
        res = self.run_cli("render_summary.py", "demo", "--check")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_an_unreadable_state_file_does_not_claim_none_reported(self):
        self._seed({"sources_failed": [{"source": "gong", "reason": "r"}]})
        (self.run / "state.json").write_text("{ not json", encoding="utf-8")
        res = self.run_cli("render_summary.py", "demo")
        self.assertEqual(res.returncode, 0, res.stderr)
        body = (self.run / "summary.md").read_text(encoding="utf-8")
        self.assertIn("not recorded", body)
        self.assertNotIn("none reported", body)

    def test_a_re_render_does_not_revert_a_correct_region(self):
        # refresh, not render_frame, is the path taken from the second render onward. This is
        # the case that would have silently reintroduced the defect.
        self._seed({"sources_failed": [{"source": "gong", "reason": "no connector"}]})
        self.run_cli("render_summary.py", "demo")
        self.run_cli("render_summary.py", "demo")
        body = (self.run / "summary.md").read_text(encoding="utf-8")
        self.assertIn("- gong", body)
        self.assertNotIn("not recorded", body)


class TestCitationsInValidateCLI(CLIHarness):
    """The synthesis prose is the one place a run's citations were never checked.

    feedback.md and market-research.md are hand-typed throughout. ost.md, summary.md and
    critique.md are generated and already drift-checked against the data they came from.
    """

    def write_md(self, name, text):
        (self.run / name).write_text(text, encoding="utf-8")

    def seed(self, records=None):
        self.write("evidence.json",
                   {"records": records if records is not None else [VALID_RECORD],
                    "inference": []})
        self.write("ost.json", tree_with([{"id": "OPP-1", "need": "n", "framing": "pain",
                                           "parent": "OUT-1", "evidence": ["EV-1"],
                                           "confidence": "low"}]))

    def validate(self):
        return self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")

    def test_a_dangling_prose_citation_fails_the_run(self):
        self.seed()
        self.write_md("feedback.md", "The partner said so (EV-404).")
        res = self.validate()
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn("DANGLING_PROSE_CITATION", res.stdout)
        self.assertIn("EV-404", res.stdout)

    def test_market_research_is_checked_too(self):
        self.seed()
        self.write_md("market-research.md", "The census reports (EV-404).")
        res = self.validate()
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn("market-research.md", res.stdout)

    def test_a_resolving_citation_passes(self):
        self.seed()
        self.write_md("feedback.md", "The partner said so (EV-1).")
        res = self.validate()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_citing_an_amended_record_warns_without_failing(self):
        # The full shape, because that is what amend_record.py writes and what the
        # INCOMPLETE_AMENDMENT invariant requires. Seeded with `amended` alone this fixture
        # was itself a half-done amendment, and the run it built exited 1 for that reason
        # rather than for the citation the test is about.
        amended = dict(VALID_RECORD, amended="2026-09-03",
                       amendment_reason="paraphrase drift found at the summary audit",
                       excerpt_before_amendment="it broke")
        self.seed([amended])
        self.write_md("market-research.md", "As recorded (EV-1).")
        res = self.validate()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("CITES_AMENDED_RECORD", res.stdout)

    def test_a_run_with_no_synthesis_documents_is_silent(self):
        # Not every run has done synthesis yet. A warning on every fresh run is a warning
        # nobody reads by Gate 2.
        self.seed()
        res = self.validate()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        # Lowercased: matching only the uppercase problem codes would guard the failure path
        # and leave a prose success line ("Citations checked") free to appear here.
        self.assertNotIn("citation", res.stdout.lower())

    def test_no_success_line_is_ever_printed(self):
        # The governing design rule, stated exactly. This pass may not tell a reader their
        # citations were checked, because the failure that actually happens - a citation
        # pointing at the wrong but valid record - is not something it can see. Asserting the
        # absence of two particular phrases would let "Citations verified" through. Two
        # assertions, because neither is sufficient alone. Byte-equality is a statement about
        # CONDITIONALITY - it catches a success line gated on a document being found, and
        # misses one printed unconditionally in the summary block, which is the shape such a
        # line would most naturally take. The substring check catches that one, and is the
        # reason a bare "citations checked" cannot creep back.
        #
        # EVIDENCE REACH is excluded from the byte comparison and from nothing else. It is a
        # measurement of where records are cited, so adding a document that cites one genuinely
        # moves that record from node_only to both, and the line changing is the line working.
        # Narrowed rather than dropped: every other byte must still match, and the substring
        # check still runs over the whole output including this line — which is why the line is
        # named for the evidence it counts and not for the citations it does not verify.
        def comparable(out):
            return [ln for ln in out.splitlines() if not ln.startswith("EVIDENCE REACH")]

        self.seed()
        without = self.validate().stdout
        self.write_md("feedback.md", "The partner said so (EV-1).")
        with_clean_document = self.validate().stdout
        self.assertEqual(comparable(without), comparable(with_clean_document))
        self.assertNotIn("citation", with_clean_document.lower())
        self.assertNotEqual([], comparable(with_clean_document),
                            "the exclusion must not be the whole output")

    def test_solutions_md_is_checked_too(self):
        # The document this pass was silent on for longest, and the one carrying the most
        # argument: 93 unchecked citations in run A, 125 in run B. It was excused
        # as generated on the reasoning that fits ost.md, and it is hand-typed throughout.
        self.seed()
        self.write_md("solutions.md", "SOL-1 rests on (EV-404).")
        res = self.validate()
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn("DANGLING_PROSE_CITATION", res.stdout)
        self.assertIn("solutions.md", res.stdout)

    def test_a_run_before_solutioning_says_nothing_about_solutions_md(self):
        # Solutioning is Gate 3. Every gate before it runs this CLI against a run directory with
        # no solutions.md in it, and a warning on each of those is a warning nobody reads by the
        # time it means something.
        self.seed()
        self.write_md("feedback.md", "The partner said so (EV-1).")
        res = self.validate()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertNotIn("solutions.md", res.stdout)

    def test_the_generated_documents_are_not_scanned(self):
        # critique.md is rendered from the tree and has its own --check. Scanning it here would
        # check the renderer's output against the ledger the renderer built it from. Paired with
        # a hand-typed document citing the same missing id in the same run, so the silence is
        # shown to be about which file it is and not about the run being quiet throughout.
        self.seed()
        self.write_md("critique.md", "Generated prose citing (EV-404).")
        self.write_md("solutions.md", "Hand-typed prose citing (EV-404).")
        res = self.validate()
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertEqual(1, res.stdout.count("EV-404"))
        self.assertNotIn("critique.md", res.stdout)

    def test_the_error_can_be_grandfathered(self):
        self.seed()
        self.write_md("feedback.md", "The partner said so (EV-404).")
        self.write("state.json", {"grandfathered_rules": ["DANGLING_PROSE_CITATION"]})
        res = self.validate()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("GRANDFATHERED DANGLING_PROSE_CITATION", res.stdout)

    def test_an_unreadable_document_warns_rather_than_passing_silently(self):
        self.seed()
        path = self.run / "feedback.md"
        path.write_text("The partner said so (EV-404).", encoding="utf-8")
        path.chmod(0o000)
        try:
            res = self.validate()
        finally:
            path.chmod(0o644)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("CITATION_SOURCE_UNREADABLE", res.stdout)
        self.assertIn("feedback.md", res.stdout)

    def test_the_unreadable_warning_says_the_citations_were_not_checked(self):
        self.seed()
        path = self.run / "market-research.md"
        path.write_text("(EV-404)", encoding="utf-8")
        path.chmod(0o000)
        try:
            out = self.validate().stdout
        finally:
            path.chmod(0o644)
        self.assertIn("not checked", out)

    def test_a_directory_at_the_document_path_warns_rather_than_crashing(self):
        self.seed()
        (self.run / "feedback.md").mkdir()
        res = self.validate()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("CITATION_SOURCE_UNREADABLE", res.stdout)

    def test_one_unreadable_document_does_not_stop_the_other_being_checked(self):
        self.seed()
        path = self.run / "feedback.md"
        path.write_text("(EV-1)", encoding="utf-8")
        path.chmod(0o000)
        (self.run / "market-research.md").write_text("(EV-404)", encoding="utf-8")
        try:
            res = self.validate()
        finally:
            path.chmod(0o644)
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn("DANGLING_PROSE_CITATION", res.stdout)
        self.assertIn("CITATION_SOURCE_UNREADABLE", res.stdout)

    def test_a_dangling_symlink_is_reported_as_present_but_unreadable(self):
        # The case paths.look exists for. exists() follows symlinks and would answer "not
        # there", which is the one answer that is silent - a document nobody can read would
        # then be indistinguishable from a run that has not reached synthesis yet.
        self.seed()
        (self.run / "feedback.md").symlink_to(self.run / "nothing-here.md")
        res = self.validate()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("CITATION_SOURCE_UNREADABLE", res.stdout)
        self.assertIn("is there but", res.stdout)

    def test_a_document_that_is_not_utf8_warns_rather_than_crashing_the_run(self):
        # UnicodeDecodeError is a ValueError, not an OSError. Caught by the wrong clause it
        # escapes as a traceback with empty stdout and exit 1, and every other check in the
        # run - tree, manifest, render drift - is never reached. One badly encoded hand-typed
        # file must not take out the gate.
        self.seed()
        (self.run / "feedback.md").write_bytes(
            b"The partner said so (EV-1). Latin-1 byte: \xe9 here.\n")
        res = self.validate()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("CITATION_SOURCE_UNREADABLE", res.stdout)
        self.assertNotIn("Traceback", res.stderr)

    def test_the_non_utf8_warning_does_not_say_none(self):
        # A UnicodeDecodeError has strerror = None. Printing it would produce
        # "will not read (None)", which names nothing.
        self.seed()
        (self.run / "market-research.md").write_bytes(b"(EV-1) \xe9\n")
        out = self.validate().stdout
        self.assertIn("market-research.md", out)
        self.assertNotIn("(None)", out)

    def test_a_dangling_citation_in_the_tree_prose_fails_the_run(self):
        self.write("evidence.json", {"records": [VALID_RECORD], "inference": []})
        self.write("ost.json", tree_with([{"id": "OPP-1", "need": "n", "framing": "pain",
                                           "parent": "OUT-1", "evidence": ["EV-1"],
                                           "confidence": "low",
                                           "note": "the census says so (EV-404)"}]))
        res = self.validate()
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn("DANGLING_PROSE_CITATION", res.stdout)
        self.assertIn("ost.json OPP-1.note", res.stdout)

    def test_a_rationale_citing_an_amended_record_warns(self):
        # The gap this pass closes. ost.md is drift-checked against ost.json, which verifies the
        # rendering and nothing about the citations inside the text being rendered.
        amended = dict(VALID_RECORD, amended="2026-08-10",
                       amendment_reason="paraphrase drift at the summary audit",
                       excerpt_before_amendment="it broke")
        self.write("evidence.json", {"records": [amended], "inference": []})
        tree = tree_with([{"id": "OPP-1", "need": "n", "framing": "pain", "parent": "OUT-1",
                           "evidence": ["EV-1"], "confidence": "low"}])
        tree["solutions"] = [{"id": "SOL-1", "opportunity": "OPP-1", "summary": "s",
                              "depth": "sketch", "feasibility": "high", "effort": "M",
                              "evidence": ["EV-1"],
                              "rationale": "root cause given as (EV-1), so feasibility is high"}]
        self.write("ost.json", tree)
        res = self.validate()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("CITES_AMENDED_RECORD", res.stdout)
        self.assertIn("ost.json SOL-1.rationale", res.stdout)

    def test_the_evidence_arrays_are_not_reported_twice(self):
        # check_tree has always read them. A dangling id reported under two codes reads as two
        # defects, and a reader who sees one problem counted twice stops trusting the count.
        self.write("evidence.json", {"records": [VALID_RECORD], "inference": []})
        self.write("ost.json", tree_with([{"id": "OPP-1", "need": "n", "framing": "pain",
                                           "parent": "OUT-1", "evidence": ["EV-1", "EV-404"],
                                           "confidence": "low"}]))
        res = self.validate()
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertNotIn("DANGLING_PROSE_CITATION", res.stdout)

class TestSummaryArgumentCitationsCLI(CLIHarness):
    """summary.md is half generated, and only the other half is a hand-typed claim.

    The sentinel regions are rendered from the ledger, so checking their citations would check
    the renderer's output against the source it was built from. The argument between them is
    typed by an agent and carried 21 unchecked citations in run A and 108 in run B
    — excused, along with the rendered half, by one comment that said "generated".
    """

    def seed(self, records=None):
        self.write("evidence.json",
                   {"records": records if records is not None else [VALID_RECORD],
                    "inference": []})
        self.write("ost.json", tree_with([{"id": "OPP-1", "need": "n", "framing": "pain",
                                           "parent": "OUT-1", "evidence": ["EV-1"],
                                           "confidence": "low"}]))

    def write_summary(self, argument="", generated_cites="", close=True):
        """A summary with the frame's generated regions and the agent's argument below them.

        Not the real frame's *contents*: validate_run does not drift-check summary.md —
        render_summary.py --check does — so the text inside each region is whatever this test
        needs. The region *names* are `summary.REGIONS` rather than a chosen one, because a
        document carrying some of them and not others is a document written against an older
        frame, which `_summary_argument` now refuses to read as an argument. A fixture missing
        seven of the eight would be testing the everyday path through the refusal.
        """
        regions = []
        for name in summary.REGIONS:
            regions += [f"<!-- generated:{name} -->",
                        f"The tree rests on {generated_cites}."
                        if generated_cites and name == "tree" else "",
                        f"<!-- /generated:{name} -->" if close or name != "tree" else ""]
        (self.run / "summary.md").write_text(
            "\n".join(["# Discovery Summary — demo", "", *regions, "",
                       "## 4. Justification for the selection", "", argument, ""]),
            encoding="utf-8")

    def validate(self, *args):
        return self.run_cli("validate_run.py", "demo", "--today", "2026-08-11", *args)

    def test_a_dangling_citation_in_the_argument_fails_the_run(self):
        self.seed()
        self.write_summary(argument="The case rests on EV-999.")
        res = self.validate()
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn("DANGLING_PROSE_CITATION", res.stdout)
        self.assertIn("EV-999", res.stdout)

    def test_the_summary_argument_is_checked_and_its_generated_regions_are_not(self):
        # EV-999 exists nowhere. In the argument it must be reported; inside a generated
        # region it must not, because the renderer wrote that text from the ledger itself.
        self.seed()
        self.write_summary(argument="The case rests on EV-999.", generated_cites="EV-999")
        out = self.validate().stdout
        self.assertEqual(out.count("EV-999"), 1)
        self.assertIn("summary.md (argument)", out)

    def test_a_citation_only_inside_a_generated_region_is_silent(self):
        # The half of the pair that would pass if the whole file were scanned. Without it the
        # test above would still go green on an implementation that read summary.md entire and
        # happened to de-duplicate the id.
        self.seed()
        self.write_summary(generated_cites="EV-999")
        res = self.validate()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertNotIn("EV-999", res.stdout)

    def test_the_label_says_which_half_of_the_file_is_at_fault(self):
        # "summary.md cites EV-999" would send a reader through the generated regions too, which
        # are the half that cannot be at fault.
        self.seed()
        self.write_summary(argument="The case rests on EV-999.")
        line = next(l for l in self.validate().stdout.splitlines()
                    if "DANGLING_PROSE_CITATION" in l)
        self.assertIn("summary.md (argument)", line)

    def test_a_resolving_citation_in_the_argument_passes(self):
        self.seed()
        self.write_summary(argument="The case rests on EV-1.")
        res = self.validate()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_the_argument_citing_an_amended_record_warns_without_failing(self):
        amended = dict(VALID_RECORD, amended="2026-09-03",
                       amendment_reason="paraphrase drift found at the summary audit",
                       excerpt_before_amendment="it broke")
        self.seed([amended])
        self.write_summary(argument="The case rests on EV-1.")
        res = self.validate()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("CITES_AMENDED_RECORD", res.stdout)
        self.assertIn("summary.md (argument)", res.stdout)

    def test_a_run_with_no_summary_is_silent(self):
        # The case that fires on every early run if it is wrong. Most runs reach Gate 2 long
        # before a summary exists, and paths.look answers (None, None) for a file that is
        # genuinely absent — which must stay distinct from one nobody can read.
        self.seed()
        res = self.validate()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertNotIn("summary.md", res.stdout)

    def test_an_unclosed_sentinel_warns_rather_than_guessing_the_boundary(self):
        # An opened region that never closes makes the boundary between the two halves
        # unknowable. render_summary.py refuses to write on the same ValueError; here it must
        # say the citations went unchecked rather than scan a boundary it cannot locate.
        self.seed()
        self.write_summary(argument="The case rests on EV-999.", generated_cites="EV-1",
                           close=False)
        res = self.validate()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("CITATION_SOURCE_UNREADABLE", res.stdout)
        self.assertIn("summary.md", res.stdout)
        self.assertNotIn("Traceback", res.stderr)

    def test_the_unclosed_sentinel_warning_names_what_it_found(self):
        # A ValueError has strerror = None, so "will not read (None)" is the shape to avoid.
        self.seed()
        self.write_summary(generated_cites="EV-1", close=False)
        out = self.validate().stdout
        self.assertNotIn("(None)", out)
        self.assertIn("never closed", out)

    def test_an_unreadable_summary_warns_rather_than_passing_silently(self):
        self.seed()
        path = self.run / "summary.md"
        path.write_text("The case rests on EV-999.", encoding="utf-8")
        path.chmod(0o000)
        try:
            res = self.validate()
        finally:
            path.chmod(0o644)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("CITATION_SOURCE_UNREADABLE", res.stdout)
        self.assertIn("not checked", res.stdout)

    def test_a_summary_with_no_generated_regions_at_all_is_read_whole(self):
        # summary.refresh's recovery path can leave a region missing, and a draft written before
        # the renderer ran has none. Nothing is rendered, so nothing is excused.
        self.seed()
        (self.run / "summary.md").write_text("The case rests on EV-999.\n", encoding="utf-8")
        res = self.validate()
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn("EV-999", res.stdout)

    def test_the_json_output_carries_the_argument_error(self):
        self.seed()
        self.write_summary(argument="The case rests on EV-999.")
        payload = json.loads(self.validate("--json").stdout)["errors"]
        self.assertEqual(["DANGLING_PROSE_CITATION"], [p["code"] for p in payload])
        self.assertIn("summary.md (argument)", payload[0]["message"])

    def test_the_error_can_be_grandfathered_like_any_other(self):
        self.seed()
        self.write_summary(argument="The case rests on EV-999.")
        self.write("state.json", {"grandfathered_rules": ["DANGLING_PROSE_CITATION"]})
        res = self.validate()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("GRANDFATHERED DANGLING_PROSE_CITATION", res.stdout)

    def test_a_clean_argument_adds_nothing_to_the_output(self):
        # The module docstring's rule, applied to the document this task added: a line saying the
        # summary's citations were checked would tell a reader the thing that actually goes wrong
        # — a citation pointing at the wrong but valid record — had been examined. Byte equality
        # rather than the absence of a phrase, which only ever catches the phrasings guessed at.
        #
        # EVIDENCE REACH is excluded and nothing else is: the argument cites EV-1, which genuinely
        # moves that record from node_only to both, and the line changing is the line working.
        def comparable(out):
            return [ln for ln in out.splitlines() if not ln.startswith("EVIDENCE REACH")]

        self.seed()
        without = self.validate().stdout
        self.write_summary(argument="The case rests on EV-1.")
        with_clean_argument = self.validate().stdout
        self.assertEqual(comparable(without), comparable(with_clean_argument))
        self.assertNotEqual([], comparable(with_clean_argument),
                            "the exclusion must not be the whole output")

    def write_pre_frame_summary(self, argument=""):
        """A summary written against an older frame: some regions marked, three not.

        The shape both real runs' summaries are in. `render_summary.py --check` reports it and
        `refresh` refuses it; this pass used to read it as an argument.
        """
        kept = [name for name in summary.REGIONS
                if name not in ("alternatives", "risks", "tasks")]
        lines = ["# Discovery Summary — demo", ""]
        for name in kept:
            lines += [f"<!-- generated:{name} -->", "rendered", f"<!-- /generated:{name} -->"]
        lines += ["", "## 5. Top three alternative solutions", "",
                  "_Write one paragraph per solution below this block, not inside it: "
                  "everything between the sentinels is regenerated from `ost.json`, and only "
                  "what you write outside counts towards the word budget._", "", argument, ""]
        (self.run / "summary.md").write_text("\n".join(lines), encoding="utf-8")

    def test_a_summary_older_than_the_frame_is_refused_rather_than_read(self):
        # It used to report exit 0 on this document and attribute the frame's own question
        # sheet to the author. Same code and same warning as a summary that will not open: the
        # fact is the same one, that this pass could not tell which half of the file it had.
        self.seed()
        self.write_pre_frame_summary(argument="The case rests on EV-999.")
        res = self.validate()
        self.assertIn("CITATION_SOURCE_UNREADABLE", res.stdout)
        self.assertIn("older frame", res.stdout)
        for name in ("alternatives", "risks", "tasks"):
            self.assertIn(name, res.stdout)
        self.assertIn("not checked", res.stdout)

    def test_the_refusal_does_not_report_the_frames_own_words_as_the_argument(self):
        # The measured consequence: 6 uncited paragraphs of 6 counted, every one written by
        # render_frame. A refusal that still counted them would have fixed nothing.
        self.seed()
        self.write_pre_frame_summary()
        line = next(l for l in self.validate().stdout.splitlines()
                    if l.startswith("UNCITED PARAGRAPHS"))
        self.assertNotIn("summary.md (argument)", line)

    def test_the_everyday_document_is_still_read_and_checked(self):
        # The other branch. A refusal that also caught the current shape would take the whole
        # citation pass over summary.md out with it, silently, at exit 0.
        self.seed()
        self.write_summary(argument="The case rests on EV-999.")
        res = self.validate()
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn("DANGLING_PROSE_CITATION", res.stdout)
        self.assertNotIn("CITATION_SOURCE_UNREADABLE", res.stdout)


class TestAmendRecordCLI(CLIHarness):
    """The producer for `amended`. Exit 0 written, 1 refused, 2 unreadable.

    Before this existed the field was set by hand, which is how ten records in one run came to
    carry it and no new run ever could — a warning that cannot fire.
    """

    def seed(self, records=None):
        self.write("evidence.json",
                   {"records": records if records is not None else [VALID_RECORD],
                    "inference": []})

    def new_excerpt(self, text):
        path = self.run / "new-excerpt.txt"
        path.write_text(text, encoding="utf-8")
        return str(path)

    def amend(self, *args):
        return self.run_cli("amend_record.py", "demo", *args)

    def ledger(self):
        return json.loads((self.run / "evidence.json").read_text(encoding="utf-8"))

    def test_it_rewrites_the_excerpt(self):
        self.seed()
        res = self.amend("EV-1", "--excerpt-file", self.new_excerpt("it broke, but slowly"),
                         "--reason", "paraphrase drift found at the summary audit",
                         "--date", "2026-09-04")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(self.ledger()["records"][0]["excerpt"], "it broke, but slowly")

    def test_it_preserves_the_previous_excerpt(self):
        self.seed()
        self.amend("EV-1", "--excerpt-file", self.new_excerpt("it broke, but slowly"),
                   "--reason", "paraphrase drift", "--date", "2026-09-04")
        self.assertEqual(self.ledger()["records"][0]["excerpt_before_amendment"], "it broke")

    def test_it_keeps_the_excerpt_as_collected(self):
        # merge.py matches re-read fragments against this; the fragment never changes.
        self.seed()
        self.amend("EV-1", "--excerpt-file", self.new_excerpt("it broke, but slowly"),
                   "--reason", "paraphrase drift", "--date", "2026-09-04")
        self.assertEqual(self.ledger()["records"][0]["excerpt_as_collected"], "it broke")

    def test_a_second_amendment_does_not_overwrite_the_excerpt_as_collected(self):
        # excerpt_before_amendment moves on to the first amendment's wording; the fragment
        # still holds the original, so the field merge.py keys on must not move with it.
        self.seed()
        self.amend("EV-1", "--excerpt-file", self.new_excerpt("it broke, but slowly"),
                   "--reason", "paraphrase drift", "--date", "2026-09-04")
        self.amend("EV-1", "--excerpt-file", self.new_excerpt("it broke, slowly, twice"),
                   "--reason", "second drift", "--date", "2026-09-05")
        rec = self.ledger()["records"][0]
        self.assertEqual(rec["excerpt_before_amendment"], "it broke, but slowly")
        self.assertEqual(rec["excerpt_as_collected"], "it broke")

    def test_a_record_amended_before_this_field_existed_backfills_it(self):
        # One prior amendment, no excerpt_as_collected: the previous text is the collected one.
        self.seed([dict(VALID_RECORD, excerpt="it broke, but slowly", amended="2026-09-03",
                        amendment_reason="drift", excerpt_before_amendment="it broke")])
        self.amend("EV-1", "--excerpt-file", self.new_excerpt("it broke, slowly, twice"),
                   "--reason", "second drift", "--date", "2026-09-05")
        self.assertEqual(self.ledger()["records"][0]["excerpt_as_collected"], "it broke")

    def test_it_stamps_the_date_and_the_reason(self):
        self.seed()
        self.amend("EV-1", "--excerpt-file", self.new_excerpt("it broke, but slowly"),
                   "--reason", "paraphrase drift", "--date", "2026-09-04")
        rec = self.ledger()["records"][0]
        self.assertEqual(rec["amended"], "2026-09-04")
        self.assertEqual(rec["amendment_reason"], "paraphrase drift")

    def test_the_result_passes_the_amendment_invariant(self):
        # The producer must write a shape the validator accepts. If these two ever disagree,
        # the tool that exists to keep the ledger valid is the thing invalidating it.
        self.seed()
        self.write("ost.json", tree_with([{"id": "OPP-1", "need": "n", "framing": "pain",
                                           "parent": "OUT-1", "evidence": ["EV-1"],
                                           "confidence": "low"}]))
        self.amend("EV-1", "--excerpt-file", self.new_excerpt("it broke, but slowly"),
                   "--reason", "paraphrase drift", "--date", "2026-09-04")
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-09-04")
        self.assertNotIn("INCOMPLETE_AMENDMENT", res.stdout)
        self.assertNotIn("MALFORMED_AMENDED_DATE", res.stdout)

    def test_an_unknown_id_is_refused(self):
        self.seed()
        res = self.amend("EV-99", "--excerpt-file", self.new_excerpt("something else"),
                         "--reason", "drift", "--date", "2026-09-04")
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn("EV-99", res.stdout + res.stderr)

    def test_an_unchanged_excerpt_is_refused(self):
        # Stamping `amended` without changing anything marks a record as rewritten when it was
        # not, and every downstream reader is told to re-read a sentence that never moved.
        self.seed()
        res = self.amend("EV-1", "--excerpt-file", self.new_excerpt("it broke"),
                         "--reason", "drift", "--date", "2026-09-04")
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)

    def test_a_blank_reason_is_refused(self):
        self.seed()
        res = self.amend("EV-1", "--excerpt-file", self.new_excerpt("it broke, but slowly"),
                         "--reason", "   ", "--date", "2026-09-04")
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)

    def test_an_excerpt_naming_an_individual_is_refused(self):
        # The one place free text enters the ledger after the merge has run its PII check.
        # PII_VALUE is never grandfatherable, so it must not be reachable by this path either.
        self.seed()
        res = self.amend("EV-1", "--excerpt-file",
                         self.new_excerpt("as sam.patel@example.com put it, it broke"),
                         "--reason", "drift", "--date", "2026-09-04")
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn("PII", res.stdout + res.stderr)

    def test_a_missing_run_is_exit_two(self):
        res = self.run_cli("amend_record.py", "nosuchrun", "EV-1",
                           "--excerpt-file", self.new_excerpt("x"), "--reason", "drift")
        self.assertEqual(res.returncode, 2, res.stdout + res.stderr)

    def test_a_missing_excerpt_file_is_exit_two(self):
        self.seed()
        res = self.amend("EV-1", "--excerpt-file", str(self.run / "nothing-here.txt"),
                         "--reason", "drift")
        self.assertEqual(res.returncode, 2, res.stdout + res.stderr)

    def test_a_refusal_leaves_the_ledger_untouched(self):
        self.seed()
        before = (self.run / "evidence.json").read_text(encoding="utf-8")
        self.amend("EV-99", "--excerpt-file", self.new_excerpt("x"), "--reason", "drift")
        self.assertEqual((self.run / "evidence.json").read_text(encoding="utf-8"), before)

    def test_amending_twice_keeps_only_the_immediately_previous_text(self):
        # Deliberate: the runs directory is a git repository and every amendment is committed,
        # so the full history lives in `git log -p evidence.json`. This field is a convenience
        # for a reader holding the file without the history, not the system of record.
        self.seed()
        self.amend("EV-1", "--excerpt-file", self.new_excerpt("second"),
                   "--reason", "first amendment", "--date", "2026-09-04")
        self.amend("EV-1", "--excerpt-file", self.new_excerpt("third"),
                   "--reason", "second amendment", "--date", "2026-09-05")
        rec = self.ledger()["records"][0]
        self.assertEqual(rec["excerpt"], "third")
        self.assertEqual(rec["excerpt_before_amendment"], "second")
        self.assertEqual(rec["amended"], "2026-09-05")

    def test_other_records_are_left_alone(self):
        other = dict(VALID_RECORD, id="EV-2", excerpt="unrelated")
        self.seed([VALID_RECORD, other])
        self.amend("EV-1", "--excerpt-file", self.new_excerpt("it broke, but slowly"),
                   "--reason", "drift", "--date", "2026-09-04")
        self.assertEqual(self.ledger()["records"][1]["excerpt"], "unrelated")

    def test_amending_makes_the_citing_prose_name_itself(self):
        # The whole point of the feature, end to end. CITES_AMENDED_RECORD was merged
        # dormant: it read a field nothing wrote. This is the test that would have failed
        # the day it shipped.
        self.seed()
        self.write("ost.json", tree_with([{"id": "OPP-1", "need": "n", "framing": "pain",
                                           "parent": "OUT-1", "evidence": ["EV-1"],
                                           "confidence": "low"}]))
        (self.run / "market-research.md").write_text(
            "The partner reported that it broke (EV-1).", encoding="utf-8")

        before = self.run_cli("validate_run.py", "demo", "--today", "2026-09-04")
        self.assertNotIn("CITES_AMENDED_RECORD", before.stdout)

        self.amend("EV-1", "--excerpt-file", self.new_excerpt("it broke, but slowly"),
                   "--reason", "paraphrase drift", "--date", "2026-09-04")

        after = self.run_cli("validate_run.py", "demo", "--today", "2026-09-04")
        self.assertIn("CITES_AMENDED_RECORD", after.stdout)
        self.assertIn("market-research.md", after.stdout)
        self.assertIn("EV-1", after.stdout)
        self.assertEqual(after.returncode, 0, after.stdout + after.stderr)

    def test_the_warning_names_the_field_that_actually_changed(self):
        # It said "whose excerpt was amended" on every stamped record. Run A's EV-6
        # amended `kind` with its excerpt re-verified unchanged, and the warning sent a reader
        # to re-read a quotation against a change that had not happened to it.
        self.seed([dict(VALID_RECORD, kind="summary", amended="2026-09-03",
                        amendment_reason="artifact is an escape hatch from attribution",
                        kind_before_amendment="artifact")])
        self.write("ost.json", tree_with([{"id": "OPP-1", "need": "n", "framing": "pain",
                                           "parent": "OUT-1", "evidence": ["EV-1"],
                                           "confidence": "low"}]))
        (self.run / "feedback.md").write_text("As filed (EV-1).", encoding="utf-8")
        res = self.run_cli("validate_run.py", "demo", "--today", "2026-09-04")
        self.assertIn("whose kind was amended", res.stdout)
        self.assertNotIn("whose excerpt was amended", res.stdout)


class TestRecordRereadCLI(CLIHarness):
    """The producer for the re-read memory. Exit 0 recorded, 1 refused, 2 unreadable.

    A suppression map with no tool behind it is a hand-edited mute button, and this repo spent
    a day on what happens when a field has no producer.
    """

    AMENDED = dict(VALID_RECORD, amended="2026-09-02",
                   amendment_reason="paraphrase drift at the summary audit",
                   excerpt_before_amendment="it broke")

    def seed(self, records=None, tree=None):
        self.write("evidence.json",
                   {"records": records if records is not None else [self.AMENDED],
                    "inference": []})
        self.write("ost.json", tree if tree is not None else tree_with(
            [{"id": "OPP-1", "need": "n", "framing": "pain", "parent": "OUT-1",
              "evidence": ["EV-1"], "confidence": "low"}]))

    def md(self, name, text):
        (self.run / name).write_text(text, encoding="utf-8")

    def record(self, *args):
        return self.run_cli("record_reread.py", "demo", *args)

    def state(self):
        return json.loads((self.run / "state.json").read_text(encoding="utf-8"))

    def validate(self):
        return self.run_cli("validate_run.py", "demo", "--today", "2026-09-04")

    def test_it_records_the_amendment_it_was_read_against(self):
        self.seed()
        self.md("feedback.md", "as recorded (EV-1)")
        res = self.record("feedback.md", "--date", "2026-09-04")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual({"amended": "2026-09-02", "reread": "2026-09-04"},
                         self.state()["citation_rereads"]["feedback.md"]["EV-1"])

    def test_recording_silences_the_warning_it_was_recorded_for(self):
        # End to end, through both CLIs. This is the feature.
        self.seed()
        self.md("feedback.md", "as recorded (EV-1)")
        before = self.validate()
        self.assertIn("CITES_AMENDED_RECORD", before.stdout)
        self.record("feedback.md", "--date", "2026-09-04")
        after = self.validate()
        self.assertNotIn("CITES_AMENDED_RECORD", after.stdout)
        self.assertIn("CITATION_REREAD_SUPPRESSED", after.stdout)
        self.assertEqual(after.returncode, 0, after.stdout + after.stderr)

    def test_a_later_amendment_brings_the_warning_back(self):
        # The reason the stamp stores a value. Recorded, then the record moves again.
        self.seed()
        self.md("feedback.md", "as recorded (EV-1)")
        self.record("feedback.md", "--date", "2026-09-04")
        self.write("evidence.json", {"records": [dict(self.AMENDED, amended="2026-09-05")],
                                     "inference": []})
        res = self.validate()
        self.assertIn("CITES_AMENDED_RECORD", res.stdout)

    def test_it_reaches_the_tree_prose_too(self):
        tree = tree_with([{"id": "OPP-1", "need": "n", "framing": "pain", "parent": "OUT-1",
                           "evidence": ["EV-1"], "confidence": "low",
                           "note": "the churn is documented (EV-1)"}])
        self.seed(tree=tree)
        res = self.record("ost.json OPP-1.note", "--date", "2026-09-04")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("EV-1", self.state()["citation_rereads"]["ost.json OPP-1.note"])

    def test_it_accepts_the_summary_argument(self):
        # Refused as "not a passage in this run" until both CLIs read prose through
        # prose.documents: run C carried six warnings under this label that nothing
        # could clear.
        self.seed()
        TestSummaryArgumentCitationsCLI.write_summary(self, argument="The case rests on EV-1.")
        res = self.record("summary.md (argument)", "--date", "2026-09-04")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual({"amended": "2026-09-02", "reread": "2026-09-04"},
                         self.state()["citation_rereads"]["summary.md (argument)"]["EV-1"])

    def test_recording_the_summary_argument_silences_its_warning(self):
        self.seed()
        TestSummaryArgumentCitationsCLI.write_summary(self, argument="The case rests on EV-1.")
        before = self.validate()
        self.assertIn("CITES_AMENDED_RECORD", before.stdout)
        self.assertIn("summary.md (argument)", before.stdout)
        self.record("summary.md (argument)", "--date", "2026-09-04")
        after = self.validate()
        self.assertNotIn("CITES_AMENDED_RECORD", after.stdout)
        self.assertIn("CITATION_REREAD_SUPPRESSED", after.stdout)
        self.assertEqual(after.returncode, 0, after.stdout + after.stderr)

    def test_a_label_that_cites_nothing_amended_is_refused(self):
        # Recording a re-read of nothing writes a suppression that can only ever mislead.
        self.seed(records=[VALID_RECORD])
        self.md("feedback.md", "as recorded (EV-1)")
        res = self.record("feedback.md")
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)

    def test_an_unknown_label_is_refused_and_lists_what_exists(self):
        self.seed()
        self.md("feedback.md", "as recorded (EV-1)")
        res = self.record("no-such-document.md")
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn("feedback.md", res.stdout + res.stderr)

    def test_an_id_not_cited_in_that_label_is_refused(self):
        # Per label on purpose: reading a passage is not reading every passage citing the same
        # record, and this is the one argument that could quietly widen the suppression.
        self.seed()
        self.md("feedback.md", "as recorded (EV-1)")
        res = self.record("feedback.md", "--ids", "EV-2")
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)

    def test_a_missing_run_is_exit_two(self):
        res = self.run_cli("record_reread.py", "nosuchrun", "feedback.md")
        self.assertEqual(res.returncode, 2, res.stdout + res.stderr)

    def test_it_preserves_the_rest_of_state(self):
        self.seed()
        self.md("feedback.md", "as recorded (EV-1)")
        self.write("state.json", {"slug": "demo", "phase": "done"})
        self.record("feedback.md", "--date", "2026-09-04")
        self.assertEqual("done", self.state()["phase"])

    def test_a_refusal_writes_no_state(self):
        self.seed()
        self.md("feedback.md", "as recorded (EV-1)")
        self.record("no-such-document.md")
        self.assertFalse((self.run / "state.json").exists())


class TestAttributionDisclosureCLI(CLIHarness):
    """The unattributed surface, stated at every gate rather than judged record by record."""

    def seed(self, records):
        self.write("evidence.json", {"records": records, "inference": []})
        self.write("ost.json", tree_with([{"id": "OPP-1", "need": "n", "framing": "pain",
                                           "parent": "OUT-1", "evidence": ["EV-1"],
                                           "confidence": "low"}]))

    def rec(self, **fields):
        return dict(VALID_RECORD, **fields)

    def validate(self, *args):
        return self.run_cli("validate_run.py", "demo", "--today", "2026-08-11", *args)

    def test_it_states_the_count(self):
        self.seed([self.rec(), self.rec(id="EV-2", kind="artifact", speaker_role=None)])
        res = self.validate()
        self.assertIn("ATTRIBUTION SURFACE", res.stdout)
        self.assertIn("1 of 2", res.stdout)

    def test_zero_is_stated_and_not_omitted(self):
        # An absent line and a zero count look identical, and only one of them is a disclosure.
        # Same rule summary._unverifiable_line follows for the same reason.
        self.seed([self.rec()])
        res = self.validate()
        self.assertIn("ATTRIBUTION SURFACE", res.stdout)
        self.assertIn("0 of 1", res.stdout)

    def test_it_is_not_a_warning_and_does_not_inflate_the_count(self):
        # A disclosure that always fires as a warning is a warning readers learn to skip, which
        # is the failure this project keeps finding in its own instruments.
        self.seed([self.rec(id="EV-2", kind="artifact", speaker_role=None), self.rec()])
        res = self.validate()
        self.assertNotIn("WARNING ATTRIBUTION", res.stdout)
        # The summary line must count the WARNING lines and nothing else. Asserting a literal
        # count would pass on a run whose warnings happened to add up, so this compares them.
        stated = int(res.stdout.rsplit("OK — ", 1)[1].split(" ")[0])
        self.assertEqual(sum(1 for line in res.stdout.splitlines()
                             if line.startswith("WARNING ")), stated)

    def test_it_does_not_change_the_exit_code(self):
        # Weak until the line is located: "returncode == 0" and "no WARNING ATTRIBUTION" both
        # hold trivially with the whole feature reverted, since this fixture's records raise no
        # error or warning of their own either way. Finding the ATTRIBUTION SURFACE line first
        # means the test fails outright — not passes vacuously — if the disclosure vanishes.
        self.seed([self.rec(id="EV-2", kind="artifact", speaker_role=None), self.rec()])
        res = self.validate()
        line = next(l for l in res.stdout.splitlines() if l.startswith("ATTRIBUTION SURFACE"))
        self.assertFalse(line.startswith("ERROR") or line.startswith("WARNING"))
        self.assertEqual(0, res.returncode)

    def test_it_names_the_records_that_were_attributed_anyway(self):
        # The gap between exempt and unattributed is the finding: the hatch is a choice.
        self.seed([self.rec(id="EV-2", kind="artifact", speaker_role=None),
                   self.rec(id="EV-3", kind="metric", speaker_role="Shopify docs")])
        res = self.validate()
        self.assertIn("1 further", res.stdout)

    def test_it_says_nothing_about_others_when_there_are_none(self):
        self.seed([self.rec(id="EV-2", kind="artifact", speaker_role=None)])
        self.assertNotIn("further", self.validate().stdout)

    def test_the_json_output_carries_it_too(self):
        # A disclosure present in one output mode and absent in the other is a check that goes
        # quiet depending on how it was called.
        self.seed([self.rec(id="EV-2", kind="artifact", speaker_role=None), self.rec()])
        payload = json.loads(self.validate("--json").stdout)
        self.assertEqual({"unattributed": 1, "exempt": 1, "records": 2},
                         payload["attribution_surface"])


class TestEvidenceReachCLI(CLIHarness):
    """Where the ledger's records are cited, disclosed at every gate without a verdict."""

    def seed(self, tree, *ids, prose=None):
        self.write("evidence.json",
                   {"records": [dict(VALID_RECORD, id=i) for i in ids], "inference": []})
        self.write("ost.json", tree)
        if prose:
            (self.run / "feedback.md").write_text(prose, encoding="utf-8")

    def opp(self, *evidence):
        return tree_with([{"id": "OPP-1", "need": "n", "framing": "pain", "parent": "OUT-1",
                           "evidence": list(evidence), "confidence": "low"}])

    def validate(self, *args):
        return self.run_cli("validate_run.py", "demo", "--today", "2026-08-11", *args)

    def test_it_states_the_three_gaps(self):
        self.seed(self.opp("EV-1"), "EV-1", "EV-2", "EV-3", prose="per (EV-2)")
        out = self.validate().stdout
        self.assertIn("EVIDENCE REACH", out)
        self.assertIn("1 appear in prose no node rests on", out)
        self.assertIn("1 support a node and are explained in no prose", out)
        self.assertIn("1 are cited by neither", out)

    def test_a_fully_covered_run_still_states_it(self):
        # Zero stated, like every other disclosure here: an absent line and a zero look the same
        # and only one of them tells a reader somebody counted.
        self.seed(self.opp("EV-1"), "EV-1", prose="per (EV-1)")
        self.assertIn("EVIDENCE REACH", self.validate().stdout)

    def test_it_is_not_a_warning_and_does_not_change_the_exit_code(self):
        # Both assertions held trivially with the whole feature reverted, since this fixture's
        # records raise no error or warning of their own either way. Locating the EVIDENCE REACH
        # line first means an absent disclosure fails the test outright.
        self.seed(self.opp("EV-1"), "EV-1", "EV-2")
        res = self.validate()
        line = next(l for l in res.stdout.splitlines() if l.startswith("EVIDENCE REACH"))
        self.assertFalse(line.startswith("ERROR") or line.startswith("WARNING"))
        self.assertEqual(0, res.returncode)

    def test_it_offers_no_verdict(self):
        # None of the three gaps is a defect, and the line must not read as though one is —
        # 99 of run A's 443 records are cited by neither, and that is what looking costs.
        self.seed(self.opp("EV-1"), "EV-1", "EV-2")
        line = next(l for l in self.validate().stdout.splitlines()
                    if l.startswith("EVIDENCE REACH"))
        for alarm in ("error", "must", "fix", "should", "missing", "fail"):
            self.assertNotIn(alarm, line.lower())

    def test_the_json_output_carries_the_ids(self):
        # Counts are what a human can read; the ids are what somebody acts on. A report whose
        # detail exists nowhere leaves a reader a number they cannot follow up.
        self.seed(self.opp("EV-1"), "EV-1", "EV-2", "EV-3", prose="per (EV-2)")
        reach = json.loads(self.validate("--json").stdout)["evidence_reach"]
        self.assertEqual(["EV-2"], reach["prose_only"])
        self.assertEqual(["EV-1"], reach["node_only"])
        self.assertEqual(["EV-3"], reach["neither"])

    def test_a_rationale_counts_as_prose(self):
        tree = self.opp("EV-1")
        tree["solutions"] = [{"id": "SOL-1", "opportunity": "OPP-1", "summary": "s",
                              "depth": "sketch", "feasibility": "high", "effort": "M",
                              "evidence": ["EV-1"], "rationale": "verified (EV-1)"}]
        self.seed(tree, "EV-1")
        reach = json.loads(self.validate("--json").stdout)["evidence_reach"]
        self.assertEqual([], reach["node_only"])


class TestTheDisclosuresAgreeAboutOneLedger(CLIHarness):
    """Three consecutive lines open with a count of the same ledger. They must be one count.

    `ATTRIBUTION SURFACE`, `EVIDENCE REACH` and `VOICE CONCENTRATION` print in that order, and
    two of them counted the record list while the third counted a set of ids — so a ledger
    holding a duplicated id was read out at the gate as 11 records, then 10, then 11 again.

    Only reachable on a run `DUPLICATE_EVIDENCE_ID` already fails, which is why nothing clean
    ever showed it, and not a reason to leave it: `voice_mix`'s own docstring promises that two
    disclosures contradicting each other about one number is worse than either being wrong alone.
    """

    def validate(self, *args):
        return self.run_cli("validate_run.py", "demo", "--today", "2026-08-11", *args)

    def seed(self, records):
        self.write("evidence.json", {"records": records, "inference": []})
        self.write("ost.json", tree_with([{"id": "OPP-1", "need": "n", "framing": "pain",
                                           "parent": "OUT-1", "evidence": ["EV-1"],
                                           "confidence": "low"}]))

    def counts(self, out):
        """The number each of the three lines opens with, in the order they are printed."""
        found = []
        for prefix in ("ATTRIBUTION SURFACE", "EVIDENCE REACH", "VOICE CONCENTRATION"):
            line = next(l for l in out.splitlines() if l.startswith(prefix))
            found.append(int(re.search(r"of (\d+) record\(s\)", line).group(1)))
        return found

    def test_a_duplicated_id_does_not_split_the_three_lines(self):
        records = [dict(VALID_RECORD, id="EV-1"), dict(VALID_RECORD, id="EV-1"),
                   dict(VALID_RECORD, id="EV-2")]
        self.seed(records)
        out = self.validate().stdout
        self.assertIn("DUPLICATE_EVIDENCE_ID", out)
        self.assertEqual([3, 3, 3], self.counts(out))

    def test_a_record_with_no_id_is_counted_by_all_three_as_well(self):
        # The second way the id set differs from the list, and the quieter one: a record with no
        # id is dropped from the set entirely while every attribution rule still counts it.
        records = [dict(VALID_RECORD, id="EV-1"), {k: v for k, v in VALID_RECORD.items()
                                                   if k != "id"}]
        self.seed(records)
        self.assertEqual([2, 2, 2], self.counts(self.validate().stdout))

    def test_the_ordinary_ledger_still_reads_the_same(self):
        # The everyday path, so the agreement above is not bought by all three going wrong
        # together on a run with nothing unusual in it.
        self.seed([dict(VALID_RECORD, id="EV-1"), dict(VALID_RECORD, id="EV-2")])
        out = self.validate().stdout
        self.assertNotIn("DUPLICATE_EVIDENCE_ID", out)
        self.assertEqual([2, 2, 2], self.counts(out))

    def test_the_buckets_still_add_up_to_the_ids_they_partition(self):
        # `records` is the ledger's size and `distinct` is what the four buckets partition. On a
        # duplicated-id ledger they differ, and the arithmetic a reader checks is against
        # `distinct` — otherwise the fix above would have turned one wrong number into a
        # disclosure that no longer adds up.
        self.seed([dict(VALID_RECORD, id="EV-1"), dict(VALID_RECORD, id="EV-1")])
        reach = json.loads(self.validate("--json").stdout)["evidence_reach"]
        self.assertEqual(2, reach["records"])
        self.assertEqual(1, reach["distinct"])
        self.assertEqual(reach["distinct"],
                         len(reach["prose_only"]) + len(reach["node_only"])
                         + len(reach["neither"]) + reach["both"])


class TestVoiceConcentrationCLI(CLIHarness):
    """Whose voice the evidence carries, disclosed at every gate without a verdict."""

    def seed(self, records, evidence=("EV-1",)):
        self.write("evidence.json", {"records": records, "inference": []})
        self.write("ost.json", tree_with([{"id": "OPP-1", "need": "n", "framing": "pain",
                                           "parent": "OUT-1", "evidence": list(evidence),
                                           "confidence": "low"}]))

    def rec(self, **fields):
        return dict(VALID_RECORD, **fields)

    def validate(self, *args):
        return self.run_cli("validate_run.py", "demo", "--today", "2026-08-11", *args)

    def test_voice_concentration_names_the_most_concentrated_node(self):
        # Two records under one node, both `internal`: the only fixture that actually reaches the
        # `most_concentrated` branch — a single-record node never clears voice_mix's two-record
        # floor, so it would exercise the "names only one record each" fallback instead and pass
        # even with the branch deleted.
        self.seed([self.rec(voice="internal"), self.rec(id="EV-2", voice="internal")],
                   evidence=("EV-1", "EV-2"))
        out = self.validate().stdout
        self.assertIn("VOICE CONCENTRATION:", out)
        self.assertIn("Most concentrated node: OPP-1, 2 of 2 record(s) internal.", out)
        self.assertIn("Not a defect", out)

    def test_zero_is_stated_and_not_omitted(self):
        # Same rule as the other two disclosures: an absent line and a zero look identical.
        self.seed([self.rec(voice="customer")])
        self.assertIn("VOICE CONCENTRATION:", self.validate().stdout)

    def test_it_is_not_a_warning_and_does_not_change_the_exit_code(self):
        # Both assertions held trivially with the whole feature reverted, since this fixture's
        # records raise no error or warning of their own either way. Locating the VOICE
        # CONCENTRATION line first means an absent disclosure fails the test outright.
        self.seed([self.rec(voice="internal"), self.rec(id="EV-2", voice="internal")],
                   evidence=("EV-1", "EV-2"))
        res = self.validate()
        line = next(l for l in res.stdout.splitlines() if l.startswith("VOICE CONCENTRATION"))
        self.assertFalse(line.startswith("ERROR") or line.startswith("WARNING"))
        self.assertEqual(0, res.returncode)

    def test_the_json_output_carries_the_shape(self):
        # Only ever verified by reading the diff before this test existed. Shape, not presence:
        # every key voice_mix returns, through a real CLI invocation.
        self.seed([self.rec(voice="internal"), self.rec(id="EV-2", voice="internal")],
                   evidence=("EV-1", "EV-2"))
        payload = json.loads(self.validate("--json").stdout)["voice_mix"]
        self.assertEqual(2, payload["records"])
        self.assertEqual({"internal": 2}, payload["overall"])
        self.assertEqual({"OPP-1": {"internal": 2}}, payload["by_node"])
        self.assertEqual(["OPP-1", "internal", 2, 2], payload["most_concentrated"])

    def test_the_single_record_floor_branch_is_stated(self):
        # Two nodes, one record each: neither clears voice_mix's two-record floor, so neither
        # can be named. This wording must stay distinct from "No node cites a record" below —
        # both of these nodes do cite one, just not enough to compare concentration. Only the
        # `most_concentrated` branch's text was asserted before this test existed.
        self.write("evidence.json", {"records": [self.rec(voice="internal"),
                                                  self.rec(id="EV-2", voice="customer")],
                                     "inference": []})
        self.write("ost.json", tree_with([
            {"id": "OPP-1", "need": "n", "framing": "pain", "parent": "OUT-1",
             "evidence": ["EV-1"], "confidence": "low"},
            {"id": "OPP-2", "need": "n", "framing": "pain", "parent": "OUT-1",
             "evidence": ["EV-2"], "confidence": "low"},
        ]))
        out = self.validate().stdout
        self.assertIn("Every node citing evidence names only one record each; concentration "
                      "needs at least two to compare.", out)

    def test_the_no_citation_branch_is_stated(self):
        # No node cites anything at all — by_node is empty, distinct from the single-record
        # case above, and the wording must say so rather than reusing that branch's text.
        self.write("evidence.json", {"records": [self.rec(voice="internal")], "inference": []})
        self.write("ost.json", tree_with([
            {"id": "OPP-1", "need": "n", "framing": "pain", "parent": "OUT-1",
             "evidence": [], "unsupported": True, "confidence": "low"},
        ]))
        out = self.validate().stdout
        self.assertIn("No node cites a record.", out)


class TestGate2OutcomeCLI(CLIHarness):
    """The outcome put back in front of the PM once the research has come back.

    It states facts and asks a question. It cannot fail a run — exit 0 unless the files will not
    read — so every test here pins what it SAYS, and one pins that a run it has nothing good to
    report about still exits 0.
    """

    def seed(self, state=None, **tree_over):
        self.write("evidence.json", {"records": [VALID_RECORD], "inference": []})
        t = tree_with([{"id": "OPP-1", "need": "n", "framing": "pain", "parent": "OUT-1",
                        "evidence": ["EV-1"], "confidence": "low"}])
        t["outcome"].update(tree_over)
        self.write("ost.json", t)
        if state is not None:
            self.write("state.json", state)

    def gate2(self, *args):
        return self.run_cli("gate2_outcome.py", "demo", *args)

    def test_it_shows_the_outcome_and_ends_in_the_question(self):
        self.seed()
        res = self.gate2()
        self.assertEqual(0, res.returncode, res.stderr)
        self.assertIn("OUTCOME REVIEW — demo", res.stdout)
        self.assertIn("Statement", res.stdout)
        self.assertIn("Keep this outcome, amend it, or reframe it?", res.stdout)

    def test_it_states_how_much_of_the_research_the_tree_uses(self):
        self.write("evidence.json", {"records": [VALID_RECORD, dict(VALID_RECORD, id="EV-2")],
                                     "inference": []})
        self.write("ost.json", tree_with([{"id": "OPP-1", "need": "n", "framing": "pain",
                                           "parent": "OUT-1", "evidence": ["EV-1"],
                                           "confidence": "low"}]))
        out = self.gate2().stdout
        self.assertIn("2 records collected", out)
        self.assertIn("1 support the outcome, an opportunity or a solution", out)

    def test_a_quick_run_reports_no_further_round(self):
        self.seed(state={"mode": "quick", "iterations_used": 0, "iterations_max": 0})
        res = self.gate2()
        self.assertEqual(0, res.returncode, res.stderr)
        self.assertIn("0 of 0, none still available", res.stdout)

    def test_an_unset_baseline_says_so_rather_than_printing_nothing(self):
        # An absent line and "not set" look identical to a reader only if the line is missing.
        self.seed()
        self.assertIn("not set", self.gate2().stdout)

    def test_a_long_baseline_is_wrapped_rather_than_truncated(self):
        # Run B's baseline is a 40-word paragraph explaining why no baseline is derivable,
        # with citations. A [:60] would have cut it at "unknown —", losing the whole reason.
        long = ("unknown — not derivable from round 1. Any ticket-derived baseline is biased in "
                "both directions, because routing discards breadth and resolution codes discard "
                "reliability (EV-58, EV-65)")
        self.seed(baseline=long)
        out = self.gate2().stdout
        self.assertIn("EV-58, EV-65", out)

    def test_only_the_first_five_failed_sources_are_named(self):
        # Run A recorded 55. Printing all of them buried the four numbers above them.
        self.seed(state={"iterations_used": 1, "iterations_max": 2,
                         "sources_failed": [{"source": f"src-{n}", "reason": "403"}
                                            for n in range(9)]})
        out = self.gate2().stdout
        self.assertIn("9 source(s) failed — first 5:", out)
        self.assertIn("src-4", out)
        self.assertNotIn("src-5", out)

    def test_it_reports_the_round_and_whether_another_is_available(self):
        self.seed(state={"iterations_used": 2, "iterations_max": 2})
        out = self.gate2().stdout
        self.assertIn("after research round 2 of 2", out)
        self.assertIn("none still available", out)

    def test_a_missing_state_file_does_not_stop_the_review(self):
        # Absent is normal at Gate 2, and unreadable is validate_run's report to make. Withholding
        # the review over a malformed sidecar would refuse it for the wrong fault.
        self.seed()
        (self.run / "state.json").write_text("{not json", encoding="utf-8")
        res = self.gate2()
        self.assertEqual(0, res.returncode, res.stderr)
        self.assertIn("OUTCOME REVIEW", res.stdout)

    def test_an_unreadable_tree_exits_two(self):
        self.write("evidence.json", {"records": [], "inference": []})
        (self.run / "ost.json").write_text("{not json", encoding="utf-8")
        self.assertEqual(2, self.gate2().returncode)

    def test_the_json_output_carries_the_shape(self):
        self.seed(state={"iterations_used": 1, "iterations_max": 2})
        payload = json.loads(self.gate2("--json").stdout)
        self.assertEqual("OUT-1", payload["id"])
        self.assertEqual(1, payload["records"])
        self.assertEqual(1, payload["supporting"])
        self.assertEqual(1, payload["opportunities"]["total"])
        self.assertEqual(1, payload["round"])


class TestOutcomeConfirmationCLI(CLIHarness):
    """The enforced half: not the PM's answer, but that somebody was asked.

    Every assertion locates the OUTCOME_NOT_CONFIRMED line or its absence against a fixture that
    differs only in the confirmation, so none of them can pass with the rule reverted.
    """

    CONFIRMED = {"statement": "s", "metric": "m", "round": 1,
                 "decision": "kept", "date": "2026-09-23"}

    def seed(self, state, with_solution=True):
        self.write("evidence.json", {"records": [VALID_RECORD], "inference": []})
        t = tree_with([{"id": "OPP-1", "need": "n", "framing": "pain", "parent": "OUT-1",
                        "evidence": ["EV-1"], "confidence": "low"}])
        if with_solution:
            t["solutions"] = [{"id": "SOL-1", "opportunity": "OPP-1", "summary": "s",
                               "depth": "sketch", "feasibility": "high", "effort": "M",
                               "evidence": ["EV-1"], "rationale": "because"}]
        self.write("ost.json", t)
        self.write("state.json", state)

    def validate(self):
        return self.run_cli("validate_run.py", "demo", "--today", "2026-08-11")

    def test_solutioning_without_a_confirmation_is_an_error(self):
        self.seed({"iterations_used": 1})
        res = self.validate()
        self.assertEqual(1, res.returncode)
        self.assertIn("OUTCOME_NOT_CONFIRMED", res.stdout)

    def test_a_matching_confirmation_clears_it(self):
        self.seed({"iterations_used": 1, "outcome_confirmed": self.CONFIRMED})
        res = self.validate()
        self.assertNotIn("OUTCOME_NOT_CONFIRMED", res.stdout)
        self.assertEqual(0, res.returncode, res.stdout)

    def test_a_tree_without_solutions_is_not_asked(self):
        # Before Gate 2 the ledger is empty and the question is unanswerable.
        self.seed({"iterations_used": 0}, with_solution=False)
        res = self.validate()
        self.assertNotIn("OUTCOME_NOT_CONFIRMED", res.stdout)
        self.assertEqual(0, res.returncode, res.stdout)

    def test_it_is_an_error_and_not_a_warning(self):
        # A disclosure the PM may accept would warn. This is a gate that was skipped, and the
        # flow's first rule is that none is passed without an explicit answer.
        self.seed({"iterations_used": 1})
        line = next(l for l in self.validate().stdout.splitlines()
                    if "OUTCOME_NOT_CONFIRMED" in l)
        self.assertTrue(line.startswith("ERROR"))

    def test_it_can_be_grandfathered_like_any_other_rule(self):
        # The escape hatch a run predating this rule should have to use deliberately.
        self.seed({"iterations_used": 1, "grandfathered_rules": ["OUTCOME_NOT_CONFIRMED"]})
        res = self.validate()
        self.assertIn("GRANDFATHERED OUTCOME_NOT_CONFIRMED", res.stdout)
        self.assertEqual(0, res.returncode, res.stdout)

    def test_an_unreadable_state_file_does_not_report_it_twice(self):
        # STATE_UNREADABLE is the report for a malformed state.json. Adding a second code from
        # the same file reads to a PM as two faults.
        self.seed({"iterations_used": 1})
        (self.run / "state.json").write_text("{not json", encoding="utf-8")
        out = self.validate().stdout
        self.assertIn("STATE_UNREADABLE", out)
        self.assertNotIn("OUTCOME_NOT_CONFIRMED", out)


class TestSourceConcentrationCLI(CLIHarness):
    """How independently each node was sourced, disclosed at every gate without a verdict.

    Every assertion here locates the SOURCE CONCENTRATION line or reads its own JSON key first.
    Four sibling classes shipped with tests that passed with the feature reverted, because they
    asserted on the whole of stdout and the fixture raised nothing either way.
    """

    def seed(self, records, nodes=None):
        self.write("evidence.json", {"records": records, "inference": []})
        self.write("ost.json", tree_with(nodes or [
            {"id": "OPP-1", "need": "n", "framing": "pain", "parent": "OUT-1",
             "evidence": [r["id"] for r in records], "confidence": "low"}]))

    def rec(self, **fields):
        return dict(VALID_RECORD, **fields)

    def validate(self, *args):
        return self.run_cli("validate_run.py", "demo", "--today", "2026-08-11", *args)

    def line(self, *args):
        out = self.validate(*args).stdout
        return next(l for l in out.splitlines() if l.startswith("SOURCE CONCENTRATION"))

    def test_a_node_resting_on_one_document_is_named_with_its_arithmetic(self):
        # Run B's SOL-28 in miniature: two records, one system, one document. Every number
        # on the line is asserted, because the line exists to be read rather than counted.
        self.seed([self.rec(), self.rec(id="EV-2")])
        line = self.line()
        self.assertIn("1 of 1 evidenced node(s)", line)
        self.assertIn("OPP-1 2 record(s): 1 system(s), 2 from jira; "
                      "1 document(s), 2 from jira PROJ-1", line)
        self.assertIn("Not a defect", line)

    def test_the_document_count_separates_one_channel_from_one_document(self):
        # The distinction the line would lose without `document(s)`: both nodes rest on two
        # records in one system, and only one of them rests on a single document twice.
        # Both documents carry one record, so which is named is a tie-break and not a judgement.
        # It resolves the way `voice_mix`'s does — last by label — because the two lines print
        # next to each other and both name a "top" thing; two adjacent disclosures breaking ties
        # in opposite directions is the kind of quiet inconsistency this project keeps finding.
        self.seed([self.rec(source="productboard", source_ref="A"),
                   self.rec(id="EV-2", source="productboard", source_ref="B")])
        self.assertIn("OPP-1 2 record(s): 1 system(s), 2 from productboard; "
                      "2 document(s), 1 from productboard B", self.line())

    def test_a_node_dominated_by_one_system_shows_which_system_on_the_line(self):
        # SOL-6's shape: three systems, no repeated document, six of eight records from Jira.
        # Without the system share on the line this node would appear with nothing on it
        # explaining why it was named — three tests can name a node, and the line has to say
        # which one did.
        records = ([self.rec(id=f"EV-{n}", source_ref=c)
                    for n, c in enumerate("ABCDEF", start=1)]
                   + [self.rec(id="EV-7", source="confluence", source_ref="G"),
                      self.rec(id="EV-8", source="web", source_ref="H")])
        self.seed(records)
        line = self.line()
        # Eight documents carrying one record each, so the named document is the label tie-break
        # and says nothing; the 6-from-jira beside it is what named the node.
        self.assertIn("OPP-1 8 record(s): 3 system(s), 6 from jira; "
                      "8 document(s), 1 from web H", line)

    def test_a_node_spread_across_systems_leaves_the_count_at_zero(self):
        # Zero is stated rather than omitted, the same rule as the five disclosures above: an
        # absent line and a zero look identical to a reader and only one of them is information.
        self.seed([self.rec(), self.rec(id="EV-2", source="confluence", source_ref="A"),
                   self.rec(id="EV-3", source="web", source_ref="B")])
        line = self.line()
        self.assertIn("0 of 1 evidenced node(s)", line)
        self.assertNotIn("OPP-1", line)

    def test_only_the_first_five_are_named_and_the_line_says_so(self):
        # Six one-record nodes, each resting on its own system-of-one. The cap is real branching
        # and "first 5 of 6" has to say which, rather than trailing off.
        records = [self.rec(id=f"EV-{n}") for n in range(1, 7)]
        self.seed(records, nodes=[
            {"id": f"OPP-{n}", "need": "n", "framing": "pain", "parent": "OUT-1",
             "evidence": [f"EV-{n}"], "confidence": "low"} for n in range(1, 7)])
        line = self.line()
        self.assertIn("6 of 6 evidenced node(s)", line)
        self.assertIn("first 5 of 6:", line)
        self.assertIn("OPP-5", line)
        self.assertNotIn("OPP-6", line)

    def test_it_is_not_a_warning_and_does_not_change_the_exit_code(self):
        # Locating the line first is what makes this fail with the feature reverted; asserting
        # only on the return code passes on a fixture that raises nothing either way.
        self.seed([self.rec(), self.rec(id="EV-2")])
        res = self.validate()
        line = next(l for l in res.stdout.splitlines()
                    if l.startswith("SOURCE CONCENTRATION"))
        self.assertFalse(line.startswith("ERROR") or line.startswith("WARNING"))
        self.assertEqual(0, res.returncode)

    def test_the_no_citation_branch_is_stated(self):
        # Distinct wording from a zero count: "0 of 0" with no explanation would read as a tree
        # whose nodes are all well sourced, rather than one where no node cites anything.
        self.write("evidence.json", {"records": [self.rec()], "inference": []})
        self.write("ost.json", tree_with([
            {"id": "OPP-1", "need": "n", "framing": "pain", "parent": "OUT-1",
             "evidence": [], "unsupported": True, "confidence": "low"}]))
        self.assertIn("no node cites a record.", self.line())

    def test_the_json_output_carries_the_shape(self):
        self.seed([self.rec(), self.rec(id="EV-2")])
        payload = json.loads(self.validate("--json").stdout)["source_concentration"]
        self.assertEqual(1, payload["nodes"])
        self.assertEqual(["OPP-1"], [e["id"] for e in payload["flagged"]])
        self.assertEqual({"id": "OPP-1", "records": 2, "systems": 1, "documents": 1,
                          "top_system": "jira", "top_system_records": 2,
                          "top_document": "jira PROJ-1", "top_records": 2},
                         payload["by_node"]["OPP-1"])


class TestTagCoverageCLI(CLIHarness):
    """How many records each tag carries, disclosed at every gate without a verdict."""

    def seed(self, records):
        self.write("evidence.json", {"records": records, "inference": []})
        self.write("ost.json", tree_with([{"id": "OPP-1", "need": "n", "framing": "pain",
                                           "parent": "OUT-1", "evidence": ["EV-1"],
                                           "confidence": "low"}]))

    def rec(self, **fields):
        return dict(VALID_RECORD, **fields)

    def validate(self, *args):
        return self.run_cli("validate_run.py", "demo", "--today", "2026-08-11", *args)

    def test_it_states_the_distinct_count_and_most_cited(self):
        self.seed([self.rec(tags=["adyen", "checkout"]),
                   self.rec(id="EV-2", tags=["adyen"])])
        out = self.validate().stdout
        self.assertIn("TAG COVERAGE: 2 distinct tag(s)", out)
        self.assertIn("most-cited: adyen 2, checkout 1.", out)

    def test_zero_is_stated_and_not_omitted(self):
        # An absent line and a zero count look identical, and only one of them is a disclosure.
        self.seed([self.rec()])
        out = self.validate().stdout
        self.assertIn("TAG COVERAGE: 0 distinct tag(s).", out)

    def test_it_is_not_a_warning_and_does_not_change_the_exit_code(self):
        # Both assertions held trivially with the whole feature reverted, since this fixture's
        # records raise no error or warning of their own either way. Locating the TAG COVERAGE
        # line first means an absent disclosure fails the test outright.
        self.seed([self.rec(tags=["adyen"])])
        res = self.validate()
        line = next(l for l in res.stdout.splitlines() if l.startswith("TAG COVERAGE"))
        self.assertFalse(line.startswith("ERROR") or line.startswith("WARNING"))
        self.assertEqual(0, res.returncode)

    def test_it_offers_no_verdict(self):
        self.seed([self.rec(tags=["adyen"] * 40)])
        line = next(l for l in self.validate().stdout.splitlines()
                    if l.startswith("TAG COVERAGE"))
        for alarm in ("error", "must", "fix", "should", "missing", "fail"):
            self.assertNotIn(alarm, line.lower())

    def test_the_json_output_carries_the_shape(self):
        self.seed([self.rec(tags=["adyen", "checkout"]), self.rec(id="EV-2", tags=["adyen"])])
        payload = json.loads(self.validate("--json").stdout)["tag_counts"]
        self.assertEqual([{"tag": "adyen", "records": 2}, {"tag": "checkout", "records": 1}],
                         payload)

    def test_a_repeated_tag_on_one_record_is_not_double_counted(self):
        self.seed([self.rec(tags=["adyen", "adyen"])])
        payload = json.loads(self.validate("--json").stdout)["tag_counts"]
        self.assertEqual([{"tag": "adyen", "records": 1}], payload)

    def test_case_and_whitespace_variants_collapse_to_one_tag_but_keep_the_first_spelling(self):
        # Grouping is case-insensitive; the label shown is not — it is the first original
        # spelling the ledger used ("Adyen", from EV-1), never the lowercase grouping key.
        self.seed([self.rec(tags=["Adyen"]), self.rec(id="EV-2", tags=[" adyen "])])
        payload = json.loads(self.validate("--json").stdout)["tag_counts"]
        self.assertEqual([{"tag": "Adyen", "records": 2}], payload)

    def test_a_string_tags_field_is_not_iterated_as_characters(self):
        # Nothing validates evidence.json against evidence-record.schema.json at runtime, so a
        # hand-typed "tags": "adyen" is reachable; it must contribute nothing rather than five
        # fabricated one-letter tags.
        self.seed([self.rec(tags="adyen")])
        out = self.validate().stdout
        self.assertIn("TAG COVERAGE: 0 distinct tag(s).", out)
        payload = json.loads(self.validate("--json").stdout)["tag_counts"]
        self.assertEqual([], payload)

    def test_more_than_ten_tags_says_so_and_points_to_json(self):
        # "10 of 200" and "10 of 11" mean very different things; the line must say which one
        # this run is rather than silently trailing off at ten.
        records = [self.rec(id=f"EV-{n}", tags=[f"tag{n:02d}"]) for n in range(1, 13)]
        self.seed(records)
        out = self.validate().stdout
        self.assertIn("TAG COVERAGE: 12 distinct tag(s); top 10 of 12 by record count:", out)
        self.assertNotIn("tag11", out)
        self.assertNotIn("tag12", out)
        payload = json.loads(self.validate("--json").stdout)["tag_counts"]
        self.assertEqual(12, len(payload))
        self.assertIn({"tag": "tag12", "records": 1}, payload)

    def test_exactly_ten_tags_takes_the_most_cited_branch_with_no_truncation(self):
        # The boundary between the two wordings. At exactly ten, nothing is left out, and the
        # line must say "most-cited" rather than "top 10 of 10" — that phrasing is reserved for
        # a run where --json genuinely holds more than the line shows.
        records = [self.rec(id=f"EV-{n}", tags=[f"tag{n:02d}"]) for n in range(1, 11)]
        self.seed(records)
        out = self.validate().stdout
        self.assertIn("TAG COVERAGE: 10 distinct tag(s); most-cited:", out)
        self.assertNotIn("top 10 of", out)
        for n in range(1, 11):
            self.assertIn(f"tag{n:02d} 1", out)

    def test_a_tag_spelled_three_ways_prints_the_first_spelling_seen(self):
        # Grouping is case-insensitive so three spellings of one tag are one count; the label
        # printed is the first spelling the ledger used (EV-1's "TCO"), not the last ("Tco") and
        # not the lowercase grouping key ("tco").
        self.seed([self.rec(tags=["TCO"]), self.rec(id="EV-2", tags=["tco"]),
                   self.rec(id="EV-3", tags=["Tco"])])
        out = self.validate().stdout
        self.assertIn("TAG COVERAGE: 1 distinct tag(s); most-cited: TCO 3.", out)
        payload = json.loads(self.validate("--json").stdout)["tag_counts"]
        self.assertEqual([{"tag": "TCO", "records": 3}], payload)


class TestUncitedParagraphsCLI(CLIHarness):
    """How much of each document's argument runs on assertion, disclosed at every gate.

    The review's item 2.5 attacked a sentence that cites nothing, because it is a conclusion.
    Nothing could see it: the citation pass reads the ids that are there and has nothing to say
    about a paragraph holding none. This counts those paragraphs without deciding which of them
    needed a citation, which is a judgement no checker can make.
    """

    CITED = ("This paragraph makes a claim and names the record it rests on, EV-1, so it counts "
             "as cited and is long enough to clear the floor this counter applies to a block.")
    BARE = ("This paragraph makes an equally large claim and names nothing at all, which is the "
            "shape the counter exists to make visible to whoever reads the document next.")

    def seed(self, documents=None, tree=None):
        self.write("evidence.json", {"records": [VALID_RECORD], "inference": []})
        self.write("ost.json", tree or tree_with(
            [{"id": "OPP-1", "need": "n", "framing": "pain", "parent": "OUT-1",
              "evidence": ["EV-1"], "confidence": "low"}]))
        for name, text in (documents or {}).items():
            (self.run / name).write_text(text, encoding="utf-8")

    def validate(self, *args):
        return self.run_cli("validate_run.py", "demo", "--today", "2026-08-11", *args)

    def line(self, out):
        return next(l for l in out.splitlines() if l.startswith("UNCITED PARAGRAPHS"))

    def test_it_states_the_count_against_the_paragraphs_counted(self):
        self.seed({"feedback.md": f"{self.CITED}\n\n{self.BARE}\n"})
        self.assertIn("feedback.md 1 of 2", self.line(self.validate().stdout))

    def test_a_document_whose_paragraphs_all_cite_is_named_with_a_zero(self):
        # The run this disclosure is happiest to report. Omitting it would make a fully cited
        # document indistinguishable from one that has no prose in it yet.
        self.seed({"market-research.md": f"{self.CITED}\n"})
        self.assertIn("market-research.md 0 of 1", self.line(self.validate().stdout))

    def test_a_run_with_no_prose_states_that_rather_than_omitting_the_line(self):
        # An absent line and a zero count look identical, and only one of them is a disclosure.
        self.seed()
        self.assertIn("no prose counted", self.line(self.validate().stdout))

    def test_two_documents_are_stated_separately(self):
        self.seed({"feedback.md": f"{self.BARE}\n", "solutions.md": f"{self.CITED}\n"})
        line = self.line(self.validate().stdout)
        self.assertIn("feedback.md 1 of 1", line)
        self.assertIn("solutions.md 0 of 1", line)

    def test_the_summary_argument_is_counted_under_its_own_label(self):
        # The document the review's complaint was actually in, and the half of it that is typed
        # rather than rendered.
        # Every region, not one: a summary carrying only some of them was written against an
        # older frame, and `_summary_argument` refuses to read that as an argument at all.
        rendered = [line for name in summary.REGIONS
                    for line in (f"<!-- generated:{name} -->", "rendered",
                                 f"<!-- /generated:{name} -->")]
        self.seed({"summary.md": "\n".join(
            [*rendered, "", "## 4. Justification for the selection", "", self.BARE, ""])})
        self.assertIn("summary.md (argument) 1 of 1", self.line(self.validate().stdout))

    def test_the_trees_prose_is_not_counted_as_a_document(self):
        # `ost.json SOL-1.rationale` is a field label, not a document, and a rationale is one
        # paragraph by construction. Counting paragraphs across the tree's fields would report a
        # feasibility rating as a document whose argument runs on assertion.
        #
        # The rationale CITES, and has to: tree_prose collects only the strings that carry a
        # citation, so a bare one never reaches the merged dict and this test would pass against
        # an implementation that counted the tree's prose along with everything else.
        tree = tree_with([{"id": "OPP-1", "need": "n", "framing": "pain", "parent": "OUT-1",
                           "evidence": ["EV-1"], "confidence": "low"}])
        tree["solutions"] = [{"id": "SOL-1", "opportunity": "OPP-1", "summary": "s",
                              "depth": "sketch", "feasibility": "high", "effort": "M",
                              "evidence": ["EV-1"], "rationale": self.CITED}]
        self.seed(tree=tree)
        line = self.line(self.validate().stdout)
        self.assertNotIn("ost.json", line)
        self.assertIn("no prose counted", line)

    def test_the_json_output_carries_the_shape(self):
        self.seed({"feedback.md": f"{self.CITED}\n\n{self.BARE}\n"})
        payload = json.loads(self.validate("--json").stdout)["uncited_paragraphs"]
        self.assertEqual({"feedback.md": {"uncited": 1, "counted": 2}}, payload)

    def test_the_json_output_is_an_empty_map_when_nothing_was_read(self):
        self.seed()
        self.assertEqual({}, json.loads(self.validate("--json").stdout)["uncited_paragraphs"])

    def test_it_is_not_a_warning_and_does_not_change_the_exit_code(self):
        # Both assertions hold trivially with the whole feature reverted, since this fixture
        # raises no error or warning either way. Locating the line first means an absent
        # disclosure fails the test outright.
        self.seed({"feedback.md": f"{self.BARE}\n"})
        res = self.validate()
        line = self.line(res.stdout)
        self.assertFalse(line.startswith("ERROR") or line.startswith("WARNING"))
        self.assertEqual(0, res.returncode)

    def test_it_offers_no_verdict(self):
        self.seed({"feedback.md": "\n\n".join([self.BARE] * 6)})
        line = self.line(self.validate().stdout)
        for alarm in ("error", "must", "fix", "should", "missing", "fail"):
            self.assertNotIn(alarm, line.lower())


class TestDemoMarkInValidateCLI(CLIHarness):
    """The demo may confirm its own gates, so the mark that allows it has to be earned.

    The run skill waits for LINE. Every way of carrying the mark without being the packaged demo
    must both fail the run and withhold that line.
    """

    LINE = "demo run verified: it may confirm its own gates"

    def scaffold(self, *args):
        env = dict(self.env, HOME=str(self.runs / "nohome"), GIT_CONFIG_NOSYSTEM="1")
        res = subprocess.run([sys.executable, str(REPO / "scripts" / "scaffold_run.py"), *args],
                             capture_output=True, text=True, env=env, cwd=str(REPO))
        self.assertEqual(res.returncode, 0, res.stderr)
        self.run = Path(res.stdout.strip())
        self.write("ost.json", tree_with([]))

    def seed_demo(self, slug="demo-x"):
        self.scaffold(slug, "--demo", "--today", "2026-12-14")

    def edit(self, name, change):
        data = json.loads((self.run / name).read_text(encoding="utf-8"))
        change(data)
        self.write(name, data)

    def validate(self):
        return self.run_cli("validate_run.py", self.run.name, "--today", "2026-12-14")

    def test_a_packaged_demo_is_verified(self):
        self.seed_demo()
        res = self.validate()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        lines = res.stdout.rstrip().splitlines()
        self.assertEqual(lines[-2], self.LINE)
        self.assertTrue(lines[-1].startswith("OK"), lines[-1])

    def test_each_way_of_faking_the_mark_fails(self):
        def extra_file(document):
            document["files"].append(dict(document["files"][0], filename="acme.csv"))

        fakes = {
            "brief-edited": lambda: (self.run / "brief.md").write_bytes(
                (self.run / "brief.md").read_bytes() + b"\n"),
            "brief-gone": lambda: (self.run / "brief.md").unlink(),
            "extra-file": lambda: self.edit("input-manifest.json", extra_file),
            "manifest-gone": lambda: (self.run / "input-manifest.json").unlink(),
            "manifest-broken": lambda: (self.run / "input-manifest.json").write_text("{ no"),
            "not-quick": lambda: self.edit("state.json", lambda d: d.update(mode="full")),
            "file-swapped": lambda: (self.run / "inbox" / "local" / "calls.csv").write_text(
                "our,own,customers\n"),
            "file-gone": lambda: (self.run / "inbox" / "local" / "calls.csv").unlink(),
            "connector-record": lambda: self.write(
                "evidence.json", {"records": [VALID_RECORD], "inference": []}),
        }
        for name, fake in fakes.items():
            with self.subTest(fake=name):
                self.seed_demo(name)
                fake()
                res = self.validate()
                self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
                self.assertIn("ERROR   DEMO_MARK_INVALID", res.stdout)
                self.assertNotIn(self.LINE, res.stdout)

    def test_a_demo_stays_verified_once_its_own_evidence_is_in(self):
        self.seed_demo()
        record = dict(VALID_RECORD, source="local", access_mode="file", url=None,
                      local_ref="calls.csv", export_date="2026-12-14")
        self.write("evidence.json", {"records": [record], "inference": []})
        entry = json.loads((self.run / "input-manifest.json").read_text())["files"][0]
        self.edit("state.json", lambda d: d["input_files_dispatched"].update(
            {"calls.csv": {"rounds": [1], "entry": entry}}))
        res = self.validate()
        self.assertEqual(res.returncode, 0, res.stdout)
        self.assertIn(self.LINE, res.stdout)

    def test_a_mark_added_to_a_real_run_fails(self):
        self.scaffold("real")
        self.edit("state.json", lambda d: d.update(demo=True, mode="quick"))
        (self.run / "brief.md").write_text("# Our own brief\n", encoding="utf-8")
        res = self.validate()
        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("ERROR   DEMO_MARK_INVALID", res.stdout)
        self.assertNotIn(self.LINE, res.stdout)

    def test_the_mark_cannot_be_grandfathered(self):
        self.seed_demo()
        (self.run / "brief.md").write_text("# Our own brief\n", encoding="utf-8")
        self.edit("state.json", lambda d: d.update(grandfathered_rules=["DEMO_MARK_INVALID"]))
        res = self.validate()
        self.assertEqual(res.returncode, 1, res.stdout)
        refusal = next(ln for ln in res.stdout.splitlines() if ln.startswith("REFUSED EXEMPTION"))
        self.assertIn("DEMO_MARK_INVALID", refusal)
        self.assertNotIn("customer", refusal)
        self.assertNotIn(self.LINE, res.stdout)

    def test_any_other_error_withholds_the_line(self):
        self.seed_demo()
        self.edit("ost.json", lambda d: d["outcome"].update(metric=None))
        res = self.validate()
        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertNotIn("DEMO_MARK_INVALID", res.stdout)
        self.assertNotIn(self.LINE, res.stdout)

    def test_a_quick_run_on_real_data_is_never_verified(self):
        self.scaffold("topic", "--quick")
        res = self.validate()
        self.assertEqual(res.returncode, 0, res.stdout)
        self.assertNotIn(self.LINE, res.stdout)


class TestSummaryAuditCheck(CLIHarness):
    """A full run's summary is quoted with its citations clicked, so its audit must have run.

    Until this check, only an instruction said so. A quick run skips that audit by design and
    its summary says as much.
    """

    def check(self, state=None, audit=None):
        self.write("evidence.json", {"records": [VALID_RECORD], "inference": []})
        self.write("ost.json", tree_with([{"id": "OPP-1", "need": "n", "framing": "pain",
                                           "parent": "OUT-1", "evidence": ["EV-1"],
                                           "confidence": "low"}]))
        if state is not None:
            (self.run / "state.json").write_text(state, encoding="utf-8")
        for name in ("summary.md", "audit-summary.json"):
            if (self.run / name).exists():
                (self.run / name).unlink()
        if audit is not None:
            (self.run / "audit-summary.json").write_text(audit, encoding="utf-8")
        written = self.run_cli("render_summary.py", "demo")
        self.assertEqual(written.returncode, 0, written.stdout + written.stderr)
        return self.run_cli("render_summary.py", "demo", "--check")

    def test_a_full_run_needs_the_second_audit(self):
        for audit in (None, "{ not json", "[]", "{}", '{"stage": "gate-2"}'):
            with self.subTest(audit=audit):
                res = self.check(audit=audit)
                self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
                self.assertIn("ERROR   SUMMARY_AUDIT_MISSING", res.stdout)
                self.assertIn("audit-summary.json", res.stdout)

    def test_a_full_run_with_the_second_audit_passes(self):
        res = self.check(audit='{"stage": "summary"}')
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_a_misspelled_or_unreadable_mode_still_needs_it(self):
        for state in ('{"mode": "Quick"}', "{ not json"):
            with self.subTest(state=state):
                res = self.check(state=state)
                self.assertEqual(res.returncode, 1, res.stdout)
                self.assertIn("SUMMARY_AUDIT_MISSING", res.stdout)

    def test_a_quick_run_does_not_need_it(self):
        res = self.check(state='{"mode": "quick"}')
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("Quick run: a first look",
                      (self.run / "summary.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
