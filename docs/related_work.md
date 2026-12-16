# Related Work and Positioning

Scoping search done 2026-10-30. Bibliographic data for every entry below was checked
against Crossref (DOI given) or, for the two items without a DOI, against the
publisher or DBLP record.

**What this search is, and is not.** It combined Crossref lookups with targeted web
searches across eight threads (data migration testing, ETL/data warehouse testing,
SQL mutation, data validation, test selection, differential testing, audit sampling,
pre-registration). It is *not* a systematic review in the PRISMA sense. Scopus,
IEEE Xplore and ACM DL were not searched with fixed query strings, and forward
citation tracking was not done. Claims of the form "no prior work does X" below are
therefore stated as "this search found none". Section 5 lists what is needed before
the paper can say "to our knowledge".

## 1. Closest prior work

| Work | What it does | How this project differs |
|---|---|---|
| Homayouni, Ghosh & Ray (2018) | Generates *balancing tests* for ETL from source-to-target mappings (completeness, consistency, syntactic validity). Evaluates them by mutation analysis on a health data warehouse. | Closest method. Their tests are data-level (our S1 family). We add a decision-level outcome, compare data-level checks with budgeted quote sampling, and use a legacy-vs-new design with an independent oracle. Their thesis notes that the fault-finding ability of data quality tests had not been evaluated, which supports the gap we address. |
| Matthes, Schulz & Haller (2011) | Testing and quality-assurance measures for data migration projects, organised by migration risk. | Process-level guidance with no controlled comparison of detection effectiveness and no business-outcome measure. |
| Haller (2009) | Concepts and patterns for industrialising data migration in standard-software projects. | Same as above: engineering process, not validation effectiveness. |
| Jamshidi, Ahmad & Pahl (2013) | Systematic review of cloud migration research. Reports insufficient validation research. | Supports the gap. It concerns application migration in general, not data or pricing logic. |
| Foidl & Felderer (2019) | Risk-based data validation: prioritise checks on ML input data by the risk of data defects. | Same principle as S3, applied to ML input data. We apply it to migrated business logic and test it against random sampling. |
| Practitioner tools: dbt-audit-helper, Datafold data-diff; "parallel run" in core-banking migrations | Row- and column-level comparison of old and new outputs, often with zero tolerance and an exception list. | These are our S1/S2 in practice. The search found no controlled study measuring their detection rates, which is what this project supplies. |

## 2. Threads the project builds on

**Mutation analysis as an experimental instrument.** DeMillo et al. (1978) introduced
mutation. Jia & Harman (2011) survey it. Andrews et al. (2005) and Just et al. (2014)
justify mutants as stand-ins for real faults in testing experiments. SQL-specific
operators come from Tuya et al. (2007), and schema mutation from McMinn et al. (2016).
Abraham & Erwig (2009) define mutation operators for spreadsheets, the end-user
computing setting that legacy pricing tools often come from. Our blind mutant set
(`faults/blind_catalog.yaml`) follows this line. The high share of equivalent mutants
we observed (22 of 70) is a known issue in this literature.

**Risk-based testing and test selection.** Amland (2000) applies risk-based testing to a
financial application. Felderer & Schieferdecker (2014) give a taxonomy of the area.
Rothermel et al. (2001) and Yoo & Harman (2012) cover regression test prioritisation
and selection. S3 is a risk-based selection, but over *records* (quotes) rather than
over test cases. That is closer to audit sampling than to classic test prioritisation.

**Audit sampling.** ISA 530 (IAASB) separates statistical sampling (random,
monetary-unit) from judgmental selection of high-risk items. S2b vs S3 is the same
contrast. Making the analogy explicit gives the paper a vocabulary that auditors and
finance reviewers already use.

**Differential testing and the oracle problem.** McKeeman (1998) introduced differential
testing: run two implementations and compare. Barr et al. (2015) survey the oracle
problem. Practitioner sources make the same point we encode in the change ledger:
a parallel run reproduces legacy defects faithfully. The independent spec, exact oracle
and ledger (`docs/change_ledger.md`) are our answer to this.

