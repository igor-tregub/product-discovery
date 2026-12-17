# Gates and State Transitions

Three gates. The flow never advances past one on its own, except on the packaged demo, under the
conditions in [quick-mode.md](quick-mode.md). Every gate writes `state.json`
first, so a session that ends here resumes cleanly.

## Resuming

On invocation, if `state.json` exists, read it and say where the run stands and what it is
waiting for. Never restart a completed phase. A run in `publishing` is finished and stopped partway
through a post: follow "Resuming" in [publishing.md](publishing.md).

Write protection needs nothing on resume. The plugin's PreToolUse hook re-reads `phase` from
every run's `state.json` on every MCP call, so it cannot carry a stale answer from another
session. A run is a folder holding `state.json`, `ost.json` and `evidence.json`, as
`scaffold_run.py` writes them; nothing else counts, whatever its `state.json` says. The hook
looks in each runs directory it can find from the session: `$DISCOVERY_RUNS_DIR` (or
`./discovery` under the session's working directory), `$CLAUDE_PROJECT_DIR/discovery`, a folder
named `discovery` that contains the working directory and holds a run, and the folder holding
any run the working directory is inside. The strictest phase across all of them wins. A run
whose `state.json` cannot be read or names no known phase still counts, and blocks writes. A
runs directory none of those reach, such as a custom `$DISCOVERY_RUNS_DIR` set in another shell,
is not guarded from this session.

## Gate 1 — scope (phase `interview` → `research`)

Present:
- The outcome, its metric, baseline
- The seeded tree: opportunities you already know of, with evidence ids where they exist
- The main discovery hypothesis
- **Source access table**: per source, `live` / `file-drop available (exported <date>)` /
  `unreachable (<reason>)`
- **Write protection**, as a disclosure: the plugin's PreToolUse hook keeps every connected
  source read-only while this run is in `interview` or `research` — it denies any MCP tool that is
  not plainly a read — and from `solutioning` onward asks the PM for permission before each write.
  A discovery reads and the skills say so, but an instruction is not enforcement, and the
  connectors' writers have no undo. Say this out loud; silence reads as protection nobody checked.
- Which sources are in scope, and the search terms

Ask: proceed, adjust scope, or export something first?

On confirmation: write `brief.md`, set `phase: "research"`, `awaiting: null`, commit.

## Gate 2 — tree after research (phase `research` → `solutioning`)

Present:
- Updated tree (`ost.md`), new opportunities marked
- The merge report: added, duplicates skipped, per-source counts
- Integrity checklist result, especially unsupported nodes and snapshot exports
- **Precision audit result** — see below
- Sources that failed, and which conclusion each most affects
- **Iteration triggers**, if any: uncovered opportunities, and capability questions. For each,
  name which agents would re-run with which terms, and the rough cost.

### The outcome review — every Gate 2, including the second

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/gate2_outcome.py" <slug>
```

The outcome was framed at Gate 1, out of what the PM believed before any evidence existed. The
research has now run. **Nothing else in the flow ever goes back and asks whether the sentence the
whole tree hangs off still frames what was found** — every other decision has a gate and this one
had none, which is how a tree comes to hang off a sentence nobody has looked at since.

The script prints the statement, metric, baseline and target as the tree holds them, what now
hangs off them, how much of the collected research the tree uses, and what is still unresolved. It
states facts and stops. **It cannot fail a run and must never be read as a verdict** — whether an
outcome still fits its evidence is a judgement about the claim, and the one person who can make it
is the PM.

Put it to them and take one of three answers:

- **Keep it.** The research found what the outcome anticipated. The ordinary result.
- **Amend it.** The framing holds, the wording does not — an unmeasurable metric, a scope narrower
  than assumed. Take the new wording, write it into `ost.json`, re-render.
- **Reframe it.** The research found the problem is somewhere else. The expensive answer, and it
  should be: say which opportunities would no longer hang off the new outcome before the PM
  commits to it.

Then record the answer in `state.json`:

```json
"outcome_confirmed": {
  "statement": "<the statement verbatim, exactly as ost.json now holds it>",
  "metric": "<the metric verbatim>",
  "round": 1,
  "decision": "kept",
  "date": "2026-09-23"
}
```

**The wording goes in, never a boolean.** `"outcome_confirmed": true` says somebody looked once
and goes on saying it after the outcome has been rewritten underneath it. Holding the text means
`validate_run.py` can compare what the PM agreed to against what the tree now says, which is what
makes `OUTCOME_NOT_CONFIRMED` capable of firing at all.

`round` is `iterations_used` **as it stands when they answer**. An iteration re-opens this: the
answer was about what the earlier round found, and the later one found more. Amending the outcome
re-opens it too, so record the confirmation *after* writing the new wording into `ost.json`, not
before.

Ask: proceed to solutioning, or run an iteration (`iterations_used` of `iterations_max`)?

On iteration: increment `iterations_used`, re-dispatch only the named agents, return here.
Never exceed `iterations_max`. A quick run has none to offer ([quick-mode.md](quick-mode.md)).

## Gate 3 — solution shortlist (within phase `solutioning`)

Present the sketch table: opportunity, candidate solutions, feasibility, effort, evidence count.
Recommend 2-3 with reasons, or one bet on a quick run ([quick-mode.md](quick-mode.md)).

Then, per candidate, **every capability question bearing on it — whatever its feasibility rating**:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/gate3_questions.py" <slug> SOL-1 SOL-25
```

**Do not select "any capability question that left feasibility unknown".** That filters on the
wrong attribute: it surfaces the doubt a sketcher *admitted* and
hides the belief a sketcher *resolved wrongly* — and a wrong resolution reads as `high`. On one
past run **21 of 29 capability questions attached only to high or medium solutions**, and
**7 bore on the two the PM went on to shortlist**. That rule would have shown 8 questions and
none of those 7.

One of the seven, a single capability question about a platform limit, became **the riskiest
assumption in the entire run**: its failure invalidated the whole shortlist at once. It was
available at Gate 3 and invisible under that rule.

Report `unmapped` questions too. A question naming no opportunity appears under no candidate, so
without saying so it leaves the run unseen.

Ask the PM to confirm or change the shortlist. Write it to `state.json` as `shortlist`, **an array
of solution ids and nothing else** — `["SOL-1", "SOL-4"]`; the PM's reasoning goes in a sibling
`shortlist_note`, because `audit_sample.py` matches this value against solution ids and a rich
object matches its own keys instead. **Also record a `disposition` on every opportunity in
`ost.json`** — `shortlisted`, `runner_up`,
`owned_elsewhere`, `declined` or `not_shortlisted`, with a `disposition_note` where the reason is
not obvious. This gate is where the decision comes into existence, so it is where the decision
gets written down; `validate_run.py` fails without it from the design pass onward. The disposition
table in `summary.md` is generated from these values, which is what makes it capable of being
wrong — the same column was typed by hand on an earlier run and nothing could compare it to the
tree.

**Capability questions do not need an iteration.** The design pass converts them into assumptions
with tests, which is a better answer than desk research: it produces something falsifiable rather
than an opinion. ASM-3 in that run is a capability question with a three-day API experiment
attached. Reserving a research round for them was considered and rejected — many are not
researchable by an agent at all, needing client data or the partner channel. What they needed was
to be *visible at the decision*, which is what this section does.

## After Gate 3

No further gates: design → critique → summary runs to completion. Report when `summary.md` is
written, with the checklist result and the run repo commit hash.

## The precision audit

Run at two points, by a `discovery-audit` subagent that collected none of the evidence:

| When | Frame | Catches |
|---|---|---|
| After the merge, before Gate 2 | `--stage gate-2`, stratified across sources | A collector misreading its source. Failures cluster inside one source, and this is the last moment a bad record can be pulled before it shapes the tree |
| Before `discovery-summary` writes | `--stage summary`, the recommendation's own evidence, plus a full scan of declined-only records | A conclusion resting on a record that does not say what it claims, and evidence severed from the decision by a Gate 3 decline |

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/audit_sample.py" <slug> --stage gate-2 --json
```

**Never choose the records yourself.** The draw is seeded and reproducible so the audit can
itself be audited; a hand-picked five is the five you already found interesting.

**Records the auditor could not open are neither passes nor failures.** Present them to the PM
as a click-list at the gate — three to five urls, a minute of their time — and record their
verdicts alongside the agent's. Sources with no connector are usually the ones carrying evidence
nothing else can corroborate, so treating "unreachable" as "fine" inverts the risk.

**A failed verdict is not a reason to delete a record.** Report it, decide with the PM, and if a
record is withdrawn, say so at the gate with what it was citing.

## Exemptions are presented, never assumed

`validate_run.py` may print lines a passing exit code hides. **Read them out at every gate,
verbatim:**

| Line | Means |
|---|---|
| `GRANDFATHERED <code>: <n>` | the run declared it predates that rule; `<n>` problems were downgraded to warnings rather than fixed |
| `UNUSED_EXEMPTION <code>` | a code listed in `state.json` matched nothing — usually a typo, so the exemption the PM thinks they have is not in force |
| `STATE_UNREADABLE` | the declaration would not parse; **no** exemption was applied |
| `REFUSED EXEMPTION <code>` | `PII_FIELD` and `PII_VALUE` may never be grandfathered. A run cannot waive a customer's privacy on their behalf. Nor may `DEMO_MARK_INVALID`: a run cannot vouch for its own demo mark |
| `ATTRIBUTION SURFACE: <n> of <m>` | how many records name no `speaker_role` and sit in a kind never asked for one. Not a defect and not fixable record by record — an artefact genuinely has no speaker. It is how much of the ledger nothing checks the provenance of, and the author of each record chose the kind that put it there. Printed even at zero. Weigh those records by reading them |
| `EVIDENCE REACH: of <n> record(s)…` | where the ledger's records are cited: in prose no node rests on, under a node no prose explains, or by neither. **No verdict — none of the three is a defect.** Records cited by neither are what looking cost. A large "explained in no prose" means the tree rests on evidence the narrative never discusses; a large "prose no node rests on" means the argument is wider than the tree. `--json` lists the ids |
| `VOICE CONCENTRATION: of <n> record(s)…` | whose voice the evidence carries — `customer`, `partner`, `internal`, `vendor`, `published` — and the node with the largest single-voice share, once at least two of its records carry one (a node citing a single record cannot take the title — that is the absence of a second data point, not concentration). **Not a defect: there is no share at which a mix becomes wrong.** It is meant to turn "too much focus and weight in recommendations is seemingly placed on internal Jira/Confluence artefacts" into a number instead of an impression — `source: local` covers a customer call transcript and an internal win/loss analysis alike, so nothing else in the ledger could tell them apart. **A run whose records predate `voice` reads `unset` throughout** — read that as a backfill gap, not a balanced mix. A node citing 6 Jira records of 8 is a `source` fact, not one `voice_mix` reports; this line only tells that story once `voice` is populated. **`SOURCE CONCENTRATION` below reports that half of it** — it would name that node on exactly those 6 of 8 — so the two lines are complementary and neither replaces the other: that one asks which systems a node drew on, this one asks whose words those records carry, and `source: local` is precisely where the second question cannot be answered from the first. `--json` lists every node |
| `SOURCE CONCENTRATION: <n> of <m> evidenced node(s)…` | how independently each node was sourced: how many source systems its records came from, how many distinct documents, and how much of it the largest of each supplies. A node is named on any of three tests — it rests on one system, or one system supplies 75%+ of 4 or more records, or one document supplies 50%+. Up to 5 are named on the line, `--json` lists every node. **Not a defect: one document, or one system, can be the whole honest support for a claim.** It counts how independently a node was sourced, never whether that is enough — that judgement is about the claim, and a rule would have taught the collectors to pad nodes with corroborating junk to clear it. **This was refused once before, on a premise nobody re-derived**: that no node in a run rested on fewer than three source systems, so the check could not fire. False — on past runs it named 16 of 42 evidenced nodes in one and 2 of 21 in another. Read the arithmetic rather than the count: a node's 6 records can be one Jira ticket six times, or six separate Productboard items in one channel, or span three systems with 6 of 8 from Jira. The three shapes look identical in `ost.md`, which prints only how many records a node cites |
| `TAG COVERAGE: <n> distinct tag(s)…` | how many records carry each tag, most-cited first; up to 10 are named on the line, `--json` lists the rest. **Not a defect, and nothing checks for a comparison table** — the review asked for three, and most of what they need is already tagged: on one past run, a handful of competitor names carried 3 to 9 records each — and there was no row at all for one named competitor, the one product genuinely absent from the ledger. **A tag no record carries is not in the ledger to be counted**, so this line can never print a zero beside a name: absence shows up as a name that is not there, which is the one thing a list of counts is bad at. Reading it means bringing the list of products you expected. **The count is also a floor, not the whole of what was collected**: it counts the tag, not the topic, and prose can discuss a product no record was tagged for — a competitor tagged on 3 records can be mentioned in 13. A tag spelled two ways is two floors: `acme-pay` carries 4 records, but the literal string `acme.pay` carries none — which reads exactly like a real gap to anyone who searches the tag they expect rather than the tag the ledger used |
| `UNCITED PARAGRAPHS: of 20+ words, naming no record…` | paragraphs long enough to be making a claim that name no record at all, per document — a document is named even at zero once it has any prose counted, and omitted only when none does. **Not a defect: it says where the argument rests on assertion, not that it is wrong to.** `solutions.md` ran 78 uncited of 132 counted in one run and 107 of 145 in another — this is what would have flagged a sweeping conclusion that reframed the whole solution set in one uncited sentence, which the citation pass cannot see because it cites nothing |
| `CITATION_REREAD_SUPPRESSED: <n>` | `<n>` amendment warnings withheld because `state.json` records those passages as re-read. The run's claim about itself: somebody looked, not that they were right |

A run must not look clean on the strength of its own exemption list, and an exit code of 0 is
exactly what makes that easy to miss.

**Never add a code to `grandfathered_rules` without the PM's explicit answer at a gate** — the
same rule that governs advancing. An exemption is a decision about what this run is allowed not
to know, and it is not yours to take.

## Integrity — the standing question at every gate

`validate_run.py` checks the invariants somebody thought to write down. This is the check for
everything else. At each gate, after presenting the validator result, ask:

> **Does anything here look wrong that the validator passed?**

Every catch becomes a new validator rule, in the same session, written test-first. That loop has
already produced `check_inference()`, `NO_RISKIEST` and the `-uall` fix in the commit check —
each one a rule that could not fail before it was written, and each found by eye rather than by
the suite. Record the catch in `state.json` even when the rule is trivial: the pattern is the
finding, and it is invisible from any single instance.

## Probe a boundary before you write it down

When something is refused — a denied write, a tool that will not answer, a query that overflows —
**establish what is actually refused before recording the limit.** One observation describes one
operation, by one actor, on one input. It does not describe a class, and writing it down as a class
makes it true for everyone who reads it afterwards.

Three constraints in this project were recorded wider or firmer than the evidence supported:

| Written | Actually |
|---|---|
| "an agent cannot commit" | Only `git init` is blocked. `git commit` always worked — but every commit step was authored as a human handoff for four months on the strength of that one denial |
| "writes to `~/.claude/skills/` are denied" | Denied to *the agent*. The same `ln -sfn` succeeded for the PM at once, so installing a skill is a one-line handoff and not an environment limit |
| "restart after any skill edit" | Adding a skill needs no restart. Whether editing one does was never tested, and was briefly rewritten as fact **with a mechanism attached**, inside the commit correcting the other two |

Cheap probes that would have caught all three: try the neighbouring operation, try it as the other
actor, try the smallest input. Each costs one command.

**This is the same shape as a check that cannot fail**, and the two rules on this page are one rule
seen from opposite ends. There, a claim is never exposed to input that could refute it. Here, a
claim is generalised past the input that produced it. Both leave something in writing that nothing
will ever contradict — and the more confidently it is phrased, the longer it survives.

**Record the probe, not just the conclusion.** "`git init` denied, `git commit` succeeds" stays true
and stays checkable. "An agent cannot use git" does neither.

