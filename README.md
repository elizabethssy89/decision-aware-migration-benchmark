# When Reconciliation Is Not Enough

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25309284.svg)](https://doi.org/10.5281/zenodo.25309284)

**A decision-aware validation benchmark for pricing-system migrations**

When pricing logic moves from legacy SQL, spreadsheets and macros to a cloud data
platform, the migration is usually validated by reconciling row counts and totals. These
checks can pass while individual quotes, approval flags or minimum charges change. This
repository is an open benchmark for asking which validation strategies catch the faults
that change business decisions, and at what cost.

It contains:

* a written pricing specification and an exact-arithmetic oracle;
* a legacy implementation (SQL, a floating-point dataframe step, VBA-style rounding) and
  a new implementation of the same rules in dbt on DuckDB;
* hand-written, generated and bug-report-derived migration faults;
* three study protocols, two of them registered on OSF before the confirmatory runs;
* every result file behind the reported numbers.

All customers, markets and service configurations are **synthetic** (IDs prefixed
`SYN-`). The v3 cost parameters come from public sources listed in
`data/v3/public/sources.csv`. No company code, data or pricing logic is used.

## Studies

| Study | Protocol | Registration | Frozen files | Results |
|---|---|---|---|---|
| v1 (pilot) | `docs/preregistration.md` | not registered | `prereg/FREEZE.txt` | `results/*.csv`, `docs/results.md` |
| v2 | `docs/preregistration_v2.md` | OSF, https://osf.io/e3rpy | `prereg/FREEZE_v2.txt` | `results/v2/` |
| v3 | `docs/preregistration_v3.md` | OSF, https://osf.io/szbr7 | `prereg/FREEZE_v3.txt` | `results/v3/` |

Deviations from the v2 protocol are listed in `prereg/DEVIATIONS_v2.md`; there are none
for v3. Registration records are in `prereg/REGISTRATION_v2.md` and
`prereg/REGISTRATION_v3.md`.

## Checking the frozen files

The freeze files hold SHA-256 hashes (line endings normalised to LF) of every file a
protocol fixed in advance. Check them with:

```bash
python -m pdv.freeze verify      # v1
python -m pdv.freeze verify-v2
python -m pdv.freeze verify-v3
```

`verify-v2` reports one file, `faults/v2/G1_drawn.yaml`; this is deviation D2 in
`prereg/DEVIATIONS_v2.md`.

This repository is a snapshot without the development history. Commit hashes quoted in
the protocols and registration records (for example the frozen commits) refer to that
history. The file hashes above are the check that the frozen files are unchanged.

## Quick start

Python 3.11 or later.

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]" -r requirements-v3.txt   # Windows
# .venv/bin/python -m pip install -e ".[dev]" -r requirements-v3.txt     # Linux/macOS
python -m pdv.generate_data
python -m pdv.faults run B2 E1   # builds the two faulted outputs some tests read
python -m pytest
```

One test is expected to fail: `test_v2_preregistration_freeze_intact`, for the reason
given under "Checking the frozen files".

## Reproducing the results

| Step | Command |
|---|---|
| v1 experiment | `python -m pdv.experiment` |
| v1 explanatory analysis | `python -m pdv.explanatory` |
| v2 experiment and analysis | `python scripts/run_v2_analysis.py` (runs the frozen `pdv.experiment_v2` with fix D1) |
| v3 data | `python -m pdv3.data confirmatory` |
| v3 experiment and analysis | `python -m pdv3.experiment run`, then `python -m pdv3.experiment analyse` |
| Figures | `python -m pdv.figures`, `python -m pdv.figures_v2`, `python -m pdv.figures_v3` |

Each exploratory script in `scripts/` says in its docstring what it tests and where it
writes.

### Post hoc analyses (added in version 1.1.0)

These analyses were run after the results of both registered studies were known. They are
exploratory and not part of either registration.

| Analysis | Script | Results |
|---|---|---|
| Reconciliation extended with counts of decisions (v2 and v3 faults) | `scripts/explore_decision_reconciliation.py` | `results/exploratory_decision_reconciliation/` |
| Block-balanced random sample (v3 faults) | `scripts/explore_block_random.py` | `results/v3/exploratory/` |
| Robustness to the fault mix and the stratum weights | `scripts/explore_robustness.py` | `results/exploratory_robustness.json` |

The first two read the faulted outputs that the v2 and v3 experiments write to `build/`,
so run those experiments first. The third needs only the files in `results/`. Run them
from the repository root with `src` and `scripts` on `PYTHONPATH`.

## Layout

| Path | Role |
|---|---|
| `docs/pricing_rules.md` | Pricing specification (ground truth for rule correctness) |
| `docs/change_ledger.md` | Known legacy defects and intentional changes |
| `docs/fault_catalog.md` | Fault catalogue |
| `src/pdv/reference.py` | Oracle: exact-arithmetic transcription of the specification |
| `src/pdv/legacy_engine.py` | Legacy system: SQL, float dataframe step, VBA-style rounding |
| `dbt_pricing/` | New system: dbt models on DuckDB |
| `src/pdv/compare.py` | Quote-level and decision-level differences |
| `src/pdv/strategies.py`, `src/pdv/risk.py` | Validation strategies and the risk score |
| `src/pdv/budget_model.py` | Budget model for splitting validation effort |
| `src/pdv3/` | v3: public cost parameters, bug-report faults, complementary score |
| `faults/` | Fault definitions and draws |
| `data/` | Synthetic datasets per seed; `data/v3/public/` holds the public inputs |
| `results/` | All result files |
| `results/literature_search/`, `docs/literature_search.md` | Structured literature search |
| `figures/` | Figures (PNG and SVG) |

The paper is released separately as a preprint.

## Related software

[decision-diff](https://github.com/elizabethssy89/decision-diff) is a small Python
package that applies the benchmark's main ideas to a real migration: compare the decisions
two systems make, reconcile them, and size a random sample of records.

## Licence

* Code: MIT (`LICENSE`).
* Documentation, synthetic data, results and figures: CC BY 4.0 (`LICENSE-CC-BY-4.0.md`).
* Third-party files kept for reproducibility keep their owners' terms; see
  `THIRD_PARTY.md`.

## Citation

See `CITATION.cff`. The DOI 10.5281/zenodo.25309284 always resolves to the latest
version; version 1.0.0 is 10.5281/zenodo.25309285. Version 1.1.0 adds the post hoc
analyses and changes no earlier result.
