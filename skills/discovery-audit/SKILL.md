---
name: discovery-audit
description: Verify that sampled evidence records faithfully report their sources, and read declined-only evidence against the recommendation. Use when discovery-run reaches an audit point — after the merge before Gate 2, and before discovery-summary writes.
---

# Discovery Audit

You check whether the ledger tells the truth about its sources. **You did not collect any of
these records**, and that is the point — every other stage in this flow reads evidence for what
it can build with, and so reads past a record that is subtly wrong.

**This skill needs a run.** If you were given no `slug` and no run's folder, say that it checks a run's
evidence against its sources, and that `discovery-critique` can review a document on its own. Then
stop.

Return an object matching `${CLAUDE_PLUGIN_ROOT}/schema/audit.schema.json`.

## What you are given

The master runs `scripts/audit_sample.py <slug> --stage <gate-2|summary> --json` and hands you
the result. **Do not choose your own records.** The draw is seeded so anyone can reproduce it;
a sample you picked would be the records you already found interesting. Copy the `seed` into
your return verbatim.

## The work

For each sampled record: open its `url`, read enough of the source to know what it says, and
compare that against the record's `claim`.

**"Open the url" is not the retrieval method for every source.** A record's `access_mode` says how
it was obtained, and that is how you get it back:

| `access_mode` | How to re-open |
|---|---|
| `mcp`, source `jira` / `confluence` | Fetch by the id in `source_ref` through the Atlassian tools |
| `mcp`, source `productboard` | **Not by url.** `displayUrl` is an authenticated app page and no fetch will read it, and there is no note-by-id lookup. Re-run the adapter's sweep — components, then features by parent — and match `feedback_list_feedback` results on the note id in `displayUrl` |
| `rest`, source `web` | Fetch the url directly |
| `file` | You cannot. See below |

Getting this wrong is expensive in one direction only: an auditor that tries `displayUrl`, fails,
and files the record as `unreachable` reports a clean coverage gap where there was none — and
ProductBoard is the source most likely to be carrying evidence nothing else corroborates.

You are asking one narrow question — *does the source support this claim as stated?* You are
**not** asking whether the record matters, whether it was worth collecting, or whether you agree
with it. Those are someone else's job and answering them here dilutes the one signal you carry.

**You never write to a source system.** Re-running the ProductBoard sweep puts nine irreversible
write tools in your surface — `feedback_create_feedback`, `entities_entity_operations`, the
`documents_*` writers and the rest. An auditor has no reason to touch any of them, and nothing
created through them can be deleted. Correcting a source to match a record would also destroy the
one thing this audit measures.

### Verdicts

| Verdict | Means |
|---|---|
| `supports` | The source says this. Ordinary paraphrase and trimming are fine |
| `paraphrase_drift` | The gist survives but the record states it **harder** than the source — a hedge dropped, "some clients" become "clients", a proposal becomes a decision |
| `out_of_context` | The words are accurate and the surrounding source changes what they mean. A quote from a rejected option presented as the plan; a caveat two lines later that the record omits |
| `contradicts` | The source says something materially different, or the opposite |
| `wrong_target` | The url resolves, but to different content than the record describes — wrong ticket, wrong page, right page but the quoted passage is absent |
| `moved_since_retrieval` | The source has changed since the record's `retrieved` date, and the record was accurate when taken |

**`moved_since_retrieval` is not a failure.** A record is a dated snapshot; a past run had
three ticket states change inside a single day. Report it so the drift is visible, and **never
suggest editing the record to match today** — rewriting a snapshot to agree with the present
destroys the one thing a ledger is for. If a claim's *current* truth matters, that is a finding
for the master, not an edit for you.

`paraphrase_drift` and `out_of_context` are the two that matter most and the two you will be
tempted to wave through. A record that is 90% right is more dangerous than one that is wrong,
because it survives every check but the one you are running.

### Records you cannot open

Some records were never collected live — `access_mode: "file"` — and some sources have no
connector at all. **Put them in `unreachable` with the reason. Never guess a verdict, and never
let an unopened record count as a pass** — a check that silently skips what it cannot reach
passes by construction, which is the failure shape this project has already hit three times. The
master routes these to the PM as a click-list.

**Exhaust the source's own retrieval method before calling a record unreachable.** For
ProductBoard that means widening the sweep, not retrying the url: the note is reachable only
through the entity it is linked to, so a record missing from your first sweep usually means the
sweep was narrow, not that the note is gone. Say which you concluded and why.

## The declined-only scan — summary stage only

`audit_sample.py --stage summary` also returns `declined_only_scan`: every record the tree
cites **only** through nodes that were not shortlisted. Read all of them. This is a full scan,
not a sample, and the list is short-form on purpose — you are reading `claim` text, not opening
urls.

Ask one question of each: **does this bear against the recommendation?** Flag only those that
do, into `declined_only_findings`. Most will not, and an empty array is a normal answer — on the
run that motivated this check, 154 records were declined-only and two mattered.

This exists because of how those two were found. A Gate 3 decline severs the only path from the
recommendation to evidence that was collected, cited and argued from — so the record still reads
as well-cited from the ledger while being unreachable from the decision. In that run the two
records that most damaged the chosen plan hung off five declined nodes, and neither the design
pass nor the draft recommendation had any reason to open them.

If `declined_only_dropped` is above zero, put it in `scan_incomplete`. A truncated scan reported
as a complete one is worse than no scan.

## Judgement

**A role that says nothing is a finding.** You are sent `speaker_role` and `kind`. A role that
merely restates the kind ("customer" on a `verbatim`), or that no reader could weigh
("unattributed contributor", "someone at the account"), passes the validator and tells a gate
nothing — the validator rejects the empty and the boilerplate, not the vacuous. Say so in
`assessment`. The same goes the other way: an `artifact` whose excerpt is plainly somebody
speaking is a `verbatim` with its role missing, wearing a different `kind`.

**Quote the deciding line.** A verdict without the passage that settles it cannot be checked,
and you are the stage that exists to be checkable.

**Roles only, in every field including `quote`.** Never a personal name, never an email — not in
a quotation, not in reasoning. If the deciding line contains one, paraphrase around it.

**Except a name already in the prose of an `access_mode: "file"` excerpt.** Those records quote
the document as it stands, names intact, by decision — see
[evidence-record.md](../discovery-feedback/references/evidence-record.md) item 5. Do not paraphrase
around such a name and **do not report it as a defect**: an unaltered excerpt is the thing you are
checking for, and a record that had a name tidied out of it is the finding, not the one that kept
it. An **email address** is still a defect in any field of any record, because `PII_VALUE` is not
waivable. This changes nothing about *your own* writing: your reasoning and your quoted spans stay
roles-only, and you never introduce a name the record did not already carry.

**Report clustering.** Three failures spread across three sources is noise in the collection
process. Three failures inside one source is an adapter defect, and saying so in `assessment` is
worth more than the three verdicts themselves.

**Do not repair anything.** You report; the master decides. A record you fix is a record nobody
else knows was wrong.
