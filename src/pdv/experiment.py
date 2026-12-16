"""Run S1-S3 over every valid fault and test H1-H4 (preregistration sections 6 and 8).

python -m pdv.experiment
"""
from __future__ import annotations

import json
import math
import time
from collections import deque

import numpy as np
import pandas as pd
from scipy import stats

from pdv import faults, legacy_engine, new_engine, risk, strategies
from pdv.io import ROOT

RESULTS_DIR = ROOT / "results"
H_BUDGET = 100


# --- localization effort (section 8, secondary) --------------------------------
def lineage_bfs_order(manifest_path=ROOT / "build" / "lineage_scan" / "target" / "manifest.json"):
    """Models in breadth-first order walking upstream from fct_quotes (ties by name)."""
    nodes = json.loads(manifest_path.read_text(encoding="utf-8"))["nodes"]
    parents = {n["name"]: sorted(p.split(".")[-1] for p in n["depends_on"]["nodes"]
                                 if p.startswith("model."))
               for n in nodes.values() if n["resource_type"] == "model"}
    order, seen, queue = [], {"fct_quotes"}, deque(["fct_quotes"])
    while queue:
        m = queue.popleft()
        order.append(m)
        for p in parents[m]:
            if p not in seen:
                seen.add(p)
                queue.append(p)
    return order


def mutated_models(fault: dict) -> set[str]:
    out = set()
    for e in fault["edits"]:
        name = e["file"].rsplit("/", 1)[-1].removesuffix(".sql")
        # the only macro is used only by fct_quotes
        out.add("fct_quotes" if e["file"].startswith("macros/") else name)
    return out


def localization_effort(fault: dict, order: list[str]) -> int:
    targets = mutated_models(fault)
    return next(i for i, m in enumerate(order, 1) if m in targets)


# --- statistics -----------------------------------------------------------------
def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return centre - half, centre + half


def mcnemar_exact(a: pd.Series, b: pd.Series) -> dict:
    """Exact McNemar on paired booleans: discordant pairs under Binomial(n, 0.5)."""
    only_a, only_b = int((a & ~b).sum()), int((~a & b).sum())
    n = only_a + only_b
    p = stats.binomtest(only_a, n, 0.5).pvalue if n else 1.0
    return {"only_first": only_a, "only_second": only_b, "p_two_sided": p}


def wilcoxon(x: pd.Series, y: pd.Series) -> dict:
    d = x - y
    nz = int((d != 0).sum())
    if nz == 0:
        return {"nonzero_pairs": 0, "p_two_sided": 1.0, "median_diff": 0.0}
    res = stats.wilcoxon(x, y, zero_method="wilcox", alternative="two-sided")
    return {"nonzero_pairs": nz, "statistic": float(res.statistic),
            "p_two_sided": float(res.pvalue), "median_diff": float(d.median())}


