# Deviations from the registered v2 protocol

Continuation of protocol §13 for anything arising after registration
(https://osf.io/e3rpy, frozen commit `cdf14e6`). Frozen files are not edited; every
entry here is reported in the paper. Dates are UTC.

## D1. Seed type in the G4 analysis path (2026-11-23)

**What happened.** The confirmatory chain ran in the registered order. Data for seeds
5401–5404 were generated at 16:23. The G1 draw finished at 18:55, G2 at 18:57 and G4 at
18:58. The analysis step (`python -m pdv.experiment_v2 G1 G2 G4`) then stopped with
`FileNotFoundError` before producing any output. The ground-truth CSVs store the seed
as a float (`540.0`). `experiment_v2.run_g4` passes that value to
`faults_v2.quotes_path` without casting it, so the path became `seed_540.0/` instead of
`seed_540/`. The G1 and G2 code paths already cast the seed to int.

**What was done.** The frozen modules were not edited. The analysis was re-run through
`scripts/run_v2_analysis.py`. This wrapper replaces `faults_v2.quotes_path` with a
version that casts the seed to `int` and then calls `experiment_v2.run` unchanged.

**Effect on results.** None intended. For an integer seed the path is identical, so
the only change is that the G4 quotes are found. No fault, seed, quota, test, threshold
or estimator was changed. No analysis output existed before the re-run.

## D2. `verify-v2` reports a new file as changed (2026-11-23)

**What happened.** After the G1 draw, `python -m pdv.freeze verify-v2` printed
`CHANGED: faults/v2/G1_drawn.yaml`. The freeze list is built partly from a glob over
`faults/v2/*.yaml`. The G1 draw creates `G1_drawn.yaml`, a confirmatory output that did
not exist at the freeze, so the glob now picks up a file with no recorded hash.

**Check.** All 65 hashes recorded in `prereg/FREEZE_v2.txt` were recomputed and all 65
match. No frozen file has changed.

The test `tests/test_freeze.py::test_v2_preregistration_freeze_intact` fails for the
same reason. It uses the same file list. The other 130 tests pass.

**What was done.** Nothing in the freeze was changed. Later integrity checks compare the
65 recorded hashes directly, and report outputs created by the confirmatory run
separately.

## D3. A frozen file edited during v3 preparation, then restored (2026-12-08)

**What happened.** Commit c330ee2 (2026-12-02), which added the v3 public extracts,
also added one line to `pyproject.toml`, a file frozen by v2: an optional dependency
group `v3 = ["xlrd>=2.0.2"]`, needed only to read the EIA `.xls` extract for v3.
`python -m pdv.freeze verify-v2` then reported `pyproject.toml` as changed. This was
noticed on 2026-12-08, while the v3 code was being checked against the v2 freeze.

**Effect on v2.** None. The v2 confirmatory run and its results date from 2026-11-23,
before the edit, and the added line declares an optional extra that no v2 code reads.

**What was done.** `pyproject.toml` was restored byte-for-byte to its frozen content;
its recorded hash matches again. The v3 dependency is declared in
`requirements-v3.txt` instead. After the restore, `verify-v2` reports only the D2 item.