**Data validation in production pipelines.** Wang & Strong (1996) define data quality
from the consumer's side, which is the conceptual root of "decision-aware". Schelter et
al. (2018, Deequ) and Breck et al. (2019, TFX data validation) are industrial
data-validation systems; both validate data properties, not downstream decisions.
Foidl & Felderer (2019) propose *risk-based* data validation for ML systems: prioritise
validation by the risk of data defects. This is the closest precedent for S3's idea,
although it targets input data for ML models, not migrated business logic. Section 2a
covers Foidl et al. (2024) in detail. Yang et al. (2021) show that data-wrangling code
contains subtle bugs that raise no error, and Munappy et al. (2020) work on automated
detection of pipeline faults.

## 2a. Foidl et al. (2024) in detail, and our fault catalog mapped onto it

Read in full (arXiv 2309.07067v1). What the paper actually does:

* **Taxonomy:** 41 influencing factors (IFs) in 14 categories and 5 themes. It comes
  from a multivocal review of 109 sources, and 8 experts rated the 14 categories.
* **GitHub study:** 12,345 issues from 11 projects. Two samples (400 random, then 200
  after keyword filtering) gave **100 data-related issues**. Their root causes were:
  data type 33%, symbols/characters 17%, raw data 17%, functionality 13%, data frame
  11%, input size 7%, logic errors 2%. By stage: cleaning 35%, ingestion 34%,
  integration 21%. Loading and transformation were the least frequent.
* **Stack Overflow study:** 99 relevant posts out of a sample of 400. Integration and
  ingestion account for 47%; compatibility is a sixth topic.
* **Scope:** the projects are mostly Python data tools (e.g., ckan, networkx,
  pandas-profiling). None is a warehouse migration or a SQL/dbt business-logic pipeline.

**The finding that matters most for us (§6.2).** The authors note that data-related
issues rarely surface in the transformation stage. They offer an explanation:
incorrect transformations raise no immediate error, so they can go unnoticed. Their
method counts *reported* issues, so it cannot see silent faults. Our study is built to
measure those: 22 of 24 hand-written faults pass every dbt schema test and are only
visible by comparing outputs. This gives the paper a citable motivation: an
issue-mining study suggests silent transformation faults exist but could not measure
them, so a controlled injection design is needed.

**Mapping of our hand-written faults to their taxonomy** (using their IF names):

| Our category | Faults | Foidl IF (category) | Foidl root cause |
|---|---|---|---|
| A: mapping / reference data | A1–A3 | Configuration (Functionality); Metadata (Data management) | Raw data |
| B: time and versioning | B1–B4 | Data dependencies (Data characteristics) | Functionality |
| C: nulls, types, codes | C1–C3 | Data type handling (Software code); Data cleaning (Functionality) | Data type; raw data |
| D: units and constants | D1–D4 | Requirements specifications (Communication); Data representation | Data type (D2); functionality |
| E: joins and deduplication | E1–E3 | Complexity of sources / joinability (Data sources) | Data frame |
| F: order of operations | F1–F4 | **Sequence of data operations** (Data flow architecture); Data type handling (F4) | Functionality; data type (F4) |
| G: grain / aggregation | G1–G3 | Sequence of data operations; Data flow complexity | Data frame |

Uses in the paper:
1. Justify the fault catalog: every category maps to an IF that their experts rated
   medium-to-high influence (Processing and Software code ranked highest).
2. Cover their two most frequent root causes, data type and raw data, with C2 and F4
   (type overflow, float-to-int) and C1 and C3 (missing rates, code mismatch).
3. Name a gap: their *Code equality* IF (ported code paths) and *Testing scope* IF
   describe the migration risk and the validation budget we study, but the taxonomy
   does not say how to test them.
4. Be explicit that their sample is general data tooling, not business-rule migration.
   They support the fault *categories*, not the fault *frequencies*.

Correction to an earlier note: the paper analyses **100** data-related issues, not 600.
The 600 is the number of issues sampled before filtering.

**Legacy systems and numeric defects.** Bisbal et al. (1999) frame legacy migration.
Goldberg (1991) and Panko (1998) explain the float and spreadsheet errors behind
ledger items L1/L2.

**Pre-registration.** Nosek et al. (2018) make the general case. Ernst & Baldassarre
(2023) describe registered reports in software engineering, which shows the practice
is recognised in the field this paper targets.

