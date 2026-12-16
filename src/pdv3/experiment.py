"""v3 experiment: G1v3 and G5 ground truth, strategies, hypotheses H1-H6 (protocol §5-§10).

The v2 machinery runs unchanged. `pdv.faults_v2` keeps its paths and fault sets in
module globals; `v3_paths()` points them at the v3 data, build and results directories
for the duration of a call, so the same functions (mutant draw, scoped injection,
ground truth, validity) run on the v3 datasets. Nothing in `pdv` is edited.

python -m pdv3.experiment draw pilot          # §10.1: pilot mutants on seed 5699
python -m pdv3.experiment strategies pilot    # strategies on the pilot faults
python -m pdv3.experiment size-from-pilot     # §10.2: n and the cap
python -m pdv3.experiment budget-fit          # §8: chosen design per Λ, on the pilot
python -m pdv3.experiment coincidences pilot  # mutants identical to a v2 G1 mutant

After the freeze and registration only:
python -m pdv3.experiment draw G1v3 N CAP
python -m pdv3.experiment run G5
python -m pdv3.experiment analyse
"""
from __future__ import annotations

import contextlib
import json
import math
import sys

import numpy as np
import pandas as pd
from scipy import stats

from pdv import budget_model, experiment_v2 as ex2, faults, faults_v2, risk, strategies
from pdv.explanatory import p_detect_random
from pdv.io import ROOT
from pdv3 import ablation, data, s3c

PRIMARY_B = 50
BUDGETS = [10, 25, 50, 100, 250, 500]
SESOI = ex2.SESOI
ALPHA = ex2.ALPHA
BOOTSTRAP_SEED = 5670
BOOTSTRAP_REPS = 10_000
SIZING_SEED = 5671
G1V3_MUTATION_SEED = 5650
PILOT_MUTATION_SEED = 5640
N_CANDIDATES = [200, 300, 400, 600]
TARGET_POWER = 0.90
CAP_FACTOR = 1.5
CAP_ROUND = 500
H6_MIN_VALID = 20
# §8: budget model grid
BT_GRID = [0, 10, 25, 50, 100]
BR_GRID = budget_model.BR_GRID
C1 = 50.0
LAMBDAS = [1.0, 10.0]

V3_RESULTS = data.V3_RESULTS
V3_CATALOGS = ROOT / "faults" / "v3"
SETS = {
    "pilot": {"seeds": [data.PILOT_SEED], "draw_seed": PILOT_MUTATION_SEED},
    "G1v3": {"seeds": data.CONFIRMATORY_SEEDS, "draw_seed": G1V3_MUTATION_SEED},
    "G5": {"seeds": data.CONFIRMATORY_SEEDS, "catalog": V3_CATALOGS / "G5.yaml"},
}


@contextlib.contextmanager
def v3_paths():
    """Point pdv.faults_v2 at the v3 directories and fault sets."""
    names = ["data_dir", "V2_BUILD", "V2_RESULTS", "V2_CATALOGS", "SETS"]
    saved = {n: getattr(faults_v2, n) for n in names}
    faults_v2.data_dir = data.data_dir
    faults_v2.V2_BUILD = data.V3_BUILD
    faults_v2.V2_RESULTS = V3_RESULTS
    faults_v2.V2_CATALOGS = V3_CATALOGS
    faults_v2.SETS = SETS
    try:
        yield
    finally:
        for n, v in saved.items():
            setattr(faults_v2, n, v)


def require_freeze(what: str) -> None:
    if not data.FREEZE_V3.exists():
        sys.exit(f"refused: {what} only after the v3 freeze and registration")


# --- G1v3 draws (§5.1) ----------------------------------------------------------
def draw(set_name: str, n: int | None = None, cap: int | None = None) -> pd.DataFrame:
    """faults_v2.draw on v3 data. The scope vocabulary is v2's (seed-540 warehouse): the
    dbt project, market ids, segments, materials, container classes and quote weeks are
    the same in v3."""
    if set_name != "pilot":
        require_freeze("the confirmatory G1v3 draw")
    vocab = faults_v2.scope_vocabulary()            # v2 paths, read before patching
    with v3_paths():
        orig = faults_v2.scope_vocabulary
        faults_v2.scope_vocabulary = lambda seed=540: vocab
        try:
            cls = faults_v2.draw(set_name, n, cap)
        finally:
            faults_v2.scope_vocabulary = orig
    return cls


