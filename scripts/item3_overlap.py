"""Exploratory (post hoc, not registered): why risk-ranked sampling adds nothing to
reconciliation in v2. Item 3 of paper/TODO_DSS.md.

Part A, decomposition. For one fault x seed, with s = 1 if S1 detects, t = S3 detection
and r = S2b detection probability, the combined gain is

    Delta = (S1 or S3) - P(S1 or S2b) = (1 - s)(t - r),

so for any weights   E[Delta] = (1 - pi) G - Cov(s, t - r),

where pi = E[s] and G = E[t - r] is the stand-alone gain of targeting. Part A checks
the identity on the v2 data and estimates both terms, with the registered weights
(1/2 per stratum, equal weight per fault, equal weight per valid seed).

Part B, mechanism. For each fault x seed, how strongly the quotes the fault changes are
enriched for high risk scores: the mean percentile rank of the affected quotes' risk
scores (0.5 = no enrichment). Compared between faults S1 detects and faults S1 misses.

python scripts/item3_overlap.py   ->  results/v2/exploratory/overlap_*.{csv,json}
"""
import json

import numpy as np
import pandas as pd

from pdv import faults, faults_v2, risk
from pdv.io import ROOT

G1 = ROOT / "results" / "v2" / "G1"
OUT = ROOT / "results" / "v2" / "exploratory"
B = 50
BOOT, BOOT_SEED = 2000, 5490


def weights(obs: pd.DataFrame, cls: pd.Series) -> pd.Series:
    n_seeds = obs.groupby("fault_id").seed.transform("size")
    stratum = obs.fault_id.map(cls)
    n_faults = stratum.map(obs.assign(c=stratum).groupby("c").fault_id.nunique())
    return 0.5 / n_faults / n_seeds


def decompose(obs: pd.DataFrame, w: pd.Series) -> dict:
    w = w / w.sum()
    s = obs.S1.astype(float)
    d = obs[f"S3_{B}"].astype(float) - obs[f"S2b_exact_{B}"]
    delta = obs[f"S1orS3_{B}"] - obs[f"S1orS2b_{B}"]
    pi, g = float((w * s).sum()), float((w * d).sum())
    cov = float((w * (s - pi) * (d - g)).sum())
    return {"E_delta": float((w * delta).sum()), "pi_S1": pi, "G_standalone": g,
            "scaled_gain": (1 - pi) * g, "cov_s_gain": cov,
            "identity_residual": float((w * delta).sum() - ((1 - pi) * g - cov)),
            "gain_when_S1_detects": float((w * s * d).sum() / (w * s).sum()),
            "gain_when_S1_misses": float((w * (1 - s) * d).sum() / (w * (1 - s)).sum())}


def bootstrap(obs: pd.DataFrame, cls: pd.Series) -> dict:
    rng = np.random.default_rng(BOOT_SEED)
    groups = {c: [g for _, g in obs[obs.fault_id.map(cls) == c].groupby("fault_id")]
              for c in ["low", "high"]}
    draws = []
    for _ in range(BOOT):
        parts = []
        for c, gs in groups.items():
            for j, i in enumerate(rng.integers(0, len(gs), len(gs))):
                parts.append(gs[i].assign(fault_id=f"{c}{j}"))
        b = pd.concat(parts, ignore_index=True)
        bcls = pd.Series(np.where(b.fault_id.str.startswith("low"), "low", "high"),
                         index=b.fault_id).groupby(level=0).first()
        r = decompose(b, weights(b, bcls))
        draws.append([r["scaled_gain"], r["cov_s_gain"], r["gain_when_S1_detects"],
                      r["gain_when_S1_misses"]])
    q = np.percentile(np.array(draws), [2.5, 97.5], axis=0)
    names = ["scaled_gain", "cov_s_gain", "gain_when_S1_detects", "gain_when_S1_misses"]
    return {n: [float(q[0, k]), float(q[1, k])] for k, n in enumerate(names)}


def enrichment(obs: pd.DataFrame) -> pd.DataFrame:
    scan = json.loads((ROOT / "prereg" / "lineage_scan.json").read_text(encoding="utf-8"))
    rows = []
    for seed, grp in obs.groupby("seed"):
        ref, _ = faults_v2.baseline(int(seed))
        scored = risk.build_scores(faults_v2.data_dir(int(seed)), scan=scan)
        pct = scored.set_index("service_id").risk.rank(pct=True)
        flagged = scored.set_index("service_id")[risk.FEATURES].gt(0).any(axis=1)
        top = set(risk.select(scored, B))
        for f in grp.fault_id:
            out = faults_v2.load_quotes("G1", f, int(seed))
            aff = faults.effects(ref, out).query("affected").service_id
            aff = aff[aff.isin(pct.index)]
            rows.append({"fault_id": f, "seed": int(seed), "n_affected": len(aff),
                         "risk_pct_mean": float(pct[aff].mean()) if len(aff) else np.nan,
                         "flagged_share": float(flagged[aff].mean()) if len(aff) else np.nan,
                         "flagged_share_population": float(flagged.mean()),
                         "in_s3_top": len(top & set(aff))})
        print("seed", seed, "done", flush=True)
    return pd.DataFrame(rows)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    obs = pd.read_csv(G1 / "strategy_observations.csv")
    pf = pd.read_csv(G1 / "per_fault.csv")
    cls = pf.set_index("fault_id").incidence_class
    obs = obs[obs.fault_id.isin(cls.index)].reset_index(drop=True)

    res = {"all": decompose(obs, weights(obs, cls))}
    for c in ["low", "high"]:
        sub = obs[obs.fault_id.map(cls) == c]
        w = 1 / sub.groupby("fault_id").seed.transform("size")
        res[c] = decompose(sub, w)
    res["bootstrap95_all"] = bootstrap(obs, cls)

    enr = enrichment(obs)
    enr = enr.merge(obs[["fault_id", "seed", "S1", f"S3_{B}", f"S2b_exact_{B}"]],
                    on=["fault_id", "seed"])
    enr["stratum"] = enr.fault_id.map(cls)
    enr.to_csv(OUT / "overlap_enrichment.csv", index=False)
    summ = (enr.groupby(["stratum", "S1"])
            .agg(n=("fault_id", "size"), risk_pct_mean=("risk_pct_mean", "mean"),
                 flagged_share=("flagged_share", "mean"),
                 s3_detect=(f"S3_{B}", "mean"), s2b_detect=(f"S2b_exact_{B}", "mean"))
            .reset_index())
    summ.to_csv(OUT / "overlap_enrichment_summary.csv", index=False)
    res["enrichment_by_S1"] = summ.to_dict(orient="records")
    res["flagged_share_population_mean"] = float(enr.flagged_share_population.mean())
    (OUT / "overlap_decomposition.json").write_text(json.dumps(res, indent=2, default=float),
                                                     encoding="utf-8")
    print(json.dumps(res, indent=2, default=float))


if __name__ == "__main__":
    main()
