"""v2 experiment: strategies on every kept fault x seed, and the analysis of section 8.

Implements docs/preregistration_v2.md sections 6-8. Fault ground truth comes from
pdv.faults_v2; this module runs S1, S2b (exact and simulated) and S3 against it.

python -m pdv.experiment_v2 SET [SET ...]   # e.g. G1 G2, or pilot, or dryrun_v1
python -m pdv.experiment_v2 size-from-pilot  # section 9.2: n and the cap
The first set is the primary one (P1, S1h, S2h, S4h, S5h, C1); a set named G2 feeds S3h;
G4 is descriptive and is written to results/v2/G4/detection.csv.
"""
from __future__ import annotations

import json
import math
import sys

import numpy as np
import pandas as pd
from scipy import stats

from pdv import experiment, faults, faults_v2, new_engine, risk, strategies
from pdv.explanatory import p_detect_random
from pdv.io import ROOT, load_raw

PRIMARY_B = 50
SECONDARY_B = 100
BUDGETS = risk.BUDGETS
SESOI = 0.02
ALPHA = 0.05
S2_SIM_SEED = 5460
S2_SIM_REPLICATES = 200
BOOTSTRAP_SEED = 5470
BOOTSTRAP_REPS = 10_000
C1_MAX_MAE = 0.01


# --- per seed: references, baseline alarms, S3 selections (section 6) -----------
class SeedContext:
    def __init__(self, seed: int, scan: dict):
        raw_dir = faults_v2.data_dir(seed)
        self.seed = seed
        self.ref, work = faults_v2.baseline(seed)
        self.markets = strategies.market_of_service(load_raw(raw_dir))
        self.universe = np.array(sorted(self.ref.service_id))
        self.n = len(self.universe)
        base_q = new_engine.read_quotes(work)
        base_failing = len(new_engine.failing_tests(work))
        self.base_s1 = self._failed(base_q, base_failing, exact=False)
        self.base_s1_exact = self._failed(base_q, base_failing, exact=True)
        self.base_affected = set(faults.effects(self.ref, base_q).query("affected").service_id)
        self.scored = risk.build_scores(raw_dir, scan=scan).set_index("service_id")
        self.s3 = {b: risk.select(self.scored.reset_index(), b) for b in BUDGETS}
        rng = np.random.default_rng([S2_SIM_SEED, seed])
        self.samples = {b: np.array([rng.choice(self.n, size=b, replace=False)
                                     for _ in range(S2_SIM_REPLICATES)]) for b in BUDGETS}

    def _failed(self, out: pd.DataFrame, failing: int, exact: bool) -> set[str]:
        c = strategies.s1_checks(self.ref, out, failing, self.markets, exact=exact)
        return set(c.loc[~c.passed, "check"])

    def false_alarms(self) -> dict:
        return {"seed": self.seed, "S1": len(self.base_s1), "S1_exact": len(self.base_s1_exact),
                "S2_S3_differing_quotes": len(self.base_affected)}


# --- localization walks (section 7) -----------------------------------------------
def guided_order(ctx: SeedContext, flagged: list[str], unguided: list[str]) -> list[str]:
    """Start from the lineage paths of the active features of the highest-scoring flagged
    quote (in unguided order), then the remaining models in unguided order."""
    top = ctx.scored.loc[flagged, "score"].sort_values(ascending=False, kind="mergesort")
    row = ctx.scored.loc[top.index[0]]
    start = {m for f in risk.FEATURES if row[f] > 0 for m in risk.LINEAGE_PATH[f]}
    return [m for m in unguided if m in start] + [m for m in unguided if m not in start]


