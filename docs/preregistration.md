# Pre-registration: Decision-Risk Scoring and Validation Protocol (v1.0)

**Status:** frozen before any fault is written. Hashes of this file and of
`src/pdv/risk.py` are recorded in `prereg/FREEZE.txt`. Any later change to either
file is a protocol deviation and must be listed in §9 with its reason.

The purpose of freezing is to rule out the obvious objection to strategy 3: *"the
author knew where the faults were, so of course the risk score found them."* At
freeze time the fault catalog does not exist, and the scorer may not read it.

## 1. Information the risk scorer may use

Only information a migration team has **before** the new system produces output:

| Allowed | Not allowed |
|---|---|
| Raw input tables (`data/raw/*.csv`) | Any new-system output |
| Legacy system outputs and intermediate values (`base`, `discounted`, `subtotal`, `fuel_price`) | The fault catalog, fault IDs or mutation locations |
| The rule spec (`docs/pricing_rules.md`) and change ledger | Results of any validation run |
| The new system's **source code** (dbt models), for lineage scanning | The oracle's output (used only for scoring results, never for selection) |

## 2. Risk features

Each feature `f_i ∈ [0, 1]` is computed per service. Proximity features use a
linear ramp: `ramp(d, h) = max(0, 1 − d / h)` (1 at the boundary, 0 at distance `h`).

| # | Feature | Family | Definition | Spec link |
|---|---|---|---|---|
| F1 | `near_min_charge` | Decision threshold | `ramp(|subtotal − min_monthly_charge| / min_monthly_charge, 0.10)` | §3.14 |
| F2 | `near_large_account` | Decision threshold | `ramp(|subtotal − 5000| / 5000, 0.10)` | §5 |
| F3 | `near_margin_floor` | Decision threshold | `ramp(|cm − 0.10|, 0.03)`, `cm = (discounted − base) / discounted` | §5 |
| F4 | `near_fuel_step` | Decision threshold | `ramp(distance of fuel_price to nearest 3.00 + k·0.10, 0.010)` | §3.12 |
| F5 | `near_rate_change` | Effective-date | `ramp(days from quote_date to nearest effective_from/effective_to of the site × material, 14)` | §3.5 |
| F6 | `week_edge` | Effective-date | 1 if quote_date is a Sunday or Monday, else 0 | §3.12 |
| F7 | `multi_period_rate` | Effective-date | 1 if the site × material has more than one rate period | §3.5 |
| F8 | `null_discount` | Missing data | 1 if `discount_pct` is null | §3.11 |
| F9 | `missing_rate` | Missing data | 1 if legacy marks the service UNPRICEABLE | §3.5, §5 |
| F10 | `unit_conversion` | Configuration | 1 if container volume unit is `gal` | §3.2 |
| F11 | `rare_config` | Configuration | `ramp(p, 0.02)`, `p` = population share of (container_class, material, segment); active only below 2% | — |

Family weights (fixed a priori, reflecting the study's thesis that decision-relevant
boundaries matter most):

| Family | Base weight `w_family` |
|---|---:|
| Decision threshold (F1–F4) | 3.0 |
| Effective-date (F5–F7) | 2.0 |
| Missing data (F8–F9) | 2.0 |
| Configuration (F10–F11) | 1.5 |

## 3. Lineage multiplier

Each feature is mapped to the dbt models that implement its rule (its *lineage path*):

| Features | Lineage path |
|---|---|
| F1, F2, F3 | `fct_quotes`, `int_service_costs`, `int_service_context` |
| F4, F6 | `int_fuel_surcharge`, `stg_fuel_index` |
| F5, F7, F9 | `int_service_costs`, `stg_disposal_rates` |
| F8 | `fct_quotes`, `stg_services` |
| F10, F11 | `int_service_costs`, `int_service_context`, `stg_containers` |

An automated scan of each model's compiled SQL (comments stripped) counts **risky
constructs**: inequality operators (`<`, `>`, `<=`, `>=`), `left join`, `coalesce(`,
`cast(`, division `/`, `round(`/`floor(`, `case when`, `greatest(`/`least(`, and
`interval` (`count_risky_constructs` in `risk.py`). The lineage multiplier for
feature *i* is `L_i = 1 + 0.05 × (risky constructs summed over the models on its path)`.
The scan runs on the **unmutated** project at freeze time, and its counts are
written to `prereg/lineage_scan.json`.

*Disclosure:* faults will, by their nature, often sit in such constructs, because
that is where migration errors occur. To test whether the score's advantage depends
on this, §6 includes a blind, automatically generated mutation set.

## 4. Score and impact

```
impact     = 1 + log10(1 + legacy_final_price / 100)        (impact = 1 if unpriceable)
risk       = Σ_i w_family(i) × L_i × f_i
score      = impact × (risk + 0.1)
```

