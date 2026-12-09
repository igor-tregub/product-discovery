# In-Context Merge and Integrity Checklist

Performed by the master. **These are the guarantees a script would enforce; performed by hand
they are self-checks, so work through them literally rather than from memory.**

## Merge procedure

Run after every research round, before Gate 2.

1. Read every `$RUN/evidence-fragments/*.json` in filename order — including earlier rounds'
   files, which are kept rather than overwritten. Already-merged records will be caught by the
   dedup step, so re-reading them is safe and makes the merge reproducible from the fragments
   alone.
2. Read the existing `$RUN/evidence.json`. Note the highest existing `EV-` number and the
   highest `INF-` number.
3. For each fragment record, in order, compute a dedup key:
   `(source, source_ref, first 120 chars of excerpt with runs of whitespace collapsed and
   lowercased)`.
   - If the key matches a record already in the ledger, **skip it** and count it as a duplicate.
   - Otherwise append it with the next `EV-` number.
4. Append `inference` entries with the next `INF-` numbers.
5. **Never renumber an existing record.** A record that already has an id keeps it forever,
   even if fragments arrive out of order. Renumbering silently invalidates every tree node
   citing the old id, and nothing will tell you.
6. Report: added, duplicates skipped, total, and a per-source count. Show this at Gate 2.

## Integrity checklist

Run before every gate, and before `discovery-summary` writes. Report failures rather than
fixing them silently — a failure usually means a subagent misunderstood something worth knowing.

**Every item here checks that something *resolves*, not that it is *true*.** A citation can
point at a real record whose excerpt misreports its source, and nothing below would notice. The
precision audit in [gates.md](gates.md) is the check for that; this list is necessary and is not
sufficient. When both have run, say which one passed rather than reporting one clean result.

**Ledger**

- [ ] Every record id is unique
- [ ] Every record carries a citation: a `url` beginning `http://` or `https://`, or a
      `local_ref` naming a file the input manifest declares, or both. Never neither
- [ ] Every record carrying a `local_ref` has `access_mode: "file"` — only a record read from a
      file has one
- [ ] Every record has a `date` in `YYYY-MM-DD` form
- [ ] Every record has a non-empty `excerpt`
- [ ] Every record has a `voice` — `customer`, `partner`, `internal`, `vendor` or `published`.
      Whose mouth the words came from, never whose opinion they describe: someone at your own
      company relaying a prospect's win/loss feedback is `internal`, because they are who you are trusting
      to have relayed it. `validate_run.py` enforces the field and the enum
      (`MISSING_REQUIRED_FIELD`, `BAD_VOICE`); what it cannot see is a wrongly filed one, which is
      why this line is here and why `speaker_role` sits beside it as free text
- [ ] No record carries a field naming an individual (`speaker_name`, `contact_name`, `person`,
      `email`, `full_name`, `attendee`). Roles only.
- [ ] **No excerpt contains a personal name inline** — in particular no `@Name` mention text
      carried over from a Jira comment, and no display name pasted from a Slack thread quoted
      in Confluence. The field-name check above cannot see these.
- [ ] Every `access_mode: "file"` record has an `export_date`; flag any older than 30 days as a
      snapshot, with its age, at the gate
- [ ] Every `local_ref` names a file the input manifest declares (`UNKNOWN_LOCAL_REF`).
      `validate_run.py` enforces this; you are checking before it runs
- [ ] **No record carries both `url: null` and a `speaker_role` you could not trace to something
      the file itself says.** These records are excluded from the precision audit sample, so this
      line is the only place a vacuous role on one gets looked at. `meeting participant` repeated
      across a file's records is the shape to catch: it passes `validate.py`, which rejects an
      empty or placeholder role but cannot judge an unfalsifiable one
- [ ] Every `verbatim` and `summary` record has a real `speaker_role` — not null, not `unknown`,
      `n/a` or `tbd`. `validate_run.py` enforces this; you are checking before it runs.
- [ ] **No `artifact` record's excerpt is a first-person quotation or a conversational turn.**
      `kind` is the one field that changes what the provenance rule demands, and nothing else in
      the flow reads it — so relabelling a `verbatim` as an `artifact` clears the rule silently
      and for free. That is the cheap way out, and this checklist is the only thing looking.

**Tree**

- [ ] `outcome.metric` is non-empty
- [ ] **`outcome.statement` is non-empty** (`OUTCOME_WITHOUT_STATEMENT`). It is the sentence the
      PM approves at Gate 1 and the root every opportunity hangs off; an empty one rendered as
      `****` and an empty box in the diagram the gate presents, and validated clean until this
      rule existed
- [ ] The outcome cites nothing, **or** every id it cites resolves like any other node's. It is
      never *required* to cite — it is framed at Gate 1, before the research that would supply a
      citation — but an id it does name must exist and must not be quarantined inference. Neither
      was checked until recently: the outcome's `evidence` array sat in the one blind spot
      between the two citation passes
- [ ] **Once the tree has solutions, `state.json.outcome_confirmed` matches the outcome**
      (`OUTCOME_NOT_CONFIRMED`) — the PM was shown `gate2_outcome.py` at Gate 2 and answered, and
      neither the wording nor the round has moved since. See [gates.md](gates.md)
