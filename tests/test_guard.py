"""The plugin's PreToolUse hook: sources stay read-only while a run collects, and run repos
never get a remote.

The hook replaced `permissions.deny` rules in a project settings file, which bound only when the
session happened to start in the directory holding them. A plugin hook binds wherever the plugin
is installed, so it also runs on every MCP call in every project — which is why the hook files
must start on the oldest `python3` a user is likely to have, and why everything outside a
discovery working directory passes through silently.
"""
import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.discovery_lib import guard

REPO = Path(__file__).resolve().parents[1]
GUARD = REPO / "scripts" / "discovery_lib" / "guard.py"
HOOK = REPO / "hooks" / "write_guard.py"
HOOKS_JSON = REPO / "hooks" / "hooks.json"


def _make_run(runs: Path, slug: str, phase=None, raw=None):
    """A run as scaffold_run.py leaves one: state.json, ost.json and evidence.json."""
    run = runs / slug
    run.mkdir(parents=True, exist_ok=True)
    text = raw if raw is not None else json.dumps({"phase": phase})
    (run / "state.json").write_text(text, encoding="utf-8")
    (run / "ost.json").write_text("{}", encoding="utf-8")
    (run / "evidence.json").write_text("{}", encoding="utf-8")
    return run


class TempDirCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        # A cleanup, not tearDown: cleanups run last-in first-out after tearDown, so the
        # chmod-restoring cleanups a test registers run before the tree is removed.
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(os.path.realpath(self._tmp.name))
        self.runs = self.tmp / "discovery"


class TestToolWords(unittest.TestCase):
    def test_prefix_dropped_and_split(self):
        self.assertEqual(["get", "jira", "issue"], guard.tool_words("mcp__atlassian__getJiraIssue"))
        self.assertEqual(["notion", "fetch"], guard.tool_words("mcp__notion__notion-fetch"))
        self.assertEqual(["entities", "search", "entities"],
                         guard.tool_words("mcp__productboard__entities_search_entities"))

    def test_read_tools_pass(self):
        for name in ("mcp__atlassian__getJiraIssue",
                     "mcp__productboard__entities_search_entities",
                     "mcp__notion__notion-fetch",
                     "mcp__productboard__identity_get_identity"):
            with self.subTest(name=name):
                self.assertTrue(guard.is_read(name))

    def test_write_tools_flagged(self):
        for name in ("mcp__atlassian__createConfluencePage",
                     "mcp__productboard__documents_create_comment",
                     "mcp__productboard__entities_get_and_update"):
            with self.subTest(name=name):
                self.assertFalse(guard.is_read(name))

    def test_no_verb_is_write(self):
        # A tool whose name carries no verb this module knows is treated as a writer. Guessing
        # "read" for a name nobody classified is how a writer slips through.
        for name in ("mcp__atlassian__atlassianUserInfo",
                     "mcp__productboard__entities_entity_operations"):
            with self.subTest(name=name):
                self.assertFalse(guard.is_read(name))


    def test_names_that_read_like_reads_but_write(self):
        for name in ("mcp__x__get_or_upsert", "mcp__x__findAndModify", "mcp__x__run_query",
                     "mcp__github__resolve_review_thread", "mcp__x__listAndSubmit"):
            with self.subTest(name=name):
                self.assertFalse(guard.is_read(name))


class TestConnectorsThatRunToolsThroughOneName(TempDirCase):
    """Atlassian's connector reaches its less common tools with `discover` and `executeRead`.

    "Execute" is a write verb here, so both were denied during research and those reads with them.
    """

    def test_the_two_read_names_pass_while_a_run_collects(self):
        _make_run(self.runs, "x", "research")
        for name in ("mcp__atlassian__executeRead", "mcp__claude_ai_Atlassian__execute_read",
                     "mcp__atlassian__discover"):
            with self.subTest(name=name):
                self.assertTrue(guard.is_read(name))
                self.assertIsNone(guard.decide(name, self.runs))

    def test_nothing_near_them_does(self):
        _make_run(self.runs, "x", "research")
        for name in ("executeWrite", "executeDestructive", "execute", "executeReadWrite",
                     "executeReadAndUpdate", "execute_read_query", "discover_and_run",
                     "readExecute"):
            with self.subTest(name=name):
                self.assertEqual("deny", guard.decide(f"mcp__atlassian__{name}", self.runs)[0])