# --- one fault on one seed ------------------------------------------------------
def observe(set_name: str, fault: dict, ctx: SeedContext, gt_row, unguided: list[str]) -> dict:
    out = faults_v2.load_quotes(set_name, fault["id"], ctx.seed)
    failing = len(faults_v2.failing_tests(set_name, fault["id"], ctx.seed))
    eff = faults.effects(ctx.ref, out)
    aff = set(eff.query("affected").service_id) - ctx.base_affected
    s1 = bool(ctx._failed(out, failing, exact=False) - ctx.base_s1)
    s1x = bool(ctx._failed(out, failing, exact=True) - ctx.base_s1_exact)
    aff_mask = np.isin(ctx.universe, list(aff))
    k = int(aff_mask.sum())
    row = {"fault_id": fault["id"], "seed": ctx.seed, "n_quotes": ctx.n, "k_differing": k,
           "decision_changed_quotes": int(gt_row.decision_changed_quotes),
           "abs_price_dev": float(gt_row.abs_price_dev), "S1": s1, "S1_exact": s1x,
           "localization_unguided": experiment.localization_effort(fault, unguided)}
    for b in BUDGETS:
        p2 = float(p_detect_random(k, b, ctx.n))
        s3 = strategies.detects(aff, ctx.s3[b])
        row[f"S2b_exact_{b}"] = p2
        row[f"S2b_sim_{b}"] = float(aff_mask[ctx.samples[b]].any(axis=1).mean())
        row[f"S3_{b}"] = s3
        row[f"S1orS2b_{b}"] = 1.0 if s1 else p2
        row[f"S1orS3_{b}"] = float(s1 or s3)
    flagged = [s for s in ctx.s3[PRIMARY_B] if s in aff]
    row["localization_guided"] = (
        experiment.localization_effort(fault, guided_order(ctx, flagged, unguided))
        if flagged else np.nan)
    return row


def run_strategies(set_name: str, contexts: dict[int, SeedContext],
                   unguided: list[str]) -> pd.DataFrame:
    cls = pd.read_csv(faults_v2.V2_RESULTS / set_name / "faults.csv")
    kept = cls[cls.use == "kept"]
    gt = pd.read_csv(faults_v2.V2_RESULTS / set_name / "ground_truth.csv")
    gt = gt[(gt.status == "ok") & (gt.decision_changed_quotes > 0)].set_index(["fault_id", "seed"])
    defs = faults_v2.faults_of_set(set_name)
    rows = []
    for fid in kept.fault_id:
        for seed, ctx in contexts.items():
            if (fid, seed) in gt.index:            # valid seeds only (section 5.4)
                rows.append(observe(set_name, defs[fid], ctx, gt.loc[(fid, seed)], unguided))
    obs = pd.DataFrame(rows)
    obs.to_csv(faults_v2.V2_RESULTS / set_name / "strategy_observations.csv", index=False)
    return obs


# --- G4: detection with and without the key crosswalk (section 5.5) --------------------
def run_g4(contexts: dict[int, SeedContext]) -> pd.DataFrame:
    """Every G4 fault x seed that ran, whether or not it changed a decision. S1 uses
    counts and sums, so it is the same under both comparison keys."""
    gt = pd.read_csv(faults_v2.V2_RESULTS / "G4" / "ground_truth.csv")
    defs = faults_v2.faults_of_set("G4")
    rows = []
    for g in gt[gt.status == "ok"].itertuples():
        ctx, fault = contexts[g.seed], defs[g.fault_id]
        raw = faults_v2.load_quotes("G4", g.fault_id, g.seed)
        failing = len(faults_v2.failing_tests("G4", g.fault_id, g.seed))
        s1 = bool(ctx._failed(raw, failing, exact=False) - ctx.base_s1)
        for key, out in [("system_key", raw), ("crosswalk", faults_v2.crosswalk(raw))]:
            aff = set(faults.effects(ctx.ref, out).query("affected").service_id) - ctx.base_affected
            k = int(np.isin(ctx.universe, list(aff)).sum())
            row = {"fault_id": g.fault_id, "pattern": fault["key_pattern"]["pattern"],
                   "seed": g.seed, "comparison_key": key,
                   "decision_changed_quotes": int(g.decision_changed_quotes),
                   "rows_out": int(g.rows_out), "k_differing": k, "S1": s1}
            for b in [PRIMARY_B, SECONDARY_B]:
                row[f"S2b_exact_{b}"] = float(p_detect_random(k, b, ctx.n))
                row[f"S3_{b}"] = strategies.detects(aff, ctx.s3[b])
            rows.append(row)
    out = pd.DataFrame(rows)
    out.to_csv(faults_v2.V2_RESULTS / "G4" / "detection.csv", index=False)
    return out


