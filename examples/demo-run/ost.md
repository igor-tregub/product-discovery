# Opportunity Solution Tree — demo-run

_Generated from ost.json. Do not edit by hand._

## Outcome — OUT-1

**More retailers reorder during pre-order windows, and the reorders they place are confirmed as ordered.**

- **Metric:** Share of active retailers placing at least one reorder before the window closes; counter-metric: share of reorder lines the brand short-confirms or cuts to zero.
- **Baseline:** 21% of active retailers reordered in the SS26 windows (ordering analytics, per the brief); short-confirm rate unknown.
- **Target:** 30% of active retailers in the AW27 windows, with the short-confirm rate no higher than SS27.

## Tree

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

## Opportunities

### OPP-1 — Retailers cannot see what is left of a style in an open window, so they ask the brand's rep or skip the reorder.

- **Framing:** pain
- **Parent:** OUT-1
- **Confidence:** high
- **Disposition:** shortlisted
- **Evidence (12):** EV-1, EV-5, EV-16, EV-27, EV-28, EV-29, EV-40, EV-45, EV-51, EV-2, EV-39, EV-33

#### SOL-1 — Show a band (Available, Limited, Last units) on each pre-order style, with thresholds the brand sets, computed from the brand's remaining allocation.

- **Depth:** design · **Feasibility:** medium · **Effort:** M
- **Evidence:** EV-6, EV-25, EV-52, EV-55, EV-17, EV-16, EV-29, EV-33
- **Rationale:** Brands will show a word they control and refuse a number (EV-6, EV-25, EV-52); one already fakes it in product names (EV-55). Retailers say a band would move them to order the same day (EV-16, EV-29). Ordervane ships the same pattern (EV-33). Feasibility medium, not high: pre-order lines carry no quantity today (brief, Product context), so this depends on OPP-3 supplying one. The product docs were unreachable, so the data model is unverified.

- `ASM-2` (desirability): Brands with caps will switch bands on for their collections when they set the thresholds themselves.
  - Test: One week. Show a clickable band settings mock to the eight ASM-1 brands. Falsified if fewer than five say they would turn it on for their next window.

- `ASM-3` (viability): A Limited or Last units band brings reorders forward rather than putting retailers off, so the in-window reorder rate rises and the short-confirm rate does not.
  - Test: Two weeks, in the ASM-1 run. For the eight brands, customer success sends each brand's retailers a weekly email with the band per style, built by hand from the uploads, to half of the retailers chosen at random. Compare reorder lines and short-confirmed lines per retailer between the halves. Falsified if the emailed half does not reorder more, or is cut more often.

#### SOL-2 — Leadership's live stock counter: show exact remaining units per size on the pre-order product page.

- **Depth:** sketch · **Feasibility:** low · **Effort:** M
- **Evidence:** EV-6, EV-24
- **Rationale:** Kept from the brief so the idea is weighed, not dropped. Every brand that spoke to it refuses exact numbers (EV-6, EV-24), and the Product context forbids showing production volumes without brand opt-in. Building it is no harder than SOL-1; getting brands to switch it on is the low feasibility.

### OPP-2 — Reorders are accepted past what the brand can make, then cut after the retailer has planned around them.

- **Framing:** pain
- **Parent:** OUT-1
- **Confidence:** high
- **Disposition:** runner_up — SOL-3 needs the same allocation data and should follow once bands have run one window.
- **Evidence (11):** EV-4, EV-15, EV-23, EV-41, EV-43, EV-44, EV-48, EV-30, EV-8, EV-53, EV-10

#### SOL-3 — Stop a reorder at the brand's remaining allocation at checkout, and offer a 'request more' message to the brand for the excess.

- **Depth:** sketch · **Feasibility:** medium · **Effort:** M
- **Evidence:** EV-15, EV-44, EV-42, EV-41, EV-48
- **Rationale:** The platform accepts any reorder because pre-order lines have no quantity (EV-44); a brand estimates a cap would remove half its cut lines (EV-15), and another asked for exactly this (EV-42). Same data dependency as SOL-1. A hard stop on stale allocation would turn away orders a brand could have filled, so it is riskier than a band.

### OPP-3 — Brands keep remaining allocation in spreadsheets or an ERP and have no low-effort way to keep it current in Tallyloom.