class TestPhaseTable(unittest.TestCase):
    def test_phase_table(self):
        self.assertEqual("deny", guard.phase_decision("interview"))
        self.assertEqual("deny", guard.phase_decision("research"))
        self.assertEqual("ask", guard.phase_decision("solutioning"))
        self.assertEqual("ask", guard.phase_decision("critique"))
        self.assertEqual("ask", guard.phase_decision("publishing"))
        self.assertIsNone(guard.phase_decision("done"))
        self.assertEqual("deny", guard.phase_decision("weird"))
        self.assertEqual("deny", guard.phase_decision(None))


class TestDecide(TempDirCase):
    WRITE = "mcp__atlassian__createConfluencePage"

    def test_no_runs_dir_passes(self):
        self.assertIsNone(guard.decide(self.WRITE, self.runs))

    def test_non_mcp_tool_passes(self):
        _make_run(self.runs, "x", "research")
        self.assertIsNone(guard.decide("Write", self.runs))

    def test_read_tool_passes_in_research(self):
        _make_run(self.runs, "x", "research")
        self.assertIsNone(guard.decide("mcp__atlassian__getJiraIssue", self.runs))

    def test_research_denies_and_names_the_run(self):
        _make_run(self.runs, "acme", "research")
        decision, reason = guard.decide(self.WRITE, self.runs)
        self.assertEqual("deny", decision)
        self.assertIn('"acme"', reason)
        self.assertIn("research", reason)
        self.assertIn("read-only until solutioning", reason)

    def test_corrupt_state_denies(self):
        _make_run(self.runs, "broken", raw="{not json")
        decision, reason = guard.decide(self.WRITE, self.runs)
        self.assertEqual("deny", decision)
        self.assertIn('"broken"', reason)

    def test_critique_asks(self):
        _make_run(self.runs, "x", "critique")
        self.assertEqual("ask", guard.decide(self.WRITE, self.runs)[0])

    def test_publishing_asks_and_names_the_run_and_the_tool(self):
        _make_run(self.runs, "x", "publishing")
        decision, reason = guard.decide(self.WRITE, self.runs)
        self.assertEqual("ask", decision)
        self.assertIn('"x" is in publishing', reason)
        self.assertIn(self.WRITE, reason)

    def test_publishing_does_not_open_another_run_still_collecting(self):
        _make_run(self.runs, "a", "publishing")
        _make_run(self.runs, "b", "research")
        self.assertEqual("deny", guard.decide(self.WRITE, self.runs)[0])

    def test_strictest_run_wins(self):
        _make_run(self.runs, "a-late", "critique")
        _make_run(self.runs, "b-early", "research")
        decision, reason = guard.decide(self.WRITE, self.runs)
        self.assertEqual("deny", decision)
        self.assertIn('"b-early"', reason)

    def test_done_run_passes(self):
        _make_run(self.runs, "x", "done")
        self.assertIsNone(guard.decide(self.WRITE, self.runs))


@unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root reads mode-000 dirs")
class TestUnreadable(TempDirCase):
    """pathlib's glob swallows PermissionError, which read a locked runs dir as an empty one."""

    WRITE = "mcp__atlassian__createConfluencePage"

    def lock(self, path):
        os.chmod(path, 0)
        self.addCleanup(os.chmod, path, 0o755)

    def test_unlistable_runs_dir_denies(self):
        _make_run(self.runs, "x", "done")
        self.lock(self.runs)
        decision, reason = guard.decide(self.WRITE, self.runs)
        self.assertEqual("deny", decision)
        self.assertIn("cannot be listed", reason)

    def test_unreadable_run_dir_denies(self):
        _make_run(self.runs, "a", "done")
        run = _make_run(self.runs, "locked", "done")
        self.lock(run)
        decision, reason = guard.decide(self.WRITE, self.runs)
        self.assertEqual("deny", decision)
        self.assertIn('"locked"', reason)

    def test_a_child_with_no_state_file_is_not_a_run(self):
        (self.runs / "notes").mkdir(parents=True)
        self.assertIsNone(guard.decide(self.WRITE, self.runs))

    def test_an_unlistable_ancestor_named_discovery_is_not_a_candidate(self):
        # Searchable but not listable: an ancestor whose contents cannot be checked for a run
        # does not make an unrelated project under it deny.
        repo = self.tmp / "discovery"
        (repo / "svc").mkdir(parents=True)
        os.chmod(repo, 0o311)
        self.addCleanup(os.chmod, repo, 0o755)
        found = [Path(os.path.realpath(str(p))) for p in guard.runs_dirs_for(repo / "svc", {})]
        self.assertNotIn(repo, found)
        res = _hook({"tool_name": self.WRITE, "tool_input": {}, "cwd": str(repo / "svc")})
        self.assertEqual("", res.stdout)

    def test_cwd_named_discovery_that_cannot_be_listed_denies(self):
        _make_run(self.runs, "x", "research")
        os.chmod(self.runs, 0o311)  # searchable, not listable
        self.addCleanup(os.chmod, self.runs, 0o755)
        res = _hook({"tool_name": self.WRITE, "tool_input": {}, "cwd": str(self.runs)})
        self.assertEqual("deny", json.loads(res.stdout)["hookSpecificOutput"]["permissionDecision"])

    def test_cwd_named_discovery_with_an_unsearchable_child_denies(self):
        _make_run(self.runs, "x", "research")
        self.lock(self.runs / "x")
        res = _hook({"tool_name": self.WRITE, "tool_input": {}, "cwd": str(self.runs)})
        out = json.loads(res.stdout)["hookSpecificOutput"]
        self.assertEqual("deny", out["permissionDecision"])
        self.assertIn('"x"', out["permissionDecisionReason"])
        # Not provably a run: the reason says it could not be checked and how to release it,
        # and does not tell the user to delete a folder that may not be a run.
        self.assertIn("could not be checked", out["permissionDecisionReason"])
        self.assertIn("start the session elsewhere", out["permissionDecisionReason"])
        self.assertNotIn("delete", out["permissionDecisionReason"])

    def test_unreadable_state_in_a_real_run_keeps_the_run_wording(self):
        run = _make_run(self.runs, "bad", "done")
        (run / "state.json").write_text("{not json", encoding="utf-8")
        decision, reason = guard.decide(self.WRITE, self.runs)
        self.assertEqual("deny", decision)
        self.assertIn("unreadable state.json", reason)
        self.assertIn("delete the run folder", reason)

    def test_cwd_named_discovery_fully_readable_without_runs_passes(self):
        (self.runs / "notes").mkdir(parents=True)
        res = _hook({"tool_name": self.WRITE, "tool_input": {}, "cwd": str(self.runs)})
        self.assertEqual("", res.stdout)

    def test_git_guard_still_applies_to_a_locked_runs_dir(self):
        _make_run(self.runs, "x", "done")
        self.lock(self.runs)
        self.assertEqual("deny", guard.git_remote_decision(
            f"git -C {self.runs}/x push", self.tmp / "elsewhere", self.runs)[0])

    def test_git_guard_applies_when_the_runs_dir_cannot_be_stat(self):
        _make_run(self.runs, "x", "done")
        self.lock(self.tmp)
        self.assertEqual("deny", guard.git_remote_decision(
            "cd discovery/x && git push", self.tmp, self.runs)[0])


class TestRunsDirFor(unittest.TestCase):
    def test_default_and_override(self):
        self.assertEqual(Path("/w/discovery"), guard.runs_dir_for("/w", {}))
        self.assertEqual(Path("/r"), guard.runs_dir_for("/w", {"DISCOVERY_RUNS_DIR": "/r"}))
        self.assertEqual(Path.home() / "r",
                         guard.runs_dir_for("/w", {"DISCOVERY_RUNS_DIR": "~/r"}))


