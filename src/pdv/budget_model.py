"""Budget model for layered migration validation (DSS item 1; exploratory, post hoc).

A validation design is (use_s1, B_T, B_R):
  * use_s1   run reconciliation S1 (fixed cost c1);
  * B_T      quotes taken from the top of the frozen risk ranking (risk.select);
  * B_R      quotes drawn at random from the quotes not already in the targeted set.
Every inspected quote costs c_q = 1, which is the unit of cost.

Expected cost per migration:
    C(d) = c1 * use_s1 + (B_T + B_R) + Lam * E_f[ (1 - P_d(f)) * D(f) ]
where D(f) is the fault's number of changed decisions, P_d(f) its detection probability
under design d, and Lam = (expected faults per migration) x (loss per undetected
decision change), in quote-inspection units. Detection is exact per fault x seed:
P_d = 1 if S1 is used and detects, or if the targeted set contains a changed quote;
otherwise P_d = 1 - C(N - B_T - k, B_R) / C(N - B_T, B_R), with k the changed quotes,
which all lie outside the targeted set in that case.

Closed form (random sampling only, one fault class, binomial approximation):
    B* = ln( Lam (1 - pi) D (-ln(1 - p)) ) / (-ln(1 - p)),  and B* = 0 when the
logarithm's argument is <= 1. Hence a fault class is worth sampling for only if
Lam (1 - pi) D (-ln(1 - p)) > 1, roughly Lam (1 - pi) N p^2 > 1.

python -m pdv.budget_model hits     # per fault x seed: changed quotes in each targeted set
python -m pdv.budget_model solve    # cost sweep, leave-one-seed-out test, closed form check
python -m pdv.budget_model quadratic  # sensitivity: loss convex in changed decisions

Quadratic-loss sensitivity (exploratory, added 2026-12-09). The base model's loss is linear
in D. A convex alternative charges a missed fault D^2 / D_bar instead of D, where D_bar is
the weighted mean of D over all faults: a fault with the mean number of changed decisions
costs the same under both, a larger one costs more. Lam keeps its meaning. Convexity here
is per fault; convexity in the total over several faults in one migration is not modelled.

That normalisation also raises the expected loss, since E[D^2]/D_bar = D_bar + Var(D)/D_bar.
A second variant (added 2026-12-11) charges D^2 * D_bar / E[D^2], so that the expected loss
over all faults equals the linear model's and only the curvature changes. Both use the same
fault weights. The two convex losses differ only by the factor kappa = E[D^2] / D_bar^2,
so the mean-size optimum at Lam equals the equal-expected-loss optimum at kappa * Lam.
Regret is reported relative to the convex optimum and in quote-inspection units.
"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd
from scipy.special import gammaln

from pdv import faults, faults_v2, risk
from pdv.io import ROOT

G1 = ROOT / "results" / "v2" / "G1"
OUT = ROOT / "results" / "v2" / "exploratory"
BT_GRID = [0, 10, 25, 50, 100, 250, 500]
BR_GRID = sorted(set([0, 5, 10, 15, 20, 25, 30, 40, 50, 60, 75, 100, 125, 150, 200, 250, 300,
                      400, 500, 600, 800, 1000, 1500, 2000, 3000]))
LAM_GRID = [float(x) for x in np.logspace(-2, 2, 17)]      # 0.01 ... 100
C1_GRID = [0.0, 50.0, 200.0, 1000.0]
NATURAL_LOW_SHARE_KEY = "natural_mix_estimate"


# --- data -------------------------------------------------------------------------
def hits_table() -> pd.DataFrame:
    """Changed quotes inside each targeted set, per fault x seed (reads build/v2/G1)."""
    scan = json.loads((ROOT / "prereg" / "lineage_scan.json").read_text(encoding="utf-8"))
    obs = observations()
    rows = []
    for seed, grp in obs.groupby("seed"):
        ref, _ = faults_v2.baseline(int(seed))
        scored = risk.build_scores(faults_v2.data_dir(int(seed)), scan=scan)
        sets = {b: set(risk.select(scored, b)) for b in BT_GRID if b > 0}
        for f in grp.fault_id:
            aff = set(faults.effects(ref, faults_v2.load_quotes("G1", f, int(seed)))
                      .query("affected").service_id)
            row = {"fault_id": f, "seed": int(seed)}
            row.update({f"hits_{b}": len(aff & s) for b, s in sets.items()})
            rows.append(row)
        print("seed", seed, "done", flush=True)
    out = pd.DataFrame(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT / "budget_hits.csv", index=False)
    return out


def observations() -> pd.DataFrame:
    obs = pd.read_csv(G1 / "strategy_observations.csv")
    pf = pd.read_csv(G1 / "per_fault.csv").set_index("fault_id")
    obs = obs[obs.fault_id.isin(pf.index)].copy()
    obs["stratum"] = obs.fault_id.map(pf.incidence_class)
    return obs.reset_index(drop=True)


def fault_weights(obs: pd.DataFrame, low_share: float) -> np.ndarray:
    """Weight per fault x seed: stratum share, equal per fault, equal per valid seed."""
    n_seeds = obs.groupby("fault_id").seed.transform("size")
    n_faults = obs.stratum.map(obs.groupby("stratum").fault_id.nunique())
    share = np.where(obs.stratum == "low", low_share, 1 - low_share)
    return (share / n_faults / n_seeds).to_numpy()


# --- detection and cost -------------------------------------------------------------
def p_random(n: np.ndarray, k: np.ndarray, b: int) -> np.ndarray:
    """P(at least one of k marked items in a sample of b from n), without replacement."""
    n, k = n.astype(float), k.astype(float)
    b = np.minimum(b, n)
    ok = (n - k) >= b
    log_miss = np.where(ok, gammaln(n - k + 1) - gammaln(n - k - b + 1)
                        - gammaln(n + 1) + gammaln(n - b + 1), -np.inf)
    return 1 - np.exp(log_miss)


def detection(obs: pd.DataFrame, use_s1: bool, bt: int, br: int) -> np.ndarray:
    s1 = obs.S1.to_numpy(bool) if use_s1 else np.zeros(len(obs), bool)
    hit = obs[f"hits_{bt}"].to_numpy() > 0 if bt > 0 else np.zeros(len(obs), bool)
    n = obs.n_quotes.to_numpy() - bt
    pr = p_random(n, obs.k_differing.to_numpy(), br) if br > 0 else np.zeros(len(obs))
    return np.where(s1 | hit, 1.0, pr)


def designs():
    for use_s1 in (False, True):
        for bt in BT_GRID:
            for br in BR_GRID:
                yield use_s1, bt, br


def loss_table(obs: pd.DataFrame, w: np.ndarray, power: int = 1,
               equal_expected: bool = False) -> pd.DataFrame:
    """Expected undetected loss per fault, E_f[(1 - P) g(D)], for every design.

    power=1: g(D) = D (base model). power=2: g(D) = D^2 / D_bar, D_bar the w-weighted mean.
    power=2, equal_expected=True: g(D) = D^2 * D_bar / E[D^2], so that E[g(D)] = D_bar.
    """
    d = obs.decision_changed_quotes.to_numpy(float)
    w = w / w.sum()
    if power == 2:
        d_bar = float((w * d).sum())
        d = d ** 2 * (d_bar / float((w * d ** 2).sum()) if equal_expected else 1 / d_bar)
    elif power != 1 or equal_expected:
        raise ValueError("power must be 1 or 2; equal_expected needs power 2")
    rows = [{"use_s1": u, "bt": bt, "br": br,
             "loss": float((w * (1 - detection(obs, u, bt, br)) * d).sum())}
            for u, bt, br in designs()]
    return pd.DataFrame(rows)


def optimum(table: pd.DataFrame, lam: float, c1: float) -> pd.Series:
    cost = c1 * table.use_s1 + table.bt + table.br + lam * table.loss
    return table.assign(cost=cost).loc[cost.idxmin()]


def _compare(tab_lin: pd.DataFrame, tab_alt: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for c1 in C1_GRID:
        for lam in LAM_GRID:
            o = {1: optimum(tab_lin, lam, c1), 2: optimum(tab_alt, lam, c1)}
            q_at_lin = tab_alt[(tab_alt.use_s1 == o[1].use_s1) & (tab_alt.bt == o[1].bt)
                               & (tab_alt.br == o[1].br)].iloc[0]
            cost_lin_under_q = c1 * o[1].use_s1 + o[1].bt + o[1].br + lam * q_at_lin.loss
            rows.append({"c1": c1, "lam": lam,
                         **{f"{k}_lin": v for k, v in {"use_s1": bool(o[1].use_s1),
                            "bt": int(o[1].bt), "br": int(o[1].br)}.items()},
                         **{f"{k}_quad": v for k, v in {"use_s1": bool(o[2].use_s1),
                            "bt": int(o[2].bt), "br": int(o[2].br)}.items()},
                         "cost_quad_opt": float(o[2].cost),
                         "regret_linear_design_under_quad": cost_lin_under_q / o[2].cost - 1})
    sw = pd.DataFrame(rows)
    sw["same_design"] = ((sw.use_s1_lin == sw.use_s1_quad) & (sw.bt_lin == sw.bt_quad)
                         & (sw.br_lin == sw.br_quad))
    sw["same_kind"] = ((sw.use_s1_lin == sw.use_s1_quad) & ((sw.bt_lin > 0) == (sw.bt_quad > 0))
                       & ((sw.br_lin > 0) == (sw.br_quad > 0)))
    sw["regret_abs_linear_design_under_quad"] = (sw.regret_linear_design_under_quad
                                                 * sw.cost_quad_opt)
    sw["spend_lin"] = sw.use_s1_lin * sw.c1 + sw.bt_lin + sw.br_lin
    sw["spend_quad"] = sw.use_s1_quad * sw.c1 + sw.bt_quad + sw.br_quad
    return sw


def _summary(sw: pd.DataFrame) -> dict:
    diff = sw[~sw.same_design]
    return {"cells": len(sw), "same_design": int(sw.same_design.sum()),
            "same_kind": int(sw.same_kind.sum()),
            "differing_cells_less_spend": int((diff.spend_quad < diff.spend_lin).sum()),
            "differing_cells_more_spend": int((diff.spend_quad > diff.spend_lin).sum()),
            "s1_dropped": int((sw.use_s1_lin & ~sw.use_s1_quad).sum()),
            "s1_added": int((~sw.use_s1_lin & sw.use_s1_quad).sum()),
            "median_regret_linear_design": float(sw.regret_linear_design_under_quad.median()),
            "max_regret_linear_design_under_quad": float(sw.regret_linear_design_under_quad.max()),
            "median_abs_regret_quote_units": float(sw.regret_abs_linear_design_under_quad.median()),
            "max_abs_regret_quote_units": float(sw.regret_abs_linear_design_under_quad.max()),
            "cost_quad_opt_at_max_regret": float(
                sw.loc[sw.regret_linear_design_under_quad.idxmax(), "cost_quad_opt"]),
            "targeted_chosen_lin": int((sw.bt_lin > 0).sum()),
            "targeted_chosen_quad": int((sw.bt_quad > 0).sum())}


def quadratic() -> dict:
    """Re-solve the cost sweep with quadratic loss and compare the optimal designs."""
    obs = observations().merge(pd.read_csv(OUT / "budget_hits.csv"), on=["fault_id", "seed"])
    low_share = json.loads((G1 / "analysis.json").read_text())[NATURAL_LOW_SHARE_KEY][
        "low_share_among_valid_draws"]
    w = fault_weights(obs, low_share)
    lin = loss_table(obs, w, 1)
    sw = _compare(lin, loss_table(obs, w, 2))
    sw.to_csv(OUT / "budget_sweep_quadratic.csv", index=False)
    sw_e = _compare(lin, loss_table(obs, w, 2, equal_expected=True))
    sw_e.to_csv(OUT / "budget_sweep_quadratic_equal_expected.csv", index=False)
    wn = w / w.sum()
    d = obs.decision_changed_quotes.to_numpy(float)
    res = {"d_bar": float((wn * d).sum()), "d_sq_mean": float((wn * d ** 2).sum()),
           "kappa": float((wn * d ** 2).sum() / (wn * d).sum() ** 2),
           **_summary(sw), "equal_expected": _summary(sw_e)}
    (OUT / "budget_quadratic.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    return res


# --- closed form -----------------------------------------------------------------
def b_star(lam: float, miss: float, d: float, p: float) -> float:
    """Cost-minimising random sample for one fault class (binomial approximation)."""
    a = -np.log1p(-p)
    arg = lam * miss * d * a
    return float(np.log(arg) / a) if arg > 1 else 0.0


# --- analyses --------------------------------------------------------------------
def solve() -> dict:
    obs = observations().merge(pd.read_csv(OUT / "budget_hits.csv"), on=["fault_id", "seed"])
    low_share = json.loads((G1 / "analysis.json").read_text())[NATURAL_LOW_SHARE_KEY][
        "low_share_among_valid_draws"]
    res = {"low_share_natural": low_share, "units": "cost of inspecting one quote = 1"}

    # 1. cost sweep on all seeds, natural mix
    tab = loss_table(obs, fault_weights(obs, low_share))
    tab.to_csv(OUT / "budget_loss_table.csv", index=False)
    sweep = []
    for c1 in C1_GRID:
        for lam in LAM_GRID:
            o = optimum(tab, lam, c1)
            base = {}
            for name, (u, bt, br) in {"S1_only": (True, 0, 0), "S1_R50": (True, 0, 50),
                                      "S1_T50": (True, 50, 0)}.items():
                r = tab[(tab.use_s1 == u) & (tab.bt == bt) & (tab.br == br)].iloc[0]
                base[name] = c1 * u + bt + br + lam * r.loss
            sweep.append({"c1": c1, "lam": lam, "opt_use_s1": bool(o.use_s1),
                          "opt_bt": int(o.bt), "opt_br": int(o.br), "opt_cost": o.cost,
                          **{f"cost_{k}": v for k, v in base.items()}})
    sweep = pd.DataFrame(sweep)
    sweep.to_csv(OUT / "budget_sweep.csv", index=False)
    res["sweep"] = sweep.to_dict(orient="records")

    # 2. leave-one-seed-out: choose on four seeds, evaluate on the fifth
    loso = []
    for held in sorted(obs.seed.unique()):
        tr, te = obs[obs.seed != held], obs[obs.seed == held]
        t_tr = loss_table(tr, fault_weights(tr, low_share))
        t_te = loss_table(te, fault_weights(te, low_share))
        for c1 in [50.0, 200.0]:
            for lam in [0.1, 1.0, 10.0]:
                o = optimum(t_tr, lam, c1)
                pick = t_te[(t_te.use_s1 == o.use_s1) & (t_te.bt == o.bt) & (t_te.br == o.br)].iloc[0]
                oracle = optimum(t_te, lam, c1)
                fixed = {}
                for name, (u, bt, br) in {"S1_R50": (True, 0, 50), "S1_T50": (True, 50, 0)}.items():
                    r = t_te[(t_te.use_s1 == u) & (t_te.bt == bt) & (t_te.br == br)].iloc[0]
                    fixed[name] = c1 * u + bt + br + lam * r.loss
                loso.append({"held_out_seed": int(held), "c1": c1, "lam": lam,
                             "chosen": f"S1={bool(o.use_s1)} BT={int(o.bt)} BR={int(o.br)}",
                             "cost_chosen": c1 * o.use_s1 + o.bt + o.br + lam * pick.loss,
                             "cost_oracle": oracle.cost, **{f"cost_{k}": v for k, v in fixed.items()}})
    loso = pd.DataFrame(loso)
    loso["regret_chosen"] = loso.cost_chosen / loso.cost_oracle - 1
    loso["regret_S1_R50"] = loso.cost_S1_R50 / loso.cost_oracle - 1
    loso["regret_S1_T50"] = loso.cost_S1_T50 / loso.cost_oracle - 1
    loso.to_csv(OUT / "budget_loso.csv", index=False)
    res["loso_mean_regret"] = (loso.groupby(["c1", "lam"])
                               [["regret_chosen", "regret_S1_R50", "regret_S1_T50"]]
                               .mean().reset_index().to_dict(orient="records"))

    # 3. closed form vs numeric, random sampling after S1, one class at a time
    cf = []
    for stratum, sub in obs.groupby("stratum"):
        miss = sub[~sub.S1.astype(bool)]
        p = float((miss.k_differing / miss.n_quotes).median())
        d = float(miss.decision_changed_quotes.median())
        for lam in [0.1, 1.0, 10.0, 100.0]:
            t = loss_table(miss, np.ones(len(miss)))
            t = t[t.use_s1 & (t.bt == 0)]
            num = t.assign(cost=t.br + lam * t.loss).sort_values("cost").iloc[0]
            cf.append({"stratum": stratum, "lam": lam, "median_p_missed": p,
                       "median_D_missed": d, "B_star_closed_form": b_star(lam, 1.0, d, p),
                       "B_numeric_on_grid": int(num.br)})
    res["closed_form_check"] = cf
    (OUT / "budget_model.json").write_text(json.dumps(res, indent=2, default=float),
                                           encoding="utf-8")
    return res


if __name__ == "__main__":
    if sys.argv[1:] == ["hits"]:
        hits_table()
    elif sys.argv[1:] == ["quadratic"]:
        print(json.dumps(quadratic(), indent=2))
    elif sys.argv[1:] == ["solve"]:
        r = solve()
        print(json.dumps({k: r[k] for k in ["low_share_natural", "loso_mean_regret",
                                            "closed_form_check"]}, indent=2, default=float))
    else:
        sys.exit(__doc__)
