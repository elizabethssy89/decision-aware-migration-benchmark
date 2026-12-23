"""Post hoc exploratory analysis (added 2026-12-21, after the v2 and v3 results; not
registered): what does reconciliation detect if it also compares counts of decisions?

The registered suite S1 compares row counts, status counts, null counts, keys and money
totals. S1D adds, per market, the number of quotes with a minimum charge, the number that
need approval and the number at each fuel-surcharge step. A fault is detected if a count
differs by more than a relative tolerance (0 by default; 0.1%, 1% and 5% as stress tests).

Reads the cached mutant outputs under build/ and reruns no fault; imports frozen modules
and changes none. Datasets run in parallel (about 15 seconds). From the repository root:

  PYTHONPATH="src;scripts" .venv/Scripts/python.exe scripts/explore_decision_reconciliation.py
"""
from __future__ import annotations

import contextlib
import json
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from pdv import experiment_v2 as ex2, faults_v2, new_engine, strategies
from pdv.io import ROOT, load_raw
from pdv3 import experiment as ex3

STUDIES = {"v2": ("G1", ROOT / "results/v2/G1"), "v3": ("G1v3", ROOT / "results/v3/G1v3")}
TOLERANCES = {"D": 0.0, "D_0.1pct": 0.001, "D_1pct": 0.01, "D_5pct": 0.05}
OUT = ROOT / "results" / "exploratory_decision_reconciliation"


def flags(q: pd.DataFrame) -> pd.DataFrame:
    """One 0/1 column per categorical decision, indexed by service."""
    out = {"min_charge": q.min_charge_applied.fillna(False).astype(bool),
           "approval": q.requires_approval.fillna(False).astype(bool)}
    steps = q.fuel_steps.astype("float")
    out |= {f"fuel_{s:g}": steps == s for s in sorted(steps.dropna().unique())}
    return pd.DataFrame(out).astype(int)


def counts(q: pd.DataFrame, markets: pd.Series) -> pd.Series:
    return flags(q).groupby(q.service_id.map(markets)).sum().stack()


def max_rel_diff(a: pd.Series, b: pd.Series) -> float:
    a, b = a.align(b, fill_value=0)
    return float(((a - b).abs() / a.where(a > 0, 1)).max())


def one_dataset(study: str, seed: int) -> pd.DataFrame:
    name, folder = STUDIES[study]
    obs = pd.read_csv(folder / "strategy_observations.csv").query("seed == @seed")
    rows = []
    with ex3.v3_paths() if study == "v3" else contextlib.nullcontext():
        ref, work = faults_v2.baseline(seed)
        markets = strategies.market_of_service(load_raw(faults_v2.data_dir(seed)))
        ref_counts = counts(ref, markets)
        base = max_rel_diff(ref_counts, counts(new_engine.read_quotes(work), markets))
        rf = flags(ref).set_axis(ref.service_id)
        for fid in obs.fault_id:
            q = faults_v2.load_quotes(name, fid, seed)
            diff = max_rel_diff(ref_counts, counts(q, markets))
            first = q.drop_duplicates("service_id")
            qf = flags(first).set_axis(first.service_id)
            a, b = rf.align(qf, fill_value=0)
            up, down = ((b - a) > 0).to_numpy().sum(0), ((b - a) < 0).to_numpy().sum(0)
            rows.append({"study": study, "fault_id": fid, "seed": seed, "max_rel_diff": diff,
                         "categorical_changed": bool((up + down).sum()),
                         "both_directions": bool(((up > 0) & (down > 0))[:2].any()),
                         "baseline_max_rel_diff": base})
    return pd.DataFrame(rows)


def summarise(study: str, x: pd.DataFrame) -> dict:
    folder = STUDIES[study][1]
    o = pd.read_csv(folder / "strategy_observations.csv").merge(
        x, on=["fault_id", "seed"], validate="one_to_one")
    cls = pd.read_csv(folder / "per_fault.csv").set_index("fault_id").incidence_class
    s1, sx = o.S1.astype(float), o.S1_exact.astype(float)
    first = {"S1": s1, "S1_exact": sx}
    for k, tol in TOLERANCES.items():
        first[f"S1+{k}"] = s1.where(~(o.max_rel_diff > tol), 1.0)
    first["S1_exact+D"] = sx.where(~(o.max_rel_diff > 0), 1.0)

    def strat(v: pd.Series) -> dict:
        per = v.groupby(o.fault_id).mean()
        c = cls.reindex(per.index)
        m = ex2.strat_moments(per[c == "low"].to_numpy(), per[c == "high"].to_numpy())
        return {"est": round(float(m["est"]), 4),
                "ci95": [round(float(z), 4) for z in ex2._ci(m, 0.95)],
                "low": round(float(per[c == "low"].mean()), 4),
                "high": round(float(per[c == "high"].mean()), 4)}

    r = o.S2b_exact_50
    comb = lambda s, t: s + (1 - s) * t  # noqa: E731
    res = {"pairs": len(o), "faults": int(o.fault_id.nunique()),
           "baseline_max_rel_diff": float(o.baseline_max_rel_diff.max()), "detection": {}}
    for k, s in first.items():
        miss = s.groupby(o.fault_id).mean() < 0.5
        res["detection"][k] = {
            "alone": strat(s), "with_R50": strat(comb(s, r)),
            "with_R100": strat(comb(s, o.S2b_exact_100)),
            "faults_missed_majority": int(miss.sum()),
            "undetected_decisions_with_R50":
                round(strat((1 - comb(s, r)) * o.decision_changed_quotes)["est"], 2),
            "undetected_decisions": round(strat((1 - s) * o.decision_changed_quotes)["est"], 2)}
    d = first["S1+D"]
    res["gain_of_D"] = {"alone": strat(d - s1), "with_R50": strat(comb(d, r) - comb(s1, r))}
    res["gain_of_R50_over_D"] = strat(comb(d, r) - d)
    res["targeted_minus_random_given_D"] = {
        k: strat((1 - d) * (o[c].astype(float) - r))
        for k, c in {"S3": "S3_50", "S3c": "S3c_50"}.items() if c in o}
    cat = o[o.categorical_changed]
    res["categorical"] = {
        "pairs": len(cat), "missed_by_S1": int((~cat.S1.astype(bool)).sum()),
        "missed_by_S1+D": int(((d == 0) & o.categorical_changed).sum()),
        "pairs_with_flips_both_directions": int(cat.both_directions.sum())}
    left = o[d == 0]
    res["left_after_D"] = {"pairs": len(left),
                           "categorical": int(left.categorical_changed.sum())}
    return res


def main() -> None:
    jobs = [(s, int(k)) for s, (_, f) in STUDIES.items()
            for k in sorted(pd.read_csv(f / "strategy_observations.csv").seed.unique())]
    with ProcessPoolExecutor(max_workers=len(jobs)) as ex:
        x = pd.concat(ex.map(one_dataset, *zip(*jobs)), ignore_index=True)
    OUT.mkdir(parents=True, exist_ok=True)
    x.to_csv(OUT / "observations.csv", index=False, float_format="%.6g")
    out = {s: summarise(s, x[x.study == s].drop(columns="study")) for s in STUDIES}
    (OUT / "summary.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    np.seterr(all="raise", under="ignore")
    main()