class TestGitRemote(TempDirCase):
    def setUp(self):
        super().setUp()
        _make_run(self.runs, "x", "done")
        self.elsewhere = self.tmp / "project"
        self.elsewhere.mkdir()

    def decide(self, command, cwd=None):
        return guard.git_remote_decision(command, cwd or self.elsewhere, self.runs)

    def test_git_push_in_run_denied(self):
        result = self.decide(f"git -C {self.runs}/x push")
        self.assertIsNotNone(result)
        self.assertEqual("deny", result[0])

    def test_cd_then_push_denied(self):
        result = self.decide("cd discovery/x && git push origin main", cwd=self.tmp)
        self.assertEqual("deny", result[0])

    def test_remote_add_denied(self):
        self.assertEqual("deny", self.decide("git remote add origin git@host:o/r.git",
                                             cwd=self.runs / "x")[0])
        self.assertEqual("deny", self.decide(f"git -C {self.runs}/x remote set-url o u")[0])

    def test_config_remote_url_denied(self):
        self.assertEqual("deny", self.decide(
            f"git -C {self.runs}/x config remote.origin.url https://e.example/x.git")[0])
        self.assertEqual("deny", self.decide("git config --add remote.o.pushurl u",
                                             cwd=self.runs / "x")[0])

    def test_modern_config_subcommands(self):
        cwd = self.runs / "x"
        self.assertEqual("deny", self.decide("git config set remote.o.url u", cwd=cwd)[0])
        self.assertIsNone(self.decide("git config get remote.o.url", cwd=cwd))
        self.assertIsNone(self.decide("git config unset remote.o.url", cwd=cwd))

    def test_config_reads_on_a_run_pass(self):
        for command in ("git config --get remote.o.url", "git config --get-all remote.o.url",
                        "git config --get-regexp remote", "git config -l",
                        "git config remote.o.url", "git config --unset remote.o.url",
                        "git config --file f remote.o.url", "git config remote.o.url --file f",
                        "git config --global --get remote.o.url"):
            with self.subTest(command=command):
                self.assertIsNone(self.decide(command, cwd=self.runs / "x"))

    def test_config_writes_on_a_run_still_deny(self):
        for command in ("git config remote.o.url u", "git config --add remote.o.pushurl u",
                        "git config --replace-all remote.o.url u",
                        "git config --global remote.o.url u",
                        "git config --file f remote.o.url u",
                        "git config remote.o.url u --file f"):
            with self.subTest(command=command):
                self.assertEqual("deny", self.decide(command, cwd=self.runs / "x")[0])

    def test_one_off_remote_override_push_denied(self):
        for command in ("git -c remote.o.url=u push o", "git --config-env=remote.o.url=V push"):
            with self.subTest(command=command):
                self.assertEqual("deny", self.decide(command, cwd=self.runs / "x")[0])

    def test_other_config_passes(self):
        self.assertIsNone(self.decide(f"git -C {self.runs}/x config user.name someone"))
        self.assertIsNone(self.decide("git config remote.origin.url u"))

    def test_bundle_denied_from_inside_a_run(self):
        self.assertEqual("deny", self.decide("git bundle create /tmp/b --all",
                                             cwd=self.runs / "x")[0])

    def test_relative_dash_c_resolves_against_cwd(self):
        self.assertEqual("deny", self.decide("git -C discovery/x push", cwd=self.tmp)[0])

    def test_cd_without_slash_is_tracked(self):
        self.assertEqual("deny", self.decide("cd discovery; cd x; git push", cwd=self.tmp)[0])

    def test_push_from_the_runs_dir_itself_passes(self):
        # The runs dir is not a run repo; only a folder holding a run is.
        self.assertIsNone(self.decide("cd discovery; git push", cwd=self.tmp))
        self.assertIsNone(self.decide("git push origin main", cwd=self.runs))

    def test_text_naming_a_non_run_passes(self):
        (self.runs / "notes").mkdir()
        self.assertIsNone(self.decide("pushd discovery/notes && git push", cwd=self.tmp))
        self.assertIsNone(self.decide("git push 'unterminated discovery/notes", cwd=self.tmp))

    def test_text_naming_a_run_denies(self):
        self.assertEqual("deny", self.decide("pushd discovery/x && git push", cwd=self.tmp)[0])

    def test_unresolvable_text_denies_only_when_a_run_exists(self):
        self.assertEqual("deny", self.decide('pushd "$D"/discovery/x && git push',
                                             cwd=self.tmp)[0])
        _make_run(self.runs, "x", "done")
        for name in ("state.json", "ost.json", "evidence.json"):
            (self.runs / "x" / name).unlink()
        self.assertIsNone(self.decide('pushd "$D"/discovery/x && git push', cwd=self.tmp))

    def test_unparseable_segment_falls_back_to_text(self):
        self.assertEqual("deny", self.decide("git -C discovery/x push 'unterminated",
                                             cwd=self.tmp)[0])

    def test_git_push_elsewhere_passes(self):
        self.assertIsNone(self.decide("git push origin main"))
        self.assertIsNone(self.decide("git -C /some/other/repo push"))

    def test_harmless_git_in_run_passes(self):
        self.assertIsNone(self.decide(f"git -C {self.runs}/x commit -m push"))
        self.assertIsNone(self.decide("git remote -v", cwd=self.runs / "x"))

    def test_non_git_bash_passes(self):
        self.assertIsNone(self.decide("ls discovery/x && echo push", cwd=self.tmp))

    def test_no_runs_dir_passes(self):
        shutil.rmtree(self.runs)
        self.assertIsNone(self.decide("cd discovery/x && git push", cwd=self.tmp))


