# Pre-registration v3: Does Complementary Targeting Add to Reconciliation? Real Parameters and Real Faults

**Status: frozen 2026-12-14 (UTC).** Drafted 2026-12-01. The files listed in
`prereg/FREEZE_v3.txt` are hash-frozen with `pdv.freeze record-v3`; check with
`python -m pdv.freeze verify-v3` (`list-v3` prints the list). Any later change to a
frozen file is a deviation and must be logged (§14). Not yet registered. Nothing in
this document binds the study until the frozen protocol is registered on OSF as a new
registration linked to the v2 registration (https://osf.io/e3rpy).

Before registration, no confirmatory v3 data may be built, no confirmatory fault drawn
or written, and no strategy run. The pilot (§10.1) is the only exception. It uses its
own mutation seed and data seed, shares metros with the confirmatory datasets (§4.1,
"If the pool is small"), is reported here before registration, and never enters the
confirmatory analysis. All dates are UTC.

Author: Suying Song (sole author).

Every decision marked during drafting as *[bracketed]* was resolved before the freeze.

---

## 0. Why v3, and what is already known

### 0.1 What v2 found

The v2 confirmatory run followed its registration (`paper/draft.md` §6).

* Reconciliation (S1) missed 20.0% of 400 decision-changing faults (95% CI 16.4–24.2%).
* P1 was not supported. Adding 50 risk-ranked quotes (S3) to S1 was equivalent, within
  ±0.02, to adding 50 random quotes (S2b): μ̂_Δ = −0.0084, 95% CI [−0.0160, −0.0009].

### 0.2 What the author learnt after seeing v2

These results are exploratory and were not registered (`paper/draft.md` §7–§8).

* **Proposition 1.** The gain of S1 ∪ T over S1 ∪ R is (1 − π)G − Cov(s, t − r).
  It follows from Result 3 of Littlewood, Popov, Strigini and Shryane (2000, IEEE TSE
  26(12), doi:10.1109/32.888629) on combining diverse fault-detection procedures.
  On v2:
  - the redundancy term Cov(s, t − r) was +0.0158 [0.0084, 0.0230];
  - the scaled gain (1 − π)G was +0.0074.

  The risk score did well where S1 already detects (+0.056) and badly where S1 is
  blind (−0.042).
* **Overlap.** Quotes changed by faults that S1 detects sat at the 0.59 risk
  percentile, against 0.51 for faults that S1 misses (low stratum). The score
  multiplies every feature by an *impact* term that grows with the quote's price. It
  therefore favours high-value quotes, whose changes are the most likely to move the
  sums S1 checks.
* **Coverage.** The top 50 risk-ranked quotes spanned 30–37 of 103 weeks. Fifty random
  quotes span about 40.
* **Design rule (Proposition 2).** A targeted sample should be built from signals S1
  cannot see, and spread across blocks.
* **Budget model (§8 of the paper).** It gives a closed-form sample size (Proposition 3)
  and an optimal mix of S1, targeted and random quotes.

### 0.3 What v3 changes, and why this design

The reviewers' main objections to v2 are likely to be:

* the parameters are synthetic;
* generated faults may not resemble real ones.

v3 addresses both, and keeps the migrated rules and both systems exactly as frozen in
v2. This means any difference from v2 comes from the parameters and the faults, not
from new code.

| | v2 | v3 |
|---|---|---|
| Rules, legacy and dbt systems | as frozen in `prereg/FREEZE_v2.txt` | **unchanged**: the same frozen code |
| Cost parameters | synthetic, from ranges in `params/cost_inputs.yaml` | **real public series** (§4.1) |
| Customers and services | synthetic generator | synthetic generator, unchanged (§4.2) |
| Generated faults | G1, 400 scoped mutants | G1v3: new draws, mutation seed 5650 |
| Real faults | G2 dialect faults (3 valid) | **G5: faults reproduced from public bug reports** (§5.2) |
| Targeted strategies | S3 | S3, unchanged, **plus S3c, a complementary score** (§6.3) |
| Primary question | does S3 add to S1? | **does S3c add to S1?** |
| Model | none | the budget model makes a registered prediction (H5) |

What v3 does not claim: the customers and services are still synthetic. v3 tests the
v2 conclusions under **real cost parameters** and **real faults**, not on a real
company's data.

The author has seen v2, so the hypotheses are not independent of it. Their tests are
independent:

* the parameters, the G1v3 draws and the G5 faults are new;
* S3c, the G5 search protocol and all analysis code are frozen before any confirmatory
  run.

---

## 1. Hypotheses

Notation (B = 50 unless stated):

* d₃c = 1 if S1 ∪ S3c detects the fault, else 0;
* d₃ = 1 if S1 ∪ S3 detects the fault, else 0;
* p₂ = P(S1 ∪ S2b detects), computed exactly;
* Δc(f) = mean over valid datasets of d₃c − p₂;
* Δ(f) = mean over valid datasets of d₃ − p₂;
* s, t, r: S1's detection and the S3/S3c and S2b detection probabilities of one
  fault × dataset.

The estimator, strata, weights and tests are those of v2 §8 (§9 here).

| ID | Question | Hypothesis (G1v3 unless stated) | Role |
|---|---|---|---|
| **H1** | Does a complementary sample add to reconciliation? | μ_Δc > 0 (H0: μ_Δc ≤ 0) | **primary** |
| H2 | Does the redundancy of the v2 score replicate? | Cov(s, t₃ − r) > 0 (Proposition 1, for S3) | secondary |
| H3 | Does the v2 null replicate? | μ_Δ for S3 lies within ±0.02 (TOST) | secondary |
| H4 | Is S3c better than S3 where S1 is blind? | E[t₃c − t₃ ∣ s = 0] > 0 | secondary |
| H5 | Does the budget model choose good designs? | At c₁ = 50 and Λ ∈ {1, 10}, the design chosen on the pilot costs less on the confirmatory data than S1 + 50 random quotes | secondary |
| H6 | Does H1 hold on real faults? | μ_Δc > 0 on G5. Tested only if G5 has at least 20 valid faults; otherwise estimation only | secondary, conditional |

* **Holm family:** H2–H6, at α = 0.05. H5 counts as two tests, one for each Λ. H6 is
  in the family only if it is tested.
* **Reported for H1, as in v2:** the SESOI test (H0: μ_Δc ≤ 0.02), TOST at ±0.02,
  95% and 90% intervals, and the stratified percentile bootstrap. H1 is read with the
  table in §11.
* **Descriptive, with no test:**
  - S1's miss rate on G1v3 and on G5, against v2's 20.0%;
  - the observability table;
  - the Proposition 1 decomposition for S3 and for S3c;
  - budget curves at B ∈ {10, 25, 50, 100, 250, 500};
  - the closed-form B* against the numerical optimum.
* **Pre-specified estimate, with no test: stand-alone against incremental ranking.** At
  B = 50, for S3c against S3: the stand-alone difference E[t₃c − t₃] and the incremental
  difference E[(1 − s)(t₃c − t₃)], each with a 95% interval, and the four levels E[t]
  and E[(1 − s)t]. It is labelled by the rule in §9. No directional hypothesis is
  registered, for three reasons (decided 2026-12-10):
  - Proposition 2 says the ranking *can* reverse. It does not predict that S3c is
    weaker on its own.
  - The incremental half is already tested by H4.
  - On the pilot the stand-alone difference was −0.010 with a 95% interval of about
    ±0.14.

  The S3-against-random reversal (G > 0 with E[Δ] < 0, as on v2) is read from the S3
  decomposition above.

**Comparator for H1.** H1 compares S1 ∪ S3c with S1 ∪ S2b. This is the practical
question: is a targeted sample worth more than a random one of the same size? Whether
S3c beats the old score is asked by H4, where S1 is blind (decided 2026-12-01).

---

## 2. Design overview

```
5 datasets: 12 real metros each, synthetic customers and services (~6,000 quotes)
  × fault sets G1v3 (generated, primary) and G5 (real, secondary)
  × strategies S1, S2b, S3, S3c and the budget model's designs
  × budgets {10, 25, 50, 100, 250, 500}
compared per quote: mutated dbt project vs ledger-adjusted legacy (v2 code, unchanged)
```

The fault is the unit of analysis. The datasets are replications within a fault, as in
v2.

---

## 3. What is reused and what is new

**Reused without change** (hash-checked against `prereg/FREEZE_v2.txt` before any v3
run):

* the specification and the change ledger;
* the legacy engine and the dbt project `dbt_pricing/`;
* `pdv.strategies` (S1 suite, detection rule) and `pdv.risk` (S3);
* the fault machinery in `pdv.faults` and `pdv.faults_v2`;
* the analysis functions in `pdv.experiment_v2`.

**New code:**

| Module | Purpose |
|---|---|
| `src/pdv3/real_params.py` | builds the parameter tables of a dataset from the frozen public extracts (§4.1) |
| `src/pdv3/data.py` | per seed: runs the existing generator for customers and services, then replaces the parameter tables with the real ones for the seed's 12 metros |
| `src/pdv3/s3c.py` | the complementary score (§6.3) |
| `src/pdv3/ablation.py` | the five variants of the exploratory feature ablation (§9.1) |
| `src/pdv3/g5.py` | builds the G5 catalog from the frozen search record (§5.2) |
| `src/pdv3/experiment.py` | runs G1v3 and G5, the hypotheses, and the budget-model test |

Baseline check before the pilot: on every v3 dataset, the unmutated system must give
zero differences against the ledger-adjusted legacy. If real parameter values break an
assumption of the frozen code, for example a tipping fee with more decimals than the
legacy step handles, the conflict is recorded and resolved before the freeze. The
frozen v2 files are never edited.

* **When** (amended 2026-12-08). No confirmatory data may exist before registration
  (preamble), so the check runs in two parts:
  - before the freeze, on the pilot dataset and on two **pool-check datasets**: the
    pilot's customers and services (generator seed 5699, no new draw) with markets
    M01–M12 mapped to the pool metros sorted by CBSA code, numbers 1–12 and 6–17.
    Together they put every pool metro through the frozen code. They feed no analysis,
    and no strategy runs on them;
  - after registration, on each confirmatory dataset as it is built, before any fault
    or strategy runs on it.
* **Also checked:** the unmutated dbt project against the exact reference
  (`pdv.reference`), and the dbt tests.
* **Result, 2026-12-08** (`results/v3/baseline_check.csv`, `pdv3.data baseline`):
  pilot and both pool-check datasets, 6,066 quotes each, 0 differences against the
  ledger-adjusted legacy and 0 against the reference, 0 failing dbt tests, 0
  unpriceable quotes. Minimum charge applied on 451–623 quotes and approval required on
  916–1,037, so both decision boundaries occur.

---

## 4. Data

### 4.1 Real parameters

Each **metro** in the pool supplies one market. Parameters come from public sources,
extracted once before the freeze. The extracts and their SHA-256 are stored in
`data/v3/public/` and listed in `prereg/FREEZE_v3.txt`.

| Table, column | Source | Status |
|---|---|---|
| `fuel_index`: weekly diesel price, 2023-12-25 to 2025-12-29, by region | U.S. EIA, *Weekly Retail On-Highway Diesel Prices* by PADD (Weekly Petroleum Status Report, Table 14). The metro's PADD sets its region | U.S. Government work; EIA states its data may be used and redistributed |
| `markets.labor_rate_per_hour` | BLS OEWS, May 2024 (or the latest release at extraction), occupation 53-7081 *Refuse and Recyclable Material Collectors*, metro mean hourly wage × a fixed loading factor k (see the note below the table) | U.S. Government work |
| `materials.density_lb_per_yd3` | U.S. EPA, *Volume-to-Weight Conversion Factors for Solid Waste* (memorandum, April 2016), one fixed value per material, from the **commercial, uncompacted (loose)** rows | U.S. Government work. The row used for each material is recorded in `data/v3/public/sources.csv` |
| `disposal_rates.rate_per_ton` and change dates | the published gate rate (tipping fee) of the landfill or transfer station serving the metro, from the operator's public rate schedule, with any change dates in 2024–2025 | public documents. Copyright is unlikely to cover a price, but record each URL and its access date |
| `markets.min_monthly_charge` and `containers.monthly_rental` | the metro's published commercial collection rate schedule: the minimum charge (required), and container rental where stated. Only the rental may fall back to the v2 value, and it is then flagged | public documents, recorded as above |
| `pricing_constants`, `segments` (fuel base and step, approval margin floor, large-account threshold, margins) | **unchanged from v2**: these are business policy and have no public source | synthetic, stated as such |

**Loading factor.** In v2, `labor_rate_per_hour` is the loaded cost of a crew and truck
per hour ($85–120), not a wage. v3 keeps that meaning:

  loaded rate (metro) = k × OEWS mean hourly wage (metro),

with one k for all metros. k is set once, after the pool is built and before the
pilot, so that the median loaded rate over the pool equals the median of the v2 range,
$102.50. It is rounded to two decimals and recorded in `data/v3/public/loading_factor.csv`
by `scripts/v3_loading_factor.py`, with the hashes of its two inputs. (The draft named
`sources.csv`, which lists raw downloads only and is rewritten by the extract script.)

**k = 4.28** (set 2026-12-08). The 17 pool metros have a median wage of $23.96, so the
median loaded rate is $102.55 after rounding, and loaded rates run from $70.96
(McAllen) to $157.25 (Seattle), wider than the v2 range.

* The real data therefore set the *differences* between metros.
* The *level* stays at the v2 level, which matches the synthetic margins and approval
  thresholds that v3 keeps (§13).

k is computed from wages only, never from any outcome (decided 2026-12-01).

**Metro pool.** A metro enters the pool if every row of the table above can be filled
from a public source (the rental excepted). The pool is assembled by a written search
procedure before the freeze:

* metros (MSAs) taken in order of population, from the Census Vintage 2024 CBSA
  estimates, skipping any metro with no published OEWS 53-7081 wage
  (`data/v3/public/oews_537081_by_metro.csv`; the latest release at extraction was
  May 2025);
* the search stops at 20 complete metros, or after the metro with `pop_rank` 70 in
  `oews_537081_by_metro.csv`, whichever comes first.
  - **Amendment, 2026-12-03, after batch 4 (metros 1–40).** The original rule was
    "40 complete metros, or when the list is exhausted".
  - **Reason:** effort. After 40 metros, 11 were complete (28%); at that rate, 40
    complete metros would take more than 100 further searches. No v3 data exist, so
    the change cannot be informed by any outcome.
  - **Unchanged:** the search rules below. Each dataset needs 12 metros (§4.3), so a
    pool of 12 or more suffices to run the design.

The procedure, the search date and every metro tried, with its outcome, are recorded
in `data/v3/public/metro_search.csv`.

**Search rules** (fixed 2026-12-02, before any metro is searched). They leave as little
as possible to judgement, because the choice of facility and schedule is a threat to
validity (§13).

1. **Principal city, title cities and region.**
   - The principal city is the first city named in the CBSA title. The **title
     cities** are all the cities named in the title, in title order (one to three).
   - **Amendment, 2026-12-02, after batch 1 (metros 1–10).** Rules 2 and 5 are
     applied to the title cities in order, and each is filled from the first title
     city for which it can be filled. In rule 2 "the city" and "its county" then mean
     that title city and its county; in rule 5, that title city's schedule. The two
     items may come from different title cities. Each title city has its own 30-minute
     limit (rule 8).
     - **Reason:** in 9 of the first 10 metros the principal city publishes no
       commercial collection schedule, because commercial collection there is an
       open market.
     - **Scope:** metros 1–10 were searched under the original rule and are not
       revisited (rule 8).
   - The fuel region is the EIA region of the principal city's state:
     - PADD 1A, 1B or 1C on the East Coast;
     - PADD 2, 3 or 4 elsewhere;
     - in PADD 5, California or "PADD 5 except California".
2. **Which facility sets the disposal rate.** The first that applies:
   1. a landfill or transfer station owned or operated by the principal city that
      accepts commercial MSW;
   2. otherwise, one owned or operated by the principal city's county, or by a
      regional authority of which the city or county is a member;
   3. otherwise, a privately operated facility, but only if a government document
      (contract, ordinance, council packet or adopted fee schedule) states its gate
      rate.

   If several facilities qualify at the same level, the one nearest to the principal
   city's city hall by straight-line distance is used. If none qualifies, the metro is
   incomplete.
3. **Disposal rate.**
   - **Required:** the published gate rate for commercial MSW, in $ per ton.
   - **Per cubic yard:** a rate per cubic yard is converted with the EPA density for
     MSW (138 lb/yd³) and flagged.
   - **Separate fees:** state or local fees charged per ton in addition at the gate are
     added, and listed in the record.
   - **Other materials** (recycling, organics, C&D): the same facility's published
     rate for that material, if stated. Otherwise the real MSW rate is multiplied by
     the v2 ratio of that material's range midpoint to the MSW midpoint, and flagged:
     - recycling 40/65;
     - organics 47.5/65;
     - C&D 70/65.

     A negative or zero rate, such as a rebate for recyclables, is recorded as
     published.
4. **Time window and change dates.**
   - The rates must be those in force from 2024-01-01 to 2025-12-31, with the date of
     every change in that window.
   - If only one schedule is found and it covers the window, the rate is constant and
     flagged `history = none`.
   - If the value in force on 2025-01-01 is established but not every change in the
     window could be read (a schedule before or after it was not found, or a change
     date is taken from archived snapshots rather than published), the record is
     flagged `history = partial` (added 2026-12-03, to name the case the search met;
     the metro still counts as complete, since v3 uses only the 2025-01-01 value,
     rule 5). Every value and date that was read is recorded, and the reason says
     what is missing.
   - `history = full` means every change in the window was read with its published
     date.
   - A schedule effective only after 2025-12-31 does not qualify. An archived copy of
     the official page (Internet Archive) may be used to find the earlier schedule.
5. **Minimum monthly charge.**
   - **Source:** the principal city's adopted commercial collection rate schedule.
     Otherwise, the county's. Otherwise, the rate exhibit of a franchise contract
     published by the city or county.
   - **Value:** the stated minimum charge, if there is one. Otherwise, the lowest
     monthly charge for any commercial collection service on the schedule, typically
     the smallest cart or container collected once a week.
   - **Fallback:** if no schedule is found, the metro is incomplete. Unlike the
     rental, the minimum charge does not fall back to v2.
   - **Which value is used:** `markets.min_monthly_charge` is a single value per
     market, as in v2. v3 uses the value in force on 2025-01-01. All values in the
     window are still recorded.
6. **Container rental.** The schedule's monthly rental for each v2 container class,
   where stated. Otherwise the v2 value, flagged.
7. **Accepted sources.**
   - **Accepted:** documents and pages published by a government or public authority:
     - official websites;
     - adopted ordinances, resolutions and budgets;
     - council and board packets;
     - contracts posted by a government;
     - archived copies of these.
   - **Amendment, 2026-12-03, after batch 6 (metros 1–60).** The text of an adopted
     ordinance or code is also accepted from the municipal-code publisher that the
     city or county names as its official code (American Legal Publishing / amlegal,
     General Code / ecode360, Municode). The document must be the adopted text, and
     the record names the publisher.
     - **Reason:** these publishers print the adopted text under contract with the
       government. The document is one rule 7 already accepts; only the host differs.
       In batch 6, three metros failed only because the 2024–2025 rates were on such
       a host.
     - **Second pass:** every metro already searched whose recorded reason is that a
       schedule was found only on such a host is searched once more under this
       amendment, with the 30-minute limit of rule 8. Rule 8's "never revisited"
       does not apply to this one pass. The metros are fixed by the record, not
       chosen: Tucson (46060), Rochester (40380) and Urban Honolulu (46520). Each
       gets a new row in `metro_search.csv` with the same `pop_rank`, a `reason`
       beginning "pass 2:", and the pass-2 search date. The pool uses a metro's
       latest row.
     - No v3 data exist, so the change cannot be informed by any outcome.
   - **Not accepted:**
     - news reports;
     - company websites and price quotes;
     - industry surveys or averages;
     - third-party aggregators.
8. **Effort per metro.** At most 30 minutes of searching per metro. The searcher:
   - starts with a web search for "<principal city> landfill tipping fee" and for
     "<principal city> commercial garbage rates";
   - then follows the official sites found.

   If the metro is not complete within 30 minutes, it is recorded as incomplete with
   the reason, and the search moves on. Since the amendment to rule 1, the limit is
   30 minutes per title city, so a metro may take longer in total (clarified
   2026-12-03). A metro is never revisited after a later metro
   has been searched.
9. **Record.** Every metro tried gets one row in `metro_search.csv`, complete or not.
   Each rate used gets one row in `metro_rates.csv`, with:
   - its URL;
   - the access date;
   - the page or section;
   - its value as published;
   - any conversion.

   The pages are saved in `data/v3/public/raw/metros/`, as the PDF or HTML file
   served, and their SHA-256 is recorded.

No v3 data exist while the pool is built. The searcher therefore cannot see how any
metro would affect a result.

**Record formats.**

`metro_search.csv` has one row per metro tried:

* `pop_rank`, `cbsa`, `metro`, `principal_city`;
* `disposal_city`, `min_charge_city`: the title cities that supplied each item (rule 1);
* `state`, `fuel_region`;
* `facility`, `facility_rule` (2.1, 2.2 or 2.3), `facility_operator`;
* `rate_schedule_source`, `min_charge_source`;
* `history` (`full`, `partial` or `none`, rule 4);
* `flags`: semicolon-separated, from `per_yd3`, `material_ratio:<material>`,
  `rental_v2`, `history_none`, `archived_copy`, and these, which record how a value was
  read (added 2026-12-03; they describe the record and change no rule):
  - `min_charge_monthly_pickup`: the lowest service is collected less than weekly;
  - `min_charge_includes_account_fee`: a fixed monthly account fee is added to the cart rate;
  - `min_charge_annual_converted`: an annual charge divided by 12;
  - `min_charge_quarterly_converted`: a quarterly charge divided by 3;
  - `min_charge_prop218_schedule`: the schedule is a California Proposition 218 notice;
  - `min_charge_additional_service_line`: the lowest line is listed under additional services;
  - `min_charge_effective_date_inferred`: the value in force on 2025-01-01 is inferred
    from archived copies on either side of that date;
  - `effective_dates_from_snapshots`: no change date is published, and the value is
    the same in archived copies that span the window;
  - `nearest_facility_not_geocoded`: the distance tie-break of rule 2 was not computed;
* `outcome` (`complete` or `incomplete`), `reason` (for an incomplete metro);
* `searched_on`, `minutes`.

`metro_rates.csv` has one row per value used:

* `cbsa`;
* `table`: `disposal_rates`, `markets` or `containers`;
* `item`: the material, `min_monthly_charge`, or the container class;
* `value`, `unit`, `effective_from`, `effective_to`;
* `value_as_published`, `unit_as_published`, `conversion`;
* `url`, `accessed`, `page_or_section`, `saved_file`, `sha256`.

**If the pool is small.** A pool of 36 or more would allow 12 pilot metros disjoint from
the confirmatory draws. Under the stopping rule above the pool will be smaller, so the
pilot shares metros with the confirmatory datasets. The pool size and the overlap
are then reported in §10 before the freeze (decided 2026-12-01).

The search ended at `pop_rank` 70 with 17 complete metros, so the confirmatory datasets
are drawn from the whole pool, not from the pool minus the pilot metros: 17 − 12 = 5
would be too few for 12 per seed (§4.3, corrected 2026-12-08 before any draw).

**Building the tables** (`pdv3.real_params`, written 2026-12-08). The extracts leave
four points open; the code settles them as follows.

* **Rate periods.** Each site × material keeps its published change dates. The first
  known period starts on 2023-01-01, the v2 series start, if it has no published start
  or starts later; the last stays open. Every quote (2024-01-08 to 2025-12-22) therefore
  finds a rate. Where a metro's earliest value starts inside the window (for example
  Sarasota County from 2024-10-01), that value is extended back, and the metro's
  `history` flag already says the earlier value was not read.
