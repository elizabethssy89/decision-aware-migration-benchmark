"""Post hoc exploratory analysis (added 2026-12-16, after the v3 results; not registered,
no test in the Holm family).

A block-balanced random baseline for the v3 G1v3 faults, suggested in review. It completes
a 2 x 2 design at B = 50:

                      no block coverage      block coverage
  no boundary score   S2b (uniform random)   BR  (block-balanced random, this script)
  boundary score      blind_global (ABL D)   S3c

BR draws B distinct market x ISO-week blocks uniformly at random from the non-empty
blocks of a dataset (the blocks of pdv3.s3c), and one quote uniformly at random from each.
Its detection probability is computed exactly: with q_b = 1 - k_b / n_b for block b,

  P(miss) = e_B(q_1, ..., q_M) / C(M, B),

where e_B is the elementary symmetric polynomial of degree B. Blocks with k_b = 0 have
q_b = 1, which reduces the sum to the affected blocks.

The script reads the cached mutant outputs under build/v3 and does not rerun any fault.
It imports frozen modules but changes none. Outputs: results/v3/exploratory/.
"""
from __future__ import annotations

import json
import math
import sys

import numpy as np
import pandas as pd

from pdv import experiment_v2 as ex2, faults, faults_v2
from pdv.io import ROOT
from pdv3 import experiment as ex3, s3c

BUDGETS = [10, 25, 50, 100]
OUT = ROOT / "results" / "v3" / "exploratory"


def p_detect_block_random(k_b: np.ndarray, n_b: np.ndarray, n_blocks: int, budget: int) -> float:
    """Exact detection probability of BR. k_b, n_b: affected and total quotes of the
    affected blocks only; n_blocks: number of non-empty blocks."""
    if budget >= n_blocks:
        budget = n_blocks          # one quote per block; not reached at these budgets
    q = 1.0 - k_b / n_b
    e = np.zeros(budget + 1)
    e[0] = 1.0
    for qb in q:                   # e_j over the affected blocks
        e[1:] = e[1:] + qb * e[:-1]
    z = n_blocks - len(q)          # blocks with q = 1
    total = sum(e[j] * math.comb(z, budget - j) for j in range(0, min(budget, len(q)) + 1)
                if budget - j <= z)
    return float(1.0 - total / math.comb(n_blocks, budget))


def run() -> pd.DataFrame:
    scan = json.loads((ROOT / "prereg" / "lineage_scan.json").read_text(encoding="utf-8"))
    d = ex3.V3_RESULTS / "G1v3"
    obs = pd.read_csv(d / "strategy_observations.csv")
    rows = []
    with ex3.v3_paths():
        for seed in sorted(obs.seed.unique()):
            ctx = ex2.SeedContext(int(seed), scan)
            blk = s3c.blocks(faults_v2.data_dir(int(seed)), int(seed),
                             features=ctx.scored.reset_index())
            blk["block"] = blk.market_id.astype(str) + "|" + blk.iso_year.astype(str) + "|" + \
                blk.iso_week.astype(str)
            sizes = blk.groupby("block").size()
            block_of = blk.set_index("service_id").block
            for fid in obs.loc[obs.seed == seed, "fault_id"]:
                out = faults_v2.load_quotes("G1v3", fid, int(seed))
                aff = set(faults.effects(ctx.ref, out).query("affected").service_id) \
                    - ctx.base_affected
                aff = [a for a in aff if a in block_of.index]
                kb = pd.Series(block_of.loc[aff]).value_counts() if aff else pd.Series(dtype=int)
                row = {"fault_id": fid, "seed": int(seed), "k_in_blocks": len(aff),
                       "blocks_affected": int(len(kb)), "n_blocks": int(len(sizes))}
                for b in BUDGETS:
                    row[f"BR_{b}"] = p_detect_block_random(
                        kb.to_numpy(float), sizes.loc[kb.index].to_numpy(float),
                        len(sizes), b) if len(kb) else 0.0
                rows.append(row)
            print("seed", seed, "done", flush=True)
    res = pd.DataFrame(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    res.to_csv(OUT / "block_random_observations.csv", index=False)
    return res


def summarise() -> dict:
    d = ex3.V3_RESULTS / "G1v3"
    obs = pd.read_csv(d / "strategy_observations.csv")
    br = pd.read_csv(OUT / "block_random_observations.csv")
    cls = pd.read_csv(d / "per_fault.csv").set_index("fault_id").incidence_class
    o = obs.merge(br, on=["fault_id", "seed"], validate="one_to_one")
    w = ex3.stratum_weights(o, cls)
    w = w / w.sum()
    s = o.S1.astype(float).to_numpy()
    strategies = {"S2b": o.S2b_exact_50.to_numpy(), "BR": o.BR_50.to_numpy(),
                  "blind_global": o.ABL_blind_global_50.astype(float).to_numpy(),
                  "S3c": o.S3c_50.astype(float).to_numpy(),
                  "S3": o.S3_50.astype(float).to_numpy()}
    out = {"B": 50, "pi_S1": float((w * s).sum()), "alone": {}, "with_S1": {},
           "vs_S2b_with_S1": {}, "vs_BR_with_S1": {}}
    for name, t in strategies.items():
        out["alone"][name] = float((w * t).sum())
        out["with_S1"][name] = float((w * (s + (1 - s) * t)).sum())
    for name, t in strategies.items():
        for base in ("S2b", "BR"):
            diff = (1 - s) * (t - strategies[base])
            per = pd.DataFrame({"fault_id": o.fault_id, "d": diff}).groupby("fault_id").d.mean()
            m = ex2.strat_moments(per[cls.reindex(per.index) == "low"].to_numpy(),
                                  per[cls.reindex(per.index) == "high"].to_numpy())
            out[f"vs_{base}_with_S1"][name] = {"est": m["est"], "ci95": ex2._ci(m, 0.95)}
    for b in BUDGETS:
        out.setdefault("budget_curve_with_S1", {})[b] = {
            "S2b": float((w * (s + (1 - s) * o[f"S2b_exact_{b}"])).sum()),
            "BR": float((w * (s + (1 - s) * o[f"BR_{b}"])).sum()),
            "S3c": float((w * (s + (1 - s) * o[f"S3c_{b}"].astype(float))).sum())}
    (OUT / "block_random_summary.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out


if __name__ == "__main__":
    if sys.argv[1:] == ["run"]:
        run()
    print(json.dumps(summarise(), indent=2))
