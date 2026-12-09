# Market research — demo-run

Seven records, all from the PM's market notes of 2026-11-24. Each carries the url of the page the
PM quoted. Nothing was fetched live and no product was tested hands-on, so every competitor claim
below is what the competitor says about itself.

## What the market has shipped

| Competitor | What retailers see on pre-order lines | Where the data comes from | Date | Records |
|---|---|---|---|---|
| Ordervane | A band: Available, Limited or Final units | A cap the brand types in per style | 2026-06-10 | EV-33, EV-34 |
| Stocklark | Not stated in the notes | Sync from two ERPs every four hours, Enterprise plan only | 2026-09-02 | EV-35, EV-36 |
| Linenkite | An alert when cancelled units return | Not stated | 2026-03-18 | EV-37 |
| Trellisbuy | Nothing found | — | checked 2026-11-20 | EV-38 |

Ordervane shows bands, not numbers (EV-33). That matches what Tallyloom's brands ask for (see
`feedback.md`, theme 4). Its own help centre says it does not read ERP stock for pre-order
collections (EV-34), so its bands are only as current as the brand's typing.

Stocklark solved the other half: getting allocation in without typing (EV-35). It sells that on its
top plan only (EV-36).

Trellisbuy has shipped nothing here; its last six releases are about payment terms (EV-38). That is
the PM's own reading, filed as internal.

A trade survey reports that 41% of independent buyers reduced reorders in 2026 because they could not
confirm availability (EV-39). It is one survey, and the notes do not give its sample size.

## Where Tallyloom is behind

1. **Display.** Ordervane shows a band on pre-order lines and Tallyloom shows nothing (EV-33, EV-34).
2. **Data supply.** Stocklark receives allocation from ERPs and Tallyloom has no way to receive
   allocation at all (EV-35, EV-36).
3. **Release alerts.** Linenkite tells buyers when cancelled units return (EV-37). Nothing in
   Tallyloom's feedback asks for this.

These are in `market-gaps.json` as GAP-1 to GAP-3.

## Where Tallyloom is not behind

No competitor in the notes shows exact remaining units. Nobody in the notes reminds retailers that a
window is closing either, though the notes did not look for it.

## Dated signals

Two of four competitors shipped something on pre-order availability in 2026: Linenkite in March,
Ordervane in June, Stocklark in September. AW27 windows open in February 2027.

## Analyst inference

Not evidence. Tree nodes do not cite this section.

- INF-2: Ordervane's indicators are fed by brand-entered caps, so it has solved display, not data
  supply; that it works end to end for brands is unverified. It rests on vendor documentation only.
- INF-3: No competitor in the notes shows exact remaining units on pre-order lines. This is an
  absence across four competitors' pages, as summarised by the PM.
