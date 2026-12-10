# product-discovery

Evidence-led product discovery for Claude Code. You bring a brief and your feedback sources. You
get an opportunity solution tree in which every node cites the records it rests on (or is openly
flagged as unsupported), designed solutions for the opportunities you shortlist, an adversarial
critique of the recommendation, and a summary you can take into a prioritisation meeting.

It is built on three ideas:

- **The PM decides; the agent prepares.** A run stops at three gates and never moves past one
  without your answer. Scope, the tree after research, and the shortlist are your calls.
- **Every claim is traceable.** Feedback becomes a ledger of quoted, attributed records. Tree
  nodes cite record ids, and Python checks every citation, so a claim that points at nothing
  fails the gate instead of reaching the summary.
- **Discovery reads; it does not write.** A plugin hook keeps your connected MCP tools read-only
  while evidence is being collected, and keeps run repos off any remote.

```mermaid
flowchart LR
    A["Brief + sources"] --> B["Interview"]
    B --> G1{{"Gate 1: scope"}}
    G1 --> C["Research<br/>parallel collectors"]
    C --> G2{{"Gate 2: tree"}}
    G2 -->|"another round"| C
    G2 --> D["Solutioning"]
    D --> G3{{"Gate 3: shortlist"}}
    G3 --> E["Critique + summary"]
```

## See a finished run

[`examples/demo-run/`](examples/demo-run/) is a complete run on **Tallyloom**, a fictional
wholesale ordering platform. Every company, person and URL in it is invented. Leadership asked
for a live stock counter on pre-order pages; the run concludes that brands will not publish exact
units, and recommends brand-controlled availability bands fed by a CSV allocation upload instead.

| Read | What it is |
|---|---|
| [`summary.md`](examples/demo-run/summary.md) | The deliverable: outcome, tree, the argument, why the alternatives lost, risks, validation tasks |
| [`ost.md`](examples/demo-run/ost.md) | The opportunity solution tree, rendered from [`ost.json`](examples/demo-run/ost.json) |
| [`evidence.json`](examples/demo-run/evidence.json) | The ledger: 55 cited records from five dropped files |
| [`feedback.md`](examples/demo-run/feedback.md), [`market-research.md`](examples/demo-run/market-research.md) | Research synthesis, citing record ids |
| [`solutions.md`](examples/demo-run/solutions.md) | Designs for the shortlist, separating what was verified from what was assumed |
| [`critique.md`](examples/demo-run/critique.md) | The red-team review, including the objections the critic withdrew |
| [`audit-gate-2.json`](examples/demo-run/audit-gate-2.json) | The precision audit, which honestly reports that it could open none of its sample |
| [`brief.md`](examples/demo-run/brief.md), [`input-manifest.json`](examples/demo-run/input-manifest.json), [`state.json`](examples/demo-run/state.json) | What went in, and the run's own record of its gates |

In `summary.md`, the regions between `<!-- generated:… -->` markers are rendered from the tree.
While a section is being written they list what it owes (for example "Owed: **why it lost**"),
and each prompt disappears once the prose below the block names that item.

The demo critique was produced in the same pass as the run, so it is not an independent review.

## Requirements

