# Discovery Brief — <topic>

> Fill what you know; write "unknown" where you don't. "Unknown" is useful input, a guess
> written as fact is not. Delete the italic guidance as you go.

## 1. Decision this informs

- **Decision:** _the choice someone will make with the result — e.g. "whether to fund online
  self-booking for the clinic in H1", "which scheduling gaps go on the Q1 roadmap"._
- **Decider / readers:** _who decides; who else reads the summary (product lead, sales, eng
  leads)._
- **What would make this run a waste:** _e.g. "if it only tells us what the ticket tracker
  already says"._

## 2. Product context

_What the run must know about your own product so that solutions are grounded in what exists.
The solution and critique steps read this section by name._

- **Docs URL:** _where your product's public documentation lives, or "none"._
- **Core capabilities:** _what the product can already do that bears on this topic, in a
  line each._
- **Hard constraints:** _what it cannot or must not do: regulation, platform limits, contracts,
  an architecture you will not change. A recommendation that depends on a constraint listed here
  is an objection._
- **Who counts as "internal":** _the people and systems whose voice the run labels `internal`
  because they speak for your own company: your own staff, ticket tracker, wiki, roadmap and
  planning documents. Partners, vendors, customers and published sources are not internal._

## 3. Problem

_What is going wrong, for whom, and how you know. Describe the problem, not the fix. Ideas go in
§6._

- **Who has the problem:** _patients / front-desk staff / clinic managers / support team / … ·
  tier · region._
- **What they experience:**
- **Why now:**

## 4. Claims in this brief

_Every number or assertion the argument leans on, one per row. The run treats every one as a
claim to test, never as a premise. The most decisive thing to verify is often the figure that
everyone already repeats._

| Claim | Source (doc, person, gut) | How confident | If false, what changes |
|---|---|---|---|
| | | high / medium / low | |

## 5. Outcome you're aiming at

_A draft is fine. The behaviour or result that should change, not a deliverable. The run will challenge it at
Gate 1 and again at Gate 2._

- **Outcome:** _e.g. "more repeat bookings are made without calling the clinic"._
- **Metric:** _what you would count._
- **Can you observe it today?** _yes (where: booking data, ticket tracker, CRM, …) / no (who
  could tell you) / unknown. Metrics are often unobservable at first. Saying so up front saves a
  round._
- **Baseline, if known:**
- **Counter-metric:** _what must not get worse, e.g. no-show rate, support tickets, churn._

## 6. Ideas already on the table

_Solutions you or others already have in mind, including the one the brief was really written
for. They become candidate solutions in the tree. They are kept, never discarded, but they don't
sit at the root._

- 
- **Has this been tried before?** _past projects, epics, earlier discovery runs (slug), and
  whether to build on them or run independently._

## 7. Your hypotheses

- **What you believe the main cause or lever is:**
- **What else could explain it:** _the competing explanation. Two hypotheses the outcome can
  decide between work better than one._
- **What evidence would change your mind:**

## 8. Scope

- **In:** _channels, markets, customer tiers, product areas._
- **Out:**
- **Constraints on the output:** _e.g. "no effort estimates", "no customer names in the
  summary"._

## 9. Evidence plan

### Sources

| Source | Live connector? | If not, export you'll drop | Notes |
|---|---|---|---|
| Ticket tracker | yes / no | | projects to include / exclude |
| Wiki / docs | yes / no | | spaces; pages older than <date> count as history, not current |
| Feedback tool | yes / no | | |
| Call recordings | yes / no | call transcripts: | _who to pull: won, lost, churned, current_ |
| CRM | yes / no | win/loss, deal notes: | |
| Shared drive | yes / no | | |

_Any source with no live connector is reachable only through what you drop into the run. If
customer and market voice matter, the export is what supplies it; leaning on internal tickets
and wiki pages alone skews the run toward your own company's view._

### Weighting

_How much to trust each kind of evidence for this topic, e.g. "customer calls over internal
tickets; tickets older than 2024 are background only"._

### Files to drop in `inbox/local/`

_The run asks for these four fields per file, so filling them here saves a step. **"What it is"
says what the file is, not what it shows**: "call transcript, Acme, 2026-05-14", not "Acme
complains about checkout"._

| File | Use for (feedback / market_research / solutioning) | What it is | Date of material |
|---|---|---|---|
| | | | |

### Search terms

_Starting vocabulary, including internal jargon and old feature names. Collectors start from the
outcome and expand on it._

## 10. Market research

- **Competitors / products to compare:** _name every one you expect to see. The ledger can show
  what it found but not what it never looked for._
- **Partners / counterparty platforms:** _for integration topics, the platforms on the other side,
  plus links to their API docs, help centre and changelog. The receive side has to be checked in
  their docs, not yours._
- **Segments to profile:** _e.g. "30 regional clinics by size: booking system, payment provider,
  reminder channel"._
- **Trends / questions:**

## 11. Output you need

_Specific tables, comparisons or answers the summary must contain. Anything not listed here
competes for space under the word budget._

- [ ] _e.g. Table: booking tools A, B and C compared feature by feature_
- [ ] _e.g. Table: payment options offered by competing clinics_
- [ ] _e.g. Build / buy / partner per component_
