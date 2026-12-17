"""The test that matters most: two merge rounds must not move an evidence id."""
import json
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

from scripts.discovery_lib import merge, validate

REPO = Path(__file__).resolve().parents[1]


def rec(ref, excerpt, source="jira"):
    return {
        "source": source, "access_mode": "mcp", "source_ref": ref,
        "url": f"https://jira.example.com/browse/{ref}", "date": "2026-03-04",
        "retrieved": "2026-08-11", "excerpt": excerpt, "kind": "verbatim",
        "speaker_role": "wholesale ops lead", "voice": "customer",
    }


class TestTwoRounds(unittest.TestCase):
    def test_no_evidence_id_moves_and_citations_still_resolve(self):
        ledger = {"records": [], "inference": []}

        round1 = [rec("S-1", "sync stopped"), rec("S-2", "no categories"), rec("S-3", "price empty")]
        ledger, _ = merge.merge_fragments(ledger, [round1])
        ids_before = {r["source_ref"]: r["id"] for r in ledger["records"]}

        tree = {
            "run": "demo",
            "outcome": {"id": "OUT-1", "statement": "s", "metric": "m",
                        "baseline": "unknown", "target": None},
            "opportunities": [
                {"id": "OPP-1", "need": "n", "framing": "pain", "parent": "OUT-1",
                 "evidence": [ids_before["S-2"]], "confidence": "low"},
            ],
            "solutions": [], "assumptions": [],
        }
        errors, _ = validate.check_run(tree, ledger, today=date(2026, 8, 11))
        self.assertEqual(errors, [])

        # Round 2: one fragment overlaps round 1 entirely, one brings new material.
        round2_overlap = [rec("S-1", "sync stopped"), rec("S-2", "no categories")]
        round2_new = [rec("S-9", "variants absent")]
        ledger, report = merge.merge_fragments(ledger, [round2_overlap, round2_new])

        ids_after = {r["source_ref"]: r["id"] for r in ledger["records"]}
        for ref, old_id in ids_before.items():
            self.assertEqual(ids_after[ref], old_id, f"{ref} was renumbered")

        self.assertEqual(report["duplicates_skipped"], 2)
        self.assertEqual(report["added"], 1)

        errors, _ = validate.check_run(tree, ledger, today=date(2026, 8, 11))
        self.assertEqual(errors, [], "a tree citation stopped resolving after round 2")

    def test_citing_inference_fails_validation(self):
        ledger = {"records": [], "inference": []}
        ledger, _ = merge.merge_fragments(
            ledger, [[rec("S-1", "a")]], inference=[{"claim": "c", "basis": "b"}])
        tree = {
            "run": "demo",
            "outcome": {"id": "OUT-1", "statement": "s", "metric": "m",
                        "baseline": "unknown", "target": None},
            "opportunities": [{"id": "OPP-1", "need": "n", "framing": "pain", "parent": "OUT-1",
                               "evidence": ["INF-1"], "confidence": "low"}],
            "solutions": [], "assumptions": [],
        }
        errors, _ = validate.check_run(tree, ledger, today=date(2026, 8, 11))
        self.assertIn("INFERENCE_CITED", {p.code for p in errors})

    def test_stale_file_export_warns_without_blocking(self):
        ledger = {"records": [{"id": "EV-1", **rec("S-1", "a"),
                               "access_mode": "file", "export_date": "2026-01-01"}],
                  "inference": []}
        tree = {
            "run": "demo",
            "outcome": {"id": "OUT-1", "statement": "s", "metric": "m",
                        "baseline": "unknown", "target": None},
            "opportunities": [], "solutions": [], "assumptions": [],
        }
        errors, warnings = validate.check_run(tree, ledger, today=date(2026, 8, 11))
        self.assertEqual(errors, [])
        self.assertIn("STALE_EXPORT", {p.code for p in warnings})


