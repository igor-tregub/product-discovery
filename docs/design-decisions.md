# Design decisions

Why the plugin is built the way it is. Each section states the decision, the reason, and what it
costs.

## Gates, and no unattended mode

A run stops three times: after scope, after research, and at the shortlist. It never moves past a
gate without an explicit answer.

Discovery output is a decision, and the decisions that shape it belong to the PM: what outcome to
chase, whether the evidence changed that outcome, which opportunities to pursue. An agent that
runs end to end produces a confident document built on choices nobody made. Gates also put the
cheap correction at the cheap moment. Narrowing scope at Gate 1 costs a sentence; discovering at
the summary that the outcome was framed wrong costs the run.

Each gate asks for a decision, not approval of a document. Gate 2 also puts the outcome back to
the PM, because it is the one thing framed before any evidence existed, and nothing else in the
flow would ever ask about it again.

The cost is that a run needs the PM present at three points. That is deliberate.

The packaged demo is the one exception. Someone deciding whether to use the plugin should see a
whole run before bringing their own data, and the demo's decisions concern an invented company, so
no real choice goes unmade. The exception is checked rather than trusted: the validator compares the
run's brief and files with the packaged ones and refuses evidence from anywhere else, the run cannot exempt itself from that check,
and the summary says that no person made its decisions.

A quick run is not an exception. It does less work, and its PM still answers every gate. What it
gives up is named at the top of its summary, because a first look that reads like a full discovery
would be used as one.

## Sources are read-only, enforced by a hook

A discovery reads. Every skill says so, but an instruction to a model is not enforcement, and the
connectors a discovery reads from (ticket trackers, wikis, feedback tools) expose write tools that
have no undo. A connector's write tools sit in every subagent's tool surface whether or not that
subagent has any business with the source.

So the plugin ships a `PreToolUse` hook rather than a paragraph. It denies any MCP tool that is not
plainly a read while a run is collecting, and asks the PM from solutioning on, when writing
something somewhere may be exactly what they want.

Two choices inside the hook are worth naming:

- **Unknown means write.** A tool whose name carries no read verb is treated as a writer. This
  blocks harmless tools too, such as a browser's `navigate`, during the early phases. Failing
  closed on a tool nobody classified is the right side to err on when the alternative is an
  irreversible write to a customer's system.
- **Names, not semantics.** The hook classifies by tool name because that is all it can see. A
  writer whose name reads like a read gets through. This is stated in the README rather than
  hidden, because a protection whose limits are unknown gets trusted further than it should be.

The hook also runs on Python 3.8+ and denies on any internal error. A hook that refused to start
on an old interpreter would let every call through.

## A script writes the published page

The summary cites evidence by ids that mean nothing outside the run folder, so it cannot be posted
as it is. An agent could rewrite it for each destination. Instead a script builds the page from the
summary and the agent only sends it.

A published page has left the folder, and nobody reading it can check it against the run. So what is
on it has to be decided before it goes: the same summary always gives the same page, the PM reads that
text before approving it, and a missing source stops the script instead of vanishing. A page an agent
wrote would be a second argument, free to drift from the first.

Publishing is a phase of its own. A finished run constrains nothing, so the hook would not ask before
the post. Making it ask after every finished run would put a prompt on every connector write in that
folder for good. The phase lasts as long as the post.

The cost is plain formatting: headings, lists and tables, and none of what Confluence or Notion can
do beyond them.

## One plugin, not a zip per skill

Five skills are useful without a run, and claude.ai users want them too. The obvious package is one
zip per skill, but the skills share their evidence rules and writing style, so each zip would carry
copies, and copies drift. claude.ai installs whole plugins, and a skill there can open another
skill's files, so the plugin itself is the package and nothing is copied.

The cost is a list with two entries that do not work alone. The full run and the audit say so, and
point to the ones that do.

The two modes share one file per skill for the same reason. What a standalone answer loses is named in
the README: no merged evidence, no audit and no gate stands behind it.

## The `internal` voice

Every evidence record carries a `voice`: `customer`, `partner`, `internal`, `vendor` or
`published`. It records whose mouth the words came from, not whose opinion they describe.

