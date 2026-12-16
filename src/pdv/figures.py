"""Paper figures (static, light mode for print). Run after pdv.experiment and
pdv.explanatory.

python -m pdv.figures
"""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

from pdv import explanatory, risk  # noqa: E402
from pdv.io import ROOT  # noqa: E402

FIG_DIR = ROOT / "figures"
RESULTS_DIR = ROOT / "results"

# Reference palette, light mode. Strategy colors follow the entity in every figure.
S3_C, S2_C, S1_C = "#2a78d6", "#eb6834", "#1baf7a"
INK, INK2, MUTED, GRID, SURFACE = "#0b0b0b", "#52514e", "#8a8984", "#e6e5e1", "#fcfcfb"
THEORY = {25: "#b9cde6", 100: "#6f95c4", 500: "#2f4f7a"}   # one hue, light -> dark

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": MUTED,
    "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
    "grid.color": GRID, "grid.linewidth": 0.6, "figure.facecolor": SURFACE,
    "axes.facecolor": SURFACE, "legend.frameon": False, "text.color": INK,
})


def _save(fig, name: str):
    FIG_DIR.mkdir(exist_ok=True)
    for ext in ["png", "svg"]:
        fig.savefig(FIG_DIR / f"{name}.{ext}", dpi=200, bbox_inches="tight")
    plt.close(fig)


# --- Figure 1: framework ------------------------------------------------------------
def fig_framework():
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    ax.set_axis_off()
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 5)

    def box(x, y, w, h, text, edge=MUTED, weight="normal"):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12",
                                    fc="white", ec=edge, lw=1.2))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=8.5,
                color=INK, weight=weight, linespacing=1.3)

    def arrow(a, b, color=MUTED):
        ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=10, lw=1.1,
                                     color=color, shrinkA=2, shrinkB=2))

    box(0.1, 3.7, 2.2, 0.9, "Rule specification\n(14 steps)", weight="bold")
    box(0.1, 2.05, 2.2, 0.9, "Synthetic data\n5,964 quotes (SYN-)")
    box(3.0, 3.7, 2.1, 0.9, "Exact oracle\n(rule correctness)")
    box(3.0, 2.3, 2.1, 0.9, "Legacy engine\nSQL + float + VBA")
    box(3.0, 0.9, 2.1, 0.9, "New engine\ndbt (+ injected fault)")
    box(5.8, 2.3, 1.9, 0.9, "Change ledger\nL1-L2, IC-1, IC-2")
    box(5.8, 0.9, 1.9, 0.9, "Reference quotes\n(ledger-adjusted)")
    for i, (lbl, c) in enumerate([("S1 data-level\nreconciliation", S1_C),
                                  ("S2 random\nquote sample", S2_C),
                                  ("S3 risk-ranked\nquote sample", S3_C)]):
        box(8.3, 3.3 - i * 1.15, 1.65, 0.9, lbl, edge=c)

    arrow((2.3, 4.15), (3.0, 4.15))
    arrow((2.3, 2.5), (3.0, 2.75))
    arrow((2.3, 2.3), (3.0, 1.35))
    arrow((4.05, 3.7), (4.05, 3.2))
    ax.text(4.15, 3.45, "checks", fontsize=7, color=INK2, va="center")
    arrow((5.1, 2.75), (5.8, 2.75))
    arrow((6.75, 2.3), (6.75, 1.8))
    arrow((5.1, 1.35), (5.8, 1.35))
    for i in range(3):
        arrow((7.7, 1.35), (8.3, 3.75 - i * 1.15))
    ax.text(4.05, 0.45, "Migration consistency = new vs ledger-adjusted legacy;\n"
                        "rule correctness = legacy vs oracle", ha="center", va="center",
            fontsize=7.5, color=INK2)
    _save(fig, "fig1_framework")


# --- Figure 2: detection vs incidence -----------------------------------------------
LABELLED = {"F3": "F3", "B2": "B2, X62", "F2": "F2", "C1": "C1", "X22": "X22"}


