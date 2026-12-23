# Structured literature search (2026-12-15)

This record carries out the plan in `docs/related_work.md` §5 before the paper makes any
"we found no study" claim. Hit lists are in `results/literature_search/`; the download
script is `scripts/litsearch_openalex.py`.

## Deviation from the plan

The plan named Scopus, IEEE Xplore, ACM DL and Google Scholar. Scopus needs an
institutional login that was not available, and Google Scholar does not permit automated
querying. The search therefore used:

* **OpenAlex** (open index built on Crossref, Microsoft Academic Graph and repositories;
  it includes IEEE, ACM, Elsevier, Springer and Wiley records), with Boolean queries on
  titles and abstracts and its citation graph for forward citations;
* **Semantic Scholar** relevance search as a second, independent index (section 4);
* **Crossref** and **DataCite** to confirm the metadata of every work cited.

Coverage of IEEE Xplore and ACM DL is through their Crossref records, so full-text-only
matches are not found. This is a known limitation of the search.

## 1. Main query (plan §5, item 1)

OpenAlex `title_and_abstract.search`:

```
("data migration" OR "ETL" OR "data warehouse" OR "data pipeline")
AND (testing OR validation OR reconciliation)
AND (mutation OR "fault injection" OR "business rule" OR decision)
```

* Hits: **2,322** (`q1_main.csv`).
* Stage 1 (automatic, on title and abstract): keep a record if it mentions migration,
  ETL, a data warehouse or a data pipeline; and testing, validation, reconciliation,
  verification or quality assurance; and one of mutation, fault injection, seeded or
  injected faults, reconciliation, sampling, business rules, regression or differential
  testing, or equivalence; and drop biological and demographic uses of "migration".
  Kept: **251** (`stage1_kept = 1`).
* Stage 2 (manual, title then abstract): 26 read in full; 7 relevant (table below).
  Most of the rest are tool descriptions, frameworks without evaluation, or data
  warehouse design papers.

## 2. Forward citations (plan §5, items 2–3)

Works citing Homayouni, Ghosh & Ray (2018, IDEAS), Matthes, Schulz & Haller (2011, ICSM)
or Homayouni, Ghosh & Ray (2019, *Advances in Computers*): **61** (`fwd_forward_citations.csv`).

* The 2019 chapter is confirmed: H. Homayouni, S. Ghosh, I. Ray, "Data Warehouse
  Testing", *Advances in Computers*, pp. 223–273, doi:10.1016/bs.adcom.2017.12.005.
* No journal version of the IDEAS paper was found. A workshop paper (Homayouni, 2018,
  ISSREW) describes the same project.
* Relevant: Benoualy et al. (2026), Wei & Chen (2014), and the 2024 functional ETL testing
  survey (QRS-C). None compares data-level tests with record sampling.

## 3. Supplementary queries

| File | Query (title and abstract) | Hits | Relevant |
|---|---|---:|---|
| `q2_parallel_run.csv` | (legacy OR modernization OR migration) AND ("parallel run" OR "dual run" OR "back-to-back testing" OR "shadow testing" OR "shadow mode") AND (testing OR validation OR comparison) | 33 | Singh (2026); a shadow-testing dissertation (2026, BMW Group migration) |
| `q3_reconciliation_sampling.csv` | reconciliation AND (sampling OR "random sample" OR "statistical sampling") AND (migration OR ETL OR "data warehouse" OR "data pipeline") | 51 | none |
| `q4_pricing_billing_migration.csv` | (pricing OR billing OR "rating engine" OR tariff) AND (migration OR modernization OR "legacy system") AND (testing OR validation OR verification) AND (fault OR defect OR error) | 306 | none beyond Singh (2026) |
| `q5_preregistration.csv` | ("data pipeline" OR ETL OR dbt OR "data warehouse" OR "data migration") AND ("pre-registered" OR preregistered OR "registered report" OR preregistration) | 74 | Ushno (2026); an SSRN registered report on AI data pipeline architectures (2026, no abstract) |
| `q6_audit_sampling.csv` | ("statistical sampling" OR "judgmental sampling" OR "judgmental selection" OR "nonstatistical sampling" OR "haphazard sampling") AND audit AND (experiment OR comparison OR effectiveness) | 82 | Hall et al. (2000, 2001, 2013); Freiman et al. (2022) |

## 4. Semantic Scholar cross-check

Eight relevance queries were planned (30 results each). Anonymous access to the
Semantic Scholar API was rate-limited so heavily that only two returned results, after
two attempts with pauses of up to two minutes:

* "pricing system migration validation" (19,116 matches; top 30 read): one relevant
  work, the payroll-migration anomaly detection study already found in OpenAlex
  (doi:10.63575/cia.2026.40112). Not cited: it validates field mappings and does not
  compare validation strategies.