`internal` exists because much of what a product team calls customer feedback is its own staff
relaying customers: a support agent's note, a customer success manager's summary of a call. That
material is useful, but it is mediated, and a recommendation that rests mostly on the company
restating its customers is weaker than it looks. With a dedicated voice, that share is a count the
validator prints at every gate (`VOICE CONCENTRATION`) instead of something a reader has to
reconstruct. Your own company's published docs are `internal` too, never `vendor`, so the product's
description of itself cannot pass as third-party evidence.

`speaker_role` stays beside `voice` as free text. That is what makes a wrong `voice` visible:
`customer` next to "support agent" reads as a mistake in a way a lone enum never does.

The brief template asks who counts as internal for your company, because the line is not always
obvious: resellers, agencies and partner staff sit near it.

## Subagents inherit the session model

Research, synthesis, the audit and the critique all run as subagents, and none of them sets a model
override. They inherit whatever model the session uses.

This is a quality decision, not an oversight. Evidence collection looks like mechanical work, but
it is where citation fidelity is won or lost. In earlier runs, collectors on a cheaper model
paraphrased quotes, and the citations built on them stopped supporting their claims. Every
downstream check assumes an excerpt says what the source said; a collector that drifts breaks
that assumption invisibly.

Cost is handled differently. The work that really is mechanical (merging fragments, assigning ids,
validating, rendering the tree and the critique, drawing audit samples, enforcing the summary's word
budget) is Python and costs no model time at all. A cheaper model for narrow steps would only be
considered if a citation-fidelity check on the demo run still passed with it.

## Python for everything checkable, standard library only

Most of a discovery is judgement: what counts as evidence, whether a citation supports a claim.
Judgement lives in skill instructions, where it is cheap to change. Python is confined to what must
be reproducible, countable or capable of failing a gate. Every step the run gates on is an exit
code, not the agent's reading of some output.

Standard library only, because every dependency is a step that can fail on a machine nobody can
debug remotely. The cost is that the JSON schemas given to subagents are not validated by a schema
library. The validator's rules are hand-written instead, and parity tests fail when a schema and
its rules drift apart, for most of the schemas.

## Generated where it can be generated

`ost.md` and `critique.md` are rendered whole from JSON. `summary.md` is a generated frame the
summary agent writes into. All three renderers have a `--check` mode that fails when the file on
disk no longer matches its source. A hand-typed table cannot be compared to anything; a generated
one can be wrong, and therefore can be caught.

The summary's word budget is derived from the tree, so a run with more solutions buys more words,
and an over-long summary fails rather than being advised to shrink.

## Disclosed rather than gated

Some questions have no honest rule: whose voice the evidence carries, how independently a node was
sourced, how much of a document's argument rests on assertion. A rule would have to guess which
paragraph needed a citation, would fire on the wrong ones, and would teach its reader to skip it.
For these the validator prints a count at every gate, including when the count is zero, and cannot
fail the run. An absent line and a zero read identically; only one of them is a disclosure.

## Roles, never names

Records name a speaker's role, never the person. Fields that would name a person
(`speaker_name`, `email`, `attendees` and the like) are rejected, and so is an email address
anywhere in a record, the excerpt included. Those two rules are the ones a run cannot waive: a run
is not the party with standing to waive a customer's privacy. A name inside a quotation is left
alone, because altering a quotation is what the audit exists to catch.

## Each run is its own git repo

A run is created as a git repo of its own, with no remote, and committed at every gate.

Gates are decisions, and a commit per gate makes each one recoverable: what the tree looked like
when the PM approved it, and what changed after. Separate repos keep runs out of whatever project
you happen to start Claude in. The runs directory gets a `.gitignore` of its own so a surrounding
repo never tracks a run.

No remote, because a run holds customer material, and a push cannot be recalled. Inside the run,
`inbox/` and `evidence-fragments/` are git-ignored: they hold raw, unredacted exports and the
collectors' working files. The quoted, attributed and bounded excerpts in `evidence.json` are the
part meant to travel. The hook denies `git push`, `git bundle`, adding a remote and setting a
remote URL on run repos in every phase.

That protection is best effort. It parses the command line, so an alias, `sh -c`, or a path
written with `$VAR` gets past it. And the likeliest leak, copying the folder somewhere, is
not something any code here can see. The rule is stated to the user for that reason: a run folder
does not leave the machine.