def coincidences(set_name: str) -> dict:
    """§5.1: drawn mutants identical to a v2 G1 mutant (same site, replacement, scope)."""
    def key(f):
        e = f["edits"][0]
        return (e["file"], e["offset"], e["replace"], json.dumps(f["scope"], sort_keys=True))
    v2 = {key(f) for f in faults.load_catalog(ROOT / "faults" / "v2" / "G1_drawn.yaml")}
    mine = faults.load_catalog(V3_CATALOGS / f"{set_name}_drawn.yaml")
    same = [f["id"] for f in mine if key(f) in v2]
    return {"set": set_name, "drawn": len(mine), "identical_to_v2_G1": len(same), "ids": same}


# --- strategies (§6, §7) ----------------------------------------------------------
class Context(ex2.SeedContext):
    """v2 per-dataset context (S1 baseline, S3 selections, false alarms) plus B = 10
    for S3 and the S3c selections."""

    def __init__(self, seed: int, scan: dict):
        super().__init__(seed, scan)
        scored = self.scored.reset_index()
        for b in BUDGETS:
            if b not in self.s3:
                self.s3[b] = risk.select(scored, b)
        self.s3c = s3c.selections(faults_v2.data_dir(seed), seed, BUDGETS, features=scored)
        self.s3c_bt = s3c.selections(faults_v2.data_dir(seed), seed, [b for b in BT_GRID if b],
                                     features=scored)
        # §9.1, exploratory: the five ablation variants at B = 50
        self.abl = ablation.selections(scored, risk.lineage_multipliers(scan),
                                       self.s3[PRIMARY_B], self.s3c[PRIMARY_B], seed, PRIMARY_B)

    def false_alarms(self) -> dict:
        out = super().false_alarms()
        out["S3c_flagged_differing"] = {b: len(set(self.s3c[b]) & self.base_affected)
                                        for b in BUDGETS}
        return out


def observe(set_name: str, fault: dict, ctx: Context, gt_row) -> dict:
    out = faults_v2.load_quotes(set_name, fault["id"], ctx.seed)
    failing = len(faults_v2.failing_tests(set_name, fault["id"], ctx.seed))
    aff = set(faults.effects(ctx.ref, out).query("affected").service_id) - ctx.base_affected
    s1 = bool(ctx._failed(out, failing, exact=False) - ctx.base_s1)
    s1x = bool(ctx._failed(out, failing, exact=True) - ctx.base_s1_exact)
    k = int(np.isin(ctx.universe, list(aff)).sum())
    row = {"fault_id": fault["id"], "seed": ctx.seed, "n_quotes": ctx.n, "k_differing": k,
           "decision_changed_quotes": int(gt_row.decision_changed_quotes),
           "abs_price_dev": float(gt_row.abs_price_dev), "S1": s1, "S1_exact": s1x}
    for b in BUDGETS:
        p2 = float(p_detect_random(k, b, ctx.n))
        s3, s3c_ = strategies.detects(aff, ctx.s3[b]), strategies.detects(aff, ctx.s3c[b])
        row.update({f"S2b_exact_{b}": p2, f"S3_{b}": s3, f"S3c_{b}": s3c_,
                    f"S1orS2b_{b}": 1.0 if s1 else p2, f"S1orS3_{b}": float(s1 or s3),
                    f"S1orS3c_{b}": float(s1 or s3c_)})
    for b, sel in ctx.s3c_bt.items():                   # §8: changed quotes in S3c's set
        row[f"hits_{b}"] = len(aff & set(sel))
    for b in BT_GRID:                                   # §8, descriptive: the same for S3
        if b:
            row[f"hits_S3_{b}"] = len(aff & set(ctx.s3[b]))
    for v, sel in getattr(ctx, "abl", {}).items():      # §9.1, exploratory
        row[f"ABL_{v}_{PRIMARY_B}"] = strategies.detects(aff, sel)
    return row