# --- per-fault outcomes (section 7) --------------------------------------------------
def per_fault(obs: pd.DataFrame, cls: pd.DataFrame) -> pd.DataFrame:
    g = obs.copy()
    for b in BUDGETS:
        g[f"delta_{b}"] = g[f"S1orS3_{b}"] - g[f"S1orS2b_{b}"]
        g[f"flips_S1orS3_{b}"] = g.decision_changed_quotes * (1 - g[f"S1orS3_{b}"])
        g[f"flips_S1orS2b_{b}"] = g.decision_changed_quotes * (1 - g[f"S1orS2b_{b}"])
        g[f"S3_{b}"] = g[f"S3_{b}"].astype(float)
    g["S1"] = g.S1.astype(float)
    g["S1_exact"] = g.S1_exact.astype(float)
    num = [c for c in g.columns if c not in ("fault_id", "seed")]
    f = g.groupby("fault_id", sort=False)[num].mean().reset_index()
    return f.merge(cls[["fault_id", "incidence", "incidence_class", "decision_only",
                        "operator", "scope_type"]], on="fault_id", how="left")


# --- tests (section 8) -------------------------------------------------------------
# Every mean-based inference uses the fixed-weight stratified estimator
#   mu_hat = 1/2 mean(low) + 1/2 mean(high),
#   SE^2   = s_L^2 / (4 n_L) + s_H^2 / (4 n_H),
# with Welch-Satterthwaite degrees of freedom, whether or not the quotas were met.
WEIGHT = 0.5


def wilcoxon_greater(x: np.ndarray) -> dict:
    nz = x[np.abs(x) > 1e-12]
    out = {"n": int(len(x)), "positive": int((x > 1e-12).sum()),
           "negative": int((x < -1e-12).sum()), "zero": int(len(x) - len(nz))}
    if len(nz) == 0:
        return {**out, "p_one_sided": 1.0}
    res = stats.wilcoxon(nz, alternative="greater")
    return {**out, "statistic": float(res.statistic), "p_one_sided": float(res.pvalue)}


def strat_moments(low: np.ndarray, high: np.ndarray) -> dict | None:
    """Estimate, standard error and Welch-Satterthwaite df; None if not estimable
    (a stratum with fewer than two faults)."""
    nl, nh = len(low), len(high)
    if nl < 2 or nh < 2:
        return None
    a, b = low.var(ddof=1) / (4 * nl), high.var(ddof=1) / (4 * nh)
    den = (a * a / (nl - 1) if a else 0.0) + (b * b / (nh - 1) if b else 0.0)
    return {"est": float(WEIGHT * low.mean() + WEIGHT * high.mean()),
            "se": float(np.sqrt(a + b)), "df": float((a + b) ** 2 / den) if den else np.inf}


def _p_greater(m: dict, mu0: float) -> float:
    if m["se"] == 0:
        return 0.0 if m["est"] > mu0 else 1.0
    return float(stats.t.sf((m["est"] - mu0) / m["se"], m["df"]))


def _p_less(m: dict, mu0: float) -> float:
    if m["se"] == 0:
        return 0.0 if m["est"] < mu0 else 1.0
    return float(stats.t.cdf((m["est"] - mu0) / m["se"], m["df"]))


def _ci(m: dict, level: float) -> list[float]:
    q = stats.t.ppf(0.5 + level / 2, m["df"]) if m["se"] else 0.0
    return [float(m["est"] - q * m["se"]), float(m["est"] + q * m["se"])]