## 2b. Combining detection procedures (DSS item 3 search, 2026-12-08)

Searched for prior formal results on combining fault-detection procedures, before any
novelty is claimed for paper §7. Three lines, with what each gives the paper.

**Design diversity and diverse fault removal (closest).**

* Eckhardt & Lee (1985) and Littlewood & Miller (1989) model coincident failures of
  multiversion software with a "difficulty function" over inputs: versions that fail
  conditionally independently are still dependent once difficulty varies.
* **Littlewood, Popov, Strigini & Shryane (2000)** carry this to fault *detection*. For
  procedures A and B with per-fault miss probabilities θ_A(i), θ_B(i), and conditional
  independence given the fault, P(A and B both miss) = E[θ_A]E[θ_B] + Cov(θ_A, θ_B)
  (their Result 3). Combining helps most when the covariance is negative, i.e. when
  each procedure finds the faults the other finds hard. Their §4 (Results 7–8) gives
  allocation rules for a fixed number of applications under an "indifference"
  assumption; their §5 a distance between procedures.
* **Consequence for Proposition 1.** With θ_A = 1 − s and θ_B = 1 − t (or 1 − r),
  Result 3 gives P(S1 ∪ T misses) = (1 − π)(1 − E[t]) + Cov(s, t). Subtracting the same
  expression for R gives E[Δ] = (1 − π)G − Cov(s, t − r). **Proposition 1 is the
  difference of two instances of their Result 3.** It must be presented as such, with
  credit, not as a new identity.
* **Littlewood, Popov & Strigini (2001, ACM Computing Surveys; full text read
  2026-12-10)** review this line. Their eq. (4.9) is the same covariance identity for
  two versions over demands, and §6.2 notes that it also covers faults escaping two
  fault-finding techniques. Their §5.1 gives the qualitative advice behind
  Proposition 2: when the method for one version is fixed and strong on one class of
  demands, choose the second to be strong on the other class. They add that the advice
  is hard to apply because the strengths and weaknesses of methods are seldom known.
* What remains ours: (a) a measurable criterion for choosing between two candidate
  second procedures (targeted vs random) given a fixed first one, G(1 − π) against
  Cov(s, t − r), and the corollary that the stand-alone gain G is the wrong selection
  criterion (the qualitative advice is Littlewood et al. 2001, §5.1); (b) the explanation of *why* the covariance is positive for
  a risk score (shared signals, §7.3) and the design rule built on it (S3c); (c)
  estimation on labelled faults with decision-change outcomes, and a pre-registered
  test of the predicted sign (v3 H2, H4); (d) the budget model of §8, which extends
  their allocation results from equal-cost, indifferent procedures to costed procedures
  with loss weighted by changed decisions.

**Empirical comparisons of defect-detection techniques.** Basili & Selby (1987) find
that code reading, functional and structural testing detect different classes of faults
(code reading more interface faults, functional testing more control faults); their
overall effectiveness was *not* similar, since code reading did best among the
professional programmers (corrected 2026-12-10, after an outside review). The
replication by Wood, Roper, Brooks & Miller (1997) finds broadly similar effectiveness,
varying by program and fault, and much higher effectiveness in combination. Its journal
version, Roper, Wood & Miller (1997, IST), reports the same study; cite one, not both
as separate evidence. This is the empirical background of
"complementarity"; it compares techniques, not a targeted against a random sample.
Wood et al. (full text read 2026-12-10) state that the techniques "appear to be finding
different faults" (§6) and form their combinations after the fact from each tester's
record, as the unions S1 ∪ T and S1 ∪ R are formed here.

**Coverage-additional prioritisation.** The "additional" strategies of test-case
prioritisation (Rothermel et al., 2001; Yoo & Harman, 2012) choose the next test by
what the tests already chosen do not cover. S3c applies the same idea across
procedures: its features are chosen for what reconciliation cannot see. Code coverage
is not fault detection, so this is an analogy.