def run_strategies(set_name: str, scan: dict) -> pd.DataFrame:
    with v3_paths():
        contexts = {s: Context(s, scan) for s in SETS[set_name]["seeds"]}
        d = V3_RESULTS / set_name
        cls = pd.read_csv(d / "faults.csv")
        kept = cls[cls.use == "kept"]
        gt = pd.read_csv(d / "ground_truth.csv")
        gt = gt[(gt.status == "ok") & (gt.decision_changed_quotes > 0)].set_index(
            ["fault_id", "seed"])
        defs = faults_v2.faults_of_set(set_name)
        rows = [observe(set_name, defs[f], contexts[s], gt.loc[(f, s)])
                for f in kept.fault_id for s in contexts if (f, s) in gt.index]
    obs = pd.DataFrame(rows)
    obs.to_csv(d / "strategy_observations.csv", index=False)
    pf = per_fault(obs, cls)
    pf.to_csv(d / "per_fault.csv", index=False)
    (d / "false_alarms.json").write_text(json.dumps(
        [c.false_alarms() for c in contexts.values()], indent=2, default=float), encoding="utf-8")
    return pf


def per_fault(obs: pd.DataFrame, cls: pd.DataFrame) -> pd.DataFrame:
    g = obs.copy()
    for b in BUDGETS:
        g[f"deltac_{b}"] = g[f"S1orS3c_{b}"] - g[f"S1orS2b_{b}"]
        g[f"delta_{b}"] = g[f"S1orS3_{b}"] - g[f"S1orS2b_{b}"]
        for s in ("S3", "S3c"):
            g[f"{s}_{b}"] = g[f"{s}_{b}"].astype(float)
    g["S1"] = g.S1.astype(float)
    g["S1_exact"] = g.S1_exact.astype(float)
    # H4: t3c - t3 on the datasets where S1 misses
    blind = g.S1 < 0.5
    g["h4_diff"] = np.where(blind, g[f"S3c_{PRIMARY_B}"] - g[f"S3_{PRIMARY_B}"], np.nan)
    num = [c for c in g.columns if c not in ("fault_id", "seed")]
    f = g.groupby("fault_id", sort=False)[num].mean().reset_index()
    return f.merge(cls[["fault_id", "incidence", "incidence_class", "decision_only",
                        "operator", "scope_type"]], on="fault_id", how="left")


# --- tests (§9) --------------------------------------------------------------------
def one_sided(values: pd.Series, strata: pd.Series, pooled_if_thin: bool = False) -> dict:
    """Stratified estimator (½ per stratum), Welch-Satterthwaite df, H0: mean <= 0.
    With `pooled_if_thin`, a stratum with fewer than 2 faults falls back to the pooled
    mean and a one-sample t test (H6, §9)."""
    x, s = values.to_numpy(float), strata.to_numpy()
    low, high = x[s == "low"], x[s == "high"]
    m = ex2.strat_moments(low, high)
    res = {"n": int(len(x)), "n_low": int(len(low)), "n_high": int(len(high))}
    if m is None:
        if not pooled_if_thin or len(x) < 2:
            return {**res, "estimable": False}
        m = {"est": float(x.mean()), "se": float(x.std(ddof=1) / np.sqrt(len(x))),
             "df": float(len(x) - 1)}
        res["pooled"] = True
    return {**res, "estimable": True, "est": m["est"], "se": m["se"], "df": m["df"],
            "p_one_sided": ex2._p_greater(m, 0.0), "ci95": ex2._ci(m, 0.95)}


def decomposition(obs: pd.DataFrame, cls: pd.Series, target: str) -> dict:
    """Proposition 1 for S1 ∪ target vs S1 ∪ S2b at B = 50, registered weights."""
    s = obs.S1.astype(float)
    d = obs[f"{target}_{PRIMARY_B}"].astype(float) - obs[f"S2b_exact_{PRIMARY_B}"]
    delta = obs[f"S1or{target}_{PRIMARY_B}"] - obs[f"S1orS2b_{PRIMARY_B}"]
    w = pd.Series(stratum_weights(obs, cls), index=obs.index)
    w = w / w.sum()
    pi, g = float((w * s).sum()), float((w * d).sum())
    cov = float((w * (s - pi) * (d - g)).sum())
    return {"E_delta": float((w * delta).sum()), "pi_S1": pi, "G_standalone": g,
            "scaled_gain": (1 - pi) * g, "cov_s_gain": cov}