def bootstrap_ci(low: np.ndarray, high: np.ndarray) -> list[float]:
    """Stratified percentile bootstrap: faults resampled with replacement within each
    stratum, stratum sizes kept, fixed weights."""
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    ml = low[rng.integers(0, len(low), (BOOTSTRAP_REPS, len(low)))].mean(axis=1)
    mh = high[rng.integers(0, len(high), (BOOTSTRAP_REPS, len(high)))].mean(axis=1)
    est = WEIGHT * ml + WEIGHT * mh
    return [float(np.quantile(est, 0.025)), float(np.quantile(est, 0.975))]


def reading(r: dict) -> str:
    """Section 10 (amended): superiority, practical importance and equivalence."""
    if r["above_sesoi"]:
        return "mean gain exceeds the SESOI"
    if r["significant"]:
        return ("mean gain above zero, within the equivalence range" if r["tost"]["equivalent"]
                else "mean gain above zero; practical importance not established")
    if r["tost"]["equivalent"]:
        return "mean difference within the equivalence range"
    return ("insufficient evidence for superiority or equivalence"
            + ("; clearly negative" if r["clearly_negative"] else ""))


def delta_test(values: pd.Series, strata: pd.Series) -> dict:
    """P1 and the outcomes analysed like it (S2h, S4h); also the G2 estimate (S3h)."""
    x = values.to_numpy(dtype=float)
    s = strata.to_numpy()
    low, high = x[s == "low"], x[s == "high"]
    w = wilcoxon_greater(x)
    res = {"n": int(len(x)), "n_low": int(len(low)), "n_high": int(len(high)),
           "mean_low": float(low.mean()) if len(low) else np.nan,
           "mean_high": float(high.mean()) if len(high) else np.nan,
           "positive": w["positive"], "negative": w["negative"], "zero": w["zero"]}
    m = strat_moments(low, high)
    if m is None:
        return {**res, "estimable": False, "significant": False,
                "reading": "not estimable: a stratum has fewer than 2 faults"}
    p_lo, p_hi = _p_greater(m, -SESOI), _p_less(m, SESOI)
    ci95, ci90 = _ci(m, 0.95), _ci(m, 0.90)
    res.update(estimable=True, mean_delta=m["est"], se=m["se"], df=m["df"],
               ci95=ci95, ci90=ci90, lower_one_sided_95=ci90[0],
               p_one_sided=_p_greater(m, 0.0), p_above_sesoi=_p_greater(m, SESOI),
               tost={"p_lower": p_lo, "p_upper": p_hi,
                     "equivalent": bool(max(p_lo, p_hi) < ALPHA)},
               bootstrap95=bootstrap_ci(low, high), clearly_negative=bool(ci95[1] < 0))
    res["significant"] = res["p_one_sided"] < ALPHA
    res["above_sesoi"] = res["p_above_sesoi"] < ALPHA
    res["reading"] = reading(res)
    return res


def holm(pvalues: dict[str, float]) -> dict[str, float]:
    items = sorted((p, k) for k, p in pvalues.items() if p == p)
    m, out, running = len(items), {}, 0.0
    for i, (p, k) in enumerate(items):
        running = max(running, min(1.0, (m - i) * p))
        out[k] = running
    return out


def welch_greater(a: np.ndarray, b: np.ndarray) -> dict:
    """S1h (amended): one-sided Welch t test that mean(a) > mean(b)."""
    out = {"n_target": int(len(a)), "n_other": int(len(b)),
           "mean_target": float(a.mean()) if len(a) else np.nan,
           "mean_other": float(b.mean()) if len(b) else np.nan}
    if len(a) < 2 or len(b) < 2 or (a.var() == 0 and b.var() == 0):
        return {**out, "p_one_sided": np.nan}
    return {**out, "p_one_sided": float(stats.ttest_ind(a, b, equal_var=False,
                                                         alternative="greater").pvalue)}