- [ ] Every node id matches `OUT-|OPP-|SOL-|ASM-` followed by digits only — no dots
- [ ] Every node id is unique
- [ ] Every `parent` / `opportunity` reference points at a node that exists
- [ ] Every evidence reference exists in the ledger
- [ ] **No node cites an `INF-` id.** Inference is quarantined; a node resting on it must say
      `unsupported: true` instead
- [ ] Every opportunity and solution has at least one evidence id, or `unsupported: true`
- [ ] **Every node whose own text is longer than the diagram box carries a `label` that fits**
      (`MISSING_SHORT_LABEL`), and no `label` is longer than the box (`LABEL_TOO_LONG`). The
      limit is **60 characters**, and **56 for an opportunity flagged `unsupported: true`**,
      which shares its box with the `[!] ` marker. It applies to the outcome, every opportunity
      and every solution — assumptions are exempt, because the diagram never draws one. `ost.md`
      is what the gate is shown, and a node whose title arrives as an ellipsis is a node nobody
      approved
- [ ] Exactly one assumption is flagged `riskiest`
- [ ] Every `depth: "design"` solution has at least one assumption
- [ ] Every opportunity carries a `disposition` once solutioning has run at design depth
      (`MISSING_DISPOSITION`), and at least one is `shortlisted` (`NOTHING_SHORTLISTED`).
      `not_shortlisted` is a real answer; no answer is not
- [ ] Every market-research gap names an opportunity id or a reason it was not pursued
      (`UNDISPOSED_GAP`). A gap with neither is one nobody decided about

**Documents**

- [ ] `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/render_summary.py" <slug> --check` exits 0 — the
      generated sections match the tree, and the argument is within the budget derived from that
      tree, which `--check` prints beside the word count (`SUMMARY_TOO_LONG`)
- [ ] `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/render_critique.py" <slug> --check` exits 0 —
      `critique.json` is on disk, carries its `unverifiable` block
      (`CRITIQUE_MISSING_UNVERIFIABLE`), and `critique.md` matches it

Both are skipped before Phase 4, when neither document exists yet.

## Committing the run

Every commit step in the master skill means exactly this, `git -C` and never `cd`. `$RUN` is
the run's own repo, so the commit holds that run and no other:

```bash
git -C "$RUN" add -A
git -C "$RUN" commit -m "<slug>: <what this phase produced>"
```

**The form matters, not just the result.** Claude Code prompts for `cd <dir> && git …` whenever
the `cd` changes directory, because git run in a newly entered directory can execute that
directory's hooks — and that is the shape an agent improvises when the step reads only "commit
the run repo". The prompt lands three times a run, at the end of each phase, which is precisely
when the PM is waiting on a gate. `git -C` carries no `cd`, so a single allow rule
covers it outright.

This is the same lesson as the ids: a step left to improvisation produces a different string
every time, and nothing downstream can be written to match it. An instruction that names the
command is the enforceable half.

**`add -A`, never `add -f`.** `inbox/` and `evidence-fragments/` are gitignored by the run's own `.gitignore`, which the scaffold writes, because they
hold full transcripts and CRM dumps rather than the excerpts that were agreed to be kept. `-A`
respects that; `-f` is how they would enter history, and history is the one place they cannot be
removed from.

**Never add a remote.** The plugin's PreToolUse hook denies `git push`, `git bundle`,
`git remote add` and `git remote set-url` aimed at a run repo — through `git -C`, from a working
directory inside the runs directory, or after a `cd` into it — in every phase, `done` included, so
this is enforced and not merely written down. The run repo holds customer excerpts and stays
local.

## Rendering the other two documents

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/render_critique.py" <slug>          # critique.json -> critique.md
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/render_summary.py"  <slug>          # frame, or refresh in place
```

`render_summary.py` is safe to re-run after the agent has written. It replaces the regions between
`<!-- generated:... -->` sentinels and leaves everything else exactly as found, so a re-render is
never the thing that deletes the argument. It refuses to write at all if a sentinel is unclosed.

Both take `--check`. Neither document may be hand-edited inside a generated region: the check
reports it as drift, and the next render discards it.

## Rendering `ost.md`

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/render_ost.py" <slug>
```

Regenerate after every change — never edit `ost.md` directly, and never let it carry wording the
JSON does not. **`validate_run.py` now fails on drift** (`OST_MD_DRIFT`, with the first differing
line), so a forgotten re-render is caught at the next gate rather than presented to the PM. This
matters because the gate shows `ost.md` while every agent reads `ost.json`: a stale view lets a
shortlist be approved against a tree that no longer exists, and nothing about the approval looks
unusual.

The structure below is what the script emits. It is kept here because the format is a contract
with the reader at the gate, not an implementation detail:

1. Title, then the line `_Generated from ost.json. Do not edit by hand._`
2. Outcome with metric, baseline, target
3. A `mermaid` `graph TD` block: one node per outcome/opportunity/solution, one edge per parent
   reference, unsupported opportunities prefixed `[!] `. Each box shows the node's `label` when
   it has one and its own text — `statement`, `need`, `summary` — when it does not, with double
   quotes replaced by single quotes and either one truncated to 60 characters. The renderer
   truncates rather than refusing, so an over-long box is how you see which nodes still need a
   label; the validator is what fails the run over it
4. Per opportunity: id, need, framing, parent, confidence, evidence ids, and `⚠ UNSUPPORTED`
   when flagged; then its solutions with depth / feasibility / effort / evidence, then their
   assumptions with type, `RISKIEST` marker, and test
