# Writing style

Every document this flow produces is read by a PM deciding what to build, and quoted in a room
where someone will click a citation. These rules apply to `summary.md`, `critique.md`,
`market-research.md`, `feedback.md` and `solutions.md`.

## Rules

1. **Lead with the claim.** The first sentence of a section says what is true. Reasoning follows
   it. A paragraph that arrives at its point in the last line makes the reader hold everything
   before it.
2. **One idea per sentence.** If a sentence has two clauses joined by a dash and a third in
   parentheses, it is three sentences.
3. **Prefer the verb to the noun built from it.** "We validated" over "validation was performed".
   "This fails when" over "there exists a failure condition in which".
4. **Name the actor.** "The collector drops the field" over "the field is dropped".
5. **A number instead of an adjective, wherever one exists.** "51 of 227 records" over
   "many records". If no number exists, say that.
6. **No stacked qualifiers.** One hedge per claim. "Possibly somewhat unclear" states nothing.
7. **Cut the throat-clearing.** "It is worth noting that", "it should be observed that",
   "in order to", "the fact that".
8. **Say the uncomfortable thing plainly.** A conclusion that the evidence does not support, a
   source that could not be reached, an objection that survived — these are the sentences the
   document exists for. Softening them is the one failure this flow cannot tolerate.
9. **Ordinary words.** Every example here shipped, in the document named beside it. An example
   that turned out to be invented would let a reader dismiss the rule, so these are quoted from
   the files. From `summary.md`: "unledgered", four times in one run; "the seam inverts the run's
   intuition"; "no channel carries client voice unmediated"; a draft claim the critique "correctly
   calls near-tautological"; and "Inference is quarantined and is not load-bearing". From
   `market-research.md` and `feedback.md`: "corroboration", once and twice. Count the word you
   quote, not its family — `critique.md` has "corroborated" and no "corroboration", and an
   earlier draft of this rule named it here on a stem count. Each of these is a common idea
   wearing an uncommon word: not in the evidence, the opposite of what we expected, nobody heard
   it first-hand, it says the same thing twice, set aside and not usable as proof, backing up.
   Nothing checks this — it is the one rule here with no mechanical guard, which is why the
   examples are named rather than described.

## Length

`summary.md` has a word budget derived from its tree: 500 words for the argument, 60 for each
alternative, risk and task the frame poses, and 500 for part 2.
`scripts/render_summary.py --check` prints it beside the count. Only what you write outside the
generated regions counts.

The old rule was a flat 1,500 words that was never raised. It is raised deliberately, on a
measurement, rather than quietly exceeded: a reviewer called the summary's risks unreadable, and
they were the most compressed section in the document at 23 words each, against 196 words per item
in `solutions.md`, which the same reviewer preferred. At 23 words there is no room for a subject,
a verb and a reason. The derived number is still a ceiling and not a target — a summary that
comes in well under it is a better summary.

## What this does not cover

This is style, not structure, and it is an instruction to a model — nothing verifies it. The only
mechanical check is the word count, which measures length and nothing else. Do not read a passing
budget as a passing document.

Parts of `summary.md` and all of `critique.md` are generated from JSON by
`scripts/render_summary.py` and `scripts/render_critique.py`. These rules govern what you write,
not the frame. In `critique.md` that means the objection text and the reasons; in `summary.md` it
means sections 4 and 8, and every paragraph written below a generated block. Do not hand-edit a
generated region to improve its prose, and do not write your own prose inside one — the next
render discards the edit, and `--check` reports it as drift in the meantime.