def natural_mix_estimate(pf: pd.DataFrame, cls: pd.DataFrame) -> dict:
    """Descriptive (section 8): the mean reweighted to the low-incidence share among all
    valid draws, over-quota ones included."""
    valid = cls[cls.valid.astype(bool)]
    share = float((valid.incidence_class == "low").mean()) if len(valid) else np.nan
    d = pf.groupby("incidence_class")[f"delta_{PRIMARY_B}"].mean()
    return {"low_share_among_valid_draws": share,
            "mean_delta": float(share * d.get("low", np.nan) + (1 - share) * d.get("high", np.nan))}


def analyse(pf: pd.DataFrame, pf_g2: pd.DataFrame | None, obs: pd.DataFrame,
            cls: pd.DataFrame, quota: int | None = None) -> dict:
    col = f"delta_{PRIMARY_B}"
    p1 = delta_test(pf[col], pf.incidence_class)
    target = pf.incidence_class.eq("low") & pf.decision_only.astype(bool)
    s1h = welch_greater(pf.loc[target, col].to_numpy(float), pf.loc[~target, col].to_numpy(float))
    s2h = delta_test(pf[f"delta_{SECONDARY_B}"], pf.incidence_class)
    s3h = (delta_test(pf_g2[col], pf_g2.incidence_class)
           if pf_g2 is not None and len(pf_g2) else {"n": 0, "estimable": False})
    s4h = delta_test(pf[f"flips_S1orS2b_{PRIMARY_B}"] - pf[f"flips_S1orS3_{PRIMARY_B}"],
                     pf.incidence_class)
    loc = pf.dropna(subset=["localization_guided"])
    s5h = wilcoxon_greater((loc.localization_unguided - loc.localization_guided).to_numpy())
    # S6h: the original primary analysis, kept as a declared secondary analysis
    s6h = wilcoxon_greater(pf[col].to_numpy(dtype=float))
    raw_p = {"S1h": s1h.get("p_one_sided", np.nan), "S2h": s2h.get("p_one_sided", np.nan),
             "S4h": s4h.get("p_one_sided", np.nan), "S5h": s5h.get("p_one_sided", np.nan),
             "S6h": s6h.get("p_one_sided", np.nan)}
    sim = obs[[f"S2b_sim_{b}" for b in BUDGETS]].to_numpy()
    ex = obs[[f"S2b_exact_{b}" for b in BUDGETS]].to_numpy()
    mae = float(np.abs(sim - ex).mean()) if len(obs) else np.nan
    shortfall = ({c: max(0, quota - int((pf.incidence_class == c).sum())) for c in ("low", "high")}
                 if quota else None)
    return {
        "P1": p1,
        "quota_per_stratum": quota, "quota_shortfall": shortfall,
        "secondary": {"S1h": s1h, "S2h": s2h, "S4h": s4h, "S5h": s5h, "S6h": s6h},
        "secondary_holm_adjusted": holm(raw_p),
        "S3h_G2_estimate": s3h,
        "natural_mix_estimate": natural_mix_estimate(pf, cls),
        "C1": {"mean_abs_error": mae, "supported": bool(mae < C1_MAX_MAE)},
        "descriptive": describe(pf),
    }


