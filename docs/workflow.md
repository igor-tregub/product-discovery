# How a discovery run works

This page describes what happens between typing `/product-discovery:discovery-run` and reading
`summary.md`: the phases, the gates, the files a run produces, and the scripts that check them.
[`examples/demo-run/`](../examples/demo-run/) is a finished run to read alongside it.

At a glance, the plugin is 7 skills, 16 on-demand reference documents, 18 library modules,
15 command-line scripts and 6 JSON schemas. The Python uses 19 standard-library modules and
nothing else.

## The shape of a run

```mermaid
flowchart TD
    A["Brief + chat context"] --> B["Phase 1: interview<br/>frame the outcome, seed the tree,<br/>probe sources, declare files"]
    B --> G1{{"Gate 1: scope"}}
    G1 -->|"adjust"| B
    G1 -->|"proceed"| C["Phase 2: research"]
    C --> D1["discovery-feedback<br/>one agent per source"]
    C --> D2["discovery-market-research<br/>one agent per area"]
    C --> D3["one agent per<br/>dropped file"]
    D1 --> M["merge into the ledger<br/>update tree, render, validate"]
    D2 --> M
    D3 --> M
    M --> AU1["discovery-audit<br/>precision sample"]
    AU1 --> S1["synthesis<br/>feedback.md, market-research.md"]
    S1 --> G2{{"Gate 2: tree after research"}}
    G2 -->|"another round"| C
    G2 -->|"proceed"| E["Phase 3: sketch<br/>every opportunity"]
    E --> G3{{"Gate 3: shortlist"}}
    G3 --> F["design the shortlist<br/>solutions.md + assumptions"]
    F --> H["Phase 4: draft recommendation"]
    H --> I["discovery-critique<br/>fresh adversarial agent"]
    I --> AU2["discovery-audit<br/>recommendation evidence"]
    AU2 --> J["discovery-summary<br/>summary.md"]
    J --> K["phase: done"]
    K -.->|"if you want"| P["publish<br/>one Confluence or Notion page"]
```

`discovery-run` runs in your session, because it interviews you and holds the gates. Everything
else is a subagent it dispatches. Collectors are isolated so raw excerpts never reach the main
conversation. The critique and the audit are isolated so neither reviews work it had a hand in.

