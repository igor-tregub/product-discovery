# Changelog

All notable changes to this project are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.3.0] - 2026-12-17

### Added
- Publish step: a finished run offers to post its summary as a Confluence or Notion page through your
  own connector, after you read and approve the page. Evidence ids become a numbered source list
  with links and no quotes. `render_page.py` builds the page and refuses a run that is unfinished,
  has unwritten sections or cites a record that does not exist (#12).
- Feedback, market research, solution, critique and summary work without a run, on pasted or uploaded
  material, in Claude Code and in claude.ai. One zip installs the plugin in claude.ai, where the full
  run says that it needs Claude Code (#10).

### Fixed
- The write guard no longer denies `executeRead` and `discover`, through which Atlassian's connector
  reaches its less common read tools, while a run is collecting evidence.

## [0.2.0] - 2026-12-15

### Added
- One-command demo: `/product-discovery:discovery-run demo` runs the packaged Tallyloom example to a
  finished summary with no questions from the run and nothing to clone. It is the only run that may
  confirm its own gates, and `validate_run.py` checks it against the packaged files
  (`DEMO_MARK_INVALID`) (#11).
- Quick runs: `/product-discovery:discovery-run quick` takes a first look at your own topic. You
  still answer every gate. It asks six questions if you have no brief, offers no second research
  round, designs one bet and skips the second
  audit, and its summary opens with a notice saying so (#11).
- "Continue this as a full run" takes a quick run back to Gate 2 with its evidence and tree
  (`continue_full.py`).

### Changed
- `render_summary.py --check` fails a full run whose second audit is not saved as
  `audit-summary.json` (`SUMMARY_AUDIT_MISSING`). A run finished earlier without that file fails
  only if you check it again.

## [0.1.3] - 2026-12-14

### Changed
- Filling in the brief by Q&A asks one question per message, one template field at a time,
  instead of a whole section at once. Every other interview question follows the same rule.

## [0.1.2] - 2026-12-10

### Changed
- Python 3.9 is now the minimum, so the `python3` that stock macOS ships runs the scripts with
  nothing to install. Every script module postpones annotation evaluation, a test keeps it that
  way, and CI runs the suite on Python 3.9 to 3.13.

## [0.1.1] - 2026-12-10

### Added
- `validate_run.py` reports `RUN_MARKER_INCOMPLETE` when a run has lost `ost.json` or
  `evidence.json`; the README states the rule (#3).

### Changed
- CI uses `actions/checkout@v7` and `actions/setup-python@v7` (Node 24).
- The summary drops "Owed" prompts and the write-below instruction once the prose below a block
  names each item; the demo is re-rendered and its test pins `--today` (#6, #7).
- Summaries rendered by 0.1.0 whose prose answers their items fail `render_summary.py --check`
  with SUMMARY_DRIFT until re-rendered once (`render_summary.py <slug>`).
- Skill references state rules and their reasons instead of change history (#8).
- Tighter tests: require-python ordering, a Python 3.8 syntax floor for every CLI, and
  manifest/schema source parity (#9).

### Fixed
- The guard fails closed when Claude Code starts inside an unreadable `discovery` runs folder (#2).
- The git rule lets `git config` reads and unsets of a run's remote URL through; writes stay
  blocked, and `-c remote.x.url=... push` is pinned by a test (#4).
- The scaffold ignores inherited `GIT_DIR` and `GIT_WORK_TREE` (#5).

## [0.1.0] - 2026-12-09

First public release.

### Added
- `product-discovery` Claude Code plugin with seven skills; `discovery-run` orchestrates a
  four-phase run (interview, research, solutioning, critique) with three PM gates.
- Runs scaffold into `./discovery/<slug>`, each its own git repo with no remote; raw inputs stay
  out of its history. `DISCOVERY_RUNS_DIR` overrides the location.
- Write guard (PreToolUse hook): MCP tools stay read-only during interview and research and need a
  permission prompt from solutioning on; run repos cannot be pushed or given a remote.
- Brief template with a Product context section, checked at Gate 1 by `brief_check.py`.
- Evidence from any connected MCP server, recorded as `source: "mcp"`, alongside dropped files and
  dedicated Jira, Confluence and ProductBoard guides.
- Tallyloom, a fictional demo company, with a complete committed example run.
- Python 3.10+ check with a clear message on older interpreters; CI on Python 3.10 to 3.13.
