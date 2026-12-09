# Changelog

All notable changes to this project are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Changed
- CI uses `actions/checkout@v7` and `actions/setup-python@v7` (Node 24).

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