def _hook(payload, env_extra=None, python=None):
    env = {k: v for k, v in os.environ.items()
           if k not in ("DISCOVERY_RUNS_DIR", "CLAUDE_PROJECT_DIR")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.update(env_extra or {})
    return subprocess.run([python or sys.executable, str(HOOK)], input=json.dumps(payload),
                          capture_output=True, text=True, env=env, cwd=str(REPO))


class TestHookCLI(TempDirCase):
    def test_hook_cli_emits_deny_json(self):
        _make_run(self.runs, "x", "research")
        res = _hook({"tool_name": "mcp__a__createPage", "tool_input": {}, "cwd": str(self.tmp)})
        self.assertEqual(0, res.returncode, res.stderr)
        out = json.loads(res.stdout)["hookSpecificOutput"]
        self.assertEqual("PreToolUse", out["hookEventName"])
        self.assertEqual("deny", out["permissionDecision"])
        self.assertIn('"x"', out["permissionDecisionReason"])

    def test_hook_cli_silent_for_reads(self):
        _make_run(self.runs, "x", "research")
        res = _hook({"tool_name": "mcp__a__getPage", "tool_input": {}, "cwd": str(self.tmp)})
        self.assertEqual(0, res.returncode, res.stderr)
        self.assertEqual("", res.stdout)

    def test_hook_silent_outside_runs(self):
        res = _hook({"tool_name": "mcp__a__createPage", "tool_input": {}, "cwd": str(self.tmp)})
        self.assertEqual(0, res.returncode, res.stderr)
        self.assertEqual("", res.stdout)

    def test_hook_honours_runs_dir_override(self):
        elsewhere = self.tmp / "runs-elsewhere"
        _make_run(elsewhere, "x", "interview")
        res = _hook({"tool_name": "mcp__a__createPage", "tool_input": {}, "cwd": str(self.tmp)},
                    env_extra={"DISCOVERY_RUNS_DIR": str(elsewhere)})
        self.assertEqual("deny", json.loads(res.stdout)["hookSpecificOutput"]["permissionDecision"])

    def test_hook_cli_bash_deny_json(self):
        _make_run(self.runs, "x", "done")
        res = _hook({"tool_name": "Bash", "tool_input": {"command": "cd discovery/x && git push"},
                     "cwd": str(self.tmp)})
        self.assertEqual(0, res.returncode, res.stderr)
        self.assertEqual("deny", json.loads(res.stdout)["hookSpecificOutput"]["permissionDecision"])

    def test_hook_error_denies_rather_than_failing_open(self):
        _make_run(self.runs, "x", "research")
        for payload in ({"tool_name": "mcp__a__createPage", "cwd": 123},
                        {"tool_name": "Bash", "tool_input": {"command": "git push"}, "cwd": 123}):
            with self.subTest(tool=payload["tool_name"]):
                res = _hook(payload)
                self.assertEqual(0, res.returncode, res.stderr)
                out = json.loads(res.stdout)["hookSpecificOutput"]
                self.assertEqual("deny", out["permissionDecision"])
                self.assertIn("product-discovery hook error", out["permissionDecisionReason"])

    def test_hook_error_on_a_read_still_passes(self):
        res = _hook({"tool_name": "mcp__a__getPage", "cwd": 123})
        self.assertEqual(0, res.returncode, res.stderr)
        self.assertEqual("", res.stdout)

    def test_hook_silent_on_garbage_stdin(self):
        res = subprocess.run([sys.executable, str(HOOK)], input="not json",
                             capture_output=True, text=True)
        self.assertEqual(0, res.returncode, res.stderr)
        self.assertEqual("", res.stdout)


class TestRunsDirCandidates(TempDirCase):
    """The hook used to look only at `cwd/discovery`, so a session started inside a run, or
    inside the runs directory itself, saw no runs and let every write and push through."""

    WRITE = "mcp__atlassian__createConfluencePage"

    def setUp(self):
        super().setUp()
        self.project = self.tmp / "proj"
        self.runs = self.project / "discovery"
        self.run = _make_run(self.runs, "acme", "research")

    def candidates(self, cwd, env=None):
        return [Path(os.path.realpath(str(p))) for p in guard.runs_dirs_for(cwd, env or {})]

    def test_default_is_first(self):
        self.assertEqual(self.runs, self.candidates(self.project)[0])
        self.assertEqual(Path("/r"), guard.runs_dirs_for("/w", {"DISCOVERY_RUNS_DIR": "/r"})[0])

    def test_inside_a_run_finds_its_runs_dir(self):
        self.assertIn(self.runs, self.candidates(self.run))
        self.assertIn(self.runs, self.candidates(self.run / "evidence"))

    def test_the_runs_dir_itself(self):
        self.assertIn(self.runs, self.candidates(self.runs))

    def test_custom_named_runs_dir_found_through_a_run(self):
        custom = self.tmp / "my-runs"
        run = _make_run(custom, "r", "interview")
        self.assertIn(custom, self.candidates(run))

    def test_a_state_json_without_a_phase_is_not_a_run(self):
        other = self.tmp / "app"
        other.mkdir()
        (other / "state.json").write_text('{"redux": 1}', encoding="utf-8")
        self.assertNotIn(self.tmp, self.candidates(other))

    def test_a_state_json_with_a_phase_alone_is_not_a_run(self):
        other = self.tmp / "app"
        (other / "src").mkdir(parents=True)
        (other / "state.json").write_text('{"phase": "build"}', encoding="utf-8")
        self.assertNotIn(self.tmp, self.candidates(other / "src"))

    def test_a_folder_named_discovery_without_runs_is_not_a_candidate(self):
        repo = self.tmp / "work" / "discovery"
        (repo / "svc").mkdir(parents=True)
        (repo / "svc" / "state.json").write_text("{}", encoding="utf-8")
        self.assertNotIn(repo, self.candidates(repo))
        self.assertNotIn(repo, self.candidates(repo / "svc"))

    def test_a_folder_named_discovery_with_a_run_is_a_candidate(self):
        self.assertIn(self.runs, self.candidates(self.runs / "acme"))
        (self.runs / "notes").mkdir()
        self.assertIn(self.runs, self.candidates(self.runs / "notes"))

    def test_a_run_with_invalid_state_still_names_its_runs_dir(self):
        custom = self.tmp / "my-runs"
        run = _make_run(custom, "r", raw="{not json")
        self.assertIn(custom, self.candidates(run))

    def test_project_dir_env(self):
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        self.assertIn(self.runs,
                      self.candidates(elsewhere, {"CLAUDE_PROJECT_DIR": str(self.project)}))

    def test_deduplicated(self):
        found = self.candidates(self.project, {"CLAUDE_PROJECT_DIR": str(self.project)})
        self.assertEqual(len(found), len(set(found)))


class TestHookCwdAnywhere(TempDirCase):
    WRITE = "mcp__a__createPage"

    def setUp(self):
        super().setUp()
        self.project = self.tmp / "proj"
        self.runs = self.project / "discovery"
        self.run = _make_run(self.runs, "acme", "research")

    def decision(self, res):
        self.assertEqual(0, res.returncode, res.stderr)
        if not res.stdout:
            return None
        return json.loads(res.stdout)["hookSpecificOutput"]["permissionDecision"]

    def test_cwd_is_a_run_in_research(self):
        res = _hook({"tool_name": self.WRITE, "tool_input": {}, "cwd": str(self.run)})
        self.assertEqual("deny", self.decision(res))
        res = _hook({"tool_name": "Bash", "cwd": str(self.run), "tool_input": {
            "command": "git remote add origin git@host:o/r.git && git push -u origin main"}})
        self.assertEqual("deny", self.decision(res))

    def test_cwd_is_the_runs_dir(self):
        res = _hook({"tool_name": self.WRITE, "tool_input": {}, "cwd": str(self.runs)})
        self.assertEqual("deny", self.decision(res))
        res = _hook({"tool_name": "Bash", "tool_input": {"command": "git -C acme push"},
                     "cwd": str(self.runs)})
        self.assertEqual("deny", self.decision(res))

    def test_project_dir_set_and_cwd_elsewhere(self):
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        res = _hook({"tool_name": self.WRITE, "tool_input": {}, "cwd": str(elsewhere)},
                    env_extra={"CLAUDE_PROJECT_DIR": str(self.project)})
        self.assertEqual("deny", self.decision(res))

    def test_custom_runs_dir_override_and_cwd_inside_a_run(self):
        custom = self.tmp / "my-runs"
        run = _make_run(custom, "r", "interview")
        res = _hook({"tool_name": self.WRITE, "tool_input": {}, "cwd": str(run)})
        self.assertEqual("deny", self.decision(res))

    def test_strictest_across_candidates(self):
        # cwd/discovery holds a finished run; the project dir's runs dir holds one in research.
        other = self.tmp / "other"
        _make_run(other / "discovery", "old", "done")
        res = _hook({"tool_name": self.WRITE, "tool_input": {}, "cwd": str(other)},
                    env_extra={"CLAUDE_PROJECT_DIR": str(self.project)})
        self.assertEqual("deny", self.decision(res))

    def test_no_candidates_pass_through(self):
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        res = _hook({"tool_name": self.WRITE, "tool_input": {}, "cwd": str(elsewhere)})
        self.assertIsNone(self.decision(res))
        res = _hook({"tool_name": "Bash", "tool_input": {"command": "git push"},
                     "cwd": str(elsewhere)})
        self.assertIsNone(self.decision(res))


class TestIsRunDir(TempDirCase):
    """One marker everywhere: a run is a folder holding state.json, ost.json and
    evidence.json, which scaffold_run.py always writes. What state.json says does not matter."""

    def test_three_files_make_a_run(self):
        self.assertTrue(guard.is_run_dir(_make_run(self.runs, "x", "research")))

    def test_invalid_or_phaseless_state_is_still_a_run(self):
        self.assertTrue(guard.is_run_dir(_make_run(self.runs, "bad", raw="{not json")))
        self.assertTrue(guard.is_run_dir(_make_run(self.runs, "nophase", raw="{}")))

    def test_state_json_alone_is_not_a_run(self):
        other = self.tmp / "app"
        other.mkdir()
        (other / "state.json").write_text('{"phase": "research"}', encoding="utf-8")
        self.assertFalse(guard.is_run_dir(other))

    def test_missing_or_file_path_is_not_a_run(self):
        self.assertFalse(guard.is_run_dir(self.tmp / "absent"))
        f = self.tmp / "file.txt"
        f.write_text("x", encoding="utf-8")
        self.assertFalse(guard.is_run_dir(f))

    def test_decide_ignores_children_that_are_not_runs(self):
        other = self.runs / "svc"
        other.mkdir(parents=True)
        (other / "state.json").write_text("{}", encoding="utf-8")
        self.assertIsNone(guard.decide("mcp__a__createPage", self.runs))


class TestNoRunNoGuard(TempDirCase):
    """An ordinary project with no discovery run must see nothing from this hook."""

    WRITE = "mcp__a__createPage"
    PUSH = "git push origin main"

    def decision(self, tool, cwd, command=None, env=None):
        payload = {"tool_name": tool, "cwd": str(cwd),
                   "tool_input": {"command": command} if command else {}}
        res = _hook(payload, env_extra=env)
        self.assertEqual(0, res.returncode, res.stderr)
        if not res.stdout:
            return None
        return json.loads(res.stdout)["hookSpecificOutput"]["permissionDecision"]

    def both(self, cwd, env=None):
        return (self.decision(self.WRITE, cwd, env=env),
                self.decision("Bash", cwd, command=self.PUSH, env=env))

    def test_a_repo_named_discovery_with_no_runs(self):
        repo = self.tmp / "discovery"
        (repo / "src").mkdir(parents=True)
        self.assertEqual((None, None), self.both(repo))
        self.assertEqual((None, None), self.both(repo / "src"))

    def test_a_repo_under_a_folder_named_discovery_with_a_phaseless_state(self):
        svc = self.tmp / "x" / "discovery" / "svc"
        svc.mkdir(parents=True)
        (svc / "state.json").write_text('{"redux": true}', encoding="utf-8")
        self.assertEqual((None, None), self.both(svc))

    def test_a_project_root_with_a_build_phase_state(self):
        root = self.tmp / "app"
        (root / "src").mkdir(parents=True)
        (root / "state.json").write_text('{"phase": "build"}', encoding="utf-8")
        self.assertEqual((None, None), self.both(root / "src"))
        self.assertEqual((None, None), self.both(root))

    def test_a_real_run_in_research_denies_both(self):
        run = _make_run(self.tmp / "my-runs", "acme", "research")
        self.assertEqual(("deny", "deny"), self.both(run))

    def test_a_run_with_invalid_state_denies(self):
        run = _make_run(self.tmp / "my-runs", "acme", raw="{not json")
        self.assertEqual(("deny", "deny"), self.both(run))
        self.assertEqual("deny", self.decision(self.WRITE, self.tmp,
                                               env={"DISCOVERY_RUNS_DIR": str(self.tmp / "my-runs")}))

    def test_a_sibling_of_a_run_may_push_but_not_write(self):
        runs = self.tmp / "proj" / "discovery"
        _make_run(runs, "acme", "research")
        sibling = runs / "notes"
        sibling.mkdir()
        self.assertEqual(("deny", None), self.both(sibling))


class TestReleaseHint(TempDirCase):
    WRITE = "mcp__atlassian__createConfluencePage"

    def test_deny_names_the_state_file_and_how_to_release(self):
        run = _make_run(self.runs, "acme", "research")
        _, reason = guard.decide(self.WRITE, self.runs)
        self.assertIn("to release, set phase to done in "
                      f"{run / 'state.json'} or delete the run folder", reason)

    def test_unknown_phase_deny_also_names_it(self):
        run = _make_run(self.runs, "odd", "weird")
        _, reason = guard.decide(self.WRITE, self.runs)
        self.assertIn(str(run / "state.json"), reason)


class TestHookFiles(unittest.TestCase):
    def test_hook_files_are_py38_syntax(self):
        for path in (GUARD, HOOK):
            with self.subTest(path=path.name):
                ast.parse(path.read_text(encoding="utf-8"), filename=str(path),
                          feature_version=(3, 8))

    def test_hook_imports_only_guard_from_the_library(self):
        for path in (GUARD, HOOK):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module and "discovery_lib" in node.module:
                    self.assertEqual(["guard"], [a.name for a in node.names], path.name)
                if isinstance(node, ast.ImportFrom) and node.level:
                    self.fail(f"{path.name} uses a relative import")

    @unittest.skipUnless(Path("/usr/bin/python3").is_file(), "no system python3")
    def test_hook_runs_on_the_system_python(self):
        """Stock macOS ships 3.9; the hook must start there, not only parse."""
        version = subprocess.run(["/usr/bin/python3", "-c", "import sys;print(sys.version_info[:2] < (3, 10))"],
                                 capture_output=True, text=True).stdout.strip()
        if version != "True":
            self.skipTest("system python3 is 3.10+; nothing older to prove against")
        with tempfile.TemporaryDirectory() as tmp:
            _make_run(Path(tmp) / "discovery", "x", "research")
            res = _hook({"tool_name": "mcp__a__createPage", "cwd": tmp}, python="/usr/bin/python3")
            self.assertEqual(0, res.returncode, res.stderr)
            self.assertEqual("deny",
                             json.loads(res.stdout)["hookSpecificOutput"]["permissionDecision"])
            res = _hook({"tool_name": "Bash", "tool_input": {"command": "git -C discovery/x push"},
                         "cwd": tmp}, python="/usr/bin/python3")
            self.assertEqual("deny",
                             json.loads(res.stdout)["hookSpecificOutput"]["permissionDecision"])

    def test_hooks_json_wires_both_matchers(self):
        doc = json.loads(HOOKS_JSON.read_text(encoding="utf-8"))
        entries = doc["hooks"]["PreToolUse"]
        self.assertEqual({"mcp__.*", "^Bash$"}, {e["matcher"] for e in entries})
        for entry in entries:
            self.assertEqual([{"type": "command",
                               "command": 'python3 "${CLAUDE_PLUGIN_ROOT}/hooks/write_guard.py"'}],
                             entry["hooks"])


class TestBlockingRuns(TempDirCase):
    """What stands between a finished run and a post, named before the PM is asked anything."""

    def test_only_runs_whose_phase_denies_are_named(self):
        for slug, phase in (("a", "research"), ("b", "interview"), ("c", "solutioning"),
                            ("d", "done")):
            _make_run(self.runs, slug, phase)
        _make_run(self.runs, "e", raw="not json")
        self.assertEqual([("a", "research"), ("b", "interview"), ("e", "unreadable")],
                         guard.blocking_runs(self.tmp, {}))

    def test_no_runs_folder_blocks_nothing(self):
        self.assertEqual([], guard.blocking_runs(self.tmp, {}))


if __name__ == "__main__":
    unittest.main()
