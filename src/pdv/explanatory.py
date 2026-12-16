"""Post hoc explanatory analysis of the v1 results (NOT pre-registered).

Written after the v1 results were seen. It explains them and feeds the v2 protocol;
none of it is a confirmatory test.

1. Detectability model: random sampling of B of N quotes finds a fault that affects
   k quotes with probability 1 - C(N-k, B) / C(N, B).
2. Budget rule: smallest B that finds a fault of a given incidence with given confidence.
3. Observability matrix: faults classed by incidence and by what S1 can see.
4. Effect sizes: paired differences with bootstrap 95% CIs.
5. Power: how many faults a McNemar test of S3 vs S2b needs, and how many the v2
   primary test (S1 + S3 vs S1 + S2b, one-sided Wilcoxon) needs.

python -m pdv.explanatory
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from scipy import stats

from pdv import risk
from pdv.io import ROOT

RESULTS_DIR = ROOT / "results"
N_QUOTES = 5964
LOW_INCIDENCE_SHARE = 0.02          # "low incidence": affects < 2% of quotes
BOOTSTRAP_SEED = 540
BOOTSTRAP_REPS = 10_000
POWER_SEED = 541
POWER_REPS = 4_000
ALPHA = 0.05


# --- 1. detectability model -------------------------------------------------------
def p_detect_random(k, budget: int, n: int = N_QUOTES):
    """P(a sample of `budget` quotes without replacement contains >= 1 of k affected)."""
    return 1.0 - stats.hypergeom.pmf(0, n, np.asarray(k), budget)


def detectability(det: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for _, r in det.iterrows():
        for b in risk.BUDGETS:
            rows.append({"fault_id": r.fault_id, "set": r.set, "budget": b,
                         "affected_quotes": int(r.affected_quotes),
                         "incidence": r.affected_quotes / N_QUOTES,
                         "S2b_simulated": r[f"S2b_p_{b}"],
                         "S2b_analytic": float(p_detect_random(r.affected_quotes, b)),
                         "S3": bool(r[f"S3_{b}"])})
    return pd.DataFrame(rows)


# --- 2. budget rule ---------------------------------------------------------------
def budget_needed(k: int, confidence: float = 0.95, n: int = N_QUOTES) -> int:
    """Smallest B with P(detect) >= confidence (exact, hypergeometric)."""
    lo, hi = 1, n
    while lo < hi:
        mid = (lo + hi) // 2
        if p_detect_random(k, mid, n) >= confidence:
            hi = mid
        else:
            lo = mid + 1
    return lo


def budget_rule(n: int = N_QUOTES) -> pd.DataFrame:
    rows = []
    for share in [0.0005, 0.001, 0.0025, 0.005, 0.01, 0.02, 0.05, 0.10]:
        k = max(1, round(share * n))
        approx = int(np.ceil(np.log(ALPHA) / np.log(1 - share)))
        rows.append({"incidence": share, "affected_of_5964": k,
                     "B_for_95pct_exact": budget_needed(k, 0.95, n),
                     "B_for_95pct_approx_infinite_N": approx,
                     "B_for_80pct_exact": budget_needed(k, 0.80, n)})
    return pd.DataFrame(rows)


# --- 3. observability matrix --------------------------------------------------------
def visibility(r) -> str:
    if r.S1:
        return "visible_to_S1"
    if r.abs_price_dev == 0:
        return "decision_only"
    return "below_tolerance"


def observability(det: pd.DataFrame, budget: int = 100) -> pd.DataFrame:
    d = det.copy()
    d["incidence_class"] = np.where(d.affected_quotes < LOW_INCIDENCE_SHARE * N_QUOTES,
                                    "low", "high")
    d["visibility"] = d.apply(visibility, axis=1)
    out = (d.groupby(["set", "incidence_class", "visibility"])
             .agg(n_faults=("fault_id", "size"),
                  fault_ids=("fault_id", lambda s: ";".join(s)),
                  S1=("S1", "mean"),
                  S2b_50=("S2b_p_50", "mean"), S3_50=("S3_50", "mean"),
                  S2b_100=(f"S2b_p_{budget}", "mean"), S3_100=(f"S3_{budget}", "mean"))
             .reset_index())
    return out


def ceiling_share(det: pd.DataFrame, budget: int = 100, threshold: float = 0.95) -> dict:
    """Faults that random sampling finds with p >= threshold cannot be discordant."""
    out = {}
    for s in ["hand", "blind"]:
        d = det[(det.set == s) & (det.decision_changed_quotes > 0)]
        p = p_detect_random(d.affected_quotes, budget)
        out[s] = {"n": int(len(d)), "p_ge_threshold": int((p >= threshold).sum()),
                  "share": float((p >= threshold).mean())}
    return out


# --- 4. effect sizes ----------------------------------------------------------------
def _boot_ci(x: np.ndarray, rng) -> list[float]:
    idx = rng.integers(0, len(x), size=(BOOTSTRAP_REPS, len(x)))
    means = x[idx].mean(axis=1)
    return [float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))]


def effect_sizes(det: pd.DataFrame) -> pd.DataFrame:
    """Paired per-fault differences, mean with bootstrap 95% CI (resampling faults)."""
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    rows = []
    for s in ["hand", "blind"]:
        d = det[(det.set == s) & (det.decision_changed_quotes > 0)]
        for b in risk.BUDGETS:
            s3, p2, s1 = d[f"S3_{b}"].astype(float).to_numpy(), d[f"S2b_p_{b}"].to_numpy(), d.S1.astype(float).to_numpy()
            comparisons = {
                "S3_minus_S2b": s3 - p2,
                "S1orS3_minus_S1orS2b": np.maximum(s1, s3) - (s1 + (1 - s1) * p2),
                "S3_minus_S1": s3 - s1,
            }
            for name, diff in comparisons.items():
                lo, hi = _boot_ci(diff, rng)
                rows.append({"set": s, "budget": b, "comparison": name, "n_faults": len(d),
                             "mean_diff": float(diff.mean()), "ci95_lo": lo, "ci95_hi": hi})
    return pd.DataFrame(rows)


# --- 5. power for v2 ---------------------------------------------------------------
def discordance_rates(d: pd.DataFrame, budget: int) -> tuple[float, float]:
    """Per-fault P(only S3 detects), P(only S2b detects); S2b as a single random draw."""
    s3, p2 = d[f"S3_{budget}"].astype(float), d[f"S2b_p_{budget}"]
    return float((s3 * (1 - p2)).mean()), float(((1 - s3) * p2).mean())


def mcnemar_power(p10: float, p01: float, n_faults: int, reps: int = POWER_REPS,
                  seed: int = POWER_SEED) -> float:
    rng = np.random.default_rng(seed)
    cells = rng.multinomial(n_faults, [p10, p01, 1 - p10 - p01], size=reps)
    hits = 0
    for a, b, _ in cells:
        if a + b and stats.binomtest(int(a), int(a + b), 0.5).pvalue < ALPHA:
            hits += 1
    return hits / reps


def power_table(det: pd.DataFrame, budget: int = 50) -> pd.DataFrame:
    hand = det[(det.set == "hand") & (det.decision_changed_quotes > 0)]
    low = det[(det.decision_changed_quotes > 0)
              & (det.affected_quotes < LOW_INCIDENCE_SHARE * N_QUOTES)]
    mixes = {"v1_hand_mix": hand, "low_incidence_only": low}
    rows = []
    for name, d in mixes.items():
        p10, p01 = discordance_rates(d, budget)
        for n in [24, 50, 100, 200, 400]:
            rows.append({"fault_mix": name, "mix_n_in_v1": len(d), "budget": budget,
                         "p_only_S3": p10, "p_only_S2b": p01, "n_faults": n,
                         "power": mcnemar_power(p10, p01, n)})
    return pd.DataFrame(rows)


def combined_delta(det: pd.DataFrame, budget: int) -> pd.Series:
    """Per-fault det(S1 or S3) - P(S1 or S2b), with S2b exact (v2 primary outcome).
    k is the number of differing quotes, as in v2 section 6."""
    d = det[det.decision_changed_quotes > 0].set_index("fault_id")
    s1 = d.S1.astype(float)
    p2 = s1 + (1 - s1) * p_detect_random(d.affected_quotes, budget)
    return np.maximum(s1, d[f"S3_{budget}"].astype(float)) - p2


def wilcoxon_power(low: np.ndarray, high: np.ndarray, low_share: float | None,
                   n_faults: int, rng, reps: int = POWER_REPS) -> float:
    """Power of a one-sided Wilcoxon signed-rank test (zeros dropped), resampling faults
    with replacement; `low_share` None keeps the v1 mix."""
    pool = np.concatenate([low, high])
    hits = 0
    for _ in range(reps):
        if low_share is None:
            s = rng.choice(pool, n_faults)
        else:
            k = round(n_faults * low_share)
            s = np.concatenate([rng.choice(low, k), rng.choice(high, n_faults - k)])
        nz = s[np.abs(s) > 1e-12]
        if len(nz) and stats.wilcoxon(nz, alternative="greater").pvalue < ALPHA:
            hits += 1
    return hits / reps


def power_table_primary(det: pd.DataFrame) -> pd.DataFrame:
    """Power for the v2 primary test (S1+S3 vs S1+S2b) by fault count and low-incidence
    share; `effect_scale` < 1 shrinks every positive low-incidence difference."""
    rng = np.random.default_rng(POWER_SEED + 1)
    rows = []
    for b in [50, 100]:
        delta = combined_delta(det, b)
        d = det[det.decision_changed_quotes > 0].set_index("fault_id")
        is_low = (d.decision_changed_quotes < LOW_INCIDENCE_SHARE * N_QUOTES).to_numpy()
        scales = [1.0, 0.5, 0.25] if b == 50 else [1.0]
        for scale in scales:
            low = delta.to_numpy()[is_low].copy()
            low[low > 0] *= scale
            high = delta.to_numpy()[~is_low]
            for share in ([None, 0.25, 0.5] if scale == 1.0 else [0.5]):
                for n in [50, 100, 150, 200]:
                    rows.append({"budget": b, "effect_scale": scale,
                                 "low_share": "v1_mix" if share is None else share,
                                 "n_faults": n, "v1_low_faults": int(is_low.sum()),
                                 "power": wilcoxon_power(low, high, share, n, rng)})
    return pd.DataFrame(rows)


def run() -> dict:
    det = pd.read_csv(RESULTS_DIR / "strategy_detection.csv")
    dt = detectability(det)
    dt.to_csv(RESULTS_DIR / "detectability.csv", index=False)
    br = budget_rule()
    br.to_csv(RESULTS_DIR / "budget_rule.csv", index=False)
    obs = observability(det)
    obs.to_csv(RESULTS_DIR / "observability_matrix.csv", index=False)
    es = effect_sizes(det)
    es.to_csv(RESULTS_DIR / "effect_sizes.csv", index=False)
    pw = power_table(det)
    pw.to_csv(RESULTS_DIR / "power_v2.csv", index=False)
    pp = power_table_primary(det)
    pp.to_csv(RESULTS_DIR / "power_v2_primary.csv", index=False)
    summary = {
        "note": "post hoc, not pre-registered",
        "model_fit_S2b": {"max_abs_error": float((dt.S2b_simulated - dt.S2b_analytic).abs().max()),
                          "mean_abs_error": float((dt.S2b_simulated - dt.S2b_analytic).abs().mean())},
        "ceiling_at_B100": ceiling_share(det),
    }
    (RESULTS_DIR / "explanatory_summary.json").write_text(json.dumps(summary, indent=2),
                                                         encoding="utf-8")
    return {"summary": summary, "budget_rule": br, "observability": obs,
            "effect_sizes": es, "power": pw}


if __name__ == "__main__":
    out = run()
    pd.set_option("display.width", 200)
    print(json.dumps(out["summary"], indent=2))
    for k in ["budget_rule", "observability", "power"]:
        print(f"\n--- {k}\n", out[k].round(3).to_string(index=False))
    es = out["effect_sizes"]
    print("\n--- effect_sizes (B=50, 100)\n",
          es[es.budget.isin([50, 100])].round(3).to_string(index=False))