A run allows at most 2 research rounds. There is no unattended mode: the run never moves past a
gate without your answer. The packaged demo is the one exception, described under
[Quick runs and the demo](#quick-runs-and-the-demo).

### Phase 1: interview

The run scaffolds `./discovery/<slug>` as a git repo of its own, then works from your brief. If
you have none, it offers [the brief template](../skills/discovery-run/references/brief-template.md)
and can fill it with you through questions. Anything you cannot answer is written as "unknown",
never guessed.

It frames a measurable outcome with a metric and a baseline, and pushes back on an outcome that is
really a solution. It seeds the tree with opportunities it can already justify. It probes each
source once, capped at one result, and lists the MCP servers in your session that expose a read
tool, so you can confirm which ones to use. It prints a stub for every file you dropped in
`inbox/local/` for you to declare in the input manifest.

**Gate 1, scope.** You see the outcome, the seeded tree, a source access table, the files that
will and will not be read, a check of the brief's required sections, and a statement of the write
protection. You choose: proceed, adjust scope, or export something first.

### Phase 2: research

All collectors are dispatched in one message: one per feedback source, one per market research
area, and one per declared file. Each writes a fragment file and returns an index, not the
evidence. The merge assigns `EV-` ids and builds `evidence.json`, the ledger every citation
resolves against. The tree gains the opportunities the evidence supports, each citing record ids.

Then an auditor that collected none of the evidence re-opens a seeded random sample of records
against their sources. Records it cannot open are reported as unreachable, never scored as passed.
Market research's "genuinely behind" findings become gaps, and every gap must end up as an
opportunity or carry a reason it was declined.

**Gate 2, the tree after research.** You see the tree, the merge report, the validator's output,
the audit, the sources that failed, and what another round would buy. The outcome is put back to
you: keep it, amend it, or reframe it now that evidence exists. You choose to proceed or spend a
round.

### Phase 3: solutioning

From here the hook asks before any MCP write instead of denying it. Every opportunity gets one or
two sketched solutions with feasibility and effort, plus the capability questions the sketch could
not answer.

**Gate 3, the shortlist.** For each candidate you see every capability question that bears on it,
whatever its feasibility rating. You pick the shortlist, and every opportunity gets a disposition:
`shortlisted`, `runner_up`, `owned_elsewhere`, `declined` or `not_shortlisted`. The shortlist is
then designed in `solutions.md`, with assumptions attached and exactly one flagged riskiest.

### Phase 4: critique and summary

The run drafts a recommendation. A fresh subagent with no part in producing it attacks it: opens
the load-bearing citations, asks whether it survives losing the two largest accounts, hunts for
the missing alternative, and withdraws its own objections where they do not stick. A second audit
reads the recommendation's own evidence, plus the records cited only by tree nodes that were not
shortlisted, up to a cap (`--scan-cap`, 200 by default) beyond which the draw reports how many it
did not read.

The summary is written into a generated frame, under a word budget derived from the tree. The run
is committed and set to `done`.

### Publishing, if you want it

A finished run offers to post its summary as one page in Confluence or Notion. `render_page.py`
builds `page.md` from part 1 of the summary: the argument as written, the tree as a list, and
evidence ids as numbers with a source list that holds no quotes, customer names or file names. It
refuses when the summary fails its own check, has an unwritten part, cites a record that does not
exist, or cites a range of records instead of naming each one, and `--ready` also names any other run whose phase would block the post.

You read the page and approve it. The run then moves to `publishing`, in which the hook asks before
each connector write, posts the page, reads it back, and returns to `done`. The link and the page's
version are kept in `state.json`, so publishing again updates the same page, and asks first if it has
changed since.

## Quick runs and the demo

A quick run is a first look. `state.json` carries `"mode": "quick"`, and the run follows the same
phases with four differences: without a brief it asks six questions instead of every template field,
Gate 2 offers no further round, Gate 3 recommends one bet (the top
solution plus anything it cannot ship without), and the second audit is skipped. `summary.md` opens
with a generated notice saying so. On a full run, `render_summary.py --check` fails until
`audit-summary.json` holds the second audit.

`continue_full.py` turns a quick run into a full one. It goes back to Gate 2, keeps the evidence,
the tree and every id, and renames the quick summary and critique with `-quick`. Designed solutions
become sketches again until you settle the shortlist a second time, and `SHORTLIST_MISMATCH` fails
the run if its designs then differ from what you chose.

The demo is a quick run on the packaged Tallyloom inputs, and the only run that confirms its own
gates. `validate_run.py` compares its brief and its files with the packaged ones before each
gate, checks that every record came from those files, and raises `DEMO_MARK_INVALID` otherwise. The gate log records the demo, not you,
as the one who decided.

## What each gate checks mechanically

Before every gate the run executes `validate_run.py`, which must exit 0. Across the library the
tool can raise 72 named problem codes, among them: a citation to a record that does not exist,
an opportunity with no evidence that is not flagged as unsupported, inference cited as evidence,
an opportunity with no disposition after Gate 3, an undisposed market gap, a node whose text does
not fit the diagram, and a person's name or email address in a record.

A few rules worth knowing:

- **Labels.** `ost.md` draws each node in a 60-character box. A node whose text is longer needs a
  short `label`, or the gate fails, because a title that arrives as an ellipsis is a title nobody
  approved. An opportunity flagged unsupported has slightly less room, since it shares its box with
  a marker.
- **Records.** Of a record's 15 fields, 8 are required. `voice` is one of them: whose mouth the
  words came from (`customer`, `partner`, `internal`, `vendor`, `published`).
- **Snapshots.** A file export older than 30 days is reported at every later gate as a snapshot,
  not current data.
- **Citations in prose.** Every `(EV-nnn)` in `feedback.md`, `market-research.md`, `solutions.md`,
  the summary's argument and the tree's own notes must resolve to a record.

The validator also prints 6 disclosure lines at every gate, whatever the run says:
`ATTRIBUTION SURFACE`, `EVIDENCE REACH`, `VOICE CONCENTRATION`, `SOURCE CONCENTRATION`,
`TAG COVERAGE` and `UNCITED PARAGRAPHS`. None of them can fail a run. Each states a count, even
when it is zero, for questions no rule can answer honestly: whose voice the evidence carries, how
independently each node was sourced, and how much of each document's argument rests on assertion.
`UNCITED PARAGRAPHS` counts blocks of 20+ words that cite no record.

## The files a run produces

Who writes a file decides how much to trust it. A file a script renders from the tree can be
re-rendered and compared; agent prose has to be read to be checked.

| File | Written by | What it is |
|---|---|---|
| `brief.md` | you, or the run with you | What was agreed at Gate 1 |
| `input-manifest.json` | the run, from what you supply | The declared files in `inbox/local/` |
| `state.json` | the run | Phase, gates, source access, shortlist, dispatch history |
| `evidence.json` | the merge | The ledger: records, plus inference held apart and never citable by the tree |
| `ost.json` | the run | The opportunity solution tree, and the source of truth for every generated section |
| `ost.md` | `render_ost.py` | The tree as a diagram and tables, shown at every gate |
| `feedback.md`, `market-research.md` | synthesis subagents | Themes with citations, disagreements between sources, failed sources as gaps |
| `market-gaps.json` | the run | Where the market is ahead, each gap disposed to an opportunity or declined |
| `capability-questions.json` | the sketch pass | Feasibility questions, surfaced per candidate at Gate 3 |
| `solutions.md` | `discovery-solution` | Shortlist designs, separating verified from assumed |
| `audit-gate-2.json`, `audit-summary.json` | `discovery-audit` | Per-record verdicts and unreachable records |
| `critique.json`, `critique.md` | `discovery-critique`, then `render_critique.py` | The red-team review |
| `summary.md` | `render_summary.py`, then `discovery-summary` | The deliverable: a frame with 8 generated regions, plus a notice on quick runs, and the argument written into it |
| `page.md` | `render_page.py` | The publishable page, written only when you publish |

`inbox/` and `evidence-fragments/` hold raw material and are git-ignored inside the run.

## The skills

| Skill | Role |
|---|---|
| `discovery-run` | The orchestrator, and the one you invoke. Interviews, dispatches, assigns every id, merges, renders, validates, holds the gates |
| `discovery-feedback` | Collects one source into cited records; in synthesis mode writes `feedback.md` |
| `discovery-market-research` | Competitors, roadmap signals and trends; quotes only pages it actually read |
| `discovery-solution` | Sketches every opportunity, designs the shortlist, reads dropped specs |
| `discovery-audit` | Re-opens a sample it did not choose and reports what each record really says |
| `discovery-critique` | Attacks the recommendation as a fresh agent |
| `discovery-summary` | Writes the summary into the generated frame, under the budget |

In a run, you invoke `discovery-run` and it dispatches the others. Feedback, market research, solution,
critique and summary also work without a run, on material you paste or upload. Each one first settles
which mode it is in: a `slug`, a `mode` or a run's folder means a run, and everything else means the
short section "On its own" and the shared rules in `standalone.md`. Audit needs a run.

Source-specific knowledge lives in reference documents beside the skills, loaded only when
needed: the evidence record contract, the file-drop rules, guides for Jira, Confluence,
ProductBoard, local files and any other MCP connector, market signals, gate rules, the merge
procedure, outcome framing, the brief template, the publish step, the rules for working without a run and a writing style.

## The scripts

Every script is run by the agent, not by you. Each `scripts/*.py` is a thin entry point; the logic
lives in `scripts/discovery_lib/`. Exit codes mean the same everywhere: **0** success, **1** the
script will not stand behind the result, **2** the run could not be read. Every step the run gates
on is an exit code, not the agent's reading of some output.

| Command-line script | What it does |
|---|---|
| `scaffold_run.py` | Creates the run folder, its starting files and its git repo |
| `brief_check.py` | Names the brief's missing required sections at Gate 1 |
| `manifest_skeleton.py` | Prints a manifest stub for every undeclared file; never writes |
| `merge_evidence.py` | Merges fragments into the ledger and assigns record ids |
| `render_ost.py` | Renders `ost.md` from `ost.json`; `--check` detects drift |
| `validate_run.py` | Runs every invariant and prints the disclosure lines |
| `audit_sample.py` | Draws the seeded audit sample for a stage |
| `gate2_outcome.py` | Puts the outcome back to you at Gate 2, with what now hangs off it |
| `gate3_questions.py` | Groups capability questions by the candidate they bear on |
| `render_critique.py` | Renders `critique.md` from `critique.json` |
| `render_summary.py` | Writes the summary frame; `--check` enforces drift and the word budget |
| `render_page.py` | Writes `page.md`, the publishable version of a finished summary; `--ready` says whether the run can be published |
| `continue_full.py` | Turns a quick run into a full one, back at Gate 2, keeping the evidence and tree |
| `amend_record.py` | Corrects a record's excerpt while keeping the previous text and the reason |
| `record_reread.py` | Records that a passage was re-read after a record it cites was amended |

| Library module | What it holds |
|---|---|
| `paths.py` | Where a run's files live |
| `model.py` | Reading and writing the tree and the ledger, one way only |
| `validate.py` | The invariants over tree and ledger |
| `citations.py` | Citation checking in prose, and the uncited-paragraph count |
| `prose.py` | Reading the hand-written documents a citation check covers |
| `merge.py` | Fragment merging and id assignment |
| `manifest.py` | The input manifest and its skeleton |
| `sample.py` | Seeded, stratified audit draws |
| `render.py` | The tree diagram and tables |
| `summary.py` | The summary frame, its generated regions and its word budget |
| `page.py` | Turns part 1 of a summary into a page with numbered sources |
| `critique.py` | The critique document |
| `capability.py` | Matching capability questions to candidates |
| `outcome.py` | The Gate 2 outcome review |
| `guard.py` | The write-protection hook's decisions |
| `cli.py` | Shared setup for every entry point |
| `mode.py` | Whether a run is quick or the demo, and what that requires |
| `requires.py` | The Python version check every script runs first |

The JSON schemas in `schema/` are passed to subagents as structured-output contracts: evidence
records, solution sketches, market gaps, audit results, critiques and the input manifest.

## Write protection

The plugin's `PreToolUse` hook runs on every MCP and Bash call. A run, to the hook, is a folder
holding `state.json`, `ost.json` and `evidence.json`, as `scaffold_run.py` writes them; a project
with no such folder in reach is left alone. On an MCP call it reads `phase` from every run's
`state.json` in every runs directory it can find from the session: `DISCOVERY_RUNS_DIR` or
`./discovery`, `$CLAUDE_PROJECT_DIR/discovery`, an enclosing folder named `discovery` that holds a
run, and the folder holding any run the session started inside. The strictest wins. While any run
is in `interview` or `research`, it denies every MCP tool whose name is not plainly a read. In
`solutioning`, `critique` and `publishing`, it asks you first. A run that is `done` constrains nothing, and a
run whose state cannot be read, or names no known phase, is treated as collecting. On a Bash call
it applies only the git rule, which ignores phase: it denies `git push`, `git bundle`,
`git remote add` and setting a remote URL on a repo inside a folder holding a run, whatever state
the run is in. A repo next to a run, in the same runs directory, can still push.

Classification is by name: a read verb and no write verb. A tool that names neither is treated as
a write, so the rule fails closed on writers nobody anticipated, and open on a writer whose name
reads like a read. The git rule parses the command line and does not see through aliases,
`sh -c`, paths written with `$VAR`, or a clone of a run pushed from the clone. A REST call made
from Bash, with `curl` say, is not covered at all, and if no `python3` is on `PATH` the hook
cannot run and nothing is guarded.

The hook runs on Python 3.8+ and imports only the standard library, because a hook that failed to
start would let every call through.