def ranking_reversal(obs: pd.DataFrame, cls: pd.Series, h4_supported: bool | None) -> dict:
    """§1 and §9 pre-specified estimate, no test: stand-alone against incremental detection
    of S3c and S3 at B = 50. Per fault, the means over its valid datasets of
    t3c - t3 (stand-alone) and (1 - s)(t3c - t3) (incremental); stratified estimator
    with 95% intervals. The label follows the rule fixed in §9."""
    b = PRIMARY_B
    s = obs.S1.astype(float)
    tc, t3 = obs[f"S3c_{b}"].astype(float), obs[f"S3_{b}"].astype(float)
    per = (pd.DataFrame({"fault_id": obs.fault_id, "alone": tc - t3, "incr": (1 - s) * (tc - t3)})
           .groupby("fault_id").mean())
    strata = cls.reindex(per.index)
    w = pd.Series(stratum_weights(obs, cls), index=obs.index)
    w = w / w.sum()
    levels = {f"E_t_{k}": float((w * v).sum()) for k, v in (("S3", t3), ("S3c", tc))}
    levels.update({f"E_1ms_t_{k}": float((w * (1 - s) * v).sum()) for k, v in (("S3", t3), ("S3c", tc))})
    alone, incr = one_sided(per.alone, strata), one_sided(per.incr, strata)
    keep = ("estimable", "est", "se", "df", "ci95")
    if h4_supported is None or not alone.get("estimable"):
        label = "not determined"
    elif not h4_supported:
        label = "no incremental advantage established"
    elif alone["est"] <= 0:
        label = "ranking reversal"
    else:
        label = "S3c better on both"
    return {"B": b, **levels, "standalone_S3c_minus_S3": {k: alone.get(k) for k in keep},
            "incremental_S3c_minus_S3": {k: incr.get(k) for k in keep},
            "H4_supported_after_Holm": h4_supported, "label": label}


def h2_bootstrap_p(obs: pd.DataFrame, cls: pd.Series) -> dict:
    """§9 H2: one-sided p for Cov(s, t3 - r) > 0, stratified bootstrap over faults."""
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    groups = {c: [g for _, g in obs[obs.fault_id.map(cls) == c].groupby("fault_id")]
              for c in ("low", "high")}
    covs = np.empty(BOOTSTRAP_REPS)
    for i in range(BOOTSTRAP_REPS):
        parts = [gs[j].assign(fault_id=f"{c}{n}")
                 for c, gs in groups.items() for n, j in enumerate(rng.integers(0, len(gs), len(gs)))]
        b = pd.concat(parts, ignore_index=True)
        bcls = pd.Series(np.where(b.fault_id.str.startswith("low"), "low", "high"),
                         index=b.fault_id).groupby(level=0).first()
        covs[i] = decomposition(b, bcls, "S3")["cov_s_gain"]
    est = decomposition(obs, cls, "S3")["cov_s_gain"]
    return {"cov_s_gain": est, "reps": BOOTSTRAP_REPS, "seed": BOOTSTRAP_SEED,
            "p_one_sided": float((covs <= 0).mean()),
            "ci95": [float(np.quantile(covs, 0.025)), float(np.quantile(covs, 0.975))]}


