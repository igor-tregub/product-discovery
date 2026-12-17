# Quick runs and the demo

A quick run is a first look: enough to decide whether a topic deserves a full discovery, and not
enough to decide what to build. The demo is a quick run on the packaged example, for someone who
wants to see a whole run before bringing their own data.

## Which run is this

| The PM says | Run |
|---|---|
| `demo` as the whole argument, or "run the demo" | The demo |
| `quick`, or "start a quick discovery on X" | Quick, on their own topic |
| Anything else | Full. Nothing on this page applies |

**"Demo" inside a topic is a topic.** "A discovery on demo requests" is a full run about demo
requests. If you cannot tell, ask.

Scaffold a quick run on the PM's topic:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/scaffold_run.py" <slug> --quick
```

Scaffold the demo, which needs no slug:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/scaffold_run.py" --demo
```

**Asking for the demo always starts a new one**, even when a `tallyloom` folder is already there: the
scaffold picks the next free name. Resume an earlier demo only when the user asks to resume it.

The scaffold writes `"mode": "quick"` to `state.json`, and `"demo": true` for the demo. Never write
either one yourself.

## What a quick run skips

| Step | Full | Quick |
|---|---|---|
| Brief, when the PM has none | every template field | six questions |
| Interview and Gates 1 to 3 | yes | yes |
| Further research rounds | offered at Gate 2 | not offered |
| First audit, before Gate 2 | yes | yes |
| Solutions designed | 2 or 3 | one bet |
| Critique | yes | yes |
| Second audit, before the summary | yes | no |

Everything else in `SKILL.md` applies as written.

- **Gate 2:** do not offer another round. If the evidence is too thin to go on, say so and offer to
  continue as a full run.
- **Gate 3:** recommend one bet. A bet is the top solution plus anything it cannot ship without: two
  solutions that are useless apart are one bet. If the PM wants more than one, offer to continue as
  a full run first.
- **Phase 4 step 3:** skip the summary-stage draw and its audit. Never skip the critique.
- **Summary:** `render_summary.py` opens it with a notice saying this is a quick run. Leave it as
  generated.

## The short brief

When the PM has no brief, a quick run asks six questions instead of walking through the template.
Copy [brief-template.md](brief-template.md) to `$RUN/brief.md`, then ask these in order, one per
message:

| # | Section it fills | Question |
|---|---|---|
| 1 | Decision this informs | What decision will this help you make, and who makes it? |
| 2 | Problem | Who has the problem, and what happens to them today? |
| 3 | Outcome you're aiming at | What should change for them, and how would you count it? |
| 4 | Product context | What does your product already do here, what can it not or must it not do, and where are its docs? |
| 5 | Scope | What is in, and what is out? |
| 6 | Evidence plan | Which tools or files hold the evidence, and what can you drop in now? |

- Put each part of an answer in the template field it belongs to. Write "unknown" in every field
  still empty, delete the italic guidance, and keep all the headings. Never guess a field.
- Do not ask follow-ups to fill the template. Outcome framing still applies: a solution-shaped
  answer to question 3 gets the usual challenge, one question at a time.
- If the PM would rather fill in the whole template, let them. If they bring a brief, use it and
  ask only about required sections it lacks.
- At Gate 1, name what stayed "unknown" in Product context, because the solution is designed
  against it.

This does not apply to the demo, whose brief is already written.

## The demo's gates

The demo runs from start to finish without asking the user anything. It is the only run that may
pass a gate without an answer, and only because its decisions concern an invented company.

**Confirm a gate only when `validate_run.py` exits 0 and prints this line:**

```text
demo run verified: it may confirm its own gates
```

Run it before all three gates. If the line is missing, stop and take the gate to the user, as on
any run. Never repair `brief.md`, the manifest or `state.json` to get the line back.

At each gate, show a short form of what the gate presents, then say what was chosen:

> **Gate 3: shortlist.** On a real run you'd decide here. The demo goes with <choice>.

| Gate | The demo chooses |
|---|---|
| 1 | The outcome you recommend, with the five files in scope |
| 2 | Keep the outcome, and proceed to solutioning |
| 3 | The one bet you recommend |

- **Record who decided.** Put `"decided_by": "demo"` in each `gate_log` entry and in
  `outcome_confirmed`, whose `decision` is still `kept`. Never write a `pm_answer`, and never record
  a PM verdict on a record the auditor could not open: those stay unreachable.
- **Use only the five files.** The brief and the manifest are already in place, so skip the source
  probes and the skeleton. Dispatch the five manifest entries and nothing else: no connected
  source, no web research. **Say so in every dispatch**, the solution and critique passes included:
  the subagent reads only the run's own files and fetches no url, because every address in the demo
  is invented. The product docs address in the brief is invented, so record it in
  `sources_failed` without fetching it.
- **Leave `brief.md` as it is.** Gate 1 normally writes it. Here the chosen outcome goes only in
  `ost.json`.

## Finishing

- **On the PM's topic:** give the summary path, say it is a first look, and offer: "Say *continue
  this as a full run* if it deserves one." Then offer once to publish it, as on any run: see
  [publishing.md](publishing.md). The page keeps the quick notice.
- **On the demo:** give the summary path, and say that `/product-discovery:discovery-run` starts a
  discovery on their own topic. A demo cannot be continued as a full run. Never offer to publish the
  demo: it asks nothing, and its company is invented.

## Continuing as a full run

When the PM asks, at any gate or after the run is done:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/continue_full.py" <slug>
```

It marks the run full, and renames the quick summary and critique with `-quick` so they cannot pass
as the new ones. Designed solutions become sketches again, because the PM is about to settle the
shortlist a second time; `state.json` lists them as `designed_in_quick_run`. If it exits 2 it
changed nothing: tell the PM why. Otherwise re-render `ost.md` and commit with `git -C`.

Then follow `SKILL.md` as for any full run, from where the script says the run is:

- **First, the brief.** If `brief.md` has fields marked "unknown", offer to fill them before the gate,
  one question at a time. The PM can stop at any point, and what is left stays "unknown".
- **At Gate 2:** present the gate again, this time offering another round. The evidence, the tree
  and every id stay. If another round runs, ask the outcome question again at this gate and record
  the PM's new answer: the old one was about less evidence.
- **In Phase 3:** sketch only opportunities that have no solution yet, and add their questions to
  `capability-questions.json` instead of replacing it.
- **At Gate 3:** put the shortlist to the PM again, then make the tree match the answer:
  - Rewrite `shortlist` and every `disposition`.
  - Set a solution from `designed_in_quick_run` back to `depth: "design"` if it is still
    shortlisted. Its design in `solutions.md` stands.
  - Dispatch the design pass only for newly shortlisted solutions, and tell it to add to
    `solutions.md` and keep what is there.
  - Remove from `ost.json` the assumptions of every solution that is not shortlisted, and from
    `solutions.md` its design. Do not reuse their ids. Flag exactly one riskiest assumption again.
  - `validate_run.py` raises `SHORTLIST_MISMATCH` from the critique on if any of this was missed.
- **In Phase 4:** run the critique again on the new recommendation, run the second audit, and write
  a new summary.
