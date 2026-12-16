# Change Ledger: Known Legacy Defects and Intentional Changes

The benchmark separates two questions:

* **Migration consistency**: does the new system reproduce the legacy system's behaviour?
* **Rule correctness**: do the systems follow the independent rule spec (`docs/pricing_rules.md`)?

A legacy defect that the new system fixes on purpose shows up as a legacy-vs-new
difference, but it is **not a migration defect**. Every such difference must be
explained by an entry below; anything unexplained is a candidate migration defect.

| ID | Where | Legacy behaviour | Spec / new behaviour | Status |
|---|---|---|---|---|
| L1 | Final pricing macro (VBA step) | `Round()` uses banker's rounding on a binary double: 2.345 → 2.34, and float error can turn ties either way | half-up to cents (spec §4) | Fixed in new system (intentional change IC-1) |
| L2 | Fuel step (R step) | `floor((price − 3.00) / 0.10)` in double precision: 3.800 → 7.999… → 7 steps | exact steps: 3.800 → 8 (spec §3 step 12) | Fixed in new system (intentional change IC-2) |

## Baseline verification (seed 540, 5,964 services)

| Comparison | Rows with any difference | Rows with decision difference |
|---|---:|---:|
| Oracle vs new (dbt) | 0 | 0 |
| Oracle vs legacy with L1, L2 off | 0 | 0 |
| Legacy (as is) vs new | 434 | 74 |

So every legacy-vs-new difference in the baseline is attributable to L1 or L2.
`tests/test_baseline.py` enforces this.

## Attribution procedure (used by every validation strategy)

1. Diff legacy (as is) against the new system.
2. Diff legacy with known defects switched off against the new system.
3. Rows that differ in step 1 but not in step 2 are **explained by the ledger**.
   Rows that still differ in step 2 are **unexplained**: candidate migration defects.
