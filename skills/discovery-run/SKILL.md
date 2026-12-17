---
name: discovery-run
description: Run an automated Product Discovery — interview the PM to frame a measurable outcome, dispatch parallel feedback and market research agents, build an evidence-cited Opportunity Solution Tree, and produce a red-teamed prioritisation recommendation. Use when a PM wants to start, resume, or continue a product discovery, take a quick first look at a topic, publish a finished summary to Confluence or Notion, or run the plugin's demo.
allowed-tools: Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/*")
---

# Discovery Run (master)

Orchestrates a full discovery. Runs in the PM's session because it must interview and gate.

**Environment:** the plugin root is `${CLAUDE_PLUGIN_ROOT}`; it holds the scripts and schemas. Write it literally in
every command, as the examples below do — it is substituted in skill text and is not an
environment variable the shell can see. Reference files under `references/` use the same
form: read `${CLAUDE_PLUGIN_ROOT}` in references as the plugin root you resolved here.
Runs live in `./discovery/<slug>` under the session's working directory; the optional
`$DISCOVERY_RUNS_DIR` replaces `./discovery`. Each run is its own git repo. `$RUN` below means
that run's folder.

**Subagents get the resolved path.** The variable is substituted only in skill text, so when you
dispatch a subagent, give it the plugin root as the absolute path you resolved, never the
variable, wherever the dispatch mentions a script or schema. Also tell it to read
`${CLAUDE_PLUGIN_ROOT}` in any reference file as that absolute path.

**Subagents are told they are in a run.** Start every dispatch with the run's `slug` and the absolute
path of `$RUN`. Five of the skills also work without a run, and one that is given neither answers in
prose, saves nothing, and looks as if it had finished.

## Start or resume

**If this session has no tool that starts a subagent, stop before creating anything.** That is the
case in a claude.ai chat. Say that the full run needs Claude Code, because it gives research, critique
and audit to separate agents and guards your connected tools while it collects. Then name the five
skills that work here on pasted or uploaded material: feedback, market research, solution, critique
and summary.

1. If the PM named an existing slug, or a run folder matches their topic, read `state.json` and
   follow [references/gates.md](references/gates.md) resume rules. Say where things stand. Asking for
   the demo is not resuming one: see [references/quick-mode.md](references/quick-mode.md). If they
   asked to publish a finished run, follow [references/publishing.md](references/publishing.md).
2. **If they asked for a quick run or the demo**, scaffold it as
   [references/quick-mode.md](references/quick-mode.md) says, and follow that page wherever it
   differs from this one. The same page applies when you resume a run whose `state.json` has
   `"mode": "quick"`, and when the PM asks to continue one as a full run.
3. Otherwise scaffold the run — slug is lowercase letters, digits and hyphens:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/scaffold_run.py" <slug>
   ```

   It creates the run's folders and its three starting files, makes the run a git repo of its
   own with a first commit, and refuses a slug that already exists. It prints the run's path:
   that is `$RUN`. If it prints a warning on stderr, relay it to the PM.

   `inbox/local` is the drop folder: it is where the PM puts arbitrary input files, and it is
   created empty so there is somewhere to put them before anyone asks. Nothing reads a file
   there until the input manifest declares it.

   The starting files are `state.json` (`phase: "interview"`, `awaiting: "gate-1"`,
   `iterations_used: 0`, `iterations_max: 2`, `input_files_dispatched: {}`), an empty `ost.json`
   with `outcome.id: "OUT-1"` and empty `opportunities` / `solutions` / `assumptions` arrays, and
   `evidence.json` as `{"records": [], "inference": []}`. Do not write them again.

## Phase 1 — interview (→ Gate 1)

1. Read the PM's brief document and chat context. **If the PM has no brief, offer the template**,
   [references/brief-template.md](references/brief-template.md), and let them choose: either copy
   it to `$RUN/brief.md` for them to fill in, or fill it with them through Q&A, writing their
   answers into `$RUN/brief.md`. Anything they cannot answer is written as "unknown", never
   guessed.

   **Ask one question at a time**, one template field per message: ask it, wait for the answer,
   write it into `$RUN/brief.md`, then ask the next. Never list several questions in one
   message, not even the fields of one section. A PM handed six questions at once answers the
   easy ones and skips the rest. The same holds for every question you put to the PM in this
   phase, outcome framing included.

   On a quick run, ask the six questions in
   [references/quick-mode.md](references/quick-mode.md) instead of every template field.
2. Follow [references/outcome-framing.md](references/outcome-framing.md). **Do not proceed to
   research with a solution-shaped root** unless the PM insists after being told why.
3. Seed the tree: opportunities you can already justify, each with evidence or
   `unsupported: true`. Set `outcome.statement` and `outcome.metric`.

   **Give `outcome` and every seeded opportunity a `label`**, under the rule in Phase 2 step 2.
   It applies from the first write: `outcome.statement` is a sentence and the diagram box is
   not, so `OUT-1` needs one as much as any opportunity does.
4. Probe access per source: check `$RUN/inbox/<source>/` for exports, check for REST tokens in
   the environment, and make one cheap call per MCP-backed source to confirm it answers. Record
   results in `state.json.source_access`. Report unreachable sources — never fall back silently.
   You do not check write protection: the plugin's PreToolUse hook enforces it. While this run's
   `state.json` says `interview` or `research`, the hook denies every MCP tool that is not plainly
   a read; from `solutioning` on it asks the PM before each one. So `phase` in `state.json` is not
   bookkeeping — set it exactly where this skill says to.
   If the hook denies a probe, the tool's name did not read as a read (it names no verb such as
   get, list, search or fetch); probe with one that does.

   **Do not stop at the sources you know by name.** Also list the tools in your session whose names
   begin with `mcp__`, group them by server, keep the servers that expose a read tool, and
   propose each one to the PM at Gate 1 as a candidate source; only the ones the PM confirms are
   used. The procedure is in
   [`discovery-feedback/references/sources/any-mcp.md`](../discovery-feedback/references/sources/any-mcp.md).

   **Cap every probe at one result** — `maxResults: 1` on Jira, `limit: 1` on Confluence, and
   the narrowest `fields` the tool allows. A probe answers one question, *does this connector
   respond*, and a single row answers it as well as fifty. Uncapped probes overflowed on both
   Atlassian sources on past runs, and narrow fields alone did not prevent it:
   the Jira probe overflowed **with** a four-field list, because the cost was in the row count.
   The collectors' `fields` rule does not protect you here — it lives in their adapters, and
   this call is yours.
5. **Offer the input manifest.** Run:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/manifest_skeleton.py" <slug>
   ```

   It prints the manifest with a stub for every file in `$RUN/inbox/local/` not yet declared, and
   it **never writes** — it prints to stdout and the saving is yours. Show the PM the stubs and ask
   them to fill in `step`, `what_it_is`, `date` and `placed`, then save the result to
   `$RUN/input-manifest.json`. All four are required and a stub left unfilled fails validation, by
   design: a file collected under a default is the failure the manifest exists to prevent.

   `placed` is the day the PM put the file in the folder, and it becomes the record's
   `export_date` — which the gate uses to report snapshot age. It is not the day the material was
   created; that is `date`, and on a year-old transcript dropped today the two are far apart.

   **`what_it_is` says what a file IS, never what it shows.** If the PM writes "customer
   complaints about slow checkout", ask them to rewrite it as "call transcript, Acme, 2026-05-14".
   A description of findings arrives before the evidence and reads as fact, and whatever it
   asserts will tend to come back as one.

   **A file in the folder but not in the manifest is not read.** That is the PM's decision to
   make and the flow does not second-guess it — but say so out loud at the gate, naming the files,
   so it is a decision rather than an oversight.

6. Agree scope: which sources, which terms, what is out of scope.
7. **Validate before gating**, so the manifest is checked before anything collects against it:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/validate_run.py" <slug>
   ```

   It must exit 0. A run at this point has no records and no opportunities, so what it actually
   checks here is the outcome's metric and the manifest — which is the pair Gate 1 exists to
   settle. Leaving it to Gate 2 means collectors have already run against unfilled stubs, and the
   fragments they wrote have to be thrown away rather than corrected.

8. **Check the brief, then Gate 1.** Run:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/brief_check.py" "<run path>/brief.md"
   ```

   It prints `MISSING: <section>` for each required section the brief lacks (decision this
   informs, problem, product context, outcome, scope, evidence plan) and exits 1. Name each one
   to the PM before asking for approval. If it exits 2 the brief could not be read: report the
   error and ask the PM for a corrected path. If the PM declines to give one, tell them the brief
   was not checked, then gate.
   Without a Product context the solution and critique steps have no docs or constraints to
   ground against, so say that plainly.

   **Gate 1.**

## Phase 2 — research (parallel)

**First, re-offer the skeleton.** Re-run `manifest_skeleton.py` and show the PM any new stubs.
Files dropped since Gate 1 are the normal case in round 2 — the usual reason to drop a file is a
gap the previous round exposed. Fill and save them as at Gate 1 before dispatching.

Dispatch subagents concurrently — one Agent call per source and per research area, **all in one
message**, each with the `slug` and `$RUN`:

- Per in-scope feedback source: `discovery-feedback` with `slug`, `outcome`, `terms`, `source`,
  `access_mode`, `round`
- Per research area: `discovery-market-research` with `slug`, `outcome`, `terms`, `area`, `round`
- Per manifest entry, in the same message as the rest:
  - `step: "feedback"` → `discovery-feedback` with `slug`, the entry and `access_mode: "file"`
  - `step: "market_research"` → `discovery-market-research` with `slug` and the entry
  - `step: "solutioning"` → `discovery-solution` with `mode: "ingest"` and the entry

  Pass the entry's **1-based position in the manifest's `files` array** along with it. The
  collector needs it for the fragment filename (`local-<nn>-<slug>-r<round>.json`) and cannot
  derive it from the entry alone. Two files whose names slug alike would otherwise write one
  fragment path, and the second would overwrite the first with nothing downstream able to
  notice.

  Batch several files into one call only when they are small and share a step and a source.
  **Dispatch only entries that are new or changed since the last round** — compare each against
  `state.json.input_files_dispatched`, which records the entry as dispatched:

  ```json
  "input_files_dispatched": {
    "acme-call.txt": {"rounds": [1], "entry": { ...the entry as dispatched... }}
  }
  ```

  A new filename, or any field differing from the recorded entry, means dispatch. This detects the
  PM changing what they said about a file, which is what should trigger a re-read. It does not
  detect the file's bytes changing under an unchanged entry — a known limit, accepted with the
  no-retention decision. **Write the record after the collector returns, not before**: an entry
  marked dispatched for a subagent that failed is one no later round will retry.

`round` is `iterations_used + 1`. Pass
`${CLAUDE_PLUGIN_ROOT}/schema/evidence-record.schema.json` as the structured-output schema so returns
are valid by construction. Do **not** set a model or effort override — subagents inherit the
session model, because loose paraphrasing in a collector produces citations that do not support
their claims. Each writes a fragment and returns a manifest. Then:

1. Merge fragments following [references/merge-and-check.md](references/merge-and-check.md).
   While reading each fragment, copy its `sources_failed` entries into
   `state.json.sources_failed`. The merge does **not** carry that field into `evidence.json`, so
   the fragments are the only place it exists and they are not read again — without this step the
   rule below about reporting gaps has nothing to report from, and the summary's evidence
   appendix says "not recorded" for every run.
2. Update `ost.json`: add opportunities the evidence supports, citing `EV-` ids. Reuse existing
   ids for existing nodes — **never renumber**. Dedup against nodes already present.

   **Write a `label` on every node whose own text is longer than the diagram box.** `ost.md` is
   the diagram the PM is shown at every gate, and a box it cannot fit ends in an ellipsis —
   a node whose title arrives cut in half is a node nobody approved. `label` is the short title
   the box shows instead; the full `need` is still printed underneath it. Write a title, not the
   first sixty characters of the sentence.

   **The limit is 60 characters, and 56 for an opportunity carrying `unsupported: true`** — that
   one shares its box with the `[!] ` marker the renderer draws in front of it. A label over the
   limit is refused too (`LABEL_TOO_LONG`): it would be truncated exactly like the text it exists
   to replace. Both numbers are `validate.py`'s, and `validate_run.py` reports a node that needs
   a label and has none as `MISSING_SHORT_LABEL` — an error, so Gate 2 cannot be reached without
   it.
3. Regenerate `ost.md` per the rendering section of that reference.
4. Run the integrity checklist. Fix errors before gating.
5. Draw the precision sample with `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/audit_sample.py" <slug> --stage gate-2 --json` and
   dispatch `discovery-audit` with it, as a subagent that collected none of it. Pass
   `${CLAUDE_PLUGIN_ROOT}/schema/audit.schema.json` as the structured-output schema. Save what it
   returns as `$RUN/audit-gate-2.json`.
6. Dispatch both skills in `mode: synthesis` to write `feedback.md` and `market-research.md`.
   Market research also returns its "genuinely behind" findings as structured gaps matching
   `${CLAUDE_PLUGIN_ROOT}/schema/market-gaps.schema.json`. Assign the `GAP-` ids yourself, as you do
   every other id, and write `$RUN/market-gaps.json`.
7. For each gap, record where it went: the `OPP-` id it became, or a `declined_reason`. Do this
   as you add opportunities, not later — a gap you leave undisposed fails the next gate
   (`UNDISPOSED_GAP`), which is the point. The largest gap market research
   found on one past run reached no opportunity; nothing asked where it went.
8. **Put the outcome back to the PM** — the one thing framed before any evidence existed, and
   until now the one thing nothing ever re-asked:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/gate2_outcome.py" <slug>
   ```

   Keep, amend or reframe. Record their answer in `state.json` as `outcome_confirmed`, holding
   the statement and metric **verbatim** rather than a boolean, and the round they answered in —
   see [references/gates.md](references/gates.md). `validate_run.py` raises
   `OUTCOME_NOT_CONFIRMED` once solutioning starts without it, and again if the outcome is edited
   afterwards or a further round runs.
9. Commit the run repo — `git -C`, never `cd`, per the commit section of
   [references/merge-and-check.md](references/merge-and-check.md).
10. **Gate 2** — present the audit result and any unreachable records as a click-list for the PM.
    A quick run offers no further round.

## Phase 3 — solutioning (→ Gate 3)

Set `phase: "solutioning"` in `state.json` first. From here a write to a source is possible again,
and the plugin's hook asks the PM before each one.

1. Dispatch `discovery-solution` in `mode: sketch`. Merge sketches into `ost.json` as
   `depth: "sketch"` solutions — **carrying each sketch's `label` across with its `summary`**,
   and writing one yourself for any sketch that arrived without one. The rule is the one in
   Phase 2 step 2 and the limit for a solution is the full **60 characters**: the `[!] ` marker
   is drawn on opportunity boxes only, so no solution is ever charged for it. A sketch `summary`
   runs to 300 characters by contract, so most of them need a label and `MISSING_SHORT_LABEL`
   fails Gate 3 for every one that does not have it. Also **write the returned
   `capability_questions` array to
   `$RUN/capability-questions.json`** — the array as returned, each entry keeping its `question`
   and its `would_change`.

   `would_change` is load-bearing and not prose for the reader: `gate3_questions.py` finds the
   `OPP-` ids in it to decide which questions bear on a candidate. A question whose
   `would_change` names no opportunity appears under no candidate, and the helper reports those
   separately rather than dropping them.

   Write the file even when the array is empty. It is the file the next step reads, and a missing
   one makes the helper exit 2 — at which point Gate 3 falls back on the doubts the sketches
   happened to admit, which filters on the wrong attribute. These are also the run's
   iteration triggers, so they reach Gate 2 on any later round.
2. Re-render, run the checklist, commit (`git -C`, see
   [references/merge-and-check.md](references/merge-and-check.md)). **Gate 3.** A quick run
   recommends one bet, as [references/quick-mode.md](references/quick-mode.md) defines it.
3. When the PM settles the shortlist, write it to `state.json` as **an array of solution ids and
   nothing else** — `"shortlist": ["SOL-1", "SOL-4"]`. Commentary goes in a sibling
   `shortlist_note`: who decided, why it differs from your recommendation, what the design pass
   must resolve. Keep writing that — it is worth having — but not in `shortlist` itself, because
   `audit_sample.py` matches this value against solution ids, and a rich object there matches its
   own keys, draws an empty precision sample, and reports the recommendation's own evidence as
   severed from the decision. Also **record a `disposition` on every opportunity in `ost.json`** —
   `shortlisted`, `runner_up`, `owned_elsewhere`, `declined` or `not_shortlisted`. Add a
   `disposition_note` where the reason is not obvious from the id.
   Every opportunity gets one, including the ordinary ones: an opportunity nobody wrote a
   disposition for is indistinguishable from one nobody considered. This is the moment the
   decision exists, and from here `validate_run.py` fails without it (`MISSING_DISPOSITION`).
4. Dispatch `discovery-solution` in `mode: design` with the shortlist. It writes `solutions.md`;
   you add assumptions to `ost.json` with exactly one flagged riskiest.

## Phase 4 — critique and summary

Set `phase: "critique"` in `state.json` first.

1. Draft the recommendation internally.
2. Dispatch `discovery-critique` as a fresh subagent with the `slug`, `$RUN` and the draft. It has no part in producing
   it. Write the object it returns to `$RUN/critique.json` and render it:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/render_critique.py" <slug>
   ```

   The returned object is the document. `critique.md` is generated from the returned object, never
   free prose an agent invents, because free prose left the PM unable to say what the skill was for.
3. Draw `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/audit_sample.py" <slug> --stage summary --json` and dispatch `discovery-audit`.
   Save what it returns as `$RUN/audit-summary.json`: on a full run `render_summary.py --check`
   fails without it (`SUMMARY_AUDIT_MISSING`). A quick run skips this step.
   This draw is the recommendation's own evidence, plus a full scan of records the tree cites
   only through declined nodes. Amend the draft on what it finds, and carry unreachable records
   to the PM rather than scoring them as passed.
4. Render the summary frame **before** dispatching, so the agent writes into it rather than
   inventing a structure:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/render_summary.py" <slug>
   ```

   Then dispatch `discovery-summary` with the `slug` and `$RUN`. It refuses to write while the checklist fails.
5. Re-run `render_summary.py <slug>` to refresh the generated regions, then
   `render_summary.py <slug> --check`. It must exit 0: the generated sections match the tree, and
   what the agent wrote is within the budget derived from that tree. That budget is not a
   number anybody carries in their head — a run with more solutions buys more words — so
   `--check` prints it beside the count. `SUMMARY_TOO_LONG` is an error and not advice, and the
   run does not advance past it: the previous run's summary was 5,807 words against a stated
   two-page limit that nothing enforced. If it fires, the message states the arithmetic that
   produced the limit; cut what the tree does not pay for.

   **The refresh can refuse.** A `summary.md` written against the older frame exits non-zero with
   `SUMMARY_PREDATES_FRAME` and is left untouched, because running the command again is not what
   repairs it. `discovery-summary/SKILL.md` carries the repair; do not restate it here.
6. Re-render, run the checklist, commit (`git -C`, see
   [references/merge-and-check.md](references/merge-and-check.md)), set `phase: "done"`. Report
   the summary path, the checklist result, the audit result, and the commit hash.
7. Offer once to publish the summary to Confluence or Notion, and follow
   [references/publishing.md](references/publishing.md) if the PM wants it. Never on the demo.

## Rules

- **Never advance past a gate without an explicit answer.** No unattended mode. The packaged demo
  is the one exception, and only while `validate_run.py` verifies it: see
  [references/quick-mode.md](references/quick-mode.md). A quick run on the PM's own topic is not an
  exception.
- **Ids are assigned by you, never by subagents.** Stability across iterations depends on it.
- **Amend a record with `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/amend_record.py"`, never by editing `evidence.json` by hand.**
  It preserves the previous excerpt, stamps the date and your reason, and refuses an amendment
  that changed nothing or that names an individual. Correcting a field other than the excerpt
  is a hand-edit — record it the same way: `amended`, `amendment_reason`, and a
  `<field>_before_amendment` holding the old value, one per field you changed.
  `validate_run.py` errors on a record carrying `amended` without a reason and without any
  previous value, so a half-done correction fails the next gate rather than the next reader.
  **Never stamp `amended` on a record you examined and left as filed** — that tells every
  reader of every citing sentence to re-read against a change that never happened.
- **When `validate_run.py` raises `CITES_AMENDED_RECORD`, re-read the passage, then record it
  with `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/record_reread.py" <slug> "<label>"`** — the label is exactly what the warning
  names, `feedback.md` or `ost.json SOL-6.rationale`. Recording without reading is the one way
  to break this: the tool takes your word, stores the amendment stamp you read against, and
  `validate_run.py` discloses on every run how many warnings it is withholding on that word.
  The warning returns by itself if the record is amended again. Record per passage, never once
  for a record — a correction reaching one document is no evidence it reached another.
- **Keep raw evidence out of your context.** Read manifests and the merged ledger, not
  fragments. You hold the tree; that is the whole reason research is delegated.
- **`iterations_max` is a hard limit.**
- **Never add a git remote to the runs repo.** It contains customer excerpts.
- **A discovery reads. No agent in this flow writes to a source system** — not ProductBoard, not
  Jira, not Confluence. This is not a per-source rule that lives in one adapter: the ProductBoard
  connector is user-scoped, so its nine write tools sit in every subagent's surface whether or not
  that subagent has any business with the source, and ProductBoard's own guide states nothing
  created through them can be removed. Say so when dispatching any subagent that will hold them.
  The one exception is the publish step: one page, in the place the PM chose, posted from this
  session after they approved its text.
- **Report gaps.** Every `sources_failed` entry reaches Gate 2 and the summary.
- **Probe a boundary before you write it down.** When something is refused, establish what is
  actually refused — the neighbouring operation, the other actor, the smaller input — before
  recording the limit. Three constraints in this project were written wider than the evidence
  supported, and each then shaped months of work. See [references/gates.md](references/gates.md).