# --- budget model (§8) ---------------------------------------------------------------
def loss_table(obs: pd.DataFrame, w: np.ndarray, targeted: str = "S3c") -> pd.DataFrame:
    """E_f[(1 - P) D] per design, with S3c (default) or S3 as the targeted part."""
    o = obs.copy()
    if targeted == "S3":
        for b in BT_GRID:
            if b:
                o[f"hits_{b}"] = o[f"hits_S3_{b}"]
    elif targeted != "S3c":
        raise ValueError("targeted must be 'S3c' or 'S3'")
    w = w / w.sum()
    d = o.decision_changed_quotes.to_numpy(float)
    rows = []
    for u in (False, True):
        for bt in BT_GRID:
            for br in BR_GRID:
                p = budget_model.detection(o, u, bt, br)
                rows.append({"use_s1": u, "bt": bt, "br": br,
                             "loss": float((w * (1 - p) * d).sum())})
    return pd.DataFrame(rows)


def ablation_summary(obs: pd.DataFrame, cls: pd.Series) -> dict:
    """§9.1, exploratory, no test and not in Holm: the five ablation variants at B = 50.

    Per variant: stand-alone detection E[t], incremental detection E[(1 - s)t] and the
    overlap share E[s t] / E[t] (registered weights). Contrasts C - A (S1-sensitive
    features removed), D - A, E - D (coverage added) and E - A, stand-alone and
    incremental, each with the stratified estimator's 95% interval. The reading follows
    the rule fixed in §9.1."""
    b = PRIMARY_B
    cols = {v: f"ABL_{v}_{b}" for v in ablation.VARIANTS}
    if not all(c in obs.columns for c in cols.values()):
        return {"available": False}
    s = obs.S1.astype(float)
    w = pd.Series(stratum_weights(obs, cls), index=obs.index)
    w = w / w.sum()
    t = {v: obs[c].astype(float) for v, c in cols.items()}
    levels = {}
    for v, x in t.items():
        e_t = float((w * x).sum())
        levels[v] = {"E_t": e_t, "E_1ms_t": float((w * (1 - s) * x).sum()),
                     "overlap_share": float((w * s * x).sum()) / e_t if e_t > 0 else None}
    keep = ("estimable", "est", "se", "df", "ci95")
    contrasts = {}
    for name, (hi, lo) in {"C_minus_A": ("S3_minus_sens", "S3"), "D_minus_A": ("blind_global", "S3"),
                           "E_minus_D": ("S3c", "blind_global"), "E_minus_A": ("S3c", "S3")}.items():
        d = t[hi] - t[lo]
        per = (pd.DataFrame({"fault_id": obs.fault_id, "alone": d, "incr": (1 - s) * d})
               .groupby("fault_id").mean())
        strata = cls.reindex(per.index)
        a, i = one_sided(per.alone, strata), one_sided(per.incr, strata)
        contrasts[name] = {"standalone": {k: a.get(k) for k in keep},
                           "incremental": {k: i.get(k) for k in keep}}
    sh = {v: levels[v]["overlap_share"] for v in ("S3_sens_only", "S3", "S3_minus_sens")}
    incr_ca = contrasts["C_minus_A"]["incremental"]
    if None in sh.values() or not incr_ca.get("estimable"):
        features = "not determined"
    elif sh["S3_sens_only"] > sh["S3"] > sh["S3_minus_sens"] and incr_ca["est"] > 0:
        features = "consistent with the shared-signal mechanism"
    else:
        features = "not consistent with the shared-signal mechanism"
    incr_ed = contrasts["E_minus_D"]["incremental"]
    if not incr_ed.get("estimable"):
        coverage = "not determined"
    else:
        coverage = "coverage adds" if incr_ed["est"] > 0 else "coverage does not add"
    return {"available": True, "B": b, "levels": levels, "contrasts": contrasts,
            "reading": {"features": features, "coverage": coverage},
            "note": "exploratory; no test; intervals for description only"}


def stratum_weights(obs: pd.DataFrame, cls: pd.Series) -> np.ndarray:
    """½ per stratum, equal per fault, equal per valid dataset (the §9 estimator)."""
    stratum = obs.fault_id.map(cls)
    n_seeds = obs.groupby("fault_id").seed.transform("size")
    n_faults = stratum.map({c: obs[stratum == c].fault_id.nunique() for c in ("low", "high")})
    return (0.5 / n_faults / n_seeds).to_numpy()


