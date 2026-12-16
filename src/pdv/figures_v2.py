"""v2 paper figures (static, light mode for print), from the confirmatory results in
results/v2/G1. Not part of the v2 freeze; it only reads frozen outputs.

python -m pdv.figures_v2
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from scipy import stats

from pdv.figures import FIG_DIR, GRID, INK, INK2, MUTED, S1_C, S2_C, S3_C, _save, plt
from pdv.io import ROOT

G1 = ROOT / "results" / "v2" / "G1"
BUDGETS = [25, 50, 100, 250, 500]
SESOI = 0.02


def _per_fault() -> pd.DataFrame:
    return pd.read_csv(G1 / "per_fault.csv")


def _mean_ci(x: np.ndarray) -> tuple[float, float, float]:
    x = np.asarray(x, float)
    m, se = x.mean(), x.std(ddof=1) / np.sqrt(len(x))
    h = stats.t.ppf(0.975, len(x) - 1) * se
    return m, m - h, m + h


def fig5_budget_curves(pf: pd.DataFrame):
    """Mean detection by budget, per incidence stratum."""
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.0), sharey=True)
    series = [("S1orS3", "S1 ∪ S3", S3_C, "-"), ("S1orS2b", "S1 ∪ S2b", S2_C, "-"),
              ("S3", "S3 alone", S3_C, ":"), ("S2b_exact", "S2b alone", S2_C, ":")]
    for ax, cls, title in [(axes[0], "low", "Low incidence (< 2% of quotes), n = 200"),
                           (axes[1], "high", "High incidence, n = 200")]:
        sub = pf[pf.incidence_class == cls]
        for col, label, color, ls in series:
            y = [sub[f"{col}_{b}"].mean() for b in BUDGETS]
            ax.plot(BUDGETS, y, color=color, ls=ls, lw=2, marker="o", ms=4, label=label)
        ax.axhline(sub.S1.mean(), color=S1_C, lw=2, label="S1 alone")
        ax.axvline(50, color=MUTED, lw=0.8, ls="--")
        ax.set_xscale("log")
        ax.set_xticks(BUDGETS, [str(b) for b in BUDGETS])
        ax.minorticks_off()
        ax.set_ylim(0, 1.02)
        ax.set_title(title, fontsize=9, color=INK, loc="left")
        ax.set_xlabel("Quotes inspected (B)")
    axes[0].set_ylabel("Mean detection probability")
    axes[0].text(52, 0.03, "primary B = 50", color=INK2, fontsize=7.5)
    axes[1].legend(loc="lower right", fontsize=7.5)
    _save(fig, "fig5_v2_budget_curves")
    plt.close(fig)


def fig6_delta_forest(pf: pd.DataFrame, analysis: dict):
    """Estimates of the mean detection difference, with the ±SESOI equivalence band."""
    p1, s2h = analysis["P1"], analysis["secondary"]["S2h"]
    expl = analysis["exploratory"]["S3_vs_S2b_alone"]
    rows = [("P1: S1∪S3 − S1∪S2b, B = 50 (primary)", p1["mean_delta"], *p1["ci95"], True)]
    for cls, name in [("low", "low incidence"), ("high", "high incidence")]:
        m, lo, hi = _mean_ci(pf.loc[pf.incidence_class == cls, "delta_50"])
        rows.append((f"   {name} stratum", m, lo, hi, False))
    rows += [("S2h: same, B = 100", s2h["mean_delta"], *s2h["ci95"], False),
             ("Exploratory: S3 − S2b alone, B = 50", expl["mean_delta"], *expl["ci95"], False)]
    fig, ax = plt.subplots(figsize=(7.2, 2.6))
    ax.axvspan(-SESOI, SESOI, color=GRID, alpha=0.8, lw=0)
    ax.axvline(0, color=MUTED, lw=1)
    y = np.arange(len(rows))[::-1]
    for yi, (label, m, lo, hi, primary) in zip(y, rows):
        color = S3_C if primary else INK2
        ax.plot([lo, hi], [yi, yi], color=color, lw=2, solid_capstyle="round")
        ax.plot(m, yi, "o", color=color, ms=7 if primary else 5)
        ax.text(0.075, yi, f"{m:+.4f} [{lo:+.3f}, {hi:+.3f}]", va="center", fontsize=7.5,
                color=INK2)
    ax.set_yticks(y, [r[0] for r in rows])
    ax.grid(axis="y", visible=False)
    ax.set_xlim(-0.06, 0.07)
    ax.set_xlabel("Mean difference in detection probability (95% CI); "
                  "shaded: equivalence range ±0.02")
    _save(fig, "fig6_v2_delta_forest")
    plt.close(fig)


def fig7_where_s3_wins(pf: pd.DataFrame):
    """Exploratory: S3 − S2b (alone, B = 50) split by whether S1 detects the fault."""
    pf = pf.assign(d=pf.S3_50 - pf.S2b_exact_50, s1=np.where(pf.S1 >= 0.5, "S1 detects",
                                                              "S1 misses"))
    fig, ax = plt.subplots(figsize=(5.2, 2.8))
    groups = [("low", "Low incidence"), ("high", "High incidence")]
    width, gap = 0.36, 0.02
    for i, (s1, color) in enumerate([("S1 detects", MUTED), ("S1 misses", S3_C)]):
        for j, (cls, _) in enumerate(groups):
            sub = pf[(pf.incidence_class == cls) & (pf.s1 == s1)].d
            m, lo, hi = _mean_ci(sub)
            x = j + (i - 0.5) * (width + gap)
            ax.bar(x, m, width, color=color, label=s1 if j == 0 else None)
            ax.plot([x, x], [lo, hi], color=INK, lw=1)
            ax.text(x, hi + 0.008, f"n = {len(sub)}", ha="center", va="bottom",
                    fontsize=7, color=INK2)
    ax.set_axisbelow(True)
    ax.axhline(0, color=INK2, lw=0.8)
    ax.set_xticks(range(len(groups)), [g[1] for g in groups])
    ax.grid(axis="x", visible=False)
    ax.set_ylabel("Mean S3 − S2b detection (95% CI)")
    ax.legend(loc="upper right", fontsize=7.5)
    _save(fig, "fig7_v2_where_s3_wins")
    plt.close(fig)


def fig8_budget_model():
    """Exploratory budget model: excess cost of fixed designs, and the optimal design."""
    path = ROOT / "results" / "v2" / "exploratory" / "budget_sweep.csv"
    if not path.exists():
        return
    s = pd.read_csv(path)
    s = s[s.c1 == 50.0]
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 2.9))
    ax = axes[0]
    for col, label, color, ls in [("cost_S1_only", "S1 only", S1_C, "-"),
                                  ("cost_S1_R50", "S1 + 50 random", S2_C, "-"),
                                  ("cost_S1_T50", "S1 + 50 risk-ranked", S3_C, "--")]:
        ax.plot(s.lam, s[col] / s.opt_cost, color=color, ls=ls, lw=2, label=label)
    ax.axhline(1, color=MUTED, lw=1)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("Λ: loss per undetected decision change × faults per migration")
    ax.set_ylabel("Cost relative to the optimal design")
    ax.legend(fontsize=7.5, loc="upper right")
    ax.set_title("Fixed designs, c₁ = 50", fontsize=9, loc="left", color=INK)
    ax = axes[1]
    ax.step(s.lam, s.opt_br, where="mid", color=S2_C, lw=2, label="random quotes B_R")
    ax.step(s.lam, s.opt_bt, where="mid", color=S3_C, lw=2, label="risk-ranked quotes B_T")
    on = s[s.opt_use_s1]
    if len(on):
        ax.axvspan(on.lam.min(), s.lam.max(), color=GRID, alpha=0.8, lw=0)
        ax.text(on.lam.min() * 1.1, ax.get_ylim()[1] * 0.92, "S1 used", fontsize=7.5,
                color=INK2, va="top")
    ax.set_xscale("log")
    ax.set_xlabel("Λ")
    ax.set_ylabel("Quotes inspected")
    ax.legend(fontsize=7.5, loc="upper left")
    ax.set_title("Optimal design, c₁ = 50", fontsize=9, loc="left", color=INK)
    fig.tight_layout()
    _save(fig, "fig8_v2_budget_model")
    plt.close(fig)


def main():
    pf = _per_fault()
    analysis = json.loads((G1 / "analysis.json").read_text(encoding="utf-8"))
    fig5_budget_curves(pf)
    fig6_delta_forest(pf, analysis)
    fig7_where_s3_wins(pf)
    fig8_budget_model()
    print("written:", sorted(p.name for p in FIG_DIR.glob("fig[5-8]_v2_*.png")))


if __name__ == "__main__":
    main()