def describe(pf: pd.DataFrame) -> dict:
    n = len(pf)
    missed = int((pf.S1 < 0.5).sum())
    lo, hi = experiment.wilson(missed, n) if n else (np.nan, np.nan)
    curves = [{"budget": b, "S1": float(pf.S1.mean()), "S3": float(pf[f"S3_{b}"].mean()),
               "S2b": float(pf[f"S2b_exact_{b}"].mean()),
               "S1orS3": float(pf[f"S1orS3_{b}"].mean()),
               "S1orS2b": float(pf[f"S1orS2b_{b}"].mean())} for b in BUDGETS]
    obsm = (pf.assign(visibility=np.where(pf.S1 >= 0.5, "visible_to_S1",
                                          np.where(pf.decision_only.astype(bool), "decision_only",
                                                   "below_tolerance")))
              .groupby(["incidence_class", "visibility"])
              .agg(n=("fault_id", "size"), S1=("S1", "mean"),
                   S2b=(f"S2b_exact_{PRIMARY_B}", "mean"), S3=(f"S3_{PRIMARY_B}", "mean"))
              .reset_index().to_dict("records"))
    return {"n_faults": n, "S1_missed": missed, "S1_missed_share": missed / n if n else np.nan,
            "S1_missed_wilson95": [lo, hi], "S1_exact_missed": int((pf.S1_exact < 0.5).sum()),
            "budget_curves": curves, "observability": obsm}


def exploratory(pf: pd.DataFrame) -> dict:
    """Labelled exploratory (section 8): S3 vs S2b alone, by scope type and operator."""
    b = PRIMARY_B
    alone = delta_test(pf[f"S3_{b}"] - pf[f"S2b_exact_{b}"], pf.incidence_class)
    by = {}
    for col in ["scope_type", "operator", "incidence_class"]:
        by[col] = (pf.groupby(col)[f"delta_{b}"].agg(["size", "mean"]).reset_index()
                     .to_dict("records"))
    return {"S3_vs_S2b_alone": alone, "delta_by": by}


# --- section 9.2: n and the cap from the pilot ---------------------------------------
N_CANDIDATES = [150, 200, 300, 400]
TARGET_POWER = 0.90
CAP_ROUND = 500
SIZING_REPS = 20_000
CALIBRATION_BAND = (0.04, 0.06)     # acceptable type I error at n = 400 (set 2026-11-15 UTC,
                                    # before the first calibration run)


def _draw(stratum: np.ndarray, k: int, rng, reps: int) -> np.ndarray:
    return stratum[rng.integers(0, len(stratum), (reps, k))]


def _strat_sim(low: np.ndarray, high: np.ndarray, n: int, rng, reps: int):
    """Vectorized section 8 estimator on reps simulated designs of n/2 + n/2 faults:
    returns (estimate, se, df) arrays."""
    k = n // 2
    sl, sh = _draw(low, k, rng, reps), _draw(high, n - k, rng, reps)
    a, b = sl.var(axis=1, ddof=1) / (4 * k), sh.var(axis=1, ddof=1) / (4 * (n - k))
    den = a * a / (k - 1) + b * b / (n - k - 1)
    with np.errstate(divide="ignore", invalid="ignore"):
        df = np.where(den > 0, (a + b) ** 2 / den, np.inf)
    return WEIGHT * sl.mean(axis=1) + WEIGHT * sh.mean(axis=1), np.sqrt(a + b), df


def _reject(est, se, df, mu0: float, alternative: str = "greater") -> np.ndarray:
    with np.errstate(divide="ignore", invalid="ignore"):
        t = (est - mu0) / se
    p = stats.t.sf(t, df) if alternative == "greater" else stats.t.cdf(t, df)
    p = np.where(se > 0, p, np.where((est > mu0) if alternative == "greater" else (est < mu0), 0, 1))
    return p < ALPHA


def null_versions(low: np.ndarray, high: np.ndarray) -> dict:
    """Two null versions of the pilot distribution: zeros, signs and asymmetry kept;
    either the positive or the negative values rescaled by c so that the fixed-weight
    mean is 0."""
    def parts(x):
        return x.clip(min=0).mean(), x.clip(max=0).mean()
    (pl, nl), (ph, nh) = parts(low), parts(high)
    pos, neg = WEIGHT * pl + WEIGHT * ph, WEIGHT * nl + WEIGHT * nh
    if not (pos > 0 and neg < 0):
        return {}
    c_pos, c_neg = -neg / pos, -pos / neg
    return {
        "positives_scaled": {"c": float(c_pos), "low": np.where(low > 0, low * c_pos, low),
                             "high": np.where(high > 0, high * c_pos, high)},
        "negatives_scaled": {"c": float(c_neg), "low": np.where(low < 0, low * c_neg, low),
                             "high": np.where(high < 0, high * c_neg, high)},
    }