def fig_detection_vs_incidence(budget: int = 100):
    det = pd.read_csv(RESULTS_DIR / "strategy_detection.csv")
    det = det[det.decision_changed_quotes > 0]
    n = explanatory.N_QUOTES
    fig, ax = plt.subplots(figsize=(7.2, 4.0))
    k = np.unique(np.round(np.logspace(0, np.log10(n), 400)).astype(int))
    for b, c in THEORY.items():
        ax.plot(k / n, explanatory.p_detect_random(k, b), color=c, lw=2, zorder=1)
        j = np.searchsorted(explanatory.p_detect_random(k, b), 0.5)
        ax.text(k[j] / n * 1.15, 0.47, f"B = {b}", color=INK2, fontsize=7.5, ha="left")
    x = det.affected_quotes / n
    # jitter S3 outcomes off the 0/1 lines so they do not hide the theory curves
    s3 = det[f"S3_{budget}"].astype(bool)
    ax.scatter(x, det[f"S2b_p_{budget}"], s=30, color=S2_C, edgecolor=SURFACE, lw=1,
               zorder=3, label=f"S2 random, simulated (B = {budget})")
    ax.scatter(x[s3], np.full(s3.sum(), 1.06), marker="D", s=26, color=S3_C,
               edgecolor=SURFACE, lw=1, zorder=3)
    ax.scatter(x[~s3], np.full((~s3).sum(), -0.06), marker="D", s=26, facecolor=SURFACE,
               edgecolor=S3_C, lw=1.4, zorder=3)
    for _, r in det[det.fault_id.isin(LABELLED)].iterrows():
        ax.annotate(LABELLED[r.fault_id], (r.affected_quotes / n, r[f"S2b_p_{budget}"]),
                    xytext=(4, 4), textcoords="offset points", fontsize=7, color=INK2)
    ax.axvspan(1 / n * 0.8, explanatory.LOW_INCIDENCE_SHARE, color=GRID, alpha=0.45, lw=0,
               zorder=0)
    ax.text(0.0006, 0.8, "low incidence\n(< 2% of quotes)", fontsize=7.5, color=INK2,
            ha="center")
    ax.set_xscale("log")
    ax.set_xlim(1 / n * 0.8, 1.15)
    ax.set_ylim(-0.12, 1.12)
    ax.set_yticks([0, 0.25, 0.5, 0.75, 1])
    ax.set_xlabel("Share of quotes affected by the fault (log scale)")
    ax.set_ylabel("Probability of detection")
    ticks = [0.0002, 0.001, 0.01, 0.1, 1.0]
    ax.set_xticks(ticks)
    ax.set_xticklabels(["0.02%", "0.1%", "1%", "10%", "100%"])
    ax.minorticks_off()
    handles = [
        Line2D([], [], color=THEORY[100], lw=2, label="Random sampling, theory"),
        Line2D([], [], marker="o", ls="", color=S2_C, label=f"S2 random, simulated (B = {budget})"),
        Line2D([], [], marker="D", ls="", color=S3_C, label=f"S3 detected (top band, B = {budget})"),
        Line2D([], [], marker="D", ls="", mfc=SURFACE, mec=S3_C, label="S3 missed (bottom band)"),
    ]
    ax.legend(handles=handles, loc="lower right", fontsize=7.5)
    ax.set_title("Detection depends on how many quotes a fault touches",
                 loc="left", fontsize=10, color=INK)
    _save(fig, "fig2_detection_vs_incidence")


