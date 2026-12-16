"""v3 paper figures (static, light mode for print), from the confirmatory results in
results/v3/G1v3. Not part of any freeze; it only reads frozen outputs and calls frozen
estimators without changing them.

python -m pdv.figures_v3

Colors follow the entity, as in figures_v2: S3 blue, S2b orange, S1 green, and S3c a
deep magenta chosen for v3. Checked against the other three on the figure surface:
OKLab ΔE ≥ 17.9 for normal vision and under protan, deutan and tritan simulation
(Machado et al., 2009), contrast 7.0:1.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from pdv import experiment_v2 as ex2
from pdv.figures import FIG_DIR, GRID, INK, INK2, MUTED, S1_C, S2_C, S3_C, _save, plt
from pdv.figures_v2 import _mean_ci
from pdv.io import ROOT

G1V3 = ROOT / "results" / "v3" / "G1v3"
V2_G1 = ROOT / "results" / "v2" / "G1"
S3C_C = "#a6195e"
BUDGETS = [10, 25, 50, 100, 250, 500]
SESOI = 0.02


def _per_fault() -> pd.DataFrame:
    return pd.read_csv(G1V3 / "per_fault.csv")


def _stratified_ci(pf: pd.DataFrame, col: str) -> tuple[float, float, float]:
    """The registered stratified estimator and its 95% interval (pdv.experiment_v2)."""
    low = pf.loc[pf.incidence_class == "low", col].to_numpy(float)
    high = pf.loc[pf.incidence_class == "high", col].to_numpy(float)
    m = ex2.strat_moments(low, high)
    lo, hi = ex2._ci(m, 0.95)
    return m["est"], lo, hi


def fig9_budget_curves(pf: pd.DataFrame):
    """Mean detection by budget: with S1 (top) and samples alone (bottom), per stratum."""
    fig, axes = plt.subplots(2, 2, figsize=(7.2, 5.4), sharex=True)
    with_s1 = [("S1orS3c", "S1 ∪ S3c", S3C_C, "-", "s"), ("S1orS2b", "S1 ∪ S2b", S2_C, "-", "o"),
               ("S1orS3", "S1 ∪ S3", S3_C, "--", "^")]
    alone = [("S3c", "S3c", S3C_C, "-", "s"), ("S2b_exact", "S2b", S2_C, "-", "o"),
             ("S3", "S3", S3_C, "--", "^")]
    cols = [("low", "Low incidence (< 2% of quotes), n = 300"), ("high", "High incidence, n = 300")]
    for j, (cls, title) in enumerate(cols):
        sub = pf[pf.incidence_class == cls]
        for i, series in enumerate([with_s1, alone]):
            ax = axes[i, j]
            for col, label, color, ls, mk in series:
                y = [sub[f"{col}_{b}"].mean() for b in BUDGETS]
                ax.plot(BUDGETS, y, color=color, ls=ls, lw=2, marker=mk, ms=4.5, label=label)
            if i == 0:
                ax.axhline(sub.S1.mean(), color=S1_C, lw=2, label="S1 alone")
            ax.axvline(50, color=MUTED, lw=0.8, ls="--")
            ax.set_xscale("log")
            ax.set_xticks(BUDGETS, [str(b) for b in BUDGETS])
            ax.minorticks_off()
            ax.set_ylim(0.5 if i == 0 else 0, 1.01)
            if i == 0:
                ax.set_title(title, fontsize=9, color=INK, loc="left")
            if i == 1:
                ax.set_xlabel("Quotes inspected (B)")
    axes[0, 0].set_ylabel("Detection, with S1")
    axes[1, 0].set_ylabel("Detection, sample alone")
    axes[1, 0].text(52, 0.03, "primary B = 50", color=INK2, fontsize=7.5)
    axes[0, 1].legend(loc="lower right", fontsize=7.5)
    axes[1, 1].legend(loc="lower right", fontsize=7.5)
    fig.tight_layout()
    _save(fig, "fig9_v3_budget_curves")


def fig10_delta_forest(pf: pd.DataFrame, analysis: dict, v2: dict):
    """v3 estimates against the ±SESOI band, with the v2 primary result for reference."""
    h1, rr = analysis["H1"], analysis["ranking_reversal"]
    rows = [("H1: S1∪S3c − S1∪S2b, B = 50 (primary)", h1["mean_delta"], *h1["ci95"], S3C_C, 7)]
    for cls, name in [("low", "low incidence"), ("high", "high incidence")]:
        m, lo, hi = _mean_ci(pf.loc[pf.incidence_class == cls, "deltac_50"])
        rows.append((f"   {name} stratum", m, lo, hi, INK2, 5))
    rows.append(("H3: S1∪S3 − S1∪S2b (v3)", *_stratified_ci(pf, "delta_50"), S3_C, 6))
    p1 = v2["P1"]
    rows.append(("v2 P1: S1∪S3 − S1∪S2b (v2)", p1["mean_delta"], *p1["ci95"], MUTED, 5))
    inc = rr["incremental_S3c_minus_S3"]
    rows.append(("S3c − S3, incremental (pre-specified)", inc["est"], *inc["ci95"], INK2, 5))
    sa = rr["standalone_S3c_minus_S3"]
    rows.append(("S3c − S3, stand-alone (pre-specified)", sa["est"], *sa["ci95"], INK2, 5))
    fig, ax = plt.subplots(figsize=(7.2, 3.1))
    ax.axvspan(-SESOI, SESOI, color=GRID, alpha=0.8, lw=0)
    ax.axvline(0, color=MUTED, lw=1)
    y = np.arange(len(rows))[::-1]
    for yi, (label, m, lo, hi, color, ms) in zip(y, rows):
        ax.plot([lo, hi], [yi, yi], color=color, lw=2, solid_capstyle="round")
        ax.plot(m, yi, "o", color=color, ms=ms)
        ax.text(0.068, yi, f"{m:+.4f} [{lo:+.3f}, {hi:+.3f}]", va="center", fontsize=7.5,
                color=INK2)
    ax.set_yticks(y, [r[0] for r in rows])
    ax.grid(axis="y", visible=False)
    ax.set_xlim(-0.035, 0.065)
    ax.set_xlabel("Mean difference in detection probability (95% CI); "
                  "shaded: equivalence range ±0.02")
    _save(fig, "fig10_v3_delta_forest")


def fig11_blind_spot(pf: pd.DataFrame):
    """Exploratory: sample − S2b detection (alone, B = 50) where S1 misses the fault,
    against the advantage each stratum needs for a gain of 0.02 once S1 is in place,
    SESOI / (1 − π), with π the stratum's S1 detection rate."""
    miss = pf[pf.S1 < 0.5]
    fig, ax = plt.subplots(figsize=(5.6, 3.0))
    groups = [("low", "Low incidence"), ("high", "High incidence")]
    width, gap = 0.36, 0.04
    for i, (col, label, color) in enumerate([("S3_50", "S3", S3_C), ("S3c_50", "S3c", S3C_C)]):
        for j, (cls, _) in enumerate(groups):
            sub = miss[miss.incidence_class == cls]
            m, lo, hi = _mean_ci(sub[col] - sub.S2b_exact_50)
            x = j + (i - 0.5) * (width + gap)
            ax.bar(x, m, width, color=color, label=label if j == 0 else None)
            ax.plot([x, x], [lo, hi], color=INK, lw=1)
    for j, (cls, _) in enumerate(groups):
        pi_s = pf.loc[pf.incidence_class == cls, "S1"].mean()
        need = SESOI / (1 - pi_s)
        ax.plot([j - 0.42, j + 0.42], [need, need], color=INK2, lw=1.2, ls="--")
        ax.text(j, need + 0.005, f"needed for +0.02: {need:.3f} (π = {pi_s:.2f})",
                ha="center", va="bottom", fontsize=7, color=INK2)
    ax.set_axisbelow(True)
    ax.axhline(0, color=INK2, lw=0.8)
    n = [int((miss.incidence_class == cls).sum()) for cls, _ in groups]
    ax.set_xticks(range(len(groups)), [f"{g[1]}\n{k} faults S1 misses" for g, k in zip(groups, n)])
    ax.set_xlim(-0.6, 1.6)
    ax.set_ylim(-0.18, 0.15)
    ax.grid(axis="x", visible=False)
    ax.set_ylabel("Sample − S2b detection where S1 misses\n(mean over faults, 95% CI)")
    ax.legend(loc="lower left", fontsize=7.5)
    _save(fig, "fig11_v3_blind_spot")


def main():
    pf = _per_fault()
    analysis = json.loads((G1V3 / "analysis.json").read_text(encoding="utf-8"))
    v2 = json.loads((V2_G1 / "analysis.json").read_text(encoding="utf-8"))
    fig9_budget_curves(pf)
    fig10_delta_forest(pf, analysis, v2)
    fig11_blind_spot(pf)
    print("written:", sorted(p.name for p in FIG_DIR.glob("fig*_v3_*.png")))


if __name__ == "__main__":
    main()
