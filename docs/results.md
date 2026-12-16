# Results (v1, seed 540)

Produced by `python -m pdv.experiment` from the frozen protocol (commit `40035c9`) and
the frozen fault catalog (commit `d580c15`). Raw outputs: `results/strategy_detection.csv`
(one row per fault), `results/s1_failed_checks.csv`, `results/budget_curves.csv`,
`results/hypotheses.json`, and `results/exploratory_combined.csv` (not pre-registered).

**Setup.** 5,964 synthetic quotes; 24 hand-written and 34 valid blind faults. S1 runs 79
fixed checks. S2b uses 200 random samples per budget, shared across faults (common
random numbers). S3 uses the frozen risk score. All strategies compare against the
ledger-adjusted legacy system. **False alarms on the unmutated system: 0 for every
strategy** (S1 at both tolerances, S2, S3).

## 1. Pre-registered hypotheses

| | Claim | Result | Verdict |
|---|---|---|---|
| H1 | S1 misses ≥ 30% of decision-changing hand-written faults | 5 / 24 missed = **20.8%** (Wilson 95% CI 9.2%–40.5%). With exact tolerance: 2 / 24 (8.3%) | **Not supported** |
| H2 | At B = 100, S3 detects more faults than S2b (hand-written) | S3 23 / 24 vs S2b (majority rule) 22 / 24; mean detection 95.8% vs 90.2%. McNemar: 1 discordant pair, p = 1.00 | **Not supported** (direction favours S3, no evidence) |
| H3 | At B = 100, undetected price deviation lower for S3 than S2b | $11,729 vs $15,239 expected. Wilcoxon on 5 non-zero pairs, p = 0.35 | **Not supported** |
| H4 | H2 holds on the blind set | n = 33 (X52 changes no decision): S3 31 vs S2b 31; mean detection 93.9% vs 94.3%. No discordant pairs | **Not supported** |

Tests are two-sided. The protocol did not fix sidedness, and two-sided is the more
conservative choice.

## 2. What S1 misses

S1 misses five hand-written faults: **D1, D4, F1, F2, F3**. Two kinds stand out:

* **Decision-only faults: F2 (min-charge flag) and F3 (large-account approval).**
  Prices are unchanged, so no count or sum can move; S1 misses them at any tolerance.
* **Sub-tolerance price faults: D1, D4, F1.** These shift prices by cents across many
  quotes (D4 changes 4,786 decisions with a net −0.07%). The 0.1% tolerance hides
  them. An exact tolerance catches them, but in practice exact sum matching is rarely
  used because legitimate float noise trips it.

dbt schema tests catch only B2 and E1, the two faults that duplicate rows. S1 misses
5 of 34 blind faults, including X22 (2 quotes) and X32 (809 decision flips, $0 price
impact).

## 3. Budget curves

Mean detection rate. For S2b, mean detection probability.

| Set | B | S1 | S2b | S3 | Undetected Σ\|Δ\| S2b | Undetected Σ\|Δ\| S3 |
|---|---:|---:|---:|---:|---:|---:|
| hand (24) | 25 | 0.79 | 0.81 | 0.79 | $63,284 | $76,064 |
| | 50 | 0.79 | 0.87 | **0.96** | $26,971 | $11,729 |
| | 100 | 0.79 | 0.90 | **0.96** | $15,239 | $11,729 |
| | 250 | 0.79 | 0.94 | **1.00** | $7,790 | $0 |
| | 500 | 0.79 | 0.96 | **1.00** | $5,395 | $0 |
| blind (34) | 25 | 0.85 | 0.92 | 0.91 | $12,739 | $11,375 |
| | 50 | 0.85 | 0.94 | 0.94 | $10,624 | $11,375 |
| | 100 | 0.85 | 0.95 | 0.94 | $10,026 | $11,375 |
| | 250 | 0.85 | 0.96 | **1.00** | $7,166 | $0 |
| | 500 | 0.85 | 0.96 | **1.00** | $5,232 | $0 |

At B = 100, expected undetected decision flips are 9 for S3 and 66.9 for S2b
(hand-written), and 11 vs 14.2 (blind).

## 4. Why the confirmatory tests are null: a ceiling effect

Most faults affect hundreds or thousands of quotes. A random sample of 100 then catches
them with near certainty (S2b detection probability ≥ 0.98 for 19 of 24 hand-written
faults at B = 100), so the paired tests have almost no discordant pairs to work with.
The strategies only differ on **low-incidence faults**:

| Fault | Affected quotes | S1 | S2b p (B=25 / 50 / 100) | S3 detects from B = |
|---|---:|---|---|---:|
| F3 large-account check | 5 | miss | 0.02 / 0.04 / 0.10 | **25** |
| B2 inclusive end date | 9 | **detect** | 0.04 / 0.08 / 0.12 | 250 |
| F2 min-charge flag | 67 | miss | 0.26 / 0.45 / 0.66 | **50** |
| C1 missing rate → 0 | 100 | **detect** | 0.39 / 0.60 / 0.82 | **25** |
| X22 (blind) | 2 | miss | 0.01 / 0.01 / 0.02 | 250 |
| X62 (blind) | 9 | **detect** | 0.04 / 0.08 / 0.12 | 250 |

