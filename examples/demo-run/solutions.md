# Solutions — demo-run

Shortlist: SOL-1 and SOL-4, designed as one bet. SOL-1 is the surface retailers see; SOL-4 is how
the data gets there. Neither is worth shipping without the other: bands with no allocation behind
them show nothing, and an upload nobody sees changes nothing for retailers.

The product docs named in the brief could not be reached. Every statement below about what Tallyloom
can do today comes from the brief's Product context and is marked as such. Nothing was verified in
code.

## SOL-1 — Availability bands with brand-set thresholds

### What the retailer does differently

On each pre-order style the buyer sees one of three bands: Available, Limited or Last units. The
buyer reorders the same day the band changes instead of messaging the rep and waiting one to three
days (EV-27, EV-28). Two retailers say they would (EV-16, EV-29). A style with no current allocation
shows no band at all, never "Available" by default.

### What the brand does differently

The brand switches bands on per collection and sets two thresholds as a share of the original cap,
for example Limited below 30% and Last units below 10%. The thresholds are the brand's to set, which
is the condition two brands put on showing anything (EV-25, EV-52). Exact units are never shown,
which meets the Product context constraint and the refusals in EV-6 and EV-24.

### Surfaces that change

- Retailer line sheet and product page: the band, and the date of the brand's last upload.
- Brand collection settings: bands on or off, two thresholds.
- Order confirmation is not changed. A reorder past allocation is still accepted, as today; capping
  it is SOL-3 and waits for this to run a window.

### What has to be true

| Claim | Verified or assumed |
|---|---|
| Pre-order lines can hold a quantity | Assumed. They hold none today (Product context). ASM-4 |
| Brands will turn bands on | Assumed, from three brands asking for a word (EV-6, EV-52, EV-55). ASM-2 |
| A band moves reorders earlier, not away | Assumed. ASM-3 |
| A band hides once its upload is older than seven days | Design decision, so a stale band never says "Available" |

### Delivery risks

The largest risk is a band that is wrong. One retailer says a single "plenty" followed by a cut ends
his trust (EV-30). Off-platform agent orders reach the brand a day late (EV-22) and move "a few
units" (EV-19), so a band computed from Monday's upload can be wrong by Thursday. The seven-day
expiry limits how wrong, not whether.

Pricing: bands should ship on every plan. Stocklark puts its version on its top plan only (EV-36),
and the brands asking for this include small ones.

## SOL-4 — CSV upload of remaining allocation

### What the brand does differently

The brand exports its allocation spreadsheet or ERP report as a CSV of style, colour, size and
remaining units, and uploads it to the collection. Brands already keep this data in a spreadsheet
(EV-3, EV-21) and asked for exactly this upload (EV-47). Typing per product was tried and abandoned
(EV-12). Two brands would upload weekly, and twice weekly near the close (EV-18, EV-26).

### Surfaces that change

- Brand collection page: upload, a preview of changed lines, and the date of the last upload.
- Catalogue import: a remaining-units column on pre-order lines, using the at-once stock import
  format the Product context says exists today.
- Stock API: not in this pass. Pushing allocation from an ERP is SOL-5, and which ERPs brands run is
  an open question.

### What has to be true

| Claim | Verified or assumed |
|---|---|
| The at-once stock CSV format exists | From the Product context; the docs could not be checked |
| A pre-order quantity is not read as stock on hand at confirmation | Assumed. ASM-4 |
| Brands upload at least weekly in a window | Assumed, from two brands' own estimates (EV-18, EV-26). ASM-1, the riskiest |

### Delivery risks

If brands stop uploading after the first week, every band expires and SOL-1 shows nothing. That is
the riskiest assumption in the run, because it fails both solutions at once.

## Assumptions

Four assumptions, one of each type: usability (ASM-1, riskiest), desirability (ASM-2), viability
(ASM-3) and feasibility (ASM-4). Their tests are in `ost.md`. All four can run together in the last
two weeks of an AW27 window without building anything except the staging check in ASM-4.
