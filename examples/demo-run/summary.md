# Discovery Summary — demo-run

## Part 1 — For everyone

_No knowledge of the discovery tool is needed to read this part._

<!-- generated:outcome -->
## 1. Outcome

**More retailers reorder during pre-order windows, and the reorders they place are confirmed as ordered.**

- **Metric:** Share of active retailers placing at least one reorder before the window closes; counter-metric: share of reorder lines the brand short-confirms or cuts to zero.
- **Baseline:** 21% of active retailers reordered in the SS26 windows (ordering analytics, per the brief); short-confirm rate unknown.
- **Target:** 30% of active retailers in the AW27 windows, with the short-confirm rate no higher than SS27.
<!-- /generated:outcome -->

<!-- generated:tree -->
## 2. The tree

5 opportunities, 7 solutions.

```mermaid
graph TD
  OUT-1["Retailers reorder in-window, and reorders land"]
  OPP-1["Retailers can't see what is left in a window"]
  OPP-2["Reorders are accepted, then cut later"]
  OPP-3["Brands can't keep allocation current in Tallyloom"]
  OPP-4["Retailers miss the window close"]
  OPP-5["Sell-through is known too late to reorder"]
  SOL-1["Availability bands with brand-set thresholds"]
  SOL-2["Live stock counter: exact units per size"]
  SOL-3["Cap reorders at remaining allocation"]
  SOL-4["CSV upload of remaining allocation"]
  SOL-5["Allocation through the Stock API"]
  SOL-6["Window-close reminders with reorderable lines"]
  SOL-7["Reorder suggestions from till sell-through"]
  OUT-1 --> OPP-1
  OUT-1 --> OPP-2
  OUT-1 --> OPP-3
  OUT-1 --> OPP-4
  OUT-1 --> OPP-5
  OPP-1 --> SOL-1
  OPP-1 --> SOL-2
  OPP-2 --> SOL-3
  OPP-3 --> SOL-4
  OPP-3 --> SOL-5
  OPP-4 --> SOL-6
  OPP-5 --> SOL-7
```

| | Opportunity | Records | Confidence | Disposition |
|---|---|---|---|---|
| OPP-1 | Retailers cannot see what is left of a style in an open window, so they ask the brand's rep or skip the reorder. | 12 | high | shortlisted |
| OPP-2 | Reorders are accepted past what the brand can make, then cut after the retailer has planned around them. | 11 | high | runner_up — SOL-3 needs the same allocation data and should follow once bands have run one window. |
| OPP-3 | Brands keep remaining allocation in spreadsheets or an ERP and have no low-effort way to keep it current in Tallyloom. | 12 | medium | shortlisted — Shortlisted with OPP-1: SOL-4 supplies the data SOL-1 displays. |
| OPP-4 | Retailers miss the window close because nothing tells them it is coming. | 5 | medium | not_shortlisted — Customer success will send a manual close reminder for AW27; SOL-6 waits for its result. |
| OPP-5 | Retailers learn what is selling from weeks of till data, by which time the window is nearly shut. | 2 | low | owned_elsewhere — Retailer sell-through belongs to the analytics team; handed over with EV-9 and EV-32. |
<!-- /generated:tree -->

<!-- generated:selected -->
## 3. Selected opportunities and solutions

### OPP-1 — Retailers cannot see what is left of a style in an open window, so they ask the brand's rep or skip the reorder.

- **SOL-1** — Show a band (Available, Limited, Last units) on each pre-order style, with thresholds the brand sets, computed from the brand's remaining allocation.
  - Feasibility medium · effort M · evidence EV-6, EV-25, EV-52, EV-55, EV-17, EV-16, EV-29, EV-33

### OPP-3 — Brands keep remaining allocation in spreadsheets or an ERP and have no low-effort way to keep it current in Tallyloom.

- **SOL-4** — Let brands upload remaining allocation per style and size as a CSV, reusing the at-once stock import format, weekly or more often during a window.
  - Feasibility high · effort S · evidence EV-47, EV-18, EV-26, EV-12, EV-3, EV-21

<!-- /generated:selected -->

## 4. Why this, and not the others


Ship availability bands (SOL-1) and the allocation upload that feeds them (SOL-4) as one piece of work. Retailers cannot see what is left of a style, so they message the brand's rep before reordering and wait one to three days (EV-27); one says that by then he has usually decided not to bother (EV-28). Support's availability macro ran 212 times in October against 64 in August (EV-51). Two retailers say a visible "last units" would make them order the same day (EV-16, EV-29).

Leadership's live stock counter is the wrong surface. No brand will show exact units (EV-6, EV-24), and three ask for a word they control instead (EV-6, EV-25, EV-52). One brand already fakes it by typing LIMITED into product names (EV-55).