def budget_fit() -> dict:
    """§8: the cost-minimising design for each Λ on the pilot G1v3 faults."""
    d = V3_RESULTS / "pilot"
    obs = pd.read_csv(d / "strategy_observations.csv")
    cls = pd.read_csv(d / "per_fault.csv").set_index("fault_id").incidence_class
    obs = obs[obs.fault_id.isin(cls.index)].reset_index(drop=True)
    tab = loss_table(obs, stratum_weights(obs, cls))
    out = {"c1": C1, "grid": {"B_T": BT_GRID, "B_R": BR_GRID}, "weights": "½ per stratum",
           "chosen": {}}
    for lam in LAMBDAS:
        o = budget_model.optimum(tab, lam, C1)
        out["chosen"][str(lam)] = {"use_s1": bool(o.use_s1), "B_T": int(o.bt),
                                   "B_R": int(o.br), "pilot_cost": float(o.cost)}
    (d / "budget_fit.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out


def ranking_budget_comparison(obs: pd.DataFrame, cls: pd.Series) -> dict:
    """§8, descriptive, no test: the budget model solved on the confirmatory faults with
    each ranking as the targeted part, for each Λ. Reports the optimal design and its
    cost under S3 and under S3c, and the difference (S3 minus S3c)."""
    if not all(f"hits_S3_{b}" in obs.columns for b in BT_GRID if b):
        return {"available": False}
    w = stratum_weights(obs, cls)
    tabs = {t: loss_table(obs, w, t) for t in ("S3", "S3c")}
    out = {"available": True, "c1": C1}
    for lam in LAMBDAS:
        r = {}
        for t, tab in tabs.items():
            o = budget_model.optimum(tab, lam, C1)
            r[t] = {"use_s1": bool(o.use_s1), "B_T": int(o.bt), "B_R": int(o.br),
                    "cost": float(o.cost)}
        r["cost_S3_minus_S3c"] = r["S3"]["cost"] - r["S3c"]["cost"]
        out[str(lam)] = r
    return out


def h5_test(obs: pd.DataFrame, pf: pd.DataFrame) -> dict:
    """§8 test: per fault, cost(S1 + 50 random) - cost(chosen design), averaged over its
    valid datasets; stratified estimator, one-sided, once per Λ."""
    fit = json.loads((V3_RESULTS / "pilot" / "budget_fit.json").read_text(encoding="utf-8"))
    d = obs.decision_changed_quotes.to_numpy(float)
    out = {}
    for lam in LAMBDAS:
        ch = fit["chosen"][str(lam)]
        p_ch = budget_model.detection(obs, ch["use_s1"], ch["B_T"], ch["B_R"])
        p_ref = budget_model.detection(obs, True, 0, 50)
        c_ch = C1 * ch["use_s1"] + ch["B_T"] + ch["B_R"] + lam * (1 - p_ch) * d
        c_ref = C1 + 50 + lam * (1 - p_ref) * d
        diff = pd.Series(c_ref - c_ch).groupby(obs.fault_id.to_numpy()).mean()
        strata = pf.set_index("fault_id").incidence_class.reindex(diff.index)
        out[str(lam)] = {"chosen": ch, **one_sided(diff, strata)}
    return out


# --- §10.2: n and the cap from the pilot ---------------------------------------------
def pilot_sizing() -> dict:
    d = V3_RESULTS / "pilot"
    cls = pd.read_csv(d / "faults.csv")
    pf = pd.read_csv(d / "per_fault.csv")
    drawn = cls[cls.use != "after_stop"]
    low_valid = int(((drawn.use == "kept") & (drawn.incidence_class == "low")).sum())
    yield_low = low_valid / len(drawn) if len(drawn) else 0.0
    x = pf.set_index("fault_id")[f"deltac_{PRIMARY_B}"]
    is_low = pf.set_index("fault_id").incidence_class.eq("low")
    low, high = x[is_low].to_numpy(), x[~is_low].to_numpy()
    out = {"drawn_until_stop": int(len(drawn)), "valid_low": low_valid,
           "valid_high": int(((drawn.use == "kept") & (drawn.incidence_class == "high")).sum()),
           "yield_low_per_draw": yield_low,
           "sd_deltac_low": float(low.std(ddof=1)) if len(low) > 1 else None,
           "sd_deltac_high": float(high.std(ddof=1)) if len(high) > 1 else None,
           "mean_deltac_fixed_weight": (float(0.5 * low.mean() + 0.5 * high.mean())
                                        if len(low) and len(high) else None),
           "S1_miss_rate": float((pf.S1 < 0.5).mean()) if len(pf) else None}
    power = {}
    if len(low) > 1 and len(high) > 1:
        shift = SESOI - (0.5 * low.mean() + 0.5 * high.mean())
        rng = np.random.default_rng(SIZING_SEED)
        for n in N_CANDIDATES:
            est, se, df = ex2._strat_sim(low + shift, high + shift, n, rng, ex2.SIZING_REPS)
            power[n] = float(ex2._reject(est, se, df, 0.0).mean())
    ok = [n for n in N_CANDIDATES if power.get(n, 0) >= TARGET_POWER]
    n = ok[0] if ok else N_CANDIDATES[-1]
    cap = (None if not yield_low else
           int(math.ceil((n / 2) / yield_low * CAP_FACTOR / CAP_ROUND) * CAP_ROUND))
    out.update(power_at_sesoi_by_n=power, sizing_seed=SIZING_SEED, reps=ex2.SIZING_REPS,
               n=n, shortfall_disclosed=not ok, cap=cap)
    (d / "sizing.json").write_text(json.dumps(out, indent=2, default=float), encoding="utf-8")
    return out


# --- confirmatory analysis (§9) ------------------------------------------------------
def describe(pf: pd.DataFrame) -> dict:
    n = len(pf)
    curves = [{"budget": b, **{s: float(pf[c].mean()) for s, c in [
        ("S1", "S1"), ("S2b", f"S2b_exact_{b}"), ("S3", f"S3_{b}"), ("S3c", f"S3c_{b}"),
        ("S1orS2b", f"S1orS2b_{b}"), ("S1orS3", f"S1orS3_{b}"), ("S1orS3c", f"S1orS3c_{b}")]}}
        for b in BUDGETS]
    vis = np.where(pf.S1 >= 0.5, "visible_to_S1",
                   np.where(pf.decision_only.astype(bool), "decision_only", "below_tolerance"))
    obsm = (pf.assign(visibility=vis).groupby(["incidence_class", "visibility"])
            .agg(n=("fault_id", "size"), S1=("S1", "mean"), S2b=(f"S2b_exact_{PRIMARY_B}", "mean"),
                 S3=(f"S3_{PRIMARY_B}", "mean"), S3c=(f"S3c_{PRIMARY_B}", "mean"))
            .reset_index().to_dict("records"))
    missed = int((pf.S1 < 0.5).sum())
    return {"n_faults": n, "S1_missed": missed, "S1_missed_share": missed / n if n else None,
            "budget_curves": curves, "observability": obsm}


def closed_form(obs: pd.DataFrame, cls: pd.Series) -> list[dict]:
    """§8 descriptive: closed-form B* against the numerical optimum, by stratum (random
    sampling after S1, faults S1 misses)."""
    out = []
    for stratum in ("low", "high"):
        sub = obs[(obs.fault_id.map(cls) == stratum) & ~obs.S1.astype(bool)]
        if sub.empty:
            continue
        p = float((sub.k_differing / sub.n_quotes).median())
        dd = float(sub.decision_changed_quotes.median())
        for lam in LAMBDAS:
            t = loss_table(sub, np.ones(len(sub)))
            t = t[t.use_s1 & (t.bt == 0)]
            num = t.assign(cost=t.br + lam * t.loss).sort_values("cost").iloc[0]
            out.append({"stratum": stratum, "lam": lam, "B_star_closed_form":
                        budget_model.b_star(lam, 1.0, dd, p), "B_numeric_on_grid": int(num.br)})
    return out


def analyse() -> dict:
    require_freeze("the confirmatory analysis")
    scan = json.loads((ROOT / "prereg" / "lineage_scan.json").read_text(encoding="utf-8"))
    pf = run_strategies("G1v3", scan)
    obs = pd.read_csv(V3_RESULTS / "G1v3" / "strategy_observations.csv")
    cls = pf.set_index("fault_id").incidence_class
    obs = obs[obs.fault_id.isin(cls.index)].reset_index(drop=True)
    strata = pf.incidence_class

    h1 = ex2.delta_test(pf[f"deltac_{PRIMARY_B}"], strata)
    h2 = h2_bootstrap_p(obs, cls)
    h3 = ex2.delta_test(pf[f"delta_{PRIMARY_B}"], strata)
    h4_pf = pf.dropna(subset=["h4_diff"])
    h4 = one_sided(h4_pf.h4_diff, h4_pf.incidence_class)
    h5 = h5_test(obs, pf)

    res = {"H1": h1, "H2": h2, "H3": {"tost": h3.get("tost"), "mean_delta": h3.get("mean_delta"),
                                       "ci90": h3.get("ci90")},
           "H4": h4, "H5": h5}
    p = {"H2": h2["p_one_sided"],
         "H3": max(h3["tost"]["p_lower"], h3["tost"]["p_upper"]) if h3.get("estimable") else np.nan,
         "H4": h4.get("p_one_sided", np.nan),
         **{f"H5_lambda_{k}": v.get("p_one_sided", np.nan) for k, v in h5.items()}}

    g5_cls_path = V3_RESULTS / "G5" / "faults.csv"
    if g5_cls_path.exists():
        pf5 = run_strategies("G5", scan)
        res["G5_descriptive"] = describe(pf5)
        if len(pf5) >= H6_MIN_VALID:
            res["H6"] = one_sided(pf5[f"deltac_{PRIMARY_B}"], pf5.incidence_class,
                                  pooled_if_thin=True)
            p["H6"] = res["H6"].get("p_one_sided", np.nan)
        else:
            res["H6"] = {"tested": False, "valid_faults": int(len(pf5)),
                         "estimate": float(pf5[f"deltac_{PRIMARY_B}"].mean()) if len(pf5) else None}
    res["holm_adjusted"] = ex2.holm(p)
    h4_adj = res["holm_adjusted"].get("H4")
    res["ranking_reversal"] = ranking_reversal(
        obs, cls, None if h4_adj is None else bool(h4_adj < 0.05))
    res["descriptive"] = {**describe(pf),
                          "decomposition_S3": decomposition(obs, cls, "S3"),
                          "decomposition_S3c": decomposition(obs, cls, "S3c"),
                          "ablation": ablation_summary(obs, cls),
                          "budget_by_ranking": ranking_budget_comparison(obs, cls),
                          "closed_form_vs_numeric": closed_form(obs, cls)}
    (V3_RESULTS / "G1v3" / "analysis.json").write_text(
        json.dumps(res, indent=2, default=float), encoding="utf-8")
    return res


def run_catalog(set_name: str) -> pd.DataFrame:
    require_freeze(f"running {set_name}")
    with v3_paths():
        return faults_v2.run_catalog_set(set_name)


def main(argv: list[str]) -> None:
    cmd, args = argv[0], argv[1:]
    scan = json.loads((ROOT / "prereg" / "lineage_scan.json").read_text(encoding="utf-8"))
    if cmd == "draw":
        res = draw(args[0], *(int(a) for a in args[1:3]))
        print(res.groupby(["use", "incidence_class"]).size())
    elif cmd == "strategies":
        if args[0] != "pilot":
            require_freeze("strategies on confirmatory data")
        pf = run_strategies(args[0], scan)
        print(len(pf), "faults")
    elif cmd == "size-from-pilot":
        print(json.dumps(pilot_sizing(), indent=2, default=float))
    elif cmd == "budget-fit":
        print(json.dumps(budget_fit(), indent=2))
    elif cmd == "coincidences":
        print(json.dumps(coincidences(args[0]), indent=2))
    elif cmd == "run":
        print(run_catalog(args[0]).groupby(["use", "incidence_class"]).size())
    elif cmd == "analyse":
        print(json.dumps(analyse(), indent=2, default=float)[:4000])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
