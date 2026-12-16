"""Exploratory (post hoc, not registered): P1 without seed 540.

Seed 540 was the v1 dataset and had been seen before v2 was registered. This script
repeats the registered P1 test (stratified mean Delta at B = 50, with the registered
estimator, intervals and TOST) on the observations from seeds 5401-5404 only. Fault
validity and incidence strata are kept as registered (all five seeds).

python scripts/p1_without_seed540.py  ->  results/v2/exploratory/p1_without_seed540.json
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from pdv import experiment_v2 as ex2

ROOT = Path(__file__).resolve().parents[1]
G1 = ROOT / "results/v2/G1"


def main() -> dict:
    obs = pd.read_csv(G1 / "strategy_observations.csv")
    cls = pd.read_csv(G1 / "faults.csv")
    out = {"label": "exploratory, post hoc"}
    for name, part in {"all_seeds": obs, "without_540": obs[obs.seed != 540]}.items():
        pf = ex2.per_fault(part, cls)
        r = ex2.delta_test(pf[f"delta_{ex2.PRIMARY_B}"], pf.incidence_class)
        out[name] = {k: r[k] for k in ("n", "n_low", "n_high", "mean_delta", "ci95", "ci90",
                                       "p_one_sided", "tost", "reading")}
        out[name]["seeds"] = sorted(int(s) for s in part.seed.unique())
    dest = ROOT / "results/v2/exploratory/p1_without_seed540.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    return out


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