def calibrate(low: np.ndarray, high: np.ndarray, seed: int) -> dict:
    """Type I error of the P1 test under the null versions above."""
    rng = np.random.default_rng(seed)
    out = {}
    for name, v in null_versions(low, high).items():
        out[name] = {"scaling_coefficient": v["c"], "reps": SIZING_REPS,
                     "type_i_error": {n: float(_reject(*_strat_sim(v["low"], v["high"], n, rng,
                                                                   SIZING_REPS), 0.0).mean())
                                      for n in N_CANDIDATES}}
    rates = [v["type_i_error"][N_CANDIDATES[-1]] for v in out.values()]
    return {"nulls": out, "band_at_n400": list(CALIBRATION_BAND),
            "acceptable": bool(rates) and all(CALIBRATION_BAND[0] <= r <= CALIBRATION_BAND[1]
                                              for r in rates)}


def pilot_sizing() -> dict:
    """Apply the section 9.2 rules (amended: power of the section 8 test) to the pilot."""
    from pdv.explanatory import POWER_SEED, wilcoxon_power
    d = faults_v2.V2_RESULTS / "pilot"
    cls = pd.read_csv(d / "faults.csv")
    pf = pd.read_csv(d / "per_fault.csv")
    drawn = cls[cls.use != "after_stop"]          # draws up to and including the stop
    low_valid = int(((drawn.use == "kept") & (drawn.incidence_class == "low")).sum())
    yield_low = low_valid / len(drawn)            # full precision in the cap below
    delta = pf.set_index("fault_id")[f"delta_{PRIMARY_B}"]
    is_low = pf.set_index("fault_id").incidence_class.eq("low")
    low, high = delta[is_low].to_numpy(), delta[~is_low].to_numpy()
    nonzero = int((np.abs(delta) > 1e-12).sum())
    usable = bool(nonzero and len(low) > 1 and len(high) > 1)
    power, tost_power, power_w = {}, {}, {}
    if usable:
        rng = np.random.default_rng(POWER_SEED + 2)
        for n in N_CANDIDATES:
            est, se, df = _strat_sim(low, high, n, rng, SIZING_REPS)
            power[n] = float(_reject(est, se, df, 0.0).mean())
            tost_power[n] = float((_reject(est, se, df, -SESOI)
                                   & _reject(est, se, df, SESOI, "less")).mean())
        rng = np.random.default_rng(POWER_SEED + 4)
        power_w = {n: wilcoxon_power(low, high, 0.5, n, rng, reps=SIZING_REPS)
                   for n in N_CANDIDATES}
    ok = [n for n in N_CANDIDATES if power.get(n, 0) >= TARGET_POWER]
    n = ok[0] if ok else N_CANDIDATES[-1]
    rule = "1" if ok else ("3" if not nonzero else "2")
    cap = (None if yield_low == 0
           else int(math.ceil(2 * (n / 2) / yield_low / CAP_ROUND) * CAP_ROUND))
    out = {"drawn_until_stop": int(len(drawn)), "drawn_after_stop": int((cls.use == "after_stop").sum()),
           "valid_low": low_valid,
           "valid_high": int(((drawn.use == "kept") & (drawn.incidence_class == "high")).sum()),
           "invalid": int((drawn.use == "invalid").sum()),
           "yield_low_per_draw": yield_low,
           "cap_unrounded": 2 * (n / 2) / yield_low if yield_low else None,
           "faults_with_nonzero_delta": nonzero,
           "low_delta_positive": int((low > 1e-12).sum()), "low_delta_negative": int((low < -1e-12).sum()),
           "high_delta_positive": int((high > 1e-12).sum()), "high_delta_negative": int((high < -1e-12).sum()),
           "mean_delta_low": float(low.mean()), "mean_delta_high": float(high.mean()),
           "mean_delta_fixed_weight": float(WEIGHT * low.mean() + WEIGHT * high.mean()),
           "mean_delta_pilot_mix": float(delta.mean()),
           "sd_delta_low": float(low.std(ddof=1)), "sd_delta_high": float(high.std(ddof=1)),
           "simulation": {"reps": SIZING_REPS, "alpha_one_sided": ALPHA,
                          "design": "n/2 low + n/2 high, faults resampled with replacement within stratum",
                          "test": "section 8 stratified estimator, Welch-Satterthwaite df",
                          "seeds": {"power_and_tost": POWER_SEED + 2, "wilcoxon": POWER_SEED + 4,
                                    "calibration": POWER_SEED + 5},
                          "data": "one pilot data seed (5499); per-fault values are single-seed"},
           "power_primary_by_n": power, "power_tost_equivalence_by_n": tost_power,
           "power_wilcoxon_S6h_by_n": power_w,
           "calibration": calibrate(low, high, POWER_SEED + 5) if usable else {},
           "n": n, "rule_applied": rule, "cap": cap, "redesign_needed": yield_low == 0}
    (d / "sizing.json").write_text(json.dumps(out, indent=2, default=float), encoding="utf-8")
    return out