The bigger finding is underneath. Pre-order lines hold no quantity, and brands keep their allocation in spreadsheets or an ERP (EV-3, EV-11). So there is nothing to show until brands can get it in. They ask for a bulk upload (EV-47), gave up typing per product (EV-12), and two say they would upload weekly, twice weekly near the close (EV-18, EV-26). That is why the upload is shortlisted beside the bands, and why they are one bet.

Three challenges survived. First, if brands stop uploading, the bands disappear and retailers are back where they are today; there is no fallback. Second, bands do not stop a reorder past what the brand can make, so the cut-reorder rate may not fall: the brand that measured its cuts tied the fix to a checkout cap, not to a label (EV-15). Third, the tests can only run when windows reopen in February, after the Q1 roadmap is set. The answer to the third is to commit Q1 to the upload and its staging check first, and put the retailer-facing bands behind the February test.

Where the evidence comes from: 29 records carry this recommendation, 20 of them in brands' and retailers' own words. Two accounts supply 11, because each also gave a long interview. Without them the case still stands on 18 records from eight other accounts.


<!-- generated:alternatives -->
## 5. Top three alternative solutions

_Write one paragraph per solution below this block, not inside it: everything between the sentinels is regenerated from `ost.json`, and only what you write outside counts towards the word budget._

_The first 3 solutions not taken to design, in tree order. The tree holds no ranking, so this is a list and not one — reorder what you write if these are not the three worth answering. Each needs the specific reason it lost: evidence weight, feasibility or effort, against the same outcome._

- **SOL-2** — Leadership's live stock counter: show exact remaining units per size on the pre-order product page.
  - Opportunity OPP-1 · feasibility low · effort M
  - Owed: **why it lost**
- **SOL-3** — Stop a reorder at the brand's remaining allocation at checkout, and offer a 'request more' message to the brand for the excess.
  - Opportunity OPP-2 · feasibility medium · effort M
  - Owed: **why it lost**
- **SOL-5** — Accept remaining allocation through the Stock API so a brand's ERP can push it, the way at-once stock levels are pushed today.
  - Opportunity OPP-3 · feasibility unknown · effort L
  - Owed: **why it lost**

_Not listed here: 2 further sketched solutions. `ost.md` has the full list._
<!-- /generated:alternatives -->

**SOL-2, the live stock counter**, lost on willingness, not on effort. It is as cheap to build as the bands, but every brand asked refuses exact numbers (EV-6, EV-24), and showing production volumes without a brand's opt-in is ruled out for the product. It would ship switched off.

**SOL-3, a cap at checkout**, is the runner-up and the likeliest next step. It attacks cut reorders directly (EV-15, EV-44). It lost because it needs the same allocation data, and a hard stop on stale data turns away orders a brand could have filled. Run it after the bands have had one window of uploads.

**SOL-5, allocation pushed from an ERP**, lost on unknowns. One brand asked for it (EV-49), but which ERPs brands run is unknown and the only evidence it works is a competitor's own release notes (EV-35). The upload reaches every brand with a spreadsheet now.


<!-- generated:risks -->
## 6. Risks

_Write one paragraph per row below this block, not inside it: everything between the sentinels is regenerated from `ost.json`, and only what you write outside counts towards the word budget._

_One row per pursued solution per category. Each paragraph says what could go wrong, why it is plausible in this run and not in general, and what it would cost. Fold in the critique's surviving objections that bear on delivery._

- **SOL-1** — Show a band (Available, Limited, Last units) on each pre-order style, with thresholds the brand sets, computed from the brand's remaining allocation.
  - **delivery**
  - **commercial**
  - **platform**
- **SOL-4** — Let brands upload remaining allocation per style and size as a CSV, reusing the at-once stock import format, weekly or more often during a window.
  - **delivery**
  - **commercial**
  - **platform**
<!-- /generated:risks -->

**SOL-1, delivery.** A band that is wrong does more harm than no band: one retailer says a single "plenty" followed by a cut ends his trust (EV-30). Agent orders reach brands a day late (EV-22) and move a few units (EV-19), so Monday's band can be wrong by Thursday. Bands hide after seven days without an upload, which limits the damage but not the cause.

**SOL-1, commercial.** Bands may not move the counter-metric. They inform the buyer and still let a reorder past allocation through (EV-44). If the cut rate stays flat while reorders rise, brands cut more lines, not fewer.

**SOL-1, platform.** Pre-order lines hold no quantity today. If the staging check fails, the bands need a new data model, and the effort moves from M to L.

**SOL-4, delivery.** Brands stop uploading. Two estimate weekly uploads (EV-18, EV-26); that is intent, not behaviour. If uploads lapse after a week, every band expires and the pair delivers nothing.

**SOL-4, commercial.** A competitor charges for allocation sync on its top plan (EV-36). Charging for the upload would exclude the small brands asking for it (EV-47), so it ships on every plan and earns nothing directly.