* **Ratio rates** (rule 3) are computed per period of the MSW rate and rounded half-up
  to the cent.
* **Minimum charge in force on 2025-01-01** (rule 5). If several rows cover that date
  because none is dated, the one read from the earliest evidence dated on or after
  2025-01-01 is used (the date in the saved file's name). This reproduces the
  inference stated in the search record (Knoxville $50, Orlando $36.35).
* **Labour rate** = k × wage, rounded half-up to the cent. Containers, segments and the
  pricing constants are the v2 values.

### 4.2 Customers and services

The existing generator (`pdv.generate_data`, frozen) runs with the dataset's seed:

* 3,000 customers;
* 1–3 services each;
* quote dates from 2024-01-08 to 2025-12-22.

Its market ids M01–M12 are then mapped to the seed's 12 metros, and the real parameter
tables replace the generated ones.

Customers and services stay synthetic and labelled `SYN-`.

### 4.3 Datasets and seeds

| Use | Seed | Metros |
|---|---|---|
| Pilot | 5699 | 12, drawn from the pool with seed 5699 |
| Confirmatory | 5601–5605 | 12 per seed, drawn from the whole pool (pilot metros included), each seed independently |

**How metros are drawn** (`pdv3.data.draw_metros`): the pool is sorted by CBSA code and
`numpy.random.default_rng(seed).choice(17, 12, replace=False)` gives 12 positions; the
metro drawn first becomes market M01, and so on. The generator runs with the same seed
for customers and services.

Mutation seeds:

* G1v3: 5650;
* pilot: 5640.

Other seeds:

* S3c block order: 5660;
* bootstraps: 5670;
* the §10.2 power simulation: 5671 (added 2026-12-08).

None of these seeds is used in v1 or v2.

---

## 5. Faults

### 5.1 G1v3: scoped generated mutants (primary)

The procedure is that of v2 §5.1, on the unchanged dbt project:

* operators and scopes as in v2 (none 0.2, attribute 0.5, week 0.3);
* validity and incidence as in v2 §5.4;
* quotas of n/2 per stratum;
* draws in a fixed order, up to a cap.

Mutation seed 5650 gives draws independent of v2. Some mutants may coincide with v2
mutants (same site, replacement and scope). They are kept: the data are new. The number
of coincidences is reported.

Implementation (`pdv3.experiment`, 2026-12-08): `pdv.faults_v2` runs unchanged, with its
data, build and results paths pointed at the v3 directories. The scope vocabulary is
v2's (the seed-540 warehouse): the dbt project, market ids, segments, materials,
container classes and quote weeks are the same in v3. The pilot draw uses v2's pilot
rule unchanged: draw until 30 low-incidence valid faults, at most 600 draws.

### 5.2 G5: faults reproduced from public bug reports (secondary)

**Aim.** A set of faults whose mechanisms come from documented real defects, not from
mutation operators.

**Search procedure.** It is fixed here and run once, before the freeze.

* **Sources:**
  - the public issue trackers of `dbt-labs/dbt` (formerly `dbt-labs/dbt-core`;
    GitHub redirects the old name), `dbt-labs/dbt-utils`, `dbt-labs/dbt-adapters`
    (which now holds the Snowflake adapter), the archived `dbt-labs/dbt-snowflake`,
    and `dbt-msft/dbt-sqlserver`;
  - the Snowflake SnowConvert *functional differences* pages for SQL Server;
  - Microsoft Learn T-SQL reference pages.

  The G2 dialect candidates of v2 §5.2 are not repeated.
* **Queries** on each tracker:
  - the bug label of each tracker, as checked on 2026-12-01:

    | Tracker | Label filter |
    |---|---|
    | `dbt-labs/dbt` | `label:bug` |
    | `dbt-labs/dbt-utils` | `label:bug` |
    | `dbt-labs/dbt-adapters` | `label:type:bug label:pkg:dbt-snowflake` |
    | `dbt-labs/dbt-snowflake` (archived) | `label:type:bug` |
    | `dbt-msft/dbt-sqlserver` | `label:bug` |

    **Amendment, 2026-12-08, before any issue was screened.** `dbt-labs/dbt` uses two
    bug labels: `bug` (121 issues) and `type:bug` (3,935 issues, the current one). The
    2026-12-01 check saw only the first. Its queries are therefore run once with each
    label, and the results merged. The other four filters were re-checked the same day:
    each matches its tracker's bug issues (the alternative label returns 0 issues).

  - each filter combined with `is:issue` and, one at a time, each of these terms:
    `"wrong results"`, `incorrect`, `null`, `rounding`, `timezone`, `duplicate`,
    `"case sensitive"`, `cast`, `decimal`, `date`;
  - restricted to `created:2019-01-01..<search date>`.

  Example: `repo:dbt-labs/dbt is:issue label:bug rounding created:2019-01-01..2026-12-15`.
  Issues found by more than one query are screened once.
* **Inclusion:**
  - the report describes query output that is silently wrong or different, not a
    crash, a compile error or a performance problem;
  - the behaviour is confirmed by a maintainer, a linked fix, or vendor documentation;
  - the mechanism can be written as a change to SQL that appears in `dbt_pricing`.
* **Exclusion:**
  - features that the project does not use (snapshots, incremental models, Python
    models);
  - adapter-specific behaviour with no construct in the project.
* **Record.** Every issue screened goes into `faults/v3/G5_search.csv`, with its URL,
  date, decision and reason.

**Rule for writing faults.** Each included mechanism is applied once at every place in
the project where its construct occurs, found by a text scan written before any G5
fault is run, as for G2 in v2. Faults are never chosen or dropped by their effect.
Validity follows v2 §5.4. Faults that change no decision are reported as invalid.

**Bias control.** The author writes G5 and also designed S3c. Three safeguards limit
the risk:

* the search record is complete;
* the every-site rule leaves no choice of where to inject;
* the catalog is frozen before any strategy runs on any G5 fault.

**Result of the search (2026-12-08, before any G5 fault was run).**

* The queries returned 2,060 unique issues (1,799 from `dbt-labs/dbt`, 155 from
  `dbt-labs/dbt-utils`, 61 from `dbt-labs/dbt-snowflake`, 24 from `dbt-msft/dbt-sqlserver`
  and 21 from `dbt-labs/dbt-adapters`). Every title was read; 27 issues were read in full.
  The record (`faults/v3/G5_search.csv`, written by `scripts/v3_g5_record.py` from the
  saved query results in `faults/v3/G5_search_raw/`) gives each issue its decision and
  reason.
* Five issues were included, giving two mechanisms (`pdv3.g5`):
  - **G5-NUMSCALE** (dbt-utils #875): a decimal cast takes the dialect's default
    precision and scale, decimal(10, 0) on Databricks. Every `decimal(p, s)` cast becomes
    `decimal(10, 0)`: 3 sites.
  - **G5-NULLPRED** (dbt #7778, dbt-utils #986 and #1143): a comparison with a nullable
    operand loses its null guard, so a null makes it unknown. Every `(x is null or ...)`
    loses the guard: 1 site.
* The trackers give 4 faults. With the documentation search below, G5 has 8.
* The SnowConvert and Microsoft Learn pages listed as sources had no query in this
  procedure, so they were not searched with the trackers. The supplementary search
  below fixes one.

**Amendment, 2026-12-08: query for the two documentation sources.** Written before
either source was screened. Documentation has no issue tracker, so the query is a fixed
list of pages, and each documented behaviour on them is screened as an issue would be.

* **SnowConvert.** The SQL Server functional-difference page
  (`.../issues-and-troubleshooting/functional-difference/sqlServerFDM`). Every message
  on it (code `SSC-FDM-TS…`) is one item.
* **Microsoft Learn.** One T-SQL reference page for each SQL construct in the project's
  models and macros (version `sql-server-ver17`):
  - casts and types: CAST and CONVERT; decimal and numeric; float and real; int; date;
    precision, scale and length; data type precedence;
  - functions: ROUND; FLOOR; GREATEST; COALESCE; CASE; DATEADD (for `+ interval 7 day`);
  - operators: arithmetic operators; add; subtract; multiply; comparison operators;
    IS NULL; AND; OR; operator precedence;
  - joins: FROM (joins).

  Each behaviour stated on a page (in its description, remarks or examples) is one
  item.
* **Inclusion.** The same three tests as for the trackers, except that the vendor page is
  itself the confirmation. An item is included only if the documented T-SQL or
  translated behaviour gives a different result from the project's DuckDB SQL silently,
  and the construct occurs in the project. A behaviour that also holds in DuckDB, or
  that gives an error, is excluded.
* **Not repeated.** The v2 G2 candidates (DIV, WEEK, CASE, CONCAT, TIES, TZ, and the
  ROUND half-way rule) are recorded as such and not included again.
* **Record.** Pages are saved with their access date and SHA-256 in
  `faults/v3/G5_search_raw/docs/`. Each item screened goes into `G5_search.csv` with the
  page URL, item and decision.

**Result of the supplementary search (2026-12-08, before any G5 fault was run).**

* 24 pages were saved (`faults/v3/G5_search_raw/docs/manifest.csv`). The SnowConvert
  page now redirects to `.../aim-for-datawarehouses/code-conversion/...`; the saved copy
  is the redirect target. It lists 112 messages. The 23 Microsoft Learn pages give 29
  items. All 141 items are in `G5_search.csv`.
* No SnowConvert message is included. They concern procedural code, session settings,
  DDL, system catalogs, collation, functions the project does not use, or date literals;
  two are v2 G2 candidates (TS0024, TS0091).
* Four Microsoft Learn items are included. One corroborates G5-NUMSCALE (T-SQL's default
  is decimal(18, 0)); three give two new mechanisms:
  - **G5-DECSCALE** (precision, scale and length): T-SQL gives decimal / decimal the
    result scale max(6, s1 + p2 + 1), where DuckDB returns a double. The one decimal
    division (monthly lifts, `quantity × pickups × 52.0 / 12.0`) is rounded to 6 places:
    1 site. The page states the scale, not whether the engine rounds or truncates to it.
    The fault rounds, as the cast and convert page states for decimal to decimal; this
    is the only rule the documentation gives. The engine may truncate instead (no page
    says so). The two differ by less than 10⁻⁶ lifts, so they can differ in effect only
    at a half-cent tie. Only one variant is written, so that no choice is made between
    them by effect (decided 2026-12-08).
  - **G5-INTTRUNC** (float and real; cast and convert): T-SQL truncates numeric and float
    values on conversion to integer; DuckDB rounds. Every cast to integer whose operand is
    an expression becomes `cast(trunc(…) as integer)`: 3 sites in `int_fuel_surcharge`.
    Each operand is already `round(…)`, so these faults are expected to be equivalent and
    invalid. This is stated now, as for G2-CASE in v2.
* **G5 has 8 faults** (`faults/v3/G5.yaml`). **H6 is not tested**: G5 cannot reach 20 valid
  faults. G5 is run and reported descriptively, by fault.

**Size.** 8 faults (catalog built 2026-12-09); H6 is therefore not tested.

---

## 6. Strategies

Each strategy runs once on the unmutated system of every dataset. Anything it flags
there is recorded as a false alarm and treated as a known difference (v2 §6).

### 6.1 S1, S2b and S3

These are the v2 code, unchanged:

* S1: the fixed suite, 0.1% relative tolerance on sums;
* S2b: exact hypergeometric detection;
* S3: `pdv.risk` with its frozen weights, lineage multipliers, impact term and
  selection rule.

S3 needs no transfer: v3 uses the same domain and code.

### 6.2 Budgets

* Primary: B = 50.
* Descriptive: B ∈ {10, 25, 100, 250, 500}.

### 6.3 S3c: complementary score (new)

S3c follows the design rule of §0.2. It differs from S3 in three ways only:

* no impact weighting;
* only decision-boundary features;
* forced coverage across blocks.

The steps:

1. **Blocks.** Quotes are partitioned into market × ISO-week blocks. Empty blocks are
   dropped.
2. **Order.** The blocks are put in a random order generated with the seed (5660, data
   seed).
3. **Coverage.** For budget B, take one quote from each of the first B blocks in that
   order. If B exceeds the number of blocks, continue round-robin.
4. **Quote within a block.** Take the quote with the largest **boundary closeness**:
   the maximum of the four v2 features `near_min_charge`, `near_large_account`,
   `near_margin_floor` and `near_fuel_step`. These are computed by `pdv.risk`,
   unchanged, but without family weights, lineage multipliers or impact. Ties, and
   blocks where every value is 0, are resolved by a random choice seeded with the
   block.

Implementation (`pdv3.s3c`, 2026-12-08): blocks are sorted by (market, ISO year, ISO
week) before the seeded permutation; within a block, quotes are ranked by boundary
closeness, ties by a permutation seeded with (5660, data seed, market number, ISO year,
ISO week); round r takes the r-th ranked quote of each block, blocks in their seeded
order. The features come from the legacy outputs, as for S3, never from a fault.

**Why these choices.** Each choice targets something S1 cannot see:

* coverage matters because S1 sees blocks only through per-market sums;
* the boundary features mark quotes whose *decision* can flip with a small change in
  price, which S1's 0.1% tolerance cannot see;
* dropping the impact term removes the preference for high-value quotes, whose changes
  S1 already sees.

S3c was designed after v2, which is why H1 is confirmatory only on v3 data.

---

## 7. Outcomes

As in v2 §7, per fault × dataset:

* detection by S1, S2b (exact), S3 and S3c at each budget;
* changed decisions D;
* the number of differing quotes k;
* exploratory: detection by the five ablation variants at B = 50 (§9.1).

Per fault, Δc(f) and Δ(f) are averaged over the valid datasets. Localization is not
repeated.

---

## 8. The budget model's registered prediction (H5)

The model is `pdv.budget_model` (paper §8). Its designs are (u, B_T, B_R), where the
targeted part uses **S3c**.

* **Grid:**
  - B_T ∈ {0, 10, 25, 50, 100};
  - B_R on the v2 grid;
  - c₁ = 50;
  - Λ ∈ {1, 10}.

  Λ = (expected faults per migration) × (loss per undetected decision change), in units
  of one quote inspection. Λ = 10 means, for example, one fault per migration and a
  wrongly decided quote that costs as much as inspecting 10 quotes. The two values lie on
  either side of the sampling threshold for the median v2 low-incidence fault that S1
  misses (Λ > 3.0, paper §8.2), and both are above the high-incidence one (0.017). So the grid covers a case where sampling
  for low-incidence faults does not pay and one where it does. c₁ = 50 is the base case;
  the paper reports c₁ ∈ {0, 50, 200, 1,000} descriptively. The loss is linear in
  undetected decision changes, a first-order assumption: each wrongly decided quote
  costs the same, and losses add over faults. Convex losses (regulatory or reputational thresholds)
  are not modelled; a quadratic-loss sensitivity is reported as exploratory only
  (decided 2026-12-08).
* **Fitting.** Solved on the pilot G1v3 faults only. The chosen design for each Λ is
  written into §10.1 before the freeze. Faults are weighted ½ per stratum, equally per
  fault and per valid dataset, as in the §9 estimator. The targeted part is S3c's first
  B_T quotes; the random part is drawn from the quotes outside it (`pdv.budget_model`
  detection rule, unchanged).
* **Test.** For each fault, the cost of a design is c₁u + B_T + B_R + Λ(1 − P)D. H5
  compares the cost of S1 + 50 random quotes with the cost of the chosen design. The
  stratified estimator of the mean paired difference is tested one-sided, once for
  each Λ.
* **Descriptive:**
  - regret against the confirmatory optimum;
  - the closed-form B* against the numerical optimum, by stratum;
  - the ranking as a design variable (added 2026-12-13, no test): the model solved on
    the confirmatory faults with S3 and with S3c as the targeted part, on the same grid.
    For each Λ, the optimal design and cost under each, and the difference
    (`pdv3.experiment.ranking_budget_comparison`). H5 itself is unchanged and uses S3c.

---

## 9. Analysis

Unchanged from v2 §8 (`pdv.experiment_v2`: `strat_moments`, `delta_test`,
`bootstrap_ci`, `reading`, `holm`), applied to the v3 quantities.

* **H1:** ½Δ̄c_L + ½Δ̄c_H, Welch–Satterthwaite df, one-sided at α = 0.05.
* **H2:** the Proposition 1 covariance for S3, with the registered weights. Its
  one-sided p-value comes from a stratified bootstrap over faults (10,000 resamples,
  seed 5670): the share of resamples in which the covariance is ≤ 0.
* **H3:** TOST at ±0.02 on μ_Δ.
* **H4:** per fault, the mean of t₃c − t₃ over its datasets with s = 0. Faults that S1
  detects on every dataset are excluded. Stratified estimator, one-sided.
* **H5:** §8.
* **H6:** as H1, on G5, if G5 has at least 20 valid faults. G5 is not split into
  quotas. If one stratum has fewer than 2 faults, the pooled mean is used and this is
  reported.
* **Holm** over the tested members of H2–H6.
* **Ranking estimate (§1, no test):** per fault, the means over its valid datasets of
  t₃c − t₃ and of (1 − s)(t₃c − t₃). The stratified estimator gives each a 95%
  interval; `pdv3.experiment.ranking_reversal` computes them. The label is fixed in
  advance:
  - **"ranking reversal"** if H4 is supported after Holm and the stand-alone estimate
    is ≤ 0;
  - **"S3c better on both"** if H4 is supported and the stand-alone estimate is > 0;
  - **"no incremental advantage established"** if H4 is not supported.

  A reversal is reported as observed, not as tested. If the stand-alone interval
  contains 0, the report says so.

### 9.1 Exploratory feature ablation (added 2026-12-11; no test)

S3 and S3c differ in three ways at once: the features, the impact term and the coverage
of blocks. A comparison of the two cannot say which of these matters. Five variants at
B = 50 separate them. They were added after an outside review of the paper, before the
freeze, and were not run on the pilot.

**Feature classes**, fixed by what S1 counts and not by any fault data:

* **S1-sensitive:** features defined by a property that S1 counts directly.
  `missing_rate` is the legacy status UNPRICEABLE, which S1's status counts see;
  `null_discount` is a null field, which S1's null counts see.
* **S1-blind:** the four decision-boundary features of S3c (§6.3).
* **Neither:** the other five v2 features (`near_rate_change`, `week_edge`,
  `multi_period_rate`, `unit_conversion`, `rare_config`). They stay in A and C.

**Variants** (`pdv3.ablation`):

| | Variant | Features | Impact, weights, v2 selection rule | Blocks |
|---|---|---|---|---|
| A | S3 | all eleven | yes | no |
| B | S1-sensitive only | the two S1-sensitive | yes | no |
| C | S3 without the S1-sensitive | the other nine | yes | no |
| D | S1-blind, global | the four boundary features (closeness) | no | no |
| E | S3c | the four boundary features (closeness) | no | yes |

A feature is removed by setting it to 0 before `pdv.risk` scores, which is unchanged.
D takes the B quotes with the largest boundary closeness over the whole dataset; ties,
including quotes with closeness 0, are broken by a permutation seeded with (5661, data
seed) over the quotes sorted by id.

**Contrasts.** C − A isolates the S1-sensitive features within the v2 pipeline. E − D
isolates coverage. D − A changes the features, the impact term and the selection rule
together, so it is reported without a causal reading.

**Quantities**, with the registered weights: for each variant, stand-alone detection
E[t], incremental detection E[(1 − s)t] and the **overlap share** E[st]/E[t], the share
of its detections that S1 also makes. For C − A, D − A, E − D and E − A, the stand-alone
and incremental differences, each with the stratified estimator's 95% interval.

**Reading, fixed in advance.** No test is done, and nothing here enters Holm.

* **Features.** "Consistent with the shared-signal mechanism" if the overlap shares are
  ordered B > A > C and the incremental estimate of C − A is positive. Otherwise "not
  consistent". The point estimates decide the label; the intervals are reported with it.
* **Coverage.** "Coverage adds" if the incremental estimate of E − D is positive,
  otherwise "coverage does not add", reported with its interval.

On the v3 data `missing_rate` is 0 for every quote (no legacy quote is unpriceable;
§3), so the S1-sensitive class acts through `null_discount` alone. Variant B then ranks
the null-discount quotes by the impact term, and C − A removes one feature of eleven.
The contrast is therefore a narrow test of the mechanism; a null result on it does not
rule the mechanism out. (Feature prevalence on the pilot dataset, from its raw inputs
and legacy outputs only, 2026-12-14: `null_discount` 28.8% of quotes, `missing_rate` 0%.)

The ablation shares the G1v3 faults and datasets, and its results cannot change any
confirmatory reading.

---

## 10. Sample size

### 10.1 Pilot (before registration)

The pilot runs the whole pipeline on seed 5699 with mutation seed 5640. It reports:

* the yield of low-incidence valid faults per draw;
* the per-stratum SD of Δc;
* S1's miss rate;
* the budget model's chosen designs (§8).

**Pool and overlap.** The pool has 17 metros (`data/v3/public/metro_search.csv`, the
latest row per CBSA). The pilot and each confirmatory seed draw 12 of the 17, so a
confirmatory dataset is expected to share 12 × 12 / 17 ≈ 8.5 metros with the pilot.

Actual overlap with the pilot's 12 metros, from the seeded metro draw only (no
confirmatory dataset built): seed 5601, 9; 5602, 9; 5603, 8; 5604, 7; 5605, 10.
`data.draw_metros(seed)` gives the lists.

**Pilot results (run 2026-12-09; `results/v3/pilot/`, catalog `faults/v3/pilot_drawn.yaml`).**

* Draw: the quota of 30 valid low-incidence faults was met after 237 draws (30 low,
  62 high, 145 invalid). Yield of valid low-incidence faults per draw: 0.127.
* Mutants identical to a v2 G1 mutant (same site, replacement and scope; §5.1): 97 of
  240 drawn.
* S1 missed 15 of 92 valid faults (16.3%): 5 low, 10 high.
* SD of Δc at B = 50: 0.234 (low), 0.013 (high).
* Detection at B = 50 (mean over faults):

| Stratum | S1 | S2b | S3 | S3c | S1 ∪ S2b | S1 ∪ S3 | S1 ∪ S3c | Δc | Δ (S3) |
|---|---|---|---|---|---|---|---|---|---|
| low (30) | 0.833 | 0.318 | 0.400 | 0.300 | 0.896 | 0.900 | 0.967 | +0.071 | +0.004 |
| high (62) | 0.839 | 0.978 | 0.919 | 1.000 | 0.998 | 1.000 | 1.000 | +0.002 | +0.002 |

* Fixed-weight Δc = +0.037; Δ for the v2 score (S3) = +0.003.
* Proposition 1 decomposition (registered weights): for S3c, scaled gain +0.0003 and
  Cov(s, t − r) = −0.036; for S3, scaled gain +0.0019 and Cov = −0.0014. The S3
  covariance is near zero and negative on the pilot, against the H2 prediction (> 0;
  v2: +0.016). It splits into Cov(s, t₃) = −0.0058 and Cov(s, r) = −0.0044: on the
  pilot, both samples detect slightly more of the faults S1 misses. The pilot is one
  dataset and is not a test; H2 stays as registered.
* Stand-alone against incremental detection at B = 50 (exploratory, registered weights):
  S3 has E[t] = 0.660 and E[(1 − s)t] = 0.114; S3c has 0.650 and 0.147. The ranking
  reverses, but the stand-alone difference, −0.010 [−0.147, 0.127], is indistinguishable
  from zero. The incremental difference is +0.033 [−0.035, 0.102]. This is why §1 makes
  the ranking an estimate, not a hypothesis.
* H4 quantity (S3c − S3 where S1 misses): +0.13 over 15 faults (low +0.40 over 5;
  high 0 over 10).
* No false alarms on the unmutated pilot dataset (S1 and S3c).
* Budget model (§8), c₁ = 50, on the pilot faults: Λ = 1 chooses no S1 and 25 random
  quotes (cost 56.6); Λ = 10 chooses S1 and 50 S3c quotes, no random part (cost
  109.5). H5 compares these two designs with S1 + 50 random quotes.

**Sizing (§10.2), sizing seed 5671, 20,000 replications.** Power at the SESOI:
n = 200, 0.525; 300, 0.697; 400, 0.811; 600, 0.936. Hence **n = 600** (300 per stratum)
and the **cap = 4,000 draws** ((600/2)/0.127 × 1.5 = 3,555, rounded up to the next
500). No shortfall. At the pilot's yield, about 2,400 draws are expected, each built and
tested on 5 datasets.

### 10.2 Rule

n is the smallest value in {200, 300, 400, 600} for which simulated power for H1 is at
least 0.90 **at the SESOI**, μ_Δc = 0.02. The simulation resamples pilot faults by
stratum and shifts them so the mean equals 0.02.

* If no candidate reaches 0.90, n = 600 and the shortfall is disclosed.
* The cap is (n/2) / (pilot low-incidence yield) × 1.5, rounded up to the next 500.

Powering at the SESOI rather than at the pilot's estimate means a lucky pilot cannot
shrink the study.

---

## 11. How results will be read

The v2 §10 table applies to H1, with Δc in place of Δ.

| H1 | H0: μ ≤ 0.02 | TOST | Reading |
|---|---|---|---|
| significant | rejected | — | The complementary sample adds to reconciliation by more than the SESOI |
| significant | not rejected | not significant | It adds; practical importance not established |
| significant | — | significant | It adds, but within ±0.02 |
| not significant | — | significant | No useful gain: within ±0.02 |
| not significant | — | not significant | Insufficient evidence; state whether clearly negative |

**Joint readings with the secondary hypotheses** (fixed in advance):

* **H1 and H4 supported.** The design rule is supported: targeting helps when it is
  built for what reconciliation misses.
* **H1 not supported, H2 supported.** The diagnosis (redundancy) replicates; this remedy
  does not work.
* **H3 not supported in favour of S3.** The v2 null does not survive real parameters.
  This is a finding in itself.
* **H6 differs in sign from H1.** Generated and real faults disagree. The paper reports
  both and does not pool them.

---

## 12. Before registration (checklist)

1. Resolve every *[bracketed]* decision.
2. Collect the public extracts:
   - EIA weekly diesel by PADD;
   - BLS OEWS 53-7081 by metro;
   - EPA conversion factors;
   - the tipping fees and commercial rate schedules for the metro pool.

   Record each URL and access date, and hash the extracts. Build the metro pool
   (§4.1).
3. Write `pdv3.real_params` and `pdv3.data`. Check the baseline (zero differences) on
   the pilot dataset.
4. Run the G5 search (§5.2). Write the catalog with the every-site rule. Do not run it.
5. Implement S3c, the v3 experiment driver and the budget-model adapter, with unit
   tests.
6. Run the pilot (§10.1). Fill in §10 and H5's chosen designs.
7. Freeze with `pdv.freeze record-v3`. The freeze covers (`pdv.freeze.frozen_v3`):
   - this protocol, and every file the v2 freeze covers, at its current state (the
     reused code, specification and ledger);
   - `pdv.budget_model` (H5) and `pdv.reference` (the baseline check), which v3 adds to
     the reused code, and `pdv.freeze` itself;
   - the new code (`src/pdv3/`) and the extraction scripts (`scripts/v3_*.py`);
   - the public extracts with their raw downloads and the metro pool
     (`data/v3/public/`);
   - the pilot and pool-check datasets (`data/v3/seed_5699`, `check_a`, `check_b`);
   - the G5 catalog, its search record and raw search files, and the pilot catalog;
   - the pre-freeze baseline check and the pilot outputs (`results/v3/`).

   Files the confirmatory run creates are not in the list. After the freeze, baseline
   checks of confirmatory datasets are written to
   `results/v3/baseline_check_confirmatory.csv`, so the frozen pre-freeze file is not
   touched. `verify-v3` must report "intact" before each confirmatory step.
8. Register on OSF, linked to e3rpy. Record the registration in
   `prereg/REGISTRATION_v3.md`.
9. Only then: build seeds 5601–5605, draw G1v3, run G1v3 and G5, analyse.

---

## 13. Threats to validity (specific to v3)

* **Customers and services are synthetic.** Real parameters change the prices and the
  positions of quotes relative to thresholds. They do not change how customers order
  services.
* **Policy parameters stay synthetic.** These are the margins and the approval and
  large-account thresholds. They define several decision boundaries, and no public
  source exists for them.
* **The mapping to metros is a judgement.** The landfill serving a metro, and the rate
  schedule that stands for it, are chosen by the author. The search record documents
  each choice. Four calls were confirmed on 2026-12-08, before any pilot run. Each keeps
  the value the written rules give, and none was changed after seeing a price:
  - *Urban Honolulu:* the Keehi transfer station ($110.60 + 12% = $123.87/ton), the city
    facility nearest Honolulu Hale (rule 2.1), not the cheaper H-POWER/Waimanalo Gulch
    rate ($90.72). The distance was first judged without geocoding. Geocoded on
    2026-12-09 (`data/v3/public/facility_geocodes.csv`, addresses from the city's
    drop-off locations page, coordinates from the US Census Geocoder or, where it found
    no match, OpenStreetMap): straight-line distances from Honolulu Hale are Keehi
    5.2 km, Kapaa 12.3 km (road position, approximate), H-POWER 25.5 km, Waimanalo
    Gulch 28.4 km and Kawailoa 41.4 km. Keehi is the nearest, so the rate is unchanged.
    The same page says both that commercial users may take combustible waste to the
    transfer stations and that private haulers taking combustible waste must use
    H-POWER; rule 2 chooses by distance, so this does not change the choice, but it is
    noted as a limit of the mapping.
  - *McAllen-Edinburg-Mission:* Edinburg's in-city disposal rate ($25/ton, not $35
    out-of-city), because rule 1 makes Edinburg the city and its minimum charge is
    also used.
  - *North Port-Bradenton-Sarasota:* the nearest facility was not geocoded, but every
    Sarasota County facility uses the same fee schedule, so the choice does not
    change the rate.
  - *Albuquerque:* the commercial schedule in the code of ordinances (appendix, 2024
    S-94), the adopted schedule, although the city's web page says commercial prices
    are by quote. The administration may adjust commercial rates by up to 5% a year
    (sec. 9-10-1-11(B)), so billed prices may differ from the schedule.
* **The pool is selected by its sources.** A metro enters only if a government
  publishes a commercial collection schedule (rule 5), which mostly happens where a
  city collects commercial waste itself. In the first 40 metros, most incomplete
  metros failed for this reason. The pool therefore over-represents such markets, and
  smaller metros. Results apply to markets of this kind; they are not a sample of U.S.
  metros.
* **The pilot and the confirmatory data share metros.** With 17 metros, each
  confirmatory dataset shares about 8 or 9 of its 12 metros with the pilot (§10.1).
  The customers, services and faults are drawn afresh with each seed, so no
  confirmatory dataset repeats the pilot. But the sample size (§10.2) and the design
  chosen for H5 (§8) are set on market parameters that recur in the confirmatory
  data, which may flatter H5.
* **G5 is small and author-written.** The safeguards in §5.2 limit, but do not remove,
  the risk that the author unconsciously chose mechanisms that favour S3c. G5 is
  therefore secondary. With 8 faults, H6 is not tested (§5.2): evidence on real faults
  will be descriptive, fault by fault. Generalisation beyond generated faults therefore
  rests on that description, not on a test.
* **Author knowledge.** S3c was designed with v2's exploratory findings in hand. It is
  frozen before any v3 data exist, but it is not a blind design.
* **G1v3 shares v2's fault generator.** G1v3 uses v2's mutation operators, scopes and
  dbt project, and 97 of the 240 pilot mutants are identical to a v2 G1 mutant (§10.1).
  S3c was designed on v2's faults. H1 and H4 are therefore out of sample in data (real
  parameters, new customers, services and quotes), not in fault mechanisms. A positive
  H1 shows that the design rule holds for this fault population on new data; it does
  not show that it holds for new kinds of faults.

---

## 14. Deviations log

None at the freeze. Changes after the freeze and before registration, and deviations
after registration, go in `prereg/DEVIATIONS_v3.md`.

---

## Sources (checked 2026-12-01 UTC; to be re-checked at extraction, §12 step 2)

* U.S. EIA, Weekly Retail On-Highway Diesel Prices, procedure and PADD tables:
  https://www.eia.gov/petroleum/gasdiesel/diesel_procedure.php ;
  https://www.eia.gov/petroleum/supply/weekly/pdf/table14.pdf
* BLS OEWS, Refuse and Recyclable Material Collectors (53-7081):
  https://www.bls.gov/oes/current/oes537081.htm
* U.S. EPA, Volume-to-Weight Conversion Factors for Solid Waste:
  https://www.epa.gov/smm/volume-weight-conversion-factors-solid-waste
* dbt Labs, Upgrading to dbt utils v1.0 (surrogate-key null handling, an example of a
  documented behaviour change of the G5 kind):
  https://docs.getdbt.com/docs/dbt-versions/core-upgrade/Older%20versions/upgrading-to-dbt-utils-v1.0