- **Framing:** need
- **Parent:** OUT-1
- **Confidence:** medium
- **Disposition:** shortlisted — Shortlisted with OPP-1: SOL-4 supplies the data SOL-1 displays.
- **Evidence (12):** EV-3, EV-11, EV-12, EV-18, EV-21, EV-26, EV-42, EV-47, EV-49, EV-22, EV-19, EV-35

#### SOL-4 — Let brands upload remaining allocation per style and size as a CSV, reusing the at-once stock import format, weekly or more often during a window.

- **Depth:** design · **Feasibility:** high · **Effort:** S
- **Evidence:** EV-47, EV-18, EV-26, EV-12, EV-3, EV-21
- **Rationale:** Brands keep allocation in spreadsheets (EV-3, EV-21), gave up on per-product typing (EV-12), and ask for bulk upload (EV-47). Two would upload weekly, twice weekly near the close (EV-18, EV-26). The Product context lists CSV import for at-once stock levels, so the format exists; whether pre-order lines can hold a quantity without being treated as stock on hand is a capability question.

- `ASM-1` (usability) **RISKIEST**: During an open window, most brands with caps upload remaining allocation at least weekly, so no band is more than seven days out of date.
  - Test: Ten working days, no build. Pick eight brands at random from those who set caps, not volunteers. Ask each to email its remaining-allocation spreadsheet every Monday and Thursday of the last two weeks of an AW27 window, in the at-once stock CSV format. Falsified if fewer than five of eight send two weeks in a row, or if more than one in five uploaded lines differs from what the brand later confirms.

- `ASM-4` (feasibility): A pre-order line can carry a quantity through the at-once stock import without order confirmation treating it as stock on hand.
  - Test: Three days of an ordering-squad engineer on staging: import a quantity onto a pre-order line and run a reorder through confirmation and shipment. Falsified if confirmation decrements, reserves or blocks against it as stock.

#### SOL-5 — Accept remaining allocation through the Stock API so a brand's ERP can push it, the way at-once stock levels are pushed today.

- **Depth:** sketch · **Feasibility:** unknown · **Effort:** L
- **Evidence:** EV-49, EV-11, EV-35
- **Rationale:** One brand's ERP already holds available-to-sell and it asked for an endpoint (EV-11, EV-49). Stocklark sells ERP sync on its top plan (EV-35), which is vendor self-description. Which ERPs brands run, and whether they expose allocation, is unknown: the counterparty side could not be checked, so feasibility is unknown.

### OPP-4 — Retailers miss the window close because nothing tells them it is coming.

- **Framing:** pain
- **Parent:** OUT-1
- **Confidence:** medium
- **Disposition:** not_shortlisted — Customer success will send a manual close reminder for AW27; SOL-6 waits for its result.
- **Evidence (5):** EV-13, EV-46, EV-50, EV-54, EV-31

#### SOL-6 — Email each retailer 7 and 2 days before a window closes, listing the lines they pre-ordered that can still be reordered.

- **Depth:** sketch · **Feasibility:** high · **Effort:** S
- **Evidence:** EV-54, EV-13, EV-46, EV-50, EV-31
- **Rationale:** Retailers missed closes or could not find the date (EV-13, EV-46, EV-50) and asked for a reminder (EV-54). One wants it to carry his own lines or it is noise (EV-31). Email notifications already exist (Product context); close dates are already held per collection.

### OPP-5 — Retailers learn what is selling from weeks of till data, by which time the window is nearly shut.

- **Framing:** pain
- **Parent:** OUT-1
- **Confidence:** low
- **Disposition:** owned_elsewhere — Retailer sell-through belongs to the analytics team; handed over with EV-9 and EV-32.
- **Evidence (2):** EV-9, EV-32

#### SOL-7 — Import retailers' till sell-through with their consent and suggest reorders on lines that are selling.

- **Depth:** sketch · **Feasibility:** unknown · **Effort:** XL
- **Evidence:** EV-9, EV-32
- **Rationale:** Retailers judge reorders on weeks of till data (EV-9, EV-32), but the one retailer asked does not want Tallyloom to see his sales (EV-32). No till integration exists. Feasibility is unknown and consent is the first question.