class TestTheDroppedFileLane(unittest.TestCase):
    """The sequence discovery-run/SKILL.md tells the master to perform, actually performed.

    Task 10 is prose, and prose describing a chain of CLI calls is the one kind of instruction
    that can be confidently wrong. Everything here is a command the skill names, in the order it
    names them, against a run scaffolded the way the skill says to scaffold one.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = Path(self.tmp.name)
        self.run = self.runs / "demo"
        # Exactly the scaffold in the skill's "Start or resume" step 3.
        (self.run / "inbox" / "local").mkdir(parents=True)
        (self.run / "evidence-fragments").mkdir(parents=True)
        self.write("state.json", {"phase": "interview", "awaiting": "gate-1",
                                  "iterations_used": 0, "iterations_max": 2,
                                  "input_files_dispatched": {}})
        self.write("ost.json", {"run": "demo",
                                "outcome": {"id": "OUT-1", "statement": "Raise sync reliability",
                                            "metric": "% of syncs completing",
                                            "baseline": "unknown", "target": None},
                                "opportunities": [], "solutions": [], "assumptions": []})
        self.write("evidence.json", {"records": [], "inference": []})
        self.env = {"DISCOVERY_RUNS_DIR": str(self.runs), "PATH": "/usr/bin:/bin"}

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, data):
        (self.run / name).write_text(json.dumps(data), encoding="utf-8")

    def cli(self, script, *args):
        return subprocess.run([sys.executable, str(REPO / "scripts" / script), *args],
                              capture_output=True, text=True, env=self.env, cwd=str(REPO))

    def drop(self, name):
        (self.run / "inbox" / "local" / name).write_text("transcript body", encoding="utf-8")

    def test_the_gate_1_sequence_runs_and_catches_an_unfilled_stub(self):
        self.drop("acme-call.txt")

        skeleton = self.cli("manifest_skeleton.py", "demo")
        self.assertEqual(skeleton.returncode, 0, skeleton.stderr)
        document = json.loads(skeleton.stdout)
        self.assertEqual([f["filename"] for f in document["files"]], ["acme-call.txt"])

        # Saved unchanged, as a PM who skimmed the instruction would. Gate 1 must refuse it,
        # and must name every field still to fill -- including `placed`, which the skill's
        # earlier wording did not ask for at all.
        self.write("input-manifest.json", document)
        refused = self.cli("validate_run.py", "demo")
        self.assertEqual(refused.returncode, 1, refused.stdout)
        for field in ("step", "what_it_is", "date", "placed"):
            self.assertIn(f"{field} is still", refused.stdout)

        # Filled in, the same command is the Gate 1 green light.
        entry = dict(document["files"][0], step="feedback",
                     what_it_is="call transcript, Acme wholesale ops",
                     date="2026-05-14", placed="2026-08-17")
        self.write("input-manifest.json", {"files": [entry]})
        passed = self.cli("validate_run.py", "demo")
        self.assertEqual(passed.returncode, 0, passed.stdout + passed.stderr)

    def test_a_collected_file_survives_merge_validation_audit_and_summary(self):
        self.drop("acme-call.txt")
        self.write("input-manifest.json", {"files": [{
            "filename": "acme-call.txt", "step": "feedback",
            "what_it_is": "call transcript, Acme wholesale ops",
            "date": "2026-05-14", "placed": "2026-08-17"}]})

        # What the collector writes, at the name the skill specifies.
        (self.run / "evidence-fragments" / "local-01-acme-call-txt-r1.json").write_text(
            json.dumps({"records": [{
                "source": "local", "access_mode": "file", "source_ref": "00:14:20",
                "url": None, "local_ref": "acme-call.txt", "date": "2026-05-14",
                "retrieved": "2026-08-17", "export_date": "2026-08-17",
                "excerpt": "the sync stopped and nobody told us", "kind": "verbatim",
                "speaker_role": "wholesale ops lead", "voice": "customer"}],
                "inference": [], "sources_failed": [], "coverage_note": "one file, read whole"}),
            encoding="utf-8")

        # The master records the dispatch once the collector has returned, which is the step
        # the skill puts in bold and this test used to skip. Until DISPATCH_RECORD_MISSING
        # existed, a lane that walked scaffold -> declare -> collect -> merge -> gate could
        # omit it and still pass end to end — which is how the real run reached
        # Gate 2 with eight files collected and the record still `{}`.
        self.write("state.json", {"phase": "merge", "awaiting": "gate-2",
                                  "iterations_used": 1, "iterations_max": 2,
                                  "input_files_dispatched": {"acme-call.txt": {
                                      "rounds": [1],
                                      "entry": {"filename": "acme-call.txt",
                                                "step": "feedback",
                                                "what_it_is": "call transcript, Acme wholesale ops",
                                                "date": "2026-05-14",
                                                "placed": "2026-08-17"}}}})

        merged = self.cli("merge_evidence.py", "demo")
        self.assertEqual(merged.returncode, 0, merged.stderr)
        ledger = json.loads((self.run / "evidence.json").read_text())
        self.assertEqual([r["id"] for r in ledger["records"]], ["EV-1"])
        self.assertEqual(ledger["records"][0]["local_ref"], "acme-call.txt")

        # The gate accepts a record cited only by a declared file.
        gate = self.cli("validate_run.py", "demo", "--today", "2026-08-18")
        self.assertEqual(gate.returncode, 0, gate.stdout + gate.stderr)

        # The audit excludes it from the draw and reports it as a ledger property anyway.
        audit = self.cli("audit_sample.py", "demo", "--stage", "gate-2", "--total", "5", "--json")
        self.assertEqual(audit.returncode, 0, audit.stderr)
        drawn = json.loads(audit.stdout)
        self.assertEqual(drawn["sample"], [])
        self.assertEqual(drawn["unverifiable_in_ledger"], 1)

        # And the summary discloses it rather than counting it silently among the totals.
        rendered = self.cli("render_summary.py", "demo")
        self.assertEqual(rendered.returncode, 0, rendered.stderr)
        body = (self.run / "summary.md").read_text(encoding="utf-8")
        self.assertIn("**Records nobody can re-open:** 1", body)

    def test_collecting_a_file_without_recording_the_dispatch_fails_the_gate(self):
        """The mirror of the test above: the same lane, minus the one step, must not pass.

        Without this the rule could be satisfied by a fixture that happens to be correct, and
        nothing would show it can still fail. That is the shape this project keeps finding in
        its own guards — a check that reads as coverage while nothing could trip it.
        """
        self.drop("acme-call.txt")
        self.write("input-manifest.json", {"files": [{
            "filename": "acme-call.txt", "step": "feedback",
            "what_it_is": "call transcript, Acme wholesale ops",
            "date": "2026-05-14", "placed": "2026-08-17"}]})
        (self.run / "evidence-fragments" / "local-01-acme-call-txt-r1.json").write_text(
            json.dumps({"records": [{
                "source": "local", "access_mode": "file", "source_ref": "00:14:20",
                "url": None, "local_ref": "acme-call.txt", "date": "2026-05-14",
                "retrieved": "2026-08-17", "export_date": "2026-08-17",
                "excerpt": "the sync stopped and nobody told us", "kind": "verbatim",
                "speaker_role": "wholesale ops lead", "voice": "customer"}],
                "inference": [], "sources_failed": [], "coverage_note": "one file, read whole"}),
            encoding="utf-8")

        merged = self.cli("merge_evidence.py", "demo")
        self.assertEqual(merged.returncode, 0, merged.stderr)

        # state.json still carries the scaffold's empty `input_files_dispatched`.
        gate = self.cli("validate_run.py", "demo", "--today", "2026-08-18")
        self.assertEqual(gate.returncode, 1, gate.stdout + gate.stderr)
        self.assertIn("DISPATCH_RECORD_MISSING", gate.stdout + gate.stderr)
        self.assertIn("acme-call.txt", gate.stdout + gate.stderr)

    def test_the_scaffold_command_in_the_skill_creates_the_folder_the_tools_read(self):
        """Read the command out of discovery-run/SKILL.md and run it.

        Every other test here builds the run directory itself, so all of them would keep passing
        if the documented scaffold stopped creating `inbox/local` — and a PM following the skill
        would have nowhere to put a file and a skeleton that reports an empty folder forever.
        This is the only assertion binding the instruction to the behaviour.
        """
        text = (REPO / "skills" / "discovery-run" / "SKILL.md").read_text(encoding="utf-8")
        commands = [ln.strip() for ln in text.splitlines()
                    if "scripts/scaffold_run.py" in ln and "<slug>" in ln]
        self.assertEqual(len(commands), 1, f"expected one scaffold command, found {commands}")
        self.assertEqual(commands[0],
                         'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/scaffold_run.py" <slug>')

        # The skill substitutes the plugin root; this test substitutes the repo.
        argv = shlex.split(commands[0].replace("${CLAUDE_PLUGIN_ROOT}", str(REPO)))
        self.assertEqual(argv[0], "python3")
        argv[0] = sys.executable
        argv[argv.index("<slug>")] = "scaffolded"
        env = dict(self.env, HOME=str(self.runs / "nohome"), GIT_CONFIG_NOSYSTEM="1")
        subprocess.run(argv, check=True, cwd=str(self.runs), env=env, capture_output=True)
        fresh = self.runs / "scaffolded"
        self.assertTrue((fresh / "inbox" / "local").is_dir(),
                        "the documented scaffold does not create the drop folder")
        self.assertTrue((fresh / "evidence-fragments").is_dir())

        # And the skeleton reads that exact path, reporting an empty folder rather than an error.
        res = self.cli("manifest_skeleton.py", "scaffolded")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(json.loads(res.stdout), {"files": []})

    def test_an_undeclared_drop_is_ignored_and_a_record_citing_it_is_refused(self):
        # Decision 11 from both sides: the file itself is silently not read, and a record that
        # claims to have read it fails. Silence about the file and silence about the record
        # would be two different bugs.
        self.drop("declared.txt")
        self.drop("undeclared.txt")
        self.write("input-manifest.json", {"files": [{
            "filename": "declared.txt", "step": "feedback", "what_it_is": "call transcript",
            "date": "2026-05-14", "placed": "2026-08-17"}]})

        self.write("evidence.json", {"records": [{
            "id": "EV-1", "source": "local", "access_mode": "file", "source_ref": "p1",
            "url": None, "local_ref": "undeclared.txt", "date": "2026-05-14",
            "retrieved": "2026-08-17", "export_date": "2026-08-17", "excerpt": "x",
            "kind": "verbatim", "speaker_role": "ops lead", "voice": "customer"}], "inference": []})

        gate = self.cli("validate_run.py", "demo", "--today", "2026-08-18")
        self.assertEqual(gate.returncode, 1, gate.stdout)
        self.assertIn("UNKNOWN_LOCAL_REF", gate.stdout)

        # The skeleton offers the undeclared file as a stub rather than declaring it.
        offered = json.loads(self.cli("manifest_skeleton.py", "demo").stdout)
        names = {f["filename"]: f for f in offered["files"]}
        self.assertEqual(set(names), {"declared.txt", "undeclared.txt"})
        self.assertEqual(names["declared.txt"]["what_it_is"], "call transcript")
        self.assertIn("FILL_ME", names["undeclared.txt"]["what_it_is"])


class TestTheNameExceptionAgreesAcrossThreeFiles(unittest.TestCase):
    """A collector told it may keep names while the auditor is told to strip them produces a
    precision finding on every file-sourced record, on the first run, with no obvious cause.

    That state shipped: `sources/local.md` said "Personal names in prose are kept, as for
    `gdrive`" while the contract still said "Never an individual's name", the auditor still said
    "paraphrase around it", and no `gdrive` adapter existed to be "as for". Three files have to
    say the same thing and nothing but reading all three would notice.
    """

    FILES = {
        "contract": "skills/discovery-feedback/references/evidence-record.md",
        "auditor": "skills/discovery-audit/SKILL.md",
        "adapter": "skills/discovery-feedback/references/sources/local.md",
    }

    def text(self, which):
        return (REPO / self.FILES[which]).read_text(encoding="utf-8")

    def test_the_contract_states_both_the_rule_and_its_exception(self):
        # The exception must not have replaced the rule: every other source still bars names.
        contract = self.text("contract")
        self.assertIn("Never an individual's name", contract)
        self.assertIn('exception, scoped to `access_mode: "file"`', contract)

    def test_the_auditor_is_told_not_to_report_a_faithful_quote(self):
        auditor = self.text("auditor")
        self.assertIn("Roles only", auditor)
        self.assertIn('access_mode: "file"', auditor)
        self.assertIn("do not report it as a defect", auditor)

    def test_the_adapter_points_at_the_contract_rather_than_asserting_on_its_own(self):
        adapter = self.text("adapter")
        self.assertIn("evidence-record.md", adapter)
        # The regression itself: a precedent named for a file that does not exist.
        self.assertNotIn("as for `gdrive`", adapter)

    # The sentence that opens each file's exception. Asserted against the paragraph it starts,
    # not the whole file: `access_mode: "file"` appears elsewhere in all three for unrelated
    # reasons, so a whole-file assertion passes on a coincidence and a reworded exception
    # scoped to one source name slips through.
    OPENERS = {
        "contract": "**One exception, scoped to",
        "auditor": "**Except a name already in the prose",
        "adapter": "**Quote the file exactly.",
    }

    def test_no_file_offers_the_exception_without_naming_the_access_mode(self):
        # Scoped on the record, like everything else in this design. A source-name scoping would
        # have to be restated for every future source that hands over prose.
        for which, opener in self.OPENERS.items():
            with self.subTest(file=which):
                text = self.text(which)
                self.assertIn(opener, text, f"{which}: the exception's opening sentence moved")
                paragraph = text.split(opener, 1)[1].split("\n\n", 1)[0]
                self.assertIn('access_mode: "file"', paragraph,
                              f"{which}: the exception does not say which records it covers")

    def test_every_one_of_them_keeps_email_addresses_out(self):
        # PII_VALUE is in NEVER_GRANDFATHERABLE. An exception that blurred into addresses would
        # be waiving a third party's privacy on a run's own authority.
        for which in self.FILES:
            with self.subTest(file=which):
                self.assertIn("email", self.text(which).lower())

    def test_a_named_precedent_adapter_actually_exists(self):
        # Generalises the regression: the adapter may cite a sibling source's rules, but only a
        # sibling that is there to be read.
        adapter = self.text("adapter")
        sources = REPO / "skills" / "discovery-feedback" / "references" / "sources"
        for name in re.findall(r"`(jira|confluence|gdrive|productboard|gong|hubspot|web)`",
                               adapter):
            with self.subTest(source=name):
                if f"as for `{name}`" in adapter:
                    self.assertTrue((sources / f"{name}.md").exists(),
                                    f"local.md defers to `{name}` and no {name}.md exists")


class TestTheDeferralCoversSourcesWithNoAdapter(unittest.TestCase):
    """`local.md` sends the collector to seven named adapters and four of them do not exist.

    A collector reading the adapter it was pointed at goes looking for `gong.md`, finds nothing,
    and has been told nothing about that case by the file it is reading. `discovery-feedback`
    does cover it — list the folder, fall back to the contract, disclose in `coverage_note` —
    but the deferral itself never hands off, so whether the fallback is reached depends on the
    collector rereading a file it has already passed. Both HubSpot and Gong are reachable
    through the manifest today and neither has an adapter, so this is the ordinary path.
    """

    SOURCES = REPO / "skills" / "discovery-feedback" / "references" / "sources"
    ADAPTER = SOURCES / "local.md"
    HEADING = "## When the entry names a known source"

    # The sentence that opens the missing-adapter case, asserted against the paragraph it starts
    # rather than the section: the section already names `file-drop.md` in its own right, so a
    # section-wide assertion would pass on that and go on passing with the hand-off deleted.
    OPENER = "**Not every one of those names has an adapter file.**"

    def section(self):
        text = self.ADAPTER.read_text(encoding="utf-8")
        self.assertIn(self.HEADING, text, "the deferral section's heading moved")
        return text.split(self.HEADING, 1)[1].split("\n## ", 1)[0]

    def test_some_deferral_target_is_in_fact_missing(self):
        # Guards the two tests below against becoming vacuous. If every named source acquires an
        # adapter this fails, and the right response is to decide whether the hand-off still
        # earns its place — not to delete this assertion.
        section = self.section()
        named = set(re.findall(r"`(jira|confluence|gdrive|productboard|gong|hubspot|web)`",
                               section))
        self.assertTrue(named, "the deferral section names no sources")
        missing = {n for n in named if not (self.SOURCES / f"{n}.md").exists()}
        self.assertTrue(missing, "every deferral target now has an adapter — revisit the hand-off")

    def test_the_deferral_says_what_to_do_when_the_adapter_is_absent(self):
        section = self.section()
        self.assertIn(self.OPENER, section,
                      "the deferral sends the collector to adapters that do not exist and never "
                      "says what to do when one is missing")

    def test_the_hand_off_names_where_to_go_instead(self):
        # "Some are missing" without a destination is worse than silence: it confirms the dead
        # end and leaves the collector to invent source-side conventions, which must match
        # across rounds or dedup fails silently and the ledger double-counts.
        section = self.section()
        self.assertIn(self.OPENER, section, "the hand-off's opening sentence moved")
        paragraph = section.split(self.OPENER, 1)[1].split("\n\n", 1)[0]
        self.assertIn("discovery-feedback", paragraph,
                      "the hand-off does not name the file that carries the fallback")
        self.assertIn("coverage_note", paragraph,
                      "an adapterless pass that is not disclosed reads as an adapted one")


class TestOnlyTheEntryPointInvitesThePM(unittest.TestCase):
    """A skill description is a trigger, not a claim about what the skill can do unaided.

    `discovery-feedback` and `discovery-market-research` both ended theirs with "or when a PM
    asks ...", which invites a call their bodies cannot serve. Every input they declare comes
    from the run — `outcome` from `brief.md`, `terms` from the interview, `access_mode` as
    decided at Gate 1 — and step 4 writes into `$RUN/evidence-fragments/`. Invoked cold the
    collector has no slug, no outcome and nowhere to write.

    Worse than failing, it might not fail. The checks that make a collector's output worth
    reading all live on the ledger it would not be writing to: `PII_FIELD`/`PII_VALUE`
    enforcement, the precision audit's sample, and `sources_failed` reaching a gate. Cold
    output looks exactly like collected output and carries none of them.

    `discovery-run` is the entry point and names the PM by design. Another skill may invite the PM
    only if its body serves a call with no run behind it, which is what its "On its own" section is:
    it needs no slug, writes no file, and says what it could not check. Audit has none.
    """

    ENTRY_POINT = "discovery-run"

    def works_alone(self, name):
        text = (REPO / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
        return "\n## On its own\n" in text

    def descriptions(self):
        found = {}
        for skill in sorted((REPO / "skills").iterdir()):
            if not skill.is_dir() or skill.name.startswith("."):
                continue
            frontmatter = (skill / "SKILL.md").read_text(encoding="utf-8").split("---")[1]
            match = re.search(r"^description:\s*(.+)$", frontmatter, re.M)
            self.assertIsNotNone(match, f"{skill.name} has no description to trigger on")
            found[skill.name] = match.group(1).strip()
        self.assertIn(self.ENTRY_POINT, found, "the entry point skill is missing")
        return found

    def trigger(self, description):
        # Only the "Use when ..." clause is the trigger. What precedes it says what the skill
        # does, and may mention the PM freely — discovery-solution's description refers to
        # "specs the PM dropped into the run", which is a fact about its input, not an invitation.
        match = re.search(r"Use when.*", description)
        self.assertIsNotNone(match, "description states no trigger")
        return match.group(0)

    def test_the_entry_point_still_invites_the_pm(self):
        # Guards the test below against passing because nobody names the PM anywhere. If
        # discovery-run stops inviting them, the flow has no way in and the rule below is
        # satisfied vacuously.
        trigger = self.trigger(self.descriptions()[self.ENTRY_POINT])
        self.assertIn("PM", trigger,
                      "discovery-run is the entry point and its trigger must invite the PM")

    def test_the_audit_is_still_held_to_it(self):
        # Without one skill that has no standalone section, the rule below checks nothing.
        self.assertFalse(self.works_alone("discovery-audit"))

    def test_a_dispatched_skill_names_only_the_master_in_its_trigger(self):
        for name, description in sorted(self.descriptions().items()):
            if name == self.ENTRY_POINT:
                continue
            with self.subTest(skill=name):
                trigger = self.trigger(description)
                self.assertIn(self.ENTRY_POINT, trigger,
                              "a dispatched skill's trigger must name discovery-run, or nothing "
                              "says where its inputs come from")
                if self.works_alone(name):
                    continue
                self.assertNotIn("PM", trigger,
                                 "this trigger invites the PM to invoke a skill whose every "
                                 "declared input comes from a run it would not have")


class TestTheGateThreeHelperReadsAFileSomethingWrites(unittest.TestCase):
    """`gate3_questions.py` read a run file that no skill instructed anyone to write.

    The master skill said to record capability questions in `state.json`, which nothing reads.
    So a run built by following the instructions left the helper exiting 2 — and that helper *is*
    the corrected Gate 3 rule. Filtering on feasibility instead would have shown 8 questions on
    one past run and none of the 7 that bore on the pair the PM shortlisted, one of which
    became the riskiest assumption in the run. A gate check that cannot run is the same defect as
    a check that cannot fail: nothing downstream can tell it apart from a clean result.
    """

    CLI = REPO / "scripts" / "gate3_questions.py"
    MASTER = REPO / "skills" / "discovery-run" / "SKILL.md"

    def file_the_helper_reads(self):
        # Read out of the source rather than hardcoded, so renaming the artifact moves this
        # assertion with it instead of leaving a test that guards a filename nobody uses.
        source = self.CLI.read_text(encoding="utf-8")
        names = re.findall(r'run_dir\(args\.slug\)\s*/\s*"([^"]+)"', source)
        self.assertEqual(len(names), 1,
                         f"expected exactly one run-relative file read in {self.CLI.name}; "
                         f"found {names}. If it now reads several, assert on all of them")
        return names[0]

    def test_the_master_instructs_writing_the_file_the_helper_reads(self):
        wanted = self.file_the_helper_reads()
        self.assertIn(wanted, self.MASTER.read_text(encoding="utf-8"),
                      f"gate3_questions.py reads {wanted!r} and the master skill never says to "
                      f"write it, so the Gate 3 helper exits 2 on a run built by the book")

    def test_the_phase_that_produces_the_questions_is_told_to_write_the_file(self):
        # Naming the file anywhere would satisfy the test above, including a sentence about
        # *reading* it — which is how the defect looked from the script's side and would leave
        # the file still unwritten. So this asserts two things: the mention is in the sketch
        # phase, which is the pass that returns the questions, and it is a write.
        #
        # A mutation that swapped the instruction for "(Gate 3 later reads
        # capability-questions.json)" survived an earlier version of this test that checked
        # only for the filename.
        wanted = self.file_the_helper_reads()
        text = self.MASTER.read_text(encoding="utf-8")
        self.assertIn("## Phase 3", text, "the solutioning phase heading moved")
        phase3 = text.split("## Phase 3", 1)[1].split("\n## ", 1)[0]
        self.assertIn(wanted, phase3,
                      f"{wanted!r} is named in the master skill but not in Phase 3, where the "
                      f"sketch pass returns the questions")
        before = phase3.split(wanted, 1)[0][-240:]
        self.assertRegex(
            before, r"(?is)\bwrite\b",
            f"Phase 3 names {wanted!r} but not as something to write. A mention of reading it "
            f"leaves the file unwritten, which is the defect this guards")


class TestTheRepoDoesNotShipRealAddresses(unittest.TestCase):
    """`validate.py` rejects an email in run output. Nothing guarded the repo's own examples.

    That is the same shape as every check this project has found that could not fail: the rule
    guarded the axis the leak did not use. The `PII_VALUE` rule polices what a run writes, so
    three real addresses of real partners sat in a skill reference and in this suite's own
    fixtures — in a repo meant to be shared, and read by anyone learning the fused-`customer`
    rule from the example.

    Scope: the code surface below, not `docs/`. Docs are prose a PM writes; fixtures and
    examples are where the leak happened and where it would recur. Deliberately walks the tree
    rather than asking git, because the tool must run from an unpacked archive with no `.git`.
    """

    SEARCHED = ("skills", "scripts", "tests", "schema", "examples")
    EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")

    # RFC 2606 reserved, plus the two single-letter placeholders this suite already used.
    # Adding a domain here is a visible act; that is the point.
    ALLOWED = frozenset({"example.com", "example.org", "example.net", "b.com", "b.se"})

    def addresses_in_the_repo(self):
        found = []
        for top in self.SEARCHED:
            for path in sorted((REPO / top).rglob("*")):
                if not path.is_file() or "__pycache__" in path.parts:
                    continue
                try:
                    text = path.read_text(encoding="utf-8")
                except (UnicodeDecodeError, OSError):
                    continue
                for match in self.EMAIL.finditer(text):
                    found.append((path.relative_to(REPO), match.group(0), match.group(1)))
        return found

    def test_the_scan_finds_addresses_at_all(self):
        # Without this, a broken regex or a renamed directory makes the guard below vacuous.
        found = self.addresses_in_the_repo()
        self.assertGreaterEqual(
            len(found), 4,
            f"expected the synthetic example addresses to still be found; got {found}")

    def test_every_address_uses_a_placeholder_domain(self):
        offenders = [(str(p), addr) for p, addr, domain in self.addresses_in_the_repo()
                     if domain.lower() not in self.ALLOWED]
        self.assertEqual(
            [], offenders,
            "these look like real addresses, and this repo is meant to be shared:\n  "
            + "\n  ".join(f"{p}: {a}" for p, a in offenders))


if __name__ == "__main__":
    unittest.main()