**SOL-4, platform.** The upload reuses the in-stock import format, which the product documentation would confirm; that documentation could not be reached. If the format does not carry over, the upload needs its own importer.


<!-- generated:tasks -->
## 7. Tasks to validate and mitigate

_Write one task per assumption below this block, not inside it: everything between the sentinels is regenerated from `ost.json`, and only what you write outside counts towards the word budget._

_Riskiest first, then tree order. Each task names **how it could be falsified** and **the cheapest test** that would do it — cheapest in days and access, not in ambition._

- **ASM-1** _(riskiest)_ — During an open window, most brands with caps upload remaining allocation at least weekly, so no band is more than seven days out of date.
  - Type: usability · tests SOL-4
  - The tree records a test for this one; read it in `ost.md`
  - Owed: **how it could be falsified**, **the cheapest test**
- **ASM-2** — Brands with caps will switch bands on for their collections when they set the thresholds themselves.
  - Type: desirability · tests SOL-1
  - The tree records a test for this one; read it in `ost.md`
  - Owed: **how it could be falsified**, **the cheapest test**
- **ASM-3** — A Limited or Last units band brings reorders forward rather than putting retailers off, so the in-window reorder rate rises and the short-confirm rate does not.
  - Type: viability · tests SOL-1
  - The tree records a test for this one; read it in `ost.md`
  - Owed: **how it could be falsified**, **the cheapest test**
- **ASM-4** — A pre-order line can carry a quantity through the at-once stock import without order confirmation treating it as stock on hand.
  - Type: feasibility · tests SOL-4
  - The tree records a test for this one; read it in `ost.md`
  - Owed: **how it could be falsified**, **the cheapest test**
<!-- /generated:tasks -->

**ASM-1, the riskiest.** Falsified if fewer than five of eight randomly chosen brands with caps send their allocation twice a week for two weeks running, or if more than one line in five differs from what they later confirm. Cheapest test: ten working days of email, no build, in the last fortnight of an AW27 window.

**ASM-2.** Falsified if fewer than five of the same eight brands say they would switch bands on. Cheapest test: one week with a clickable settings mock.

**ASM-3.** Falsified if retailers who receive a weekly band email built by hand do not reorder more than a random control half, or are cut more often. Cheapest test: two weeks inside the ASM-1 run, sent by customer success.

**ASM-4.** Falsified if order confirmation reserves or blocks against an imported pre-order quantity. Cheapest test: three engineer-days on staging, and the one to run in Q1 before anything else.


---

## Part 2 — How this conclusion was reached

_For the PM who ran the discovery._

## 8. Method and what it rests on


Five dropped files were collected one per collector and merged into 55 records (`evidence.json`) with 3 inference entries held apart. Every record is `access_mode: file`, `source: local`. That is why `SOURCE CONCENTRATION` names all five opportunities: one system, by construction.

**Precision audit.** Gate 2 sampled 5 records and the summary stage 5 more (`audit-gate-2.json`, `audit-summary.json`). The auditor could open 0 of 10: 8 have originals in a call tool or support desk with no connector, and 2 have no online original. There is no pass rate. At Gate 2 the PM compared the five sampled records with their export rows and all five matched; the recordings and tickets themselves were not reopened. The summary-stage scan of 19 declined-only records found 3 that bear against the recommendation (EV-30, EV-15, EV-9). Section 4 and the risks carry the first two.

**Accounts.** Halden Goods and Fernhollow Knitwear supply 20 of the 48 feedback records; each also gave an interview. All exports were placed on 2026-12-09 and cover August to November 2026.

**Unverifiable records.** 13 records cite the two interview notes and have no online original; 7 of them carry the recommendation. Each of the 7 has a call or ticket from another account saying the same (`critique.json`, unverifiable block).

**Inference, not load-bearing.** INF-1: brands refuse numbers because numbers expose production volume. INF-2: Ordervane solved display, not data supply, on its own documentation only. INF-3: no competitor in the notes shows exact units. INF-1's basis names rows, not records, so its support cannot be weighed.

**Unreachable source.** The product documentation could not be reached. It would most change the platform risks in section 6: whether pre-order lines can hold a quantity, and whether the import format carries over. ASM-4 is the substitute.


<!-- generated:evidence_base -->
## Appendix — evidence base

55 records.
- local: 55

**Sources that could not be reached:** 1 — reasons are recorded in full in `state.json`

- product docs (https://docs.tallyloom.example.com)

**Records nobody can re-open:** 13 — cited to a dropped file with no online original, not retained after the run

**Records the validator does not ask to attribute:** none — every record names a speaker_role or sits in a kind that has one. A further 1 share those kinds and name a role anyway, so the kind does not decide it.
<!-- /generated:evidence_base -->

<!-- generated:reproduce -->
## Appendix — how to reproduce

- Run: `demo-run`
- Tree: `ost.json` / `ost.md`
- Ledger: `evidence.json`
<!-- /generated:reproduce -->