- **Claude Code.**
- **Python 3.10 or newer**, standard library only: nothing to `pip install`. Stock macOS ships
  `python3` 3.9; install a newer one from [python.org](https://www.python.org/downloads/) or with
  Homebrew (`brew install python@3.12`). If `python3` is too old, the scripts say so in one line
  and stop. The hook itself runs on Python 3.8+, so an interpreter that is merely old does not
  disable it; a missing `python3` does (see [Safety model](#safety-model)).
- **git**, since each run is a repo.

## Install

```
claude plugin marketplace add igor-tregub/product-discovery
claude plugin install product-discovery@product-discovery
```

Then, in Claude Code, type `/product-discovery:discovery-run`, or ask Claude to start a discovery
run. If you have no brief, the run offers a template and can fill it in with you, one section at
a time.

## Run the demo yourself

Clone this repo and start Claude Code in it with the plugin loaded: either install it as above,
or start with `claude --plugin-dir <path to this repo>` (from the clone, `claude --plugin-dir .`).
The demo's inputs live in
[`examples/demo/`](examples/demo/): a brief and an inbox of call snippets, support tickets, two
interview notes and competitor notes. Then ask:

> Start a discovery run called tallyloom. Use `examples/demo/brief.md` as the brief. Copy the
> five data files under `examples/demo/inbox/` (`calls.csv`, `tickets.csv`, `market-notes.md` and
> the two interview notes in `notes/`) flat into the run's `inbox/local/`, and use
> `examples/demo/inbox/input-manifest.json` as the input manifest, with `placed` set to today.

Setting `placed` to today means staleness is measured from when you ran the demo.

The run's own copy of the inputs is flat, as in
[`examples/demo-run/inbox/local/`](examples/demo-run/inbox/local/), because manifest filenames
cannot contain folders. The run lands in `./discovery/tallyloom`, which this repo's
`.gitignore` already excludes. Answer the three gates as you would on a real discovery.

To check the committed run against the same gates a live run must pass (needs Python 3.10+, see
[Requirements](#requirements)):

```bash
DISCOVERY_RUNS_DIR=examples python3 scripts/validate_run.py demo-run --today 2026-12-09
```

It prints six disclosure lines and ends `OK — 0 warning(s)`. `--today` pins the date the
staleness checks measure from, so the result does not change as the demo ages.

## Where runs live

Runs go to `./discovery/<slug>` in the folder you start Claude in. Each run is its own git repo
with no remote, committed at every gate. Raw inputs (`inbox/`, `evidence-fragments/`) are
git-ignored inside the run: they hold unredacted customer material, while the quoted, attributed
excerpts in `evidence.json` are the part meant to travel.

`DISCOVERY_RUNS_DIR` overrides the location. If you set it globally, every Claude Code session
shares one runs directory, so a run sitting in research blocks MCP writes in all of them.

A run you abandon in interview or research keeps blocking MCP writes until you release it: set
`"phase": "done"` in its `state.json`, or delete the run folder. The deny message names the file.

## Sources

- **Dropped files always work.** Put CSV exports, documents and transcripts in the run's
  `inbox/local/` and declare each one in the input manifest: what it is, which step reads it, when
  it was made, when you placed it. An undeclared file is not read, and the gate tells you which
  files those are.
- **Any MCP connector you already have** is detected at the start of a run and proposed to you as
  a candidate source. Only the ones you confirm are used. Their evidence is recorded as
  `source: "mcp"`, with the server named in each record's `source_ref`.
- **Jira, Confluence and ProductBoard** have dedicated source guides in
  [`skills/discovery-feedback/references/sources/`](skills/discovery-feedback/references/sources/).

Market research uses web search and fetch.

## Safety model

The plugin ships a `PreToolUse` hook ([`hooks/write_guard.py`](hooks/write_guard.py), logic in
[`scripts/discovery_lib/guard.py`](scripts/discovery_lib/guard.py)). It reads the phase of every
run in every runs directory it can find from the session (`DISCOVERY_RUNS_DIR` or `./discovery`,
`$CLAUDE_PROJECT_DIR/discovery`, and the runs directory holding the folder you started in) and
applies the strictest rule any of them asks for. A run is a folder holding `state.json`,
`ost.json` and `evidence.json`, as the run skill creates them. If `ost.json` or `evidence.json`
is deleted from a run, the guard stops treating it as a run; `validate_run.py` reports this as
`RUN_MARKER_INCOMPLETE`. A project with no such folder in reach is left alone, even one whose own
folder is named `discovery`. The one exception: if you start a session in a folder named
`discovery` that cannot be listed, or that holds a child whose status cannot be checked (a folder
you cannot read, a symlink loop), every non-read MCP call is denied, because that child may be a
run. To release it, make the child readable, or start the session elsewhere.

- An MCP tool counts as a **read** only if its name contains a read verb (`get`, `list`, `search`,
  `fetch`, …) and no write verb (`create`, `update`, `send`, …).
- While a run is in **interview or research**, every non-read MCP call is **denied**. From
  **solutioning** onward, Claude Code **asks** your permission for each one. A finished run
  constrains nothing.
- A tool it cannot classify is treated as a write. That includes tools that write nothing, such
  as a browser's `navigate`, which are blocked while a run is in its early phases.
- In every phase it blocks `git push`, `git bundle`, `git remote add`, `git remote set-url`, and
  setting a remote URL through `git config` (reading or unsetting one is fine) on a repo inside a
  folder holding a run.

The limits, plainly. The hook is a `python3` command: if no `python3` is on your `PATH`, the
hook cannot run and nothing is guarded. It covers MCP tools only, so a REST call made with `curl`
or any other Bash command is not covered. Classification is by tool name, so a writer whose name
reads like a read gets through. The git rule is best effort: it parses the command line, and an
alias, `sh -c '…'`, a path written with `$VAR`, or a `git clone` of a run followed by a push from
the clone is not caught.

## The other skills

The other skills (feedback, market-research, solution, critique, audit, summary) are steps the run
dispatches as subagents. You can invoke one directly, for example
`/product-discovery:discovery-critique`, to redo that step inside an existing run, but each expects
the inputs the run passes it and does nothing useful outside a run folder. Using them on their
own, and as claude.ai skills, is not available yet.

## Models

Subagents inherit your session model on purpose. In earlier runs, cheaper collectors paraphrased
quotes and broke citations. The mechanical work (merging, validation, rendering, sampling) is
Python, at zero model cost. [`docs/design-decisions.md`](docs/design-decisions.md) has the
reasoning.

## Further reading

- [`docs/workflow.md`](docs/workflow.md): phases, gates, artifacts and every script.
- [`docs/design-decisions.md`](docs/design-decisions.md): why it is built this way.

## Development

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests
```

CI runs the suite on Python 3.10 to 3.13.

## License

[MIT](LICENSE).