**Auditing.** ISA 330 combines tests of controls with substantive procedures (tests of
details and substantive analytical procedures); ISA 530 governs sampling. The audit risk
model is a product of component risks; read as unconditional probabilities, the
product treats them as independent (a product of conditional probabilities need not);
Srivastava & Shafer
(1992) give belief-function formulas for audit risk, and Srivastava's evidential-network
work shows that treating related evidence as independent misstates the support it
gives. No study was found that measures the overlap between analytical procedures and
targeted sampling, or between full-population analytics and sampling (the FRC's 2025
thematic review of audit sampling is practice guidance, not evidence). The audit
analogy stays an analogy.

**Forward citations of Littlewood et al. (2000), checked 2026-12-09.** OpenAlex lists 73
citing works and Semantic Scholar 63; merged, 75. Every title was read, and the
abstracts of the closest. Most concern design diversity, fault tolerance and
reliability. The relevant ones:

* **Quality economics of combining techniques (closest to paper §8).** Wagner (2005;
  2006, ISSTA; dissertation 2007, TUM) builds a cost-benefit model of defect-detection
  techniques and adjusts it for combination with the Littlewood et al. difficulty
  functions: the share of faults found by both techniques, E[(1 − θ_A)(1 − θ_B)], is
  subtracted from a later technique's benefit. The 2005 paper (full text read) states
  that the usage of techniques could then be optimised at planning time, but leaves the
  optimisation as future work. The 2006 paper (full text read 2026-12-10) has the same
  structure as paper §8: setup and execution costs, plus for each fault a removal cost
  if found and a fault-specific field cost if not (its eqs. 1–3); for a combination, a
  fault escapes when every technique misses it, independently given the fault. Its own
  conclusion says this per-fault model is not usable on real projects; the practical
  version uses averages by defect type, the analysis is a sensitivity analysis over
  distributions from the literature (an example of 1,000 LOC and 10–15 faults), and the
  optimisation and an application to real data are future work. The field cost of
  faults is among the factors that cannot be fixed without changing the result. Koster (2007, ISSTA) applies portfolio theory to the
  mean and variance of a mix of techniques. Cornford et al. (2022, IEEE Aerospace)
  compute an optimal investment in QA activities from defect significance, detection
  effectiveness and the cost of late discovery.
* **Choosing techniques by the faults they find.** Cotroneo, Pietrantuono & Russo (2013,
  JSS) select testing techniques by the ODC fault types expected in a component.
  This is close in spirit to Proposition 2, but chooses among techniques by fault type,
  not a sample given a fixed first procedure.

None of the 75 treats record sampling, the choice between a targeted and a random
sample given a fixed first check, data migration or ETL, or decision-level outcomes.

*What this changes.* The budget model of paper §8 is not the first economic model of
combining detection procedures and must cite Wagner, Koster and Cornford et al. In
structure it is a special case of Wagner's (2006) per-fault model, and must say so
(corrected 2026-12-10 after reading Wagner 2006: per-fault detection and a fault-specific
loss are *not* differences). What it adds is tractability (revised 2026-12-11): detection
probabilities follow from the known sampling design (hypergeometric) on labelled faults,
without estimated difficulty functions; severity is measured by the number of changed
decisions, converted to money by an assumed unit loss; and the model is solved, giving a closed-form
threshold for sampling (Proposition 3), an out-of-sample regret test and a registered
test of the chosen designs (v3 H5). *Limits of the check:* only works indexed by OpenAlex
and Semantic Scholar; Google Scholar may list more, and work that does not cite
Littlewood et al. is not covered.