The `+0.1` term gives quotes with no active feature a small, impact-ordered chance of
being selected.

## 5. Budget and selection

**Budget unit:** one quote inspected end to end, meaning all quote fields compared
against the ledger-adjusted legacy output. Budgets: **B ∈ {25, 50, 100, 250, 500}**
(≈0.4%–8% of 5,964 quotes).

**Selection rule for strategy 3 (diversified greedy):**
1. *Coverage pass.* Walk features F1→F11 in order. For each feature, take the
   highest-scoring unselected service with `f_i > 0`. Repeat the walk until
   `⌈B / 2⌉` services are selected or no feature has candidates left.
2. *Fill pass.* Fill the remaining budget by descending `score`.
3. Ties are broken by `service_id`.

## 6. Validation strategies (all compared against ledger-adjusted legacy)

Every strategy compares the new system with **legacy run with known defects off**
(`docs/change_ledger.md`), so the intentional changes IC-1 and IC-2 never count as
alarms.

| | Strategy | Protocol | Cost unit |
|---|---|---|---|
| S1 | Data-level reconciliation | Fixed suite: total row count; count by `quote_status`; null count per column; distinct `service_id`; sum of `final_price` and each component, overall and by market; dbt schema tests. Counts must match exactly; sums within **0.1% relative** (sensitivity analysis: exact). | number of checks (fixed) |
| S2 | Quote-level reconciliation | (a) *Full:* every quote compared (upper bound). (b) *Budgeted:* simple random sample of B quotes, 200 replicates per fault. | quotes inspected |
| S3 | Decision-risk testing | B quotes chosen by §5, compared field by field. | quotes inspected |

A strategy **detects** a fault if at least one check fails (S1) or at least one
inspected quote has an unexplained difference (S2, S3).

## 7. Fault catalog constraints (fixed now, catalog written after freeze)

* **Hand-written faults:** the 6 categories from the study design (wrong index join,
  as-of date error, null-to-zero, unit conversion, join duplication, rounding or
  condition change), plus **offsetting faults** (errors whose totals cancel).
  At least 3 faults per category, ≥ 21 in total, each at the severity it naturally has.
* **Blind faults:** ≥ 30 generated by a seeded random mutation operator over all dbt
  models (relational-operator swap, dropped `coalesce`, join-type change, constant
  ±1 unit, swapped column), applied without the author choosing locations.
  Mutants that fail to compile, or that leave every output unchanged against the
  oracle (equivalent mutants), are reported and then excluded.
* **No fault is removed** after results are seen.

## 8. Outcomes and hypotheses

Ground truth for each fault comes from the full quote-level diff against the
ledger-adjusted legacy, plus the oracle for rule correctness.

**Primary outcomes:** detection (yes/no) per fault × strategy × budget; *undetected
price deviation* = Σ|Δ final_price| over affected quotes of undetected faults;
*undetected decision flips* = count of affected quotes with a decision change
(spec §5) in undetected faults.

**Secondary outcomes:** detection by fault category; false alarms on the unmutated
system (expected 0); compute time; localization effort = number of dbt models
inspected, walking lineage upstream from `fct_quotes`, until the mutated model is
reached.

| ID | Hypothesis | Test |
|---|---|---|
| H1 | S1 misses ≥ 30% of decision-changing hand-written faults | proportion with 95% Wilson CI |
| H2 | At B = 100, S3 detects more decision-changing faults than S2b | paired by fault: McNemar (S2b uses majority detection across replicates) and mean detection probability |
| H3 | At B = 100, undetected price deviation is lower for S3 than for S2b | paired Wilcoxon signed-rank by fault |
| H4 | H2 holds on the blind set | as H2; if it fails, report the advantage as specific to hand-written faults |

Exploratory: the budget curves (B = 25 to 500), localization effort, and S1
sensitivity to the 0.1% tolerance.

## 9. Deviations log

| Date | Change | Reason |
|---|---|---|
| 2026-10-29 | §7 "≥ 30 blind faults" is read as **≥ 30 valid** (run and non-equivalent). The first 40 mutants (seed 540) are kept unchanged; further mutants are drawn from the remaining sites in a second seeded order (seed 541), in batches of 10, until ≥ 30 are valid. Result: 70 drawn, 34 valid, 22 equivalent, 14 failing to run. | The initial draw of 40 yielded only 16 valid mutants, too few for the paired tests in §8. The top-up rule is mechanical and was fixed before any validation strategy was run. |
| 2026-10-29 | Note (not a protocol change): hand-written fault F3 v1 was an equivalent mutant and was replaced before any strategy was run; see `faults/catalog.yaml`. | §7 requires every hand-written fault to change some output; the catalog is frozen only after this validation. |
