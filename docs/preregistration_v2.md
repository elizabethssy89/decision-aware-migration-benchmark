# Pre-registration v2: Does Quote Sampling Add to Reconciliation?

**Status: frozen 2026-11-15 (UTC).** The files listed in `prereg/FREEZE_v2.txt` are
hash-frozen; check with `python -m pdv.freeze verify-v2`. Any later change to a frozen
file is a deviation and must be logged in §13. Not yet registered. Confirmatory data collection then starts only
after a **start condition**:

* *OSF route:* the frozen protocol is registered on OSF.
* *Registered Report route:* EMSE grants Stage 1 in-principle acceptance. Submission
  alone is not enough; the journal's rules on data collection after acceptance apply.

No confirmatory seed data may be generated, no confirmatory v2 fault drawn, and no
strategy run on one before the start condition is met. The only
exception is the pilot in §9.1, which uses its own mutation seed, is reported in full
in this protocol before registration, and never enters the confirmatory analysis. The
registration timestamp, not the git history, is the evidence of order. All dates in
this document are UTC (the author's local time is UTC−7).

Author: Suying Song (sole author). The study is a confirmatory follow-up to v1
(`docs/preregistration.md`, results in `docs/results.md`).

## 0. What v1 found and what v2 changes

v1 tested four hypotheses; none was supported (`docs/results.md` §1). A post hoc
analysis (`docs/results.md` §9) explained why:

* Most v1 faults touched hundreds of quotes, so any sample of 50–100 quotes found them
  (ceiling effect: at B = 100, 20 of 24 hand-written faults had random-sampling
  detection probability ≥ 0.95).
* Strategies differed only on faults touching < 2% of quotes, and only 6 of 57
  decision-changing faults were of that kind.
* In practice reconciliation (S1) always runs, so the useful question is what a quote
  sample adds to it, not whether S3 beats S2 on its own.

| | v1 | v2 |
|---|---|---|
| Primary comparison | S3 vs S2b, at B = 100 | **S1 ∪ S3 vs S1 ∪ S2b, at B = 50** |
| Primary fault set | 24 author-written faults | **n generated faults, half low-incidence; n ≥ 150, fixed by a pilot (§9)** |
| Data | one seed (540) | **five seeds** |
| Sidedness | not stated (two-sided used) | **one-sided, stated**, plus an equivalence test |
| Primary test | exact McNemar on majority-rule detection | **one-sided t test on the mean paired difference** (amended after the pilot, §13) |
| S2b detection | majority rule over 200 replicates | **exact probability** (hypergeometric), simulation as a check |
| Sample size | not justified | **power analysis (§9)** |

Everything the strategies depend on (spec, ledger, legacy engine, dbt project, risk
score, S1 suite) is reused **unchanged** (§3). In particular the risk score is not
retuned, although v1 showed one fault (X22) on a path it does not score: retuning
after seeing v1 faults would reintroduce the bias the v1 freeze was meant to remove.

## 1. Research questions and hypotheses

| ID | Question | Hypothesis | Role |
|---|---|---|---|
| **P1** | Does a risk-ranked sample add more to reconciliation than a random sample of the same size? | On the G1 target population (§8), at B = 50, the mean per-fault detection difference μ_Δ, with Δ = det(S1 ∪ S3) − P(S1 ∪ S2b), is **greater than 0** (H0: μ_Δ ≤ 0) | **primary** |
| S1h | Where does the difference come from? | The **mean** Δ of low-incidence decision-only G1 faults is larger than the mean Δ of all other G1 faults (amended: Welch t test, §8) | secondary |
| S2h | Does the advantage hold at a larger budget? | P1 holds at B = 100 | secondary |
| S3h | Does it hold on realistic faults? | Estimate of μ_Δ on G2 (documented dialect differences), estimation only (amended: no test, §5.2, §8) | estimate |
| S4h | Does it reduce residual risk? | Undetected decision flips are lower for S1 ∪ S3 than for S1 ∪ S2b (G1, B = 50) | secondary |
| S5h | Does strategy-guided localization help? | The strategy-guided walk (§7) visits fewer models than the unguided walk | secondary |
| S6h | The original primary analysis, kept | One-sided Wilcoxon signed-rank test of Δ(f) > 0 on G1 at B = 50 (the pre-amendment P1 test) | secondary |
| C1 | Is the detectability model calibrated? | Mean absolute error between exact and simulated S2b detection < 0.01 | model check |
| E | Descriptive | S1 miss rate (Wilson CI) by fault set; budget curves B ∈ {25, 50, 100, 250, 500}; observability matrix; S1 at exact tolerance; G4 detection by pattern and comparison key (§5.5) | estimation only |

The post hoc results from v1 (detectability model, budget rule, observability
classes) are treated as predictions here. C1 and S1h test two of them.

## 2. Design overview

```
5 data seeds  ×  fault sets G1 (primary), G2, G3, G4  ×  strategies S1, S2b, S3  ×  budgets
        │                    │
        └── legacy (ledger-adjusted) vs mutated dbt project, compared per quote
```

For each seed *s*, the unmutated systems are run once, the frozen risk score selects
the S3 quotes, and every fault is applied to the dbt project and run on that seed's
data. The unit of analysis is the **fault**. Seeds are replications within a fault:
each fault's outcome is averaged over the seeds where it is valid (§5.4).

## 3. Reused unchanged from v1

Hash-checked against `prereg/FREEZE.txt` before any v2 run (`python -m pdv.freeze verify`):

* `docs/pricing_rules.md`, `docs/change_ledger.md`: spec and ledger.
* `src/pdv/legacy_engine.py`, `src/pdv/io.py`, `src/pdv/generate_data.py`.
* `src/pdv/risk.py`: features, weights, lineage multiplier, selection rule, budgets.
* `prereg/lineage_scan.json`: lineage counts from the unmutated project.

Also reused without change, though not in the v1 freeze: the dbt project
(`dbt_pricing/`), the S1 check suite and the detection rule (`src/pdv/strategies.py`),
and ground-truth definitions (`src/pdv/faults.py`, `effects` and `ground_truth`).
Their v2 hashes go into `prereg/FREEZE_v2.txt`.

## 4. Data

* Seeds: **540** (the v1 data) and **5401, 5402, 5403, 5404**, fixed now. Seed
  **5499** is reserved for the pilot (§9.1) and is never used in the confirmatory
  analysis.
* All other generator parameters are those in `params/cost_inputs.yaml`. Only `seed`
  changes; each seed's data is written to `data/v2/seed_<seed>/`, and `data/raw/`
  (seed 540) is not touched.
* The risk score, S1 sums and S2 sampling are computed per seed. N (number of quotes)
  is whatever the generator produces for that seed and is reported.

## 5. Faults

### 5.1 G1: scoped blind mutants (primary)

G1 extends the v1 blind operators (relational-operator swap, dropped `coalesce`,
join-type change, constant ±1 unit, swapped column; `pdv.faults.mutation_sites`) with
a **scope**. A scoped mutant applies the mutation only to rows that match a predicate.
The mutated model is replaced by both versions of itself, combined row by row:

```sql
with __pdv_mutated as (<mutated model>), __pdv_original as (<original model>)
select * from __pdv_mutated  where     coalesce(<scope predicate>, false)
union all
select * from __pdv_original where not coalesce(<scope predicate>, false)
```

The predicate uses the model's own output column when it has one (`direct`).
Otherwise it maps the scope to service ids through `stg_services`, plus
`stg_customers` or `stg_containers` where needed (`lookup`). A lookup is never used in
a model that the lookup itself reads (`pdv.faults_v2.scope_options`).

This models a fault that only bites for one configuration, which is how
low-incidence faults arise in practice (B2, C1 and F3 in v1). Scopes:

| Scope type | Predicate | Drawn how |
|---|---|---|
| none | always true (v1 behaviour) | — |
| attribute | `<column> = <value>` for a column in scope at the mutation site: market, material, container class, segment | column uniformly among those in scope; value uniformly among the column's **distinct values** (not weighted by frequency) |
| date window | quote date within one ISO week | week uniformly among weeks in the seed-540 data |

Sampling procedure (`pdv.faults_v2`, seed **5450**):

1. Draw a mutation site uniformly from `mutation_sites()`.
2. Draw a scope type: none with probability 0.2, attribute 0.5, date window 0.3. A site
   gets scope none if it is in a macro, or if its model has no usable column for the
   drawn type (e.g., `stg_pricing_constants`). A mutant identical to one already drawn
   (same site, replacement and scope) is skipped, and the draw continues.
3. Run the mutant on all five seeds and compute ground truth (§5.4). This step uses
   only the mutated and legacy outputs, never a strategy.
4. Classify the mutant (§5.4). Keep it if it is valid; otherwise record it and draw
   again.
5. Keep valid mutants in two classes, **low-incidence** and **high-incidence**, each
   with a quota of **n / 2** (n is fixed by §9.2). Once a class is full, further valid
   mutants of that class are recorded as "over quota" and not used. Stop when **both**
   classes are full. Mutants are drawn in this fixed order and none is removed later.

Cap: if the number of drawn mutants reaches the cap fixed by §9.2 before both quotas
are met, stop and analyse what exists with the shortfall rule of §8 (the target
quantity does not change), reporting the shortfall as a deviation.

*Disclosure:* uniform draws over distinct values reach rare configurations more often
than their population share. Rare configurations are one of the S3 features (F11,
base weight 1.5 out of 25 summed over the 11 features). S1h and an exploratory
breakdown by scope type show whether the advantage depends on attribute scopes.

### 5.2 G2: documented SQL dialect differences (secondary)

Each G2 fault reproduces a behavioural difference between SQL Server (T-SQL) and
Snowflake that vendor documentation states, at a place in the dbt project where it
can occur. The candidate list below was fixed from the cited pages before any G2
fault was written (checked 2026-11-15 UTC).

| ID | Difference | T-SQL source | Snowflake source | Applies here? |
|---|---|---|---|---|
| G2-DIV | `int / int` truncates the fractional part in T-SQL; Snowflake returns a decimal | [Division (T-SQL)][ms-div] | [Arithmetic operators][sf-arith] | yes: monthly lifts (`quantity × pickups × 52 / 12`); fuel steps (integer division in `int_fuel_surcharge`) |
| G2-WEEK | `DATEDIFF(week)` always starts weeks on Sunday, and `DATEFIRST` defaults to 7 (Sunday) for U.S. English; Snowflake's default `WEEK_START = 0` starts weeks on Monday | [DATEDIFF][ms-datediff], [SET DATEFIRST][ms-datefirst] | [Date & time functions: calendar weeks][sf-week] | yes: fuel-week assignment in `int_fuel_surcharge` |
| G2-CASE | SQL Server's default collation (`SQL_Latin1_General_CP1_CI_AS`) compares strings case-insensitively; Snowflake by default compares Unicode code points (case-sensitive) | [Collations and case sensitivity][ms-ci] | [Collation support][sf-coll] | yes: every string equality (join keys, unit check) |
| G2-CONCAT | T-SQL `CONCAT` turns `NULL` into an empty string; Snowflake `CONCAT` returns `NULL` if any argument is `NULL` | [CONCAT (T-SQL)][ms-concat] | [CONCAT][sf-concat] | no: the models do not concatenate strings |
| G2-TIES | `TOP … WITH TIES` is removed in translation, so results differ | — | [SnowConvert: SELECT][sf-select] | no: no `TOP` |
| G2-TZ | `CURRENT_TIMESTAMP` uses the server time zone in SQL Server and UTC in Snowflake | — | [SnowConvert functional differences, TS0024][sf-fdm] | no: no current-time functions |

Checked and **excluded** because the documents show no difference: `ROUND` half-way
rule. Both T-SQL ([ROUND][ms-round]) and Snowflake ([ROUND][sf-round]) round halves
away from zero by default. The v1 rounding faults come from the VBA and float legacy
steps, not from the SQL dialect.

**Rule.** Every candidate marked "yes" is applied once at **every** place in the
unmutated project where its construct occurs, as found by a text scan written before
any G2 fault is run. A fault mimics the other engine's behaviour at that place: for
G2-CASE, case-insensitive comparison where the model compares case-sensitively. None
is chosen or dropped by its effect. Places where the data has no case variants give
equivalent mutants, which are recorded as invalid (§5.4). G2 is reported with
estimates, without a minimum size.

**Result of the scan** (`pdv.faults_v2.g2_sites`, catalog `faults/v2/G2_dialect.yaml`):
13 faults.

* G2-DIV: 2 faults. Monthly lifts truncated as T-SQL would; fuel-step integer division
  turned into decimal division.
* G2-WEEK: 1 fault. The fuel week becomes Sunday to Saturday.
* G2-CASE: 10 faults, one per string equality.

The synthetic data contain no case variants in any key or code column (checked before
any G2 run). All G2-CASE faults are therefore expected to be equivalent and invalid.
This is stated now so that it is not read as a finding later: collation differences
only matter on data with mixed case, which the generator does not produce.

*Limitation:* DuckDB stands in for Snowflake, so a G2 fault is the T-SQL behaviour
**emulated** in DuckDB SQL (e.g., integer division written as `//`), not the two real
engines run side by side. G2 tests whether the strategies catch the behaviour, not
whether a translation tool produces it. This is listed as a threat to external
validity.

[ms-div]: https://learn.microsoft.com/en-us/sql/t-sql/language-elements/divide-transact-sql?view=sql-server-ver17
[ms-datediff]: https://learn.microsoft.com/en-us/sql/t-sql/functions/datediff-transact-sql?view=sql-server-ver17
[ms-datefirst]: https://learn.microsoft.com/en-us/sql/t-sql/statements/set-datefirst-transact-sql?view=sql-server-ver17
[ms-ci]: https://learn.microsoft.com/en-us/ef/core/miscellaneous/collations-and-case-sensitivity
[ms-concat]: https://learn.microsoft.com/en-us/sql/t-sql/functions/concat-transact-sql?view=sql-server-ver17
[ms-round]: https://learn.microsoft.com/en-us/sql/t-sql/functions/round-transact-sql?view=sql-server-ver17
[sf-arith]: https://docs.snowflake.com/en/sql-reference/operators-arithmetic
[sf-week]: https://docs.snowflake.com/en/sql-reference/functions-date-time
[sf-coll]: https://docs.snowflake.com/en/sql-reference/collation
[sf-concat]: https://docs.snowflake.com/en/sql-reference/functions/concat
[sf-select]: https://docs.snowflake.com/en/migrations/snowconvert-docs/translation-references/transact/transact-select
[sf-fdm]: https://docs.snowflake.com/en/migrations/snowconvert-docs/general/technical-documentation/issues-and-troubleshooting/functional-difference/sqlServerFDM
[sf-round]: https://docs.snowflake.com/en/sql-reference/functions/round

### 5.3 G3: author-written faults (exploratory)

The author writes new faults in the v1 categories A–G plus spreadsheet-style
categories (e.g., a fixed cell range that misses new rows, a lookup with approximate
match, hard-coded constants). G3 is written after the protocol freeze, like the v1
catalog, and is analysed separately and only descriptively, because its author also
wrote the risk score.

### 5.4 Ground truth, validity and incidence

* Ground truth per fault × seed follows v1: full quote-level diff of the mutated new
  system against ledger-adjusted legacy (`pdv.faults.ground_truth`).
* A fault is **valid on a seed** if it runs and changes at least one decision (spec §5)
  on that seed. A fault is **valid** if it is valid on ≥ 3 of 5 seeds. Seeds where it
  is not valid are left out of that fault's average.
* **Incidence** of a fault = mean over its valid seeds of (decision-changed quotes /
  N). **Low-incidence** means incidence < 2%.
* **Decision-only** means Σ|Δ final_price| = 0 on every valid seed.

### 5.5 G4: key-identity faults (secondary, descriptive)

**Why.** Practitioners report a migration fault that sits outside A–G and G2. The new
platform assigns new keys (new identity or sequence values, or new surrogate-key
hashes) and the old records are kept too. One business record then appears under
two keys, or a record moves to a key that belongs to another one. Every key is still
unique, so a `unique` test on the key passes. Vendor documentation describes the
mechanisms:

| Mechanism | Source |
|---|---|
| Explicit inserts into an identity column do not advance the Snowflake sequence, so later generated values can collide with migrated keys | [SnowConvert SQL Server functional differences, SSC-FDM-TS0047][sf-fdm] |
| Identity and sequence values are unique but not guaranteed gap-free or, by default for new columns, in order | [CREATE SEQUENCE][sf-seq] |
| `MERGE … WHEN NOT MATCHED THEN INSERT` inserts one row per duplicate source row | [MERGE][sf-merge] |
| dbt's `surrogate_key` treated `NULL` and blank strings the same; `generate_surrogate_key` does not, so keys of rows with nulls change when the macro changes | [Upgrading to dbt utils v1.0][dbt-sk] |

**Patterns.** Each is implemented on `fct_quotes`, the table a consumer reads. A
crosswalk maps every new key back to the legacy key; in practice it is the legacy
key column kept beside the new key.

| ID | Pattern | Rows affected | Effect on rows |
|---|---|---|---|
| K1-attr | duplicate under a new key | one attribute value (§5.1 scope) | old row kept; a copy is added under key `K-<old>` |
| K1-week | duplicate under a new key, during a parallel-run window | one ISO week (§5.1 scope) | as K1-attr |
| K2 | key collision after a sequence restart | one ISO week | the *i*-th row of the week, by key, takes the key of the *i*-th row of the whole table |
| K3 | re-key of rows with a null in a key column | rows with null `discount_pct` | the row moves to key `K-<old>`; no row remains under the old key |

Scope values for K1 and K2 are drawn with seed 5480, using the §5.1 rules (catalog
`faults/v2/G4_key.yaml`):

* K1-attr: `market_id = M10`;
* K1-week: the week of 2025-04-14;
* K2: the week of 2024-06-17.

These four faults form the whole of G4. None is chosen or dropped by its effect.

**Ground truth uses the crosswalk.** Before the §5.4 comparison, keys `K-<old>` are
mapped back to `<old>`. Two consequences:

* K1: a business record that appears twice counts as a decision change (billed
  twice), as duplicates do in v1.
* K3: after mapping, nothing has changed. K3 is therefore not valid under §5.4. It is
  reported separately as a **key-only fault**: no decision changes, but every lookup by
  the old key fails.

K2 has no crosswalk entry, because the colliding key *is* a legacy key. Its ground
truth is the plain comparison: the overwritten record is missing, and the record
whose key was taken appears twice.

**Strategies run twice on G4**, once per comparison key:

* *system key*: S2b and S3 compare quotes by the key as emitted, as in G1;
* *crosswalk*: keys are mapped to legacy keys first.

S1 is the same in both, because it uses counts and sums. G4 is reported per fault and
per comparison key with detection by S1, S2b and S3, with no test. The point of
interest is which kinds of check see each pattern: row and distinct-key counts,
quote-level comparison with or without a crosswalk.

*Limitations:* G4 has four faults and is descriptive only. Our S1 suite compares raw
row counts and distinct keys. Teams that reconcile after deduplication, or on totals
only, would see less. This is noted as a threat to external validity, not modelled.

[sf-seq]: https://docs.snowflake.com/en/sql-reference/sql/create-sequence
[sf-merge]: https://docs.snowflake.com/en/sql-reference/sql/merge
[dbt-sk]: https://docs.getdbt.com/docs/dbt-versions/core-upgrade/Older%20versions/upgrading-to-dbt-utils-v1.0

## 6. Strategies and budgets

Strategies S1, S2b, S3 are as in v1 (`docs/preregistration.md` §6), compared with
ledger-adjusted legacy.

**Baseline run per seed.** Before any fault, each strategy runs once on the unmutated
system of each seed. Any S1 check that fails, and any quote that differs, on the
unmutated system is recorded as a **false alarm** and reported. Such checks and quotes
are then treated as known differences: under a fault, a strategy detects only if a
check fails, or a quote differs, that did not on the unmutated run. (v1 had 0 false
alarms on seed 540, so this rule changes nothing there.)

* **S1:** fixed suite, sums within 0.1% relative. Exact tolerance is a sensitivity
  analysis.
* **S2b, exact:** P(detect) = 1 − C(N − k, B) / C(N, B). Here k = quotes whose output
  differs in any field (duplicated or missing quotes counted as in v1), excluding
  quotes that already differ on the unmutated run. This matches what an inspector
  sees: any differing field, not only a decision. For S1 ∪ S2b, P = 1 if S1 detects,
  otherwise the S2b probability.
* **S2b, simulated:** 200 seeded random samples per seed and budget, shared across
  faults (generator seeded with (5460, data seed)), used only for C1.
* **S3:** the frozen risk score and selection rule, run per seed.
* **Combinations:** S1 ∪ S3 detects if S1 or S3 detects.
* **Budgets:** primary **B = 50**; secondary B = 100; descriptive {25, 250, 500}.

## 7. Outcomes

Per fault *f* and seed *s* at budget B:

* d₃(f, s) = 1 if S1 ∪ S3 detects, else 0;
* p₂(f, s) = P(S1 ∪ S2b detects);
* Δ(f) = mean over valid seeds of d₃(f, s) − p₂(f, s);
* undetected decision flips: (1 − detection) × decision-changed quotes, summed over
  faults, for each strategy combination;
* false alarms per strategy and seed on the unmutated system (§6);
* localization effort, two walks over the dbt DAG, both stopping when a mutated model
  is reached:
  - *unguided* (v1): breadth-first upstream from `fct_quotes`, ties by name;
  - *strategy-guided*: take the highest-scoring inspected quote that S3 flagged; start
    with the union of the lineage paths (§3 of v1) of its features with f_i > 0, in
    breadth-first order; then continue with the remaining models in unguided order.
    Defined only for faults S3 detects.

## 8. Analysis

Implemented in `pdv.experiment_v2` (`delta_test`, `strat_moments`, `bootstrap_ci`,
`reading`, `analyse`). Sections 8–10 were amended after the pilot; see §13.

**Unit of analysis.** The fault. n = 400 is the total number of G1 faults (§9.2),
not a number per seed. Every fault is the same mutant applied to the data of all five
seeds; the seeds are repeated measurements of one fault, not independent faults. Each
fault's outcome is first averaged over the seeds where it is valid (§5.4, §7), giving
one Δ(f) per fault. All tests below treat these per-fault values as independent;
seeds enter no test directly (a per-seed breakdown is exploratory).

**Target quantity.** The primary target is

  μ_Δ = ½ μ_low + ½ μ_high,

the mean of Δ(f) over valid G1 faults with fixed, equal weight on the low-incidence
and high-incidence strata (§5.1). This is a design-weighted population, not the mix
the mutation operators produce unaided (about one third low-incidence in the pilot).
μ_Δ stays the target **whether or not the quotas are met**. If the cap is reached
first, the target is not redefined by the strata sizes actually obtained. The paper
also reports a descriptive estimate reweighted to the low-incidence share among all
valid confirmatory draws, over-quota ones included. That estimate enters no test.

**Estimator, used throughout.** With n_L and n_H faults in the two strata, stratum
means Δ̄_L and Δ̄_H, and stratum SDs s_L and s_H:

  μ̂_Δ = ½ Δ̄_L + ½ Δ̄_H,  SE = √( s_L² / (4 n_L) + s_H² / (4 n_H) ),

with Welch–Satterthwaite degrees of freedom. The same estimator is used when the
quotas are met (then μ̂_Δ equals the pooled mean, but the SE does not pool the strata)
and when they are not.

**Quota shortfall.** If the cap is reached before both quotas are met:

* report the shortfall in each stratum;
* use the estimator above unchanged;
* if either stratum has fewer than two valid faults, μ_Δ is not estimable and the
  confirmatory result is recorded as "not estimable".

**P1 (primary).** One-sided t test of H0: μ_Δ ≤ 0 against μ_Δ > 0, using μ̂_Δ, its SE
and the Welch–Satterthwaite df; zeros included; α = 0.05.

**Always computed and reported** for P1, whatever its outcome:

1. one-sided test of H0: μ_Δ ≤ 0.02 (the SESOI; see below);
2. TOST equivalence test with bounds ±0.02: two one-sided t tests, α = 0.05 each;
3. the two-sided 95% t interval;
4. the one-sided 95% lower bound;
5. the two-sided 90% t interval, which is the interval TOST corresponds to;
6. a 95% stratified bootstrap interval: 10,000 resamples, seed 5470, faults resampled
   with replacement **within each stratum**, stratum sizes kept, fixed ½/½ weights;
   **percentile** interval. It is a check on the t interval, not a separate test.
7. the number of faults with Δ > 0, Δ < 0 and Δ = 0, per stratum.

**Smallest effect size of interest (SESOI): 0.02** (two faults in a hundred). P1
tests "greater than zero" only. A gain **above** 0.02 is a stronger claim with its own
test (item 1, equivalently a one-sided 95% lower bound above 0.02). A point estimate
above 0.02 is not enough to claim it. §10 sets out how superiority, practical
importance and equivalence are read together.

*Why the mean and a t test.* The research question is how much more S3 detects on
average. The originally pre-registered Wilcoxon signed-rank test uses the signs and
the ranks of the absolute differences, so it does take magnitude into account through
the ranks. It is not, however, a test of the mean: its usual location interpretation
rests on a symmetric distribution of differences. The pilot shows many zeros and
clearly asymmetric non-zero differences, so it gives insufficient support for that
symmetric location model. A sign-flip permutation test needs the same symmetry and is
not used.

The t test targets μ_Δ directly and relies on the central limit theorem for about 200
skewed values per stratum. Its type I error was checked by simulation on two empirical
null distributions built from the pilot (§9.2): 0.049–0.054 at nominal 0.05. This
shows that it behaves well under those two distributions; it is not a general proof
of validity.

**Secondary.**

* S2h and S4h use the P1 analysis on their own outcome (B = 100; undetected decision
  flips, S1 ∪ S2b minus S1 ∪ S3).
* S1h (amended): one-sided Welch two-sample t test that the mean Δ of low-incidence
  decision-only G1 faults exceeds the mean Δ of all other G1 faults. It was a
  Mann–Whitney U test, which does not compare means.
* S5h: one-sided Wilcoxon signed-rank test of unguided − guided effort, over faults
  that S3 detects.
* S6h: the original P1 analysis (one-sided Wilcoxon signed-rank test of Δ(f) > 0,
  zeros dropped), reported in full. S6h is a declared secondary analysis, not a
  fallback: whichever of P1 and S6h is significant, the conclusion rests on P1.

The five secondary p-values (S1h, S2h, S4h, S5h, S6h) are Holm-adjusted together.
S1h, S2h and S5h have no stratified version: they compare groups, not the target mean.

**S3h, estimation only (amended).** On G2, μ̂_Δ and its intervals are reported as for
P1, without a test and outside the Holm family, consistent with §5.2. If a G2 stratum
has fewer than two valid faults, S3h is reported as not estimable, together with the
raw Δ(f) values.

**C1.** Mean absolute difference between exact and simulated S2b detection over all
G1 fault × seed × budget cells; supported if < 0.01.

**Exploratory, labelled as such.** S3 vs S2b alone (the v1 comparison); breakdown by
scope type and mutation operator; per-seed results; a mixed-effects logistic model
(fault and seed random effects); S1 at exact tolerance; the arm in §11.

**Missing or failed runs.** A run that fails for technical reasons (not because of the
mutation) is repeated once; if it fails again, that fault × seed is dropped and listed.

## 9. Sample size

### 9.0 Initial estimate from v1, and why it is not enough

Power of the **original** Wilcoxon test (the pre-amendment P1; see §13), simulated
from v1 per-fault Δ values (57 decision-changing faults, of which 6
low-incidence), computed as in §6–§8 (`power_table_primary` in
`src/pdv/explanatory.py`, output `results/power_v2_primary.csv`). Faults are resampled
with replacement within the low- and high-incidence pools; 4,000 replicates.

Power at B = 50:

| Faults in G1 | v1 mix (≈ 10% low) | 25% low | 50% low |
|---:|---:|---:|---:|
| 50 | 0.36 | 0.48 | 0.79 |
| 100 | 0.66 | 0.80 | 0.97 |
| 150 | 0.83 | 0.92 | 1.00 |
| 200 | 0.90 | 0.97 | 1.00 |

**This estimate is optimistic and does not fix n.** Of the 6 low-incidence v1 faults,
the two that favour S3 (F2, F3) are author-written. The two generated ones split
against S3: X22 favours S2b and X62 ties. G1 consists of generated faults, so v1
gives no evidence that S3 has an advantage on faults like those in G1. Nor does v1
show how often scoped mutants are valid and low-incidence: unscoped, 2 of 70 v1
mutants were. Both questions are answered by a pilot before registration.

### 9.1 Pilot (run before registration, excluded from confirmatory analysis)

* **Data:** seed **5499**, used only for the pilot.
* **Faults:** scoped mutants drawn as in §5.1 with mutation seed **5440**. Drawing
  stops at 30 valid low-incidence mutants or 600 drawn mutants, whichever comes first.
  Every drawn mutant is recorded.
* **Run:** the full pipeline of §6–§8 at B = 50 and B = 100: baseline run, ground
  truth, S1, S2b exact, S3.
* **Report in this section before freezing:**
  - yield (valid low- and high-incidence mutants per draw);
  - the Δ distribution for each class;
  - run time per mutant;
  - any defect found in `pdv.faults_v2` or `pdv.experiment_v2`, and how it was fixed.
* A confirmatory draw (seed 5450) may by chance repeat a pilot mutant. Such repeats
  are kept and listed.
* Pilot results are reported in the paper as pilot results. They are never pooled
  with the confirmatory data.

**Pilot results** (run 2026-11-15; outputs in `results/v2/pilot/`, sizing in
`results/v2/pilot/sizing.json`):

*Yield.*

* 199 mutants were drawn before the low-incidence target was met (one more was
  drawn in the last parallel batch and is marked `after_stop`).
* 30 valid low-incidence and 62 valid high-incidence faults; 107 invalid:
  - 54 failed to run;
  - 53 ran but changed no decision.
* 200 drawn in total = 199 up to the stop + 1 `after_stop`. The 199 split into
  30 + 62 + 107.
* Yield of valid low-incidence faults: 30 / 199 = 0.151 per draw. The denominator is
  199 because the `after_stop` mutant was drawn only because of parallel batching.
* Run time: about 6 minutes for 200 mutants on one seed, with 4 workers.

*Strategies at B = 50.*

* False alarms on the unmutated system: 0 for S1, S1 exact, and S2/S3.
* C1: mean absolute error 0.0074, supported.
* S1 missed 22.8% of the 92 valid faults, and 40% of the low-incidence ones.

*Δ(f) = det(S1 ∪ S3) − P(S1 ∪ S2b).*

* 18 of 92 faults have Δ ≠ 0.
* High-incidence: 6 positive, 0 negative; mean Δ 0.004.
* Low-incidence: 5 positive (Δ ≈ +0.56 to +0.73), 7 negative (Δ ≈ −0.06 to −0.47);
  mean Δ 0.047.
* All 12 low-incidence faults with Δ ≠ 0 have date-window scopes. There, S3 either
  inspects a quote in the affected week or it does not.
* §8 analysis applied to the pilot (30 low, 62 high):
  - fixed-weight μ̂_Δ = 0.026, 95% t interval −0.029 to 0.080;
  - stratified bootstrap 95% interval −0.022 to 0.079;
  - P1 one-sided p = 0.17;
  - original Wilcoxon test (now S6h): one-sided p = 0.21;
  - TOST not significant;
  - §10 reading: "insufficient evidence for superiority or equivalence".
* Unweighted mean under the pilot's own mix: 0.018.

  These are pilot figures, reported for transparency; they enter no confirmatory test.

*Defects found.* None in `pdv.faults_v2` or `pdv.experiment_v2`.

### 9.2 Rules that turn the pilot into n and the cap

The original rules were committed in `0a9f2c9`, before the pilot was run. The pilot
ran on the code state of `014d84a`. Amendments are marked and listed in §13.

1. **n** = the smallest value in {150, 200, 300, 400} for which the §9.0 simulation,
   rerun with the pilot's low- and high-incidence Δ values in place of v1's, gives
   power ≥ 0.90 at B = 50 with half the faults low-incidence.
   *Amended (§13):* "power" now means the power of the amended P1 analysis of §8: the
   stratified estimator with Welch–Satterthwaite df, one-sided against 0. The
   candidate values, the 0.90 target and the half-low design are unchanged.
2. If even n = 400 gives power < 0.90, n = 400.
   *Amended (§13):* the original text added that "the TOST result is the main
   reading". That clause is withdrawn. The rule now reads: retain n = 400 and disclose
   the shortfall before registration. Superiority, practical importance and
   equivalence are interpreted according to §10. Failure to establish superiority is
   not evidence of equivalence.
3. If no pilot fault has Δ ≠ 0, power cannot be estimated. n = 400 and point 2 applies.
4. **Cap** on drawn mutants = 2 × (n / 2) / (pilot yield of valid low-incidence
   mutants per draw), rounded up to the next 500. If the pilot yields no valid
   low-incidence mutant, G1 is redesigned and the pilot is repeated with seed 5441.
   That is the only case in which §5.1 may change before freezing.

The values of n and of the cap, entered before the freeze:

| | Value | From |
|---|---|---|
| n | **400** in total (200 per stratum); each fault is run on all five seeds | rule 2: power of the amended test stays below 0.90 at every candidate (table below) |
| Cap on drawn mutants | **3,000** | rule 4 with the full-precision yield 30 / 199 = 0.15075: 2 × 200 / 0.15075 = 2,653.3, rounded up to the next 500 |

The 200 in rule 4 is the per-stratum quota n / 2: at the pilot yield, about 1,327 draws
are expected to fill the low-incidence stratum, and the rule doubles that.

**How the numbers were obtained.** `pilot_sizing` in `pdv.experiment_v2`, output
`results/v2/pilot/sizing.json`. It uses the same `strat_moments` estimator and
Welch–Satterthwaite df as the analysis.

* For each n, each simulated design draws n/2 low-incidence and n/2 high-incidence
  pilot faults, with replacement within each stratum.
* 20,000 replicates per cell; one-sided α = 0.05.
* Generator seeds: 543 for power and TOST, 545 for Wilcoxon, 546 for calibration.

Pilot inputs:

| | Faults | Mean Δ | SD of Δ |
|---|---:|---:|---:|
| Low-incidence | 30 | 0.0469 | 0.293 |
| High-incidence | 62 | 0.0044 | 0.026 |

* Fixed-weight mean ½ μ_low + ½ μ_high: 0.0257.
* Mean under the pilot's own mix (one third low): 0.0183.

| Probability of… | n = 150 | 200 | 300 | 400 |
|---|---:|---:|---:|---:|
| P1 significant (amended test, H0 μ_Δ ≤ 0) | 0.44 | 0.55 | 0.71 | **0.82** |
| S6h significant (original Wilcoxon test) | 0.33 | 0.40 | 0.53 | 0.62 |
| TOST establishing equivalence at ±0.02 | 0.00 | 0.00 | 0.01 | 0.02 |

**Limits of this power analysis.** It rests on a single pilot data seed (5499). The
confirmatory analysis uses each fault's Δ averaged over its valid seeds, so the
simulation does not estimate three things:

* the correlation of a fault's Δ across seeds;
* the effect of the "valid on at least 3 of 5 seeds" rule, which a one-seed pilot
  cannot reproduce;
* how seed averaging changes the distribution of Δ(f).

The table therefore gives conditional planning estimates under a single-seed proxy
distribution. It is not an exact statement of the design's power. The low-incidence
estimate also rests on only 12 pilot faults with Δ ≠ 0 (5 positive, 7 negative).

**Earlier power figures.** Two earlier simulations of the Wilcoxon test gave 0.61 and
0.64 at n = 400; both used 4,000 replicates with different generator seeds. Under the
uniform setting above, 20,000 replicates give 0.62. The earlier difference may
include Monte Carlo variation. The setting used for the table is the one recorded in
`sizing.json`, and it is reproducible.

**Type I error check of the amended test.** Two null versions of the pilot
distribution were built. Each keeps the zeros, the signs and the asymmetry, and
rescales one set of values by a coefficient c so that the fixed-weight mean is 0:

* positive values × c = 0.5286;
* or negative values × c = 1.8917.

20,000 replicates per cell, generator seed 546:

| Null version | n = 150 | 200 | 300 | 400 |
|---|---:|---:|---:|---:|
| positives scaled | 0.049 | 0.050 | 0.054 | 0.049 |
| negatives scaled | 0.052 | 0.052 | 0.054 | 0.052 |

The acceptance band at n = 400 was 0.04–0.06. It was set in code on 2026-11-15
(UTC), before the first calibration run (which used the pooled t test). It was not
committed separately before that run. The rerun with the final stratified test used
the same band. Passed.

**Rule 2 statement.** Under the amended test the estimated power at n = 400 is 0.82,
below the 0.90 target. n is kept at 400; the target is not lowered and the candidate
list is not extended. The probability that TOST establishes equivalence is about
0.02, because the pilot's fixed-weight mean (0.026) lies just above the 0.02 bound.
Under these planning estimates the likeliest outcomes are:

* "mean gain above zero; practical importance not established"; or
* "insufficient evidence for superiority or equivalence".

## 10. How results will be read

All conclusions are limited to:

* the G1 target population with fixed ½/½ weights on low- and high-incidence faults;
* B = 50;
* the fixed systems (spec, legacy engine, dbt project, risk score) and the five seeds.

Every row uses the results listed in §8 items 1–5.

| Result | Permitted conclusion |
|---|---|
| One-sided 95% lower bound > 0.02 (H0 μ_Δ ≤ 0.02 rejected) | The mean gain exceeds the pre-set SESOI |
| P1 significant; H0 μ_Δ ≤ 0.02 not rejected; TOST not significant | The mean gain is above zero; whether it reaches practical importance is not established |
| P1 significant; TOST significant | The mean gain is above zero but lies within the pre-set equivalence range |
| P1 not significant; TOST significant | The mean difference lies within the pre-set equivalence range |
| P1 not significant; TOST not significant | Evidence is insufficient for superiority and for equivalence. The report states whether the result is clearly negative (two-sided 95% upper bound < 0) |
| A stratum with fewer than two valid faults | Not estimable (§8, quota shortfall) |

* An equivalence result does not by itself support any sampling-budget recommendation.
  The budget rule has its own model basis and conditions (`docs/results.md` §9) and is
  discussed separately.
* Whatever the P1 result, the paper reports S1's miss rate and the observability
  matrix. The case for adding *any* quote sample to reconciliation does not depend
  on P1.

## 11. Optional arm: spreadsheet-based legacy (exploratory)

A second legacy implementation in the style of an end-user spreadsheet (cell-formula
logic, lookups, macro rounding), written from `docs/pricing_rules.md`, generic and
fully synthetic. It runs only if it is implemented and hash-frozen before any G1
fault is drawn; its results are exploratory. If it is not ready, it moves to a later
study and this is noted, not counted as a deviation.

## 12. Before registration (checklist)

1. Implement `pdv.faults_v2` (scoped mutants, G2 application), `pdv.experiment_v2`
   (analysis in §8) and data generation per seed.
2. Dry run of `pdv.experiment_v2` on v1 data only (seed 540, v1 faults), to check it
   runs end to end. No v2 fault exists yet, so this reveals no v2 result.
3. G2 candidate list with sources (§5.2), G2 scan and G4 catalogs (§5.5), crosswalk
   comparison (`run_g4` in `pdv.experiment_v2`): done.

   Pipeline check on the pilot seed 5499 only: every G2 and G4 fault was built and run
   once, to see that it compiles and runs. Only the run status and row count were
   looked at. No ground truth was inspected and no strategy was run. One harness defect
   was found and fixed: a mutant can return `fuel_steps` as fractional values, which
   the shared normalizer could not cast. After the fix, all 17 run. The v1 dry run was
   repeated with the fixed harness, and every output file is identical to the run
   before the fix.

   `run_g4` itself has not been run end to end, because that would mean running
   strategies on G4. It is covered by unit tests only.
4. Commit this protocol with the §9.2 rules, **before** the pilot is run, so that the
   order (rules first, then pilot) is in the history. Done: `0a9f2c9`; the pilot ran on
   code `014d84a`.
5. Run the pilot (§9.1); report it in §9.1; apply §9.2 and enter n and the cap. Done,
   with the amendments in §13.
6. Freeze: done 2026-11-15 (UTC), `python -m pdv.freeze record-v2`. The list
   (`frozen_v2` in `src/pdv/freeze.py`, 65 files) covers:
   - this file and every file of the v1 freeze;
   - the dbt project;
   - the code the analysis uses: compare, new engine, strategies, faults, experiment,
     explanatory, faults_v2, experiment_v2;
   - `pyproject.toml`;
   - the v1-based power table;
   - the G2, G4 and pilot catalogs;
   - the pilot data and outputs.
7. Register on OSF (embargo allowed) with the frozen commit hash, or submit as an
   EMSE Registered Report, Stage 1. The pilot is part of what is registered.
8. Only after the start condition (top of this document: OSF registration, or Stage 1
   in-principle acceptance on the Registered Report route): generate data for seeds
   5401–5404, draw confirmatory faults (seed 5450),
   run.

## 13. Deviations log

| Date | Change | Reason |
|---|---|---|
| 2026-11-15 | **Amendment informed by the pilot, before any confirmatory data.** P1's test changed from a one-sided Wilcoxon signed-rank test to a one-sided t test on the mean paired difference (§8). The target population, estimand and unit of analysis are stated explicitly (§8). The SESOI claim gets its own test (§8, §10). The original test is kept as secondary analysis S6h. §9.2 rule 1 now uses the power of the amended test. Unchanged: fault design and mix (§5.1), budgets, seeds, candidate n values, 0.90 power target, cap rule. | The original protocol limited the pilot to fixing n and the cap. Looking at the pilot results, we found that the original primary test did not correspond to the quantity the research question asks about: the average paired detection gain. We therefore revise the primary analysis before collecting confirmatory data, and publish the original protocol (git history, commit `014d84a`), the pilot results, the reason for the revision and the comparison of methods (§9.2). This is a pilot-informed design change and is not presented as an analysis fixed before the pilot. Pilot data do not enter the confirmatory tests. The revised target population, hypotheses, unit of analysis, sample-size rule and stopping rule are frozen before the confirmatory run. If the study is submitted as a Registered Report, this amendment is part of the Stage 1 submission. Any change after in-principle acceptance would go to the editor first. |
| 2026-11-15 | **Amendment 2, refining amendment 1 before freezing (no confirmatory data).** (a) P1 and the analyses like it use a fixed-weight stratified estimator, ½ low + ½ high, with stratum-wise SE and Welch–Satterthwaite df. This estimator is used whether or not the quotas are met; a quota-shortfall rule is added (§8). (b) The bootstrap is a stratified percentile bootstrap (§8). (c) TOST, the SESOI test and the 95% and 90% intervals are always computed. §10 is replaced by a table that reads superiority, practical importance and equivalence together. The inference from equivalence to the budget rule is removed. (d) §9.2 rule 2 no longer makes TOST "the main reading". (e) S1h: Mann–Whitney U test replaced by a Welch t test on means. (f) S3h: estimation only, removed from the Holm family, matching §5.2. (g) The start condition for confirmatory data is stated (top of document, §12): OSF registration, or Stage 1 in-principle acceptance. All dates are given in UTC. (h) Wording on conservativeness and on the symmetry assumption softened (§8). Power, TOST probability and type I error were re-run with the final functions (§9.2); the single-seed limits of the power analysis are stated there. | Review of amendment 1. The pooled one-sample t test estimated the target only when the quotas were met. The bootstrap did not respect the strata. §10 conflated statistical superiority, practical importance and equivalence. S1h and S3h did not match their stated targets. Every number in §9.2 now comes from the same code as the confirmatory analysis (`strat_moments`). |
| 2026-11-15 | Note (not a protocol change): data for seeds 5401–5404 were generated by mistake before registration, contrary to §12 step 8, while preparing the pilot data. They were deleted the same day. No model, strategy or fault was run on them. `pdv.faults_v2 data` now writes only the seeds named on the command line. | Generated data are a fixed function of the seed and reveal no outcome; recorded for transparency. |