# --- Figure 3: budget curves --------------------------------------------------------
def fig_budget_curves():
    det = pd.read_csv(RESULTS_DIR / "strategy_detection.csv")
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.2), sharey=True)
    for ax, s, title in zip(axes, ["hand", "blind"], ["Hand-written faults (24)",
                                                     "Blind mutants (34)"]):
        d = det[det.set == s]
        bs = risk.BUDGETS
        s1 = np.full(len(bs), d.S1.mean())
        s2 = [d[f"S2b_p_{b}"].mean() for b in bs]
        s3 = [d[f"S3_{b}"].mean() for b in bs]
        u3 = [(d.S1 | d[f"S3_{b}"]).mean() for b in bs]
        u2 = [(d.S1 + (~d.S1) * d[f"S2b_p_{b}"]).mean() for b in bs]
        series = [("S1", s1, S1_C, "-"), ("S2", s2, S2_C, "-"), ("S3", s3, S3_C, "-"),
                  ("S1 + S2", u2, S2_C, "--"), ("S1 + S3", u3, S3_C, "--")]
        for name, y, c, ls in series:
            ax.plot(bs, y, color=c, ls=ls, lw=2, marker="o", ms=4,
                    mec=SURFACE, label=name)
        ax.set_xscale("log")
        ax.set_xticks(bs)
        ax.set_xticklabels([str(b) for b in bs])
        ax.minorticks_off()
        ax.set_title(title, loc="left", fontsize=9, color=INK)
        ax.set_xlabel("Quotes inspected (B)")
        ax.set_ylim(0.7, 1.02)
    axes[0].set_ylabel("Mean detection rate")
    axes[1].legend(loc="lower right", fontsize=7.5, ncol=2)
    _save(fig, "fig3_budget_curves")


# --- Figure 4: observability matrix --------------------------------------------------
def fig_observability():
    det = pd.read_csv(RESULTS_DIR / "strategy_detection.csv")
    det = det[det.decision_changed_quotes > 0].copy()
    det["inc"] = np.where(det.affected_quotes < explanatory.LOW_INCIDENCE_SHARE
                          * explanatory.N_QUOTES, "low", "high")
    det["vis"] = det.apply(explanatory.visibility, axis=1)
    cols = [("visible_to_S1", "Visible in totals,\ncounts or tests"),
            ("below_tolerance", "Price change below\nS1 tolerance"),
            ("decision_only", "Decision changes,\nprice unchanged")]
    rows = [("high", "Affects ≥ 2%\nof quotes"), ("low", "Affects < 2%\nof quotes")]
    fig, ax = plt.subplots(figsize=(7.2, 3.3))
    ax.set_axis_off()
    ax.set_xlim(0, 3.6)
    ax.set_ylim(0, 2.5)
    for j, (_, lbl) in enumerate(cols):
        ax.text(0.6 + j + 0.5, 2.3, lbl, ha="center", va="center", fontsize=8, color=INK2)
    for i, (key, lbl) in enumerate(rows):
        y0 = 1.1 - i * 1.05
        ax.text(0.3, y0 + 0.5, lbl, ha="center", va="center", fontsize=8, color=INK2)
        for j, (vkey, _) in enumerate(cols):
            d = det[(det.inc == key) & (det.vis == vkey)]
            hot = key == "low" and vkey == "decision_only"
            ax.add_patch(FancyBboxPatch((0.62 + j, y0 + 0.02), 0.96, 0.96,
                                        boxstyle="round,pad=0,rounding_size=0.04",
                                        fc="#eef3fb" if hot else "white",
                                        ec=S3_C if hot else GRID, lw=1.2))
            if d.empty:
                ax.text(1.1 + j, y0 + 0.5, "none observed", ha="center", va="center",
                        fontsize=7.5, color=MUTED)
                continue
            ids = list(d.fault_id)
            id_text = ", ".join(ids) if len(ids) <= 6 else f"{len(ids)} faults"
            ax.text(1.1 + j, y0 + 0.78, id_text, ha="center", va="center", fontsize=7.5,
                    color=INK, weight="bold")
            stats_text = (f"S1 {d.S1.mean():.0%}\n"
                          f"S2 {d.S2b_p_50.mean():.0%}   S3 {d.S3_50.mean():.0%}\n"
                          f"(n = {len(d)}, B = 50)")
            ax.text(1.1 + j, y0 + 0.38, stats_text, ha="center", va="center", fontsize=7,
                    color=INK2, linespacing=1.35)
    _save(fig, "fig4_observability_matrix")


def run():
    fig_framework()
    fig_detection_vs_incidence()
    fig_budget_curves()
    fig_observability()


if __name__ == "__main__":
    run()
    print("written to", FIG_DIR)