# --- driver -----------------------------------------------------------------------
def run(sets: list[str]) -> dict:
    scan = json.loads((ROOT / "prereg" / "lineage_scan.json").read_text(encoding="utf-8"))
    risk.lineage_scan()          # manifest of the unmutated project, for the lineage walk
    unguided = experiment.lineage_bfs_order()
    seeds = sorted({s for name in sets for s in faults_v2.SETS[name]["seeds"]})
    contexts = {s: SeedContext(s, scan) for s in seeds}
    if "G4" in sets:                         # descriptive only, outside section 8 tests
        run_g4({s: contexts[s] for s in faults_v2.SETS["G4"]["seeds"]})
        sets = [s for s in sets if s != "G4"]
        if not sets:
            return {"G4": "results/v2/G4/detection.csv"}
    pfs, obs_all = {}, {}
    for name in sets:
        ctx = {s: contexts[s] for s in faults_v2.SETS[name]["seeds"]}
        obs = run_strategies(name, ctx, unguided)
        cls = pd.read_csv(faults_v2.V2_RESULTS / name / "faults.csv")
        pfs[name] = per_fault(obs, cls) if len(obs) else pd.DataFrame()
        pfs[name].to_csv(faults_v2.V2_RESULTS / name / "per_fault.csv", index=False)
        obs_all[name] = obs
    primary = sets[0]
    quota = None                             # per-stratum quota, G1 only (section 9.2)
    if primary == "G1":
        sizing = json.loads((faults_v2.V2_RESULTS / "pilot" / "sizing.json").read_text(encoding="utf-8"))
        quota = sizing["n"] // 2
    cls_primary = pd.read_csv(faults_v2.V2_RESULTS / primary / "faults.csv")
    out = {"sets": sets, "primary_set": primary,
           "false_alarms_unmutated": [c.false_alarms() for c in contexts.values()],
           **analyse(pfs[primary], pfs.get("G2"), obs_all[primary], cls_primary, quota),
           "exploratory": exploratory(pfs[primary])}
    path = faults_v2.V2_RESULTS / primary / "analysis.json"
    path.write_text(json.dumps(out, indent=2, default=float), encoding="utf-8")
    return out


if __name__ == "__main__":
    if sys.argv[1:] == ["size-from-pilot"]:
        print(json.dumps(pilot_sizing(), indent=2, default=float))
        sys.exit()
    res = run(sys.argv[1:])
    print(json.dumps({k: res[k] for k in ["false_alarms_unmutated", "P1", "C1", "G4"]
                      if k in res}, indent=2, default=float))