* "ETL testing fault injection evaluation" (1,721 matches; top 30 read): all hits concern
  fault injection for hardware, embedded, microservice or vehicle software; none
  concerns data pipelines.

The other six queries ("data migration validation mutation analysis", "reconciliation
versus sampling data migration testing", "legacy system migration business rule
equivalence testing", "data pipeline testing empirical comparison detection
effectiveness", "combining fault detection techniques complementarity diversity",
"parallel run legacy modernization record level comparison") failed with HTTP 429. The
cross-check is therefore partial. It can be completed with a free Semantic Scholar API
key, or replaced by Scopus or Web of Science through a library login, before submission.

## 5. Relevant works and what they change

The entries for Kavuri, Singh, Benoualy et al. and Parkhomenko et al. were checked against
the full texts on 2026-12-22, and the last three were corrected.

| Work | What it does | Effect on the paper's claims |
|---|---|---|
| Kavuri (2026), *IJRPETM* | Layers a classifier on deterministic post-load reconciliation; simulated benchmark with injected invalid records; rule-based reconciliation F1 0.56 vs 0.91 for the hybrid. | Closest to "reconciliation plus a second layer". Compares classifiers by record-level F1, not record sampling at a budget, not decision changes, not registered. Cite. |
| Singh (2026), *J. Advances in Developmental Research* | Record-level comparator during a legacy/new dual run of insurance billing systems; argues aggregate totals cannot show whether each policy matches between the two systems (parity with the legacy system, not correctness). Field experience, no controlled evaluation; its peak transaction volume is given as both under 5,000 and under 1,000 per day. | Same motivation as ours. Cite as practice evidence. |
| Benoualy, Khourdifi & Hafidi (2026), *IJACSA* | Document-store migration evaluated against a generated oracle with seeded faults; value reconciliation through the approved mappings exposed none of 42 wrong mapping sets; checks against the target contract caught 25, and 17 passed the whole validation suite. | Independent support for separating consistency from correctness (§3). Cite. |
| Parkhomenko et al. (2026), *Computer Tools in Education* (in Russian) | Compares dbt tests, Great Expectations, Soda, Deequ and SQL under controlled fault injection; measures detection, time and resources. Tools given comparable rules find the same faults; strategies combining tools across stages flag violations in about 23% of runs, against 13–14% for one tool. "Deequ" is the authors' own SQL reimplementation. | Fault injection for data-validation tools exists. Supports combining checks; does not test reconciliation against record sampling. Cite. |
| Muhammad et al. (2026), Zenodo replication package | Mutation benchmark of ETL faults that keep per-column statistics but corrupt cross-field relations. | Related; the manuscript is not published and the author list in the record is garbled. Not cited. |
| Wei & Chen (2014), RTI Press | Checksum-based verification of migrated data. | A reconciliation method (our S1 family). Optional citation. |
| Homayouni et al. (2019), *Advances in Computers* | Survey of data warehouse testing by the IDEAS authors. | Cite next to the 2018 paper. |
| Ushno (2026), Zenodo preprint | Pre-registered comparison of DuckDB, Spark and dbt on TPC-H-derived workloads. | Pre-registration in data engineering exists: the paper should say "rare", not "none found". Cite. |
| Hall, Hunton & Pierce (2000); Hall et al. (2001; 2013) | Auditors' haphazard selection, used in place of random selection, is biased toward some items; larger samples do not remove the bias. | Anchors the random-vs-human-selection side of the audit analogy. Cite. |
| Freiman, Kim & Vasarhelyi (2022), *IJAIS* | Full-population testing of general-ledger data instead of sampling. | Raises the question the paper must answer: why sample quotes when all can be compared? See section 6. Cite. |

## 6. Consequences for the paper

1. **Claims that survive.** No study found evaluates migration validation strategies by
   the business decisions they protect, or compares data-level reconciliation with
   record sampling at a fixed budget on labelled faults. No public benchmark of a legacy
   and a dbt implementation of the same pricing rules with labelled faults was found.
2. **Claims to soften.** Pre-registration in data engineering is rare, not absent.
3. **New question raised.** Full-population testing in audit, and the decision-diff
   package itself, compare every record. The paper now states why a team checks a
   budgeted sample (§4.2, "Why sample at all"): the legacy system usually cannot be rerun
   on every quote, so a legacy reference value costs analyst effort per quote. Where it
   can be rerun, §10 advises comparing every quote.
4. **Quality of the new sources.** Most 2026 hits appear in journals with little
   editorial track record. They are cited as evidence that the problem is recognised in
   practice, not for their numbers.
