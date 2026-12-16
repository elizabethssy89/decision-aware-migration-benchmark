# Fault Catalog and Ground Truth

Written after the protocol freeze (commit `40035c9`), following
`docs/preregistration.md` §7. Definitions: `faults/catalog.yaml` (hand-written) and
`faults/blind_catalog.yaml` (generated). Ground truth: `results/fault_ground_truth.csv`,
produced by `python -m pdv.faults run`.

Ground truth compares each mutated new system with the ledger-adjusted legacy system
across all 5,964 quotes. *Net %* is the net change in total `final_price`
(baseline total $4.65M). A "decision change" follows spec §5: a change in status,
minimum-charge flag, approval flag or fuel steps, or a price change of at least $0.01.

## Hand-written faults (24, all valid)

| ID | Fault | Affected quotes | Decision changes | Σ\|Δ price\| ($) | Net % | Extra rows | dbt tests failing |
|---|---|---:|---:|---:|---:|---:|---:|
| A1 | Market mapped to wrong fuel region | 472 | 472 | 10,968 | +0.24 | 0 | 0 |
| A2 | West Coast market on Gulf fuel index | 537 | 537 | 25,243 | −0.54 | 0 | 0 |
| A3 | Market joined to another disposal site | 465 | 368 | 39,089 | −0.81 | 0 | 0 |
| B1 | Historical quotes use current disposal rate | 3,706 | 3,073 | 120,439 | +2.59 | 0 | 0 |
| B2 | Inclusive end date on rate periods | 9 | 9 | 11,729 | +0.24 | 9 | 1 |
| B3 | Fuel index lagged one week | 1,515 | 1,515 | 5,912 | −0.01 | 0 | 0 |
| B4 | UTC-to-local date shift | 231 | 229 | 1,218 | −0.01 | 0 | 0 |
| C1 | Missing disposal rate → 0 | 100 | 100 | 26,725 | +0.57 | 0 | 0 |
| C2 | Labor rate overflow → null → 0 | 2,043 | 1,707 | 566,268 | −12.17 | 0 | 0 |
| C3 | Material code mismatch zeroes density | 634 | 585 | 739,269 | −15.88 | 0 | 0 |
| D1 | 202 gal per yd³ | 561 | 363 | 4 | −0.00 | 0 | 0 |
| D2 | Case-sensitive unit check | 1,945 | 1,945 | 8,591,677 | +184.61 | 0 | 0 |
| D3 | Metric tonne divisor | 5,864 | 4,786 | 261,882 | −5.63 | 0 | 0 |
| D4 | Weeks per month = 4.33 | 5,828 | 4,786 | 3,328 | −0.07 | 0 | 0 |
| E1 | Rate join missing material key | 5,964 | 5,964 | 14,607,761 | +272.60 | 16,470 | 1 |
| E2 | Duplicate customer versions, wrong dedupe | 532 | 460 | 30,597 | −0.66 | 0 | 0 |
| E3 | Overlapping fuel weeks, wrong dedupe | 222 | 222 | 864 | +0.00 | 0 | 0 |
| F1 | Price and fuel rounded separately | 1,238 | 1,238 | 12 | +0.00 | 0 | 0 |
| F2 | Min-charge flag tested before fuel | 67 | 67 | 0 | 0.00 | 0 | 0 |
| F3 | Large-account check on pre-surcharge price | 5 | 5 | 0 | 0.00 | 0 | 0 |
| F4 | Fuel steps rounded, not floored | 2,815 | 2,815 | 10,855 | +0.23 | 0 | 0 |
| G1 | Discount allocated at customer grain | 3,915 | 3,458 | 176,813 | +0.53 | 0 | 0 |
| G2 | Discount from customer's first line | 1,973 | 1,729 | 172,662 | −0.05 | 0 | 0 |
| G3 | Quote date from customer's first line | 2,416 | 2,355 | 47,139 | −0.07 | 0 | 0 |

Observations from ground truth alone, before any strategy is run:

* 10 of 24 faults (B3, B4, D1, D4, E3, F1, F2, F3, G2, G3) move the overall total by
  less than the 0.1% tolerance S1 uses. Whether S1's per-market and per-component
  checks still catch them is an experimental result, not yet known.
* dbt schema tests (unique, not-null, accepted values) fail for only B2 and E1, the
  two faults that duplicate rows.
* G1 was designed so that customer totals cancel exactly. Minimum-charge floors break
  the cancellation (lines pushed below the floor are raised), which leaves +0.53% net.
  It is kept as is: §7 forbids tuning faults to results.
* F2 and F3 change only decision flags; the price impact is $0.

**Correction after freeze (measurement only):** for faults that duplicate rows (B2, E1),
which duplicate counts as "the" quote depended on an unstable sort. The rule is now
deterministic: first by (service_id, final_price) under a stable sort. The affected and
decision counts are unchanged; Σ|Δ price| changed from 11,600 to 11,729 (B2) and from
13,499,600 to 14,607,761 (E1). The fault definitions are untouched.

**Revision before freeze:** F3 v1 (approval on markup instead of margin) changed no
output. Every segment margin × discount tier combination falls outside the narrow
band where markup and margin disagree. It was replaced; v1 is kept as a comment in
the catalog.

## Blind mutants (70 drawn, 34 valid)

| | Count |
|---|---:|
| Initial draw (seed 540) | 40 |
| Top-up (seed 541, 3 batches of 10, see §9 of the pre-registration) | 30 |
| Valid (ran, non-equivalent): **used in H4** | 34 |
| Equivalent (no output change): reported, excluded | 22 |
| Failed to compile or run: reported, excluded | 14 |

By operator, the 142 candidate sites are: swapped column 79, constant ±1 unit 44,
join type 11, relational boundary 7, dropped coalesce 1. Per-mutant status and
effects are in the ground-truth CSV (`fault_id` X01–X70).