# --- main experiment ------------------------------------------------------------
def run() -> dict:
    t0 = time.perf_counter()
    raw_markets = strategies.market_of_service()
    ref = legacy_engine.price_all(fix_known_defects=True)
    gt = pd.read_csv(faults.RESULTS)
    catalog = {f["id"]: f for f in faults.load_catalog() + faults.load_catalog(faults.BLIND_CATALOG)}
    valid = gt[gt.status == "ok"].reset_index(drop=True)

    t = time.perf_counter()
    scan = json.loads((ROOT / "prereg" / "lineage_scan.json").read_text(encoding="utf-8"))
    scored = risk.build_scores(scan=scan)
    s3_sel = strategies.s3_selections(scored)
    s3_seconds = time.perf_counter() - t
    risk.lineage_scan()  # refresh the manifest used for the lineage walk (unmutated project)
    order = lineage_bfs_order()

    universe = sorted(ref.service_id)
    samples = strategies.s2_samples(universe)
    ids = np.array(universe)

    # false alarms on the unmutated system
    base_q, base_failing = new_engine.run_and_test(ROOT / "build" / "experiment_baseline")
    base_aff = set(faults.effects(ref, base_q).query("affected").service_id)
    false_alarms = {
        "S1": int((~strategies.s1_checks(ref, base_q, len(base_failing), raw_markets).passed).sum()),
        "S1_exact": int((~strategies.s1_checks(ref, base_q, len(base_failing), raw_markets,
                                               exact=True).passed).sum()),
        "S2_S3_affected_quotes": len(base_aff),
    }

    rows, s1_rows = [], []
    for _, g in valid.iterrows():
        fid = g.fault_id
        out = faults.load_fault_quotes(fid)
        aff = set(faults.effects(ref, out).query("affected").service_id)
        failing = int(g.dbt_tests_failing)
        t = time.perf_counter()
        c = strategies.s1_checks(ref, out, failing, raw_markets)
        s1_sec = time.perf_counter() - t
        cx = strategies.s1_checks(ref, out, failing, raw_markets, exact=True)
        failed = c[~c.passed].check
        s1_rows += [{"fault_id": fid, "check": ch} for ch in failed]
        row = {
            "fault_id": fid, "category": g.category, "set": "blind" if fid.startswith("X") else "hand",
            "affected_quotes": int(g.affected_quotes),
            "decision_changed_quotes": int(g.decision_changed_quotes),
            "abs_price_dev": float(g.abs_price_dev),
            "S1": bool(len(failed) > 0), "S1_exact": bool((~cx.passed).any()),
            "S1_failed_checks": int(len(failed)),
            "S1_failed_types": ";".join(sorted({ch.split(":")[0] for ch in failed})),
            "S1_seconds": round(s1_sec, 4),
            "S2a": len(aff) > 0,
            "localization_models": localization_effort(catalog[fid], order),
        }
        aff_mask = np.isin(ids, list(aff))
        for b in risk.BUDGETS:
            row[f"S2b_p_{b}"] = float(aff_mask[samples[b]].any(axis=1).mean())
            row[f"S3_{b}"] = strategies.detects(aff, s3_sel[b])
        rows.append(row)
    det = pd.DataFrame(rows)
    RESULTS_DIR.mkdir(exist_ok=True)
    det.to_csv(RESULTS_DIR / "strategy_detection.csv", index=False)
    pd.DataFrame(s1_rows).to_csv(RESULTS_DIR / "s1_failed_checks.csv", index=False)

    summary = {
        "n_valid_faults": {"hand": int((det.set == "hand").sum()),
                           "blind": int((det.set == "blind").sum())},
        "s1_checks_in_suite": int(len(c)),
        "false_alarms_unmutated": false_alarms,
        "seconds": {"s3_scoring_and_selection_all_budgets": round(s3_seconds, 2),
                    "s1_mean_per_fault": round(float(det.S1_seconds.mean()), 4),
                    "total": None},
        "hypotheses": test_hypotheses(det),
        "budget_curves": budget_curves(det),
    }
    summary["seconds"]["total"] = round(time.perf_counter() - t0, 1)
    (RESULTS_DIR / "hypotheses.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def _paired_at_budget(d: pd.DataFrame, b: int) -> dict:
    s3 = d[f"S3_{b}"].astype(bool)
    p2 = d[f"S2b_p_{b}"]
    s2_major = p2 >= 0.5
    und3 = d.abs_price_dev * (~s3)
    und2 = d.abs_price_dev * (1 - p2)
    return {
        "n_faults": int(len(d)),
        "S3_detected": int(s3.sum()), "S2b_majority_detected": int(s2_major.sum()),
        "S3_mean_detection": float(s3.mean()), "S2b_mean_detection_prob": float(p2.mean()),
        "mcnemar_S3_vs_S2b": mcnemar_exact(s3, s2_major),
        "undetected_price_dev_S3": round(float(und3.sum()), 2),
        "undetected_price_dev_S2b_expected": round(float(und2.sum()), 2),
        "undetected_decision_flips_S3": int((d.decision_changed_quotes * (~s3)).sum()),
        "undetected_decision_flips_S2b_expected":
            round(float((d.decision_changed_quotes * (1 - p2)).sum()), 1),
        "wilcoxon_undetected_dev_S3_vs_S2b": wilcoxon(und3, und2),
    }


def test_hypotheses(det: pd.DataFrame) -> dict:
    hand = det[(det.set == "hand") & (det.decision_changed_quotes > 0)]
    blind = det[(det.set == "blind") & (det.decision_changed_quotes > 0)]
    missed = int((~hand.S1).sum())
    lo, hi = wilson(missed, len(hand))
    missed_x = int((~hand.S1_exact).sum())
    return {
        "H1": {"claim": "S1 misses >= 30% of decision-changing hand-written faults",
               "n": int(len(hand)), "missed": missed, "missed_share": missed / len(hand),
               "wilson95": [lo, hi],
               "missed_ids": hand.loc[~hand.S1, "fault_id"].tolist(),
               "sensitivity_exact_tolerance": {"missed": missed_x,
                                               "missed_share": missed_x / len(hand)}},
        "H2_H3": {"claim": f"At B={H_BUDGET}, S3 beats S2b on hand-written faults",
                  **_paired_at_budget(hand, H_BUDGET)},
        "H4": {"claim": f"H2 holds on the blind set (B={H_BUDGET})",
               **_paired_at_budget(blind, H_BUDGET)},
    }


def budget_curves(det: pd.DataFrame) -> list[dict]:
    rows = []
    for s in ["hand", "blind"]:
        d = det[det.set == s]
        for b in risk.BUDGETS:
            rows.append({"set": s, "budget": b,
                         "S3_detection": float(d[f"S3_{b}"].mean()),
                         "S2b_detection": float(d[f"S2b_p_{b}"].mean()),
                         "S1_detection": float(d.S1.mean()),
                         "S3_undetected_dev": round(float((d.abs_price_dev * ~d[f"S3_{b}"].astype(bool)).sum()), 2),
                         "S2b_undetected_dev": round(float((d.abs_price_dev * (1 - d[f"S2b_p_{b}"])).sum()), 2)})
    pd.DataFrame(rows).to_csv(RESULTS_DIR / "budget_curves.csv", index=False)
    return rows


LOW_INCIDENCE_MAX = 120   # exploratory: faults affecting < ~2% of quotes


def exploratory(det: pd.DataFrame) -> pd.DataFrame:
    """Not pre-registered. Combined strategies (S1 run alongside a quote sample) and
    detection restricted to low-incidence faults, where the ceiling effect is absent."""
    rows = []
    for s in ["hand", "blind"]:
        for subset, d in [("all", det[det.set == s]),
                          ("low_incidence", det[(det.set == s)
                                                & (det.affected_quotes <= LOW_INCIDENCE_MAX)])]:
            for b in risk.BUDGETS:
                s3 = d[f"S3_{b}"].astype(bool)
                p2 = d[f"S2b_p_{b}"]
                rows.append({
                    "set": s, "subset": subset, "n_faults": len(d), "budget": b,
                    "S1": d.S1.mean(), "S3": s3.mean(), "S2b": p2.mean(),
                    "S1_or_S3": (d.S1 | s3).mean(),
                    # S1 and the random sample are independent, so P(miss both) multiplies
                    "S1_or_S2b": (d.S1 + (~d.S1) * p2).mean(),
                })
    out = pd.DataFrame(rows)
    out.to_csv(RESULTS_DIR / "exploratory_combined.csv", index=False)
    return out


if __name__ == "__main__":
    s = run()
    print(exploratory(pd.read_csv(RESULTS_DIR / "strategy_detection.csv")).round(3)
          .to_string(index=False))
    print(json.dumps({k: s[k] for k in ["n_valid_faults", "false_alarms_unmutated", "seconds"]}, indent=2))
    print(json.dumps(s["hypotheses"], indent=2))
