"""Exploratory (post hoc, not registered): joint bootstrap of the v2 ranking reversal.

Table 5 reports G = E[t - r] > 0 (S3 beats S2b on its own) and E[Delta] < 0 (S3 does
worse than S2b once S1 is in place). This script resamples faults within strata, with the
same scheme and seed as scripts/item3_overlap.py, and reports

  * 95% percentile intervals for G and E[Delta];
  * P*(G > 0 and E[Delta] < 0): the share of resamples showing both signs. This is a
    bootstrap frequency, not a posterior probability that the reversal is real;
  * the intersection-union check: the reversal is supported at level 0.05 when the
    one-sided 95% bound of G is above 0 and the one-sided 95% bound of E[Delta] is
    below 0 (each 5th / 95th percentile).

Added 2026-12-11 after an outside review of paper section 7.5.

python scripts/item3_reversal_bootstrap.py -> results/v2/exploratory/overlap_reversal.json
"""
import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd

spec = importlib.util.spec_from_file_location(
    "item3_overlap", Path(__file__).with_name("item3_overlap.py"))
ov = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ov)


def main():
    obs = pd.read_csv(ov.G1 / "strategy_observations.csv")
    cls = pd.read_csv(ov.G1 / "per_fault.csv").set_index("fault_id").incidence_class
    obs = obs[obs.fault_id.isin(cls.index)].reset_index(drop=True)
    point = ov.decompose(obs, ov.weights(obs, cls))

    rng = np.random.default_rng(ov.BOOT_SEED)
    groups = {c: [g for _, g in obs[obs.fault_id.map(cls) == c].groupby("fault_id")]
              for c in ["low", "high"]}
    draws = []
    for _ in range(ov.BOOT):
        parts = []
        for c, gs in groups.items():
            for j, i in enumerate(rng.integers(0, len(gs), len(gs))):
                parts.append(gs[i].assign(fault_id=f"{c}{j}"))
        b = pd.concat(parts, ignore_index=True)
        bcls = pd.Series(np.where(b.fault_id.str.startswith("low"), "low", "high"),
                         index=b.fault_id).groupby(level=0).first()
        r = ov.decompose(b, ov.weights(b, bcls))
        draws.append([r["G_standalone"], r["E_delta"]])
    d = np.array(draws)
    g, e = d[:, 0], d[:, 1]
    res = {
        "B": ov.B, "resamples": ov.BOOT, "seed": ov.BOOT_SEED,
        "G_point": point["G_standalone"], "E_delta_point": point["E_delta"],
        "G_ci95": [float(np.percentile(g, 2.5)), float(np.percentile(g, 97.5))],
        "E_delta_ci95": [float(np.percentile(e, 2.5)), float(np.percentile(e, 97.5))],
        "P_star_G_pos": float((g > 0).mean()),
        "P_star_E_delta_neg": float((e < 0).mean()),
        "P_star_reversal": float(((g > 0) & (e < 0)).mean()),
        "G_lower_one_sided_95": float(np.percentile(g, 5)),
        "E_delta_upper_one_sided_95": float(np.percentile(e, 95)),
    }
    res["reversal_supported_iut_05"] = bool(res["G_lower_one_sided_95"] > 0
                                            and res["E_delta_upper_one_sided_95"] < 0)
    (ov.OUT / "overlap_reversal.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
