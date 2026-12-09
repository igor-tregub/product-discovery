# Discovery Brief — Reorders in pre-order windows

> Tallyloom is a fictional company. Every person, brand, retailer and competitor in this demo is
> invented, and every URL uses a reserved example domain.

## 1. Decision this informs

- **Decision:** what we put on the Q1 2027 roadmap for pre-order reorders, ahead of the AW27
  pre-order windows that open in February. Leadership asked for "a live stock counter on the
  pre-order product page". This run decides whether that is the right bet, or what is.
- **Decider / readers:** the Head of Product decides. The Head of Customer Success, the brand
  partnerships lead and the ordering-squad engineering lead read the summary.
- **What would make this run a waste:** if it only restates the "is it still available?" tickets
  support already escalates, or if it recommends a counter that brands will refuse to fill in.

## 2. Product context

- **Docs URL:** https://docs.tallyloom.example.com
- **Core capabilities:**
  - Brands publish seasonal collections as line sheets with a pre-order window: an open date
    and a close date per collection.
  - Retailers place a first pre-order, then reorders on the same lines while the window is open.
  - The brand confirms each order line in full, in part ("short-confirmed") or at zero.
  - Catalogue import by CSV: styles, colours, sizes and wholesale prices. No quantity column.
  - At-once (in-stock) lines carry a stock level, set by CSV or by the Stock API. Pre-order
    lines carry no quantity at all.
  - Email notifications on order confirmation and shipment.
- **Hard constraints:**
  - Tallyloom holds no production data. Each brand owns its allocation (how many of a style it
    will make and sell) and many keep it outside Tallyloom.
  - A retailer must never see another retailer's orders or quantities.
  - Exact production volumes must not be shown to retailers without the brand opting in.
  - No native ERP connectors. Brands integrate through CSV and the public Orders and Stock APIs.
- **Who counts as "internal":** Tallyloom staff (customer success managers, support agents,
  product managers), the support desk's internal notes, and Tallyloom's own docs and analytics.
  Brands and retailers are customers. Competitors and trade press are vendor and published.

## 3. Problem

- **Who has the problem:** retailer buyers at independent boutiques reordering during a
  pre-order window, and the brand wholesale teams who confirm those reorders. All tiers, EU and
  UK.
- **What they experience:** retailers cannot see what is left of a style, so they ask the brand's
  rep, guess, or skip the reorder. Brands cut reorders they cannot fill after the retailer has
  planned around them.
- **Why now:** "is it still available?" contacts rose through the SS27 windows, and AW27 windows
  open in February 2027.

## 4. Claims in this brief

| Claim | Source (doc, person, gut) | How confident | If false, what changes |
|---|---|---|---|
| Retailers reorder less than they would because they cannot see what is left | Customer success, gut | medium | The outcome is about something else, maybe late sell-through data |
| Brands know their remaining allocation and would share it | Brand partnerships lead | low | Any visibility feature has nothing to show |
| Short-confirmed reorders are a top support complaint | Support team lead | medium | OPP on cut reorders drops in priority |
| About 21% of active retailers reorder at least once in a window | Ordering analytics, SS26 | high | Baseline moves |

## 5. Outcome you're aiming at

- **Outcome:** retailers reorder with confidence because they can see what is left in
  pre-order windows.
- **Metric:** share of active retailers who place at least one reorder before the window closes.
- **Can you observe it today?** yes, in ordering analytics, per window.
- **Baseline, if known:** 21% in the SS26 windows.
- **Counter-metric:** share of reorder lines the brand short-confirms or cuts to zero. Must not
  rise.

## 6. Ideas already on the table

- A live stock counter on the pre-order product page (leadership's ask).
- A "request more" button that messages the brand.
- **Has this been tried before?** No earlier discovery run. One brand tried hand-editing
  quantities into product names last season.

## 7. Your hypotheses

- **What you believe the main cause or lever is:** missing visibility of remaining allocation.
- **What else could explain it:** retailers only learn what sells after weeks of till data, by
  which time the window is nearly shut. Visibility would not help them then.
- **What evidence would change your mind:** brands saying they cannot or will not keep
  allocation current; retailers saying they reorder on sell-through alone.

## 8. Scope

- **In:** pre-order windows, reorders, brand allocation, the retailer ordering screens.
- **Out:** at-once (in-stock) ordering, payments and terms, invoicing.
- **Constraints on the output:** no effort estimates beyond S/M/L/XL; no retailer named in a
  claim about its own buying volume.

## 9. Evidence plan

### Sources

| Source | Live connector? | If not, export you'll drop | Notes |
|---|---|---|---|
| Ticket tracker | no | support desk export, Aug–Nov 2026 | `tickets.csv` |
| Wiki / docs | no | | product docs at the docs URL above |
| Feedback tool | no | | none in use |
| Call recordings | no | call snippet export: `calls.csv` | brand and retailer calls, Sep–Nov 2026 |
| CRM | no | | not needed |
| Shared drive | no | two interview notes | written by the PM |

### Weighting

Retailer and brand words over our own staff's. Support agents' internal notes are context, not
customer voice.

### Files to drop in `inbox/local/`

The two notes live in `inbox/notes/` here and are dropped flat into `inbox/local/`.

| File | Use for (feedback / market_research / solutioning) | What it is | Date of material |
|---|---|---|---|
| calls.csv | feedback | call snippet export, call tool, Sep–Nov 2026 | 2026-11-18 |
| tickets.csv | feedback | support desk export, Aug–Nov 2026 | 2026-11-25 |
| interview-fernhollow-2026-10-07.md | feedback | PM interview notes, Fernhollow Knitwear | 2026-10-07 |
| interview-halden-2026-10-21.md | feedback | PM interview notes, Halden Goods | 2026-10-21 |
| market-notes.md | market_research | PM's competitor notes with source links | 2026-11-24 |

### Search terms

reorder, still available, what's left, sold out, cut, short-confirmed, cap, allocation, limited,
window close, deadline, spreadsheet, ERP.

## 10. Market research

- **Competitors / products to compare:** Ordervane, Stocklark, Linenkite, Trellisbuy.
- **Partners / counterparty platforms:** brands' ERPs, unknown which ones.
- **Segments to profile:** unknown.
- **Trends / questions:** has any competitor shipped availability on pre-order lines, and where
  does its data come from?

## 11. Output you need

- [ ] Table: what each competitor shows retailers about pre-order availability
- [ ] Where the allocation data would come from, per solution