**Search record.** Web searches on 2026-12-08 for: Littlewood–Popov–Strigini–Shryane
and its follow-ups; Eckhardt–Lee; Littlewood–Miller; combining defect-detection
techniques; test-suite complementarity; audit evidence aggregation and dependence;
audit data analytics with sampling. Bibliographic details checked against Crossref. The
full text of Littlewood et al. (2000) was read (City, University of London open access,
https://openaccess.city.ac.uk/id/eprint/1626/); for the others, abstracts and records.
On 2026-12-10 the full texts of Littlewood, Popov & Strigini (2001), Wood et al. (1997)
and Wagner (2006) were read from copies the author supplied.

## 3. Positioning: what can be claimed

| Claim | Status after this search |
|---|---|
| Uses mutation, risk-based selection, differential testing, reconciliation | Not novel; cite the above |
| Unit of validation is the **business decision** (status, flags, fuel steps, ≥ $0.01), not the row or aggregate | No prior work found that measures migration validation this way. Main contribution. |
| **Controlled comparison** of data-level reconciliation vs budgeted record sampling, with labelled faults | Closest is Homayouni et al., which evaluates data-level tests only. No comparison with sampling found. |
| **Separating migration consistency from rule correctness** (independent spec + exact oracle + change ledger) | Practitioners name the problem; no formal treatment found |
| Open **dbt/SQL migration benchmark** with hand-written and blind faults | No public benchmark of this kind found |
| **Pre-registered** experiment in data engineering | Rare, not absent: Ushno (2026) pre-registers a DuckDB/Spark/dbt performance comparison. None found on migration validation (`docs/literature_search.md`) |
| Proposition 1 (gain = scaled gain − redundancy covariance) | **Not novel as an identity**: it follows from Littlewood et al. (2000), Result 3; the qualitative advice to pick a second method strong where the first is weak is in Littlewood et al. (2001, §5.1). Novel: the measurable criterion for choosing between targeted and random sampling given reconciliation, the shared-signal explanation, and the pre-registered test (§2b) |
| Budget model (§8) | **Same structure as Wagner (2006)**. Novel: every term computable (exact detection from the sampling design, decision-change loss), the model solved with a closed-form threshold, out-of-sample and registered tests |

Suggested wording for the paper: "Prior work evaluates data-level tests for ETL
(Homayouni et al., 2018) and describes migration QA processes (Matthes et al., 2011),
but, to our knowledge, no study has compared validation strategies by their ability to
detect changes in business decisions." Use "to our knowledge" only after section 5 is
done.

## 4. References

1. Abraham, R., & Erwig, M. (2009). Mutation operators for spreadsheets. *IEEE Transactions on Software Engineering*, 35(1), 94–108. https://doi.org/10.1109/TSE.2008.73
2. Amland, S. (2000). Risk-based testing: Risk analysis fundamentals and metrics for software testing including a financial application case study. *Journal of Systems and Software*, 53(3), 287–295. https://doi.org/10.1016/S0164-1212(00)00019-4
3. Andrews, J. H., Briand, L. C., & Labiche, Y. (2005). Is mutation an appropriate tool for testing experiments? *Proceedings of the 27th International Conference on Software Engineering (ICSE)*, 402–411. https://doi.org/10.1145/1062455.1062530
4. Barr, E. T., Harman, M., McMinn, P., Shahbaz, M., & Yoo, S. (2015). The oracle problem in software testing: A survey. *IEEE Transactions on Software Engineering*, 41(5), 507–525. https://doi.org/10.1109/TSE.2014.2372785
5. Bisbal, J., Lawless, D., Wu, B., & Grimson, J. (1999). Legacy information systems: Issues and directions. *IEEE Software*, 16(5), 103–111. https://doi.org/10.1109/52.795108
6. Breck, E., Polyzotis, N., Roy, S., Whang, S. E., & Zinkevich, M. (2019). Data validation for machine learning. *Proceedings of Machine Learning and Systems (SysML 2019)*. https://research.google/pubs/pub47967/ (no DOI)
7. DeMillo, R. A., Lipton, R. J., & Sayward, F. G. (1978). Hints on test data selection: Help for the practicing programmer. *Computer*, 11(4), 34–41. https://doi.org/10.1109/C-M.1978.218136
8. Ernst, N. A., & Baldassarre, M. T. (2023). Registered reports in software engineering. *Empirical Software Engineering*, 28(2). https://doi.org/10.1007/s10664-022-10277-5
9. Felderer, M., & Schieferdecker, I. (2014). A taxonomy of risk-based testing. *International Journal on Software Tools for Technology Transfer*, 16(5), 559–568. https://doi.org/10.1007/s10009-014-0332-3
10. Foidl, H., Golendukhina, V., Ramler, R., & Felderer, M. (2024). Data pipeline quality: Influencing factors, root causes of data-related issues, and processing problem areas for developers. *Journal of Systems and Software*, 207, 111855. https://doi.org/10.1016/j.jss.2023.111855
11. Goldberg, D. (1991). What every computer scientist should know about floating-point arithmetic. *ACM Computing Surveys*, 23(1), 5–48. https://doi.org/10.1145/103162.103163
12. Haller, K. (2009). Towards the industrialization of data migration: Concepts and patterns for standard software implementation projects. In *Advanced Information Systems Engineering (CAiSE 2009)*, LNCS 5565, 63–78. Springer. https://doi.org/10.1007/978-3-642-02144-2_10
13. Homayouni, H., Ghosh, S., & Ray, I. (2018). An approach for testing the extract-transform-load process in data warehouse systems. *Proceedings of the 22nd International Database Engineering & Applications Symposium (IDEAS)*, 236–245. https://doi.org/10.1145/3216122.3216149
14. IAASB. *International Standard on Auditing 530: Audit Sampling*. International Auditing and Assurance Standards Board.
15. Jamshidi, P., Ahmad, A., & Pahl, C. (2013). Cloud migration research: A systematic review. *IEEE Transactions on Cloud Computing*, 1(2), 142–157. https://doi.org/10.1109/TCC.2013.10
16. Jia, Y., & Harman, M. (2011). An analysis and survey of the development of mutation testing. *IEEE Transactions on Software Engineering*, 37(5), 649–678. https://doi.org/10.1109/TSE.2010.62
17. Just, R., Jalali, D., Inozemtseva, L., Ernst, M. D., Holmes, R., & Fraser, G. (2014). Are mutants a valid substitute for real faults in software testing? *Proceedings of the 22nd ACM SIGSOFT International Symposium on Foundations of Software Engineering (FSE)*, 654–665. https://doi.org/10.1145/2635868.2635929
18. Matthes, F., Schulz, C., & Haller, K. (2011). Testing & quality assurance in data migration projects. *Proceedings of the 27th IEEE International Conference on Software Maintenance (ICSM)*, 438–447. https://doi.org/10.1109/ICSM.2011.6080811
19. McKeeman, W. M. (1998). Differential testing for software. *Digital Technical Journal*, 10(1), 100–107. (no DOI)
20. McMinn, P., Kapfhammer, G. M., & Wright, C. J. (2016). Virtual mutation analysis of relational database schemas. *Proceedings of the 11th International Workshop on Automation of Software Test (AST)*, 36–42. https://doi.org/10.1145/2896921.2896933
21. Nosek, B. A., Ebersole, C. R., DeHaven, A. C., & Mellor, D. T. (2018). The preregistration revolution. *Proceedings of the National Academy of Sciences*, 115(11), 2600–2606. https://doi.org/10.1073/pnas.1708274114
22. Panko, R. R. (1998). What we know about spreadsheet errors. *Journal of End User Computing*, 10(2), 15–21. https://doi.org/10.4018/joeuc.1998040102 (journal since renamed *Journal of Organizational and End User Computing*)
23. Rothermel, G., Untch, R. H., Chu, C., & Harrold, M. J. (2001). Prioritizing test cases for regression testing. *IEEE Transactions on Software Engineering*, 27(10), 929–948. https://doi.org/10.1109/32.962562
24. Schelter, S., Lange, D., Schmidt, P., Celikel, M., Biessmann, F., & Grafberger, A. (2018). Automating large-scale data quality verification. *Proceedings of the VLDB Endowment*, 11(12), 1781–1794. https://doi.org/10.14778/3229863.3229867
25. Tuya, J., Suárez-Cabal, M. J., & de la Riva, C. (2007). Mutating database queries. *Information and Software Technology*, 49(4), 398–417. https://doi.org/10.1016/j.infsof.2006.06.009
26. Wang, R. Y., & Strong, D. M. (1996). Beyond accuracy: What data quality means to data consumers. *Journal of Management Information Systems*, 12(4), 5–33. https://doi.org/10.1080/07421222.1996.11518099
27. Yoo, S., & Harman, M. (2012). Regression testing minimization, selection and prioritization: A survey. *Software Testing, Verification and Reliability*, 22(2), 67–120. https://doi.org/10.1002/stv.430

28. Foidl, H., & Felderer, M. (2019). Risk-based data validation in machine learning-based software systems. *Proceedings of the 3rd ACM SIGSOFT International Workshop on Machine Learning Techniques for Software Quality Evaluation (MaLTeSQuE)*, 13–18. https://doi.org/10.1145/3340482.3342743
29. Munappy, A. R., Bosch, J., Olsson, H. H., & Wang, T. J. (2020). Towards automated detection of data pipeline faults. *27th Asia-Pacific Software Engineering Conference (APSEC)*, 346–355. https://doi.org/10.1109/APSEC51365.2020.00043
30. Theodorou, V., Abelló, A., & Lehner, W. (2014). Quality measures for ETL processes. In *Data Warehousing and Knowledge Discovery (DaWaK 2014)*, LNCS, 9–22. Springer. https://doi.org/10.1007/978-3-319-10160-6_2
31. Yang, C., Zhou, S., Guo, J. L. C., & Kästner, C. (2021). Subtle bugs everywhere: Generating documentation for data wrangling code. *36th IEEE/ACM International Conference on Automated Software Engineering (ASE)*, 304–316. https://doi.org/10.1109/ASE51524.2021.9678520
32. Basili, V. R., & Selby, R. W. (1987). Comparing the effectiveness of software testing strategies. *IEEE Transactions on Software Engineering*, SE-13(12), 1278–1296. https://doi.org/10.1109/TSE.1987.232881
33. Eckhardt, D. E., & Lee, L. D. (1985). A theoretical basis for the analysis of multiversion software subject to coincident errors. *IEEE Transactions on Software Engineering*, SE-11(12), 1511–1517. https://doi.org/10.1109/TSE.1985.231895
34. Littlewood, B., & Miller, D. R. (1989). Conceptual modeling of coincident failures in multiversion software. *IEEE Transactions on Software Engineering*, 15(12), 1596–1614. https://doi.org/10.1109/32.58771
35. Littlewood, B., Popov, P. T., Strigini, L., & Shryane, N. (2000). Modeling the effects of combining diverse software fault detection techniques. *IEEE Transactions on Software Engineering*, 26(12), 1157–1167. https://doi.org/10.1109/32.888629
36. Srivastava, R. P., & Shafer, G. (1992). Belief-function formulas for audit risk. *The Accounting Review*, 67(2), 249–283. https://doi.org/10.2308/tar-9605305885 (checked on Crossref 2026-12-10: this DOI is the 1992 journal article; 10.1007/978-3-540-44792-4_23 is the 2008 reprint in *Classic Works of the Dempster-Shafer Theory of Belief Functions*)
37. Wood, M., Roper, M., Brooks, A., & Miller, J. (1997). Comparing and combining software defect detection techniques: A replicated empirical study. In *Software Engineering — ESEC/FSE '97*, LNCS 1301, 262–277. Springer. https://doi.org/10.1007/3-540-63531-9_19 (also in *ACM SIGSOFT Software Engineering Notes* 22(6), https://doi.org/10.1145/267896.267915)
39. Wagner, S. (2006). A model and sensitivity analysis of the quality economics of defect-detection techniques. *Proceedings of the 2006 International Symposium on Software Testing and Analysis (ISSTA)*, 73–84. https://doi.org/10.1145/1146238.1146247
40. Wagner, S. (2007). *Cost-optimisation of analytical software quality assurance* (Doctoral dissertation). Technische Universität München. (The 2005 paper "Software quality economics for combining defect-detection techniques" was read as the author's PDF at wwwbroy.in.tum.de; its venue is not yet confirmed.)
41. Koster, K. (2007). Using portfolio theory for better and more consistent quality. *Proceedings of the 2007 International Symposium on Software Testing and Analysis (ISSTA)*, 108–117. https://doi.org/10.1145/1273463.1273479
42. Cotroneo, D., Pietrantuono, R., & Russo, S. (2013). Testing techniques selection based on ODC fault types and software metrics. *Journal of Systems and Software*, 86(6), 1613–1637. https://doi.org/10.1016/j.jss.2013.02.020
43. Cornford, S. L., Wheeler, A., Feather, M. S., & Plante, J. F. (2022). Assurance equations: A cost and criticality model for optimizing quality assurance surveillance. *2022 IEEE Aerospace Conference*, 1–13. https://doi.org/10.1109/AERO53065.2022.9843807
45. Roper, M., Wood, M., & Miller, J. (1997). An empirical evaluation of defect detection techniques. *Information and Software Technology*, 39(11), 763–775. https://doi.org/10.1016/S0950-5849(97)00028-1 (journal version of ref. 37; not separate evidence)
44. Littlewood, B., Popov, P. T., & Strigini, L. (2001). Modeling software design diversity: A review. *ACM Computing Surveys*, 33(2), 177–208. https://doi.org/10.1145/384192.384195
38. IAASB. *International Standard on Auditing 330: The Auditor's Responses to Assessed Risks*. International Auditing and Assurance Standards Board.

Software (grey literature): dbt-labs/dbt-audit-helper (https://github.com/dbt-labs/dbt-audit-helper);
datafold/data-diff (https://github.com/datafold/data-diff).

Vendor documentation (grey literature) behind the v2 fault sets G2 (dialect) and G4
(key identity), checked 2026-11-14; links are in `docs/preregistration_v2.md` §5.2 and
§5.5:

* Microsoft Learn, T-SQL reference: Division, DATEDIFF, SET DATEFIRST, CONCAT, ROUND;
  EF Core "Collations and case sensitivity" (default `SQL_Latin1_General_CP1_CI_AS`).
* Snowflake documentation: Arithmetic operators; Date & time functions (calendar
  weeks); Collation support; CONCAT; ROUND; CREATE SEQUENCE; MERGE; SnowConvert
  SQL Server translation reference and functional differences (SSC-FDM-TS0024,
  TS0047).
* dbt Labs, "Upgrading to dbt utils v1.0" (surrogate-key null handling).

These pages state engine behaviour. None reports how often such faults occur in real
migrations; the frequency claim in the paper must not rest on them.

## 5. Before claiming "to our knowledge"

**Done 2026-12-15:** see `docs/literature_search.md` (OpenAlex and Semantic Scholar in
place of Scopus and Google Scholar). Items 1–4 below were carried out there; the claims
in §3 survive except the pre-registration row, now softened.

1. Run fixed query strings in Scopus, IEEE Xplore and ACM DL, and record hit counts:
   `("data migration" OR "ETL" OR "data warehouse" OR "data pipeline") AND (test* OR validat* OR reconcil*) AND (mutation OR "fault injection" OR "business rule" OR decision)`.
2. Forward citation search (Google Scholar "cited by") on Homayouni et al. (2018) and
   Matthes et al. (2011), the two closest papers.
3. Check the follow-up work by Homayouni and colleagues (a data warehouse testing
   chapter in *Advances in Computers*, 2019, doi:10.1016/bs.adcom.2017.12.005, author
   list not yet confirmed) and any journal version of the IDEAS paper.
4. Check the auditing literature (e.g., *Auditing: A Journal of Practice & Theory*) for
   empirical comparisons of judgmental vs statistical selection, to anchor the S2b/S3
   analogy.

## 6. Venue options (not yet decided)

No target venue has been chosen. Candidates, ordered by fit with the design as it stands:

| Venue | Why it fits | Caveat |
|---|---|---|
| *Empirical Software Engineering* (EMSE), Registered Report via a co-located conference track (e.g., MSR, ICSME, ESEM, SANER) | The v2 protocol can be peer-reviewed **before** data collection (Stage 1). Acceptance in principle then does not depend on the results, which suits a study whose v1 hypotheses were null. | Track deadlines follow the conference cycle; check the current call. Stage 2 is not guaranteed. |
| *Journal of Systems and Software* (JSS) | Foidl et al. (2024) appeared here. It takes empirical studies of data pipelines and practice-oriented work. | A standard submission: v2 results need to be in hand. |
| *Information and Software Technology* (IST) | Tuya et al. (2007) on SQL mutation appeared here; it is a natural home for testing method comparisons. | Same as JSS. |
| *ACM Journal of Data and Information Quality* (JDIQ) | Data-quality audience; "decision-aware" validation is a data-quality contribution. Its calls ask for rigorous methods with practical implications. | Smaller software-testing readership; scope page not yet checked. |
| *IEEE Software* (practitioner article) | Short article plus checklist; reaches practitioners, which documents practical impact. | Not a substitute for the full empirical paper. |

Suggested sequence: submit v2 as a registered report (Stage 1 protocol), then a
practitioner article once the checklist and dbt test package exist.
