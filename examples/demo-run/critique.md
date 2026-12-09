# Red-team critique

_Generated from critique.json. Do not edit by hand._

## Verdict

**The recommendation holds.** The pairing follows from the evidence, and nothing found changes which opportunities to pursue. Two surviving objections change how: commit Q1 to SOL-4 and the staging check first, and measure the counter-metric, since bands alone may not lower it.

## Surviving objections

### 1. recommendation — SOL-1 and SOL-4 are one bet, not two. If brands stop uploading, every band expires and retailers see exactly what they see today. The run offers no fallback that does not depend on the same uploads.

**What would make it wrong:** The ASM-1 test: five or more of eight randomly chosen capped brands upload twice a week for two weeks running.

### 2. OUT-1 — The shortlist does not touch the counter-metric. Bands inform the retailer but the platform still accepts reorders past allocation (EV-44), and the brand that quantified its cut lines tied the fix to a cap, not to a band (EV-15). The short-confirm rate could stay flat while the reorder rate rises, which is the outcome failing on its own terms.

**What would make it wrong:** ASM-3's split shows the banded half is cut no more often than the control half.

### 3. recommendation — A non-product alternative is missing from the tree. One brand already emails its top ten retailers a weekly low-stock list by hand and says it works (EV-14). Customer success could do the same for the capped brands in AW27 at no build cost, and it would test ASM-1 and ASM-3 on the way.

**What would make it wrong:** Evidence that the manual digest does not reach beyond a handful of retailers per brand, which EV-14 itself hints at.

### 4. recommendation — The roadmap decision lands before any test can run. Windows reopen in February 2027, so ASM-1 to ASM-3 report during AW27, after the Q1 roadmap is set. The upload cadence rests today on two brands' own estimates (EV-18, EV-26).

**What would make it wrong:** Committing Q1 only to SOL-4 and the staging check, and gating SOL-1's retailer surface on the AW27 test results.

## Objections the critic killed itself

### 1. ASM-1 — A two-week test with customer success chasing brands measures goodwill, not a habit, so it can only confirm.

**What would make it wrong:** Attacked and did not hold: the test draws brands at random rather than from volunteers and states a numeric failure line (fewer than five of eight), so it can fail.

### 2. OPP-3 — GAP-2 and SOL-5 rest on Stocklark's own release notes and pricing page, vendor self-description of a capability that may not work end to end.

**What would make it wrong:** Does not reach the decision: the shortlist chose CSV upload, not ERP sync, and nothing in the recommendation depends on Stocklark's claim being true.

### 3. recommendation — INF-1's basis names rows rather than EV ids, so its support cannot be listed and weighed.

**What would make it wrong:** Not load-bearing: the case for bands over numbers rests on records EV-6, EV-24, EV-25 and EV-52 directly, not on INF-1.

## Unverifiable evidence

- **Share of load-bearing evidence:** 7 of 29 load-bearing records
- **The recommendation survives if these records are wrong.**
- **Assessment:** All seven are from the two PM interview notes (EV-21, EV-22, EV-25 to EV-29). Each has a call or ticket record from another account saying the same: EV-25 by EV-52, EV-26 by EV-18, EV-27 and EV-28 by EV-5, EV-29 by EV-16, EV-21 by EV-3, EV-22 by EV-19.

## Sampling assessment

- **Concentration:** 29 load-bearing records. Fernhollow Knitwear 6 and Halden Goods 5, together 11 of 29 (38%), because each also has a PM interview. All 29 came through one system: file drops.
- **Survives dropping the top accounts:** yes
- **Assessment:** Without those two accounts 18 records remain. Brands still ask for bands (EV-6, EV-52, EV-55) and bulk upload (EV-47), and retailers still ask reps first (EV-5, EV-40). The weekly upload cadence then rests on one brand's estimate (EV-18), which is the riskiest assumption already.