## 5. Exploratory (not pre-registered): S1 combined with a quote sample

In practice, data-level reconciliation runs anyway, and the real question is what to
add to it. S1 and S3 miss different faults: S1 misses the decision-only faults S3 targets,
and S3 at small budgets misses B2, which S1 catches through row counts.

| Set | B | S1 ∪ S2b (expected) | S1 ∪ S3 |
|---|---:|---:|---:|
| hand (24) | 25 | 0.92 | 0.92 |
| | 50 | 0.94 | **1.00** |
| | 100 | 0.95 | **1.00** |
| blind (34) | 50 | 0.97 | 0.97 |
| | 250 | 0.97 | **1.00** |

At B = 50 (0.8% of quotes), S1 ∪ S3 detects all 24 hand-written faults; S1 ∪ S2b is
expected to miss about 1.5 of them. This comparison was not pre-registered, and the
low-incidence subset behind it is tiny (4 hand-written, 2 blind faults). It is a
hypothesis for the next study, not a finding.

## 6. Secondary outcomes

* **Compute:** S3 scoring and selection for all five budgets 0.6 s; S1 0.02 s per fault.
  Neither is a meaningful cost next to a dbt run (~5 s).
* **Localization effort** (models visited walking upstream from `fct_quotes`, ties by
  name): median 3 (hand-written and blind), max 13. Under the pre-registered definition
  this walk does not depend on the strategy, so it does not separate them. A
  strategy-guided walk (starting from the lineage paths of the features that flagged
  the failing quotes) would, but it was not pre-registered.

## 7. Limitations

1. **One synthetic dataset (seed 540) and one implementation pair.** Effects of the
   data-generating choices (discount grid, threshold placement) are untested.
2. **Fault incidence is mostly high.** The design gives the paired tests little power.
   The pre-registered fault constraints (≥ 3 per category) did not require
   low-incidence faults.
3. **Hand-written faults are author-written.** The blind set addresses this, but the
   mutation operators are generic, and 36 of 70 blind mutants were equivalent or failed
   to run.
4. **S2b majority rule.** Treating S2b as "detected" at p ≥ 0.5 discards information.
   Mean detection probabilities are reported alongside.
5. **The oracle and both engines were written by one person** (the author). The
   change ledger separates migration consistency from rule correctness, but it cannot
   rule out a misunderstanding of the spec shared by all three.

## 8. Implications for a v2 pre-registration

* Fix several data seeds and treat fault × seed as the unit.
* Require a share of **low-incidence faults** (e.g., affecting < 2% of quotes), since
  that is where strategies differ.
* Pre-register **S1 ∪ S3 vs S1 ∪ S2b** as the primary comparison, since data-level
  reconciliation is always run in practice.
* Pre-register a strategy-guided localization walk.

## 9. Post hoc explanatory analysis (not pre-registered)

Written after the results above were seen: `python -m pdv.explanatory`, figures from
`python -m pdv.figures`. It explains v1 and sizes v2; it tests nothing.

* **Detectability model.** For random sampling, P(detect) = 1 − C(N−k, B)/C(N, B). It
  matches the 200-replicate simulation (mean absolute error 0.003, max 0.055;
  `results/detectability.csv`).
* **Ceiling effect, quantified.** At B = 100 the model gives P ≥ 0.95 for 20 of 24
  hand-written and 31 of 33 blind decision-changing faults. These faults cannot form
  discordant pairs.
* **Budget rule** (`results/budget_rule.csv`). For 95% detection: 59 quotes at 5%
  incidence, 290 at 1%, 2,344 at 0.1%.
* **Observability matrix** (`results/observability_matrix.csv`, Fig. 4). The only cell
  where targeting pays off is low incidence with a decision-only change (F2, F3, X22):
  at B = 50, S1 0%, S2 16%, S3 67%. Low-incidence faults that S1 sees (B2, C1, X62) are
  where S3 needs S1 (S3 33%).
* **Effect sizes** (`results/effect_sizes.csv`). S3 − S2 mean detection on hand-written
  faults: +0.091 [0.013, 0.192] at B = 50, +0.057 [−0.002, 0.144] at B = 100 (bootstrap
  over faults). Blind set: about 0. Only a handful of faults have non-zero differences,
  so treat these CIs as rough.
* **Power for v2** (`results/power_v2.csv`). At B = 50, a McNemar test reaches 0.85
  power with about 100 faults in the v1 mix, or about 50 if all faults are low incidence.
  The low-incidence rate rests on 6 faults.

The paper skeleton built on these results is `paper/draft.md`.
