"""Decision-risk scoring and budgeted selection (strategy S3).

Implements docs/preregistration.md sections 2-5 exactly. This module is frozen:
see prereg/FREEZE.txt. It may read only raw inputs, legacy outputs and
intermediates, and the unmutated dbt source; it must never import fault code.
"""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

from pdv import legacy_engine
from pdv.io import RAW_DIR, ROOT, load_raw
from pdv.new_engine import DBT_EXE, DBT_PROJECT

FEATURES = ["near_min_charge", "near_large_account", "near_margin_floor", "near_fuel_step",
            "near_rate_change", "week_edge", "multi_period_rate", "null_discount",
            "missing_rate", "unit_conversion", "rare_config"]

FAMILY_WEIGHT = {
    "near_min_charge": 3.0, "near_large_account": 3.0, "near_margin_floor": 3.0,
    "near_fuel_step": 3.0,
    "near_rate_change": 2.0, "week_edge": 2.0, "multi_period_rate": 2.0,
    "null_discount": 2.0, "missing_rate": 2.0,
    "unit_conversion": 1.5, "rare_config": 1.5,
}

LINEAGE_PATH = {
    "near_min_charge": ["fct_quotes", "int_service_costs", "int_service_context"],
    "near_large_account": ["fct_quotes", "int_service_costs", "int_service_context"],
    "near_margin_floor": ["fct_quotes", "int_service_costs", "int_service_context"],
    "near_fuel_step": ["int_fuel_surcharge", "stg_fuel_index"],
    "week_edge": ["int_fuel_surcharge", "stg_fuel_index"],
    "near_rate_change": ["int_service_costs", "stg_disposal_rates"],
    "multi_period_rate": ["int_service_costs", "stg_disposal_rates"],
    "missing_rate": ["int_service_costs", "stg_disposal_rates"],
    "null_discount": ["fct_quotes", "stg_services"],
    "unit_conversion": ["int_service_costs", "int_service_context", "stg_containers"],
    "rare_config": ["int_service_costs", "int_service_context", "stg_containers"],
}

LINEAGE_COEF = 0.05
NO_FEATURE_FLOOR = 0.1
BUDGETS = [25, 50, 100, 250, 500]


def ramp(d, h):
    return np.clip(1 - np.asarray(d, dtype=float) / h, 0, 1)


# --- lineage scan (section 3) -------------------------------------------------
def _strip_comments(sql: str) -> str:
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.S)
    return re.sub(r"--[^\n]*", " ", sql)


def count_risky_constructs(sql: str) -> dict[str, int]:
    s = _strip_comments(sql).lower()
    no_two_char = s.replace("<=", " ").replace(">=", " ").replace("<>", " ")
    return {
        "inequality": s.count("<=") + s.count(">=") + no_two_char.count("<")
                      + no_two_char.count(">"),
        "left_join": len(re.findall(r"\bleft\s+join\b", s)),
        "coalesce": len(re.findall(r"\bcoalesce\s*\(", s)),
        "cast": len(re.findall(r"\bcast\s*\(", s)),
        "division": s.count("/"),
        "round_floor": len(re.findall(r"\b(round|floor)\s*\(", s)),
        "case_when": len(re.findall(r"\bcase\s+when\b", s)),
        "greatest_least": len(re.findall(r"\b(greatest|least)\s*\(", s)),
        "interval": len(re.findall(r"\binterval\b", s)),
    }


def compile_project(project_dir: Path, work_dir: Path) -> Path:
    """Run `dbt compile` and return the directory of compiled model SQL."""
    work_dir.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "PDV_DUCKDB_PATH": str(work_dir / "compile.duckdb"),
           "DBT_SEND_ANONYMOUS_USAGE_STATS": "false"}
    proc = subprocess.run(
        [str(DBT_EXE), "compile", "--project-dir", str(project_dir), "--profiles-dir",
         str(project_dir), "--target-path", str(work_dir / "target"), "--log-path",
         str(work_dir / "logs"), "--quiet"], env=env, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stdout + proc.stderr)
    return work_dir / "target" / "compiled" / "pricing" / "models"


def lineage_scan(project_dir: Path = DBT_PROJECT,
                 work_dir: Path = ROOT / "build" / "lineage_scan") -> dict[str, dict[str, int]]:
    compiled = compile_project(project_dir, work_dir)
    return {p.stem: count_risky_constructs(p.read_text())
            for p in sorted(compiled.rglob("*.sql"))}


def lineage_multipliers(scan: dict[str, dict[str, int]]) -> dict[str, float]:
    totals = {m: sum(c.values()) for m, c in scan.items()}
    return {f: 1 + LINEAGE_COEF * sum(totals[m] for m in path)
            for f, path in LINEAGE_PATH.items()}


# --- features (section 2) -----------------------------------------------------
def compute_features(raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    raw = load_raw(raw_dir)
    k = raw["pricing_constants"].iloc[0]
    li = legacy_engine.intermediates(raw_dir)
    lq = legacy_engine.price_all(raw_dir)[["service_id", "quote_status", "final_price"]]

    svc = (raw["services"]
           .merge(raw["customers"][["customer_id", "market_id", "segment"]], on="customer_id")
           .merge(raw["markets"][["market_id", "disposal_site_id"]], on="market_id")
           .merge(raw["containers"][["container_code", "container_class", "volume_unit"]],
                  on="container_code"))
    df = (svc[["service_id", "quote_date", "material", "segment", "disposal_site_id",
               "container_class", "volume_unit", "discount_pct"]]
          .merge(li[["service_id", "base", "discounted", "subtotal", "fuel_price",
                     "min_monthly_charge"]], on="service_id")
          .merge(lq, on="service_id")
          .sort_values("service_id").reset_index(drop=True))
    qd = pd.to_datetime(df.quote_date)

    f = pd.DataFrame({"service_id": df.service_id})
    f["near_min_charge"] = ramp((df.subtotal - df.min_monthly_charge).abs()
                                / df.min_monthly_charge, 0.10)
    threshold = float(k.large_account_threshold)
    f["near_large_account"] = ramp((df.subtotal - threshold).abs() / threshold, 0.10)
    cm = (df.discounted - df.base) / df.discounted
    f["near_margin_floor"] = ramp((cm - float(k.approval_margin_floor)).abs(), 0.03)
    base, step = float(k.fuel_base_price), float(k.fuel_step)
    pos = (df.fuel_price - base) / step
    f["near_fuel_step"] = ramp((pos - pos.round()).abs() * step, 0.010)

    # F5, F7: distance to the nearest rate-period boundary of the site x material
    rates = raw["disposal_rates"]
    bounds = pd.concat([rates[["disposal_site_id", "material", "effective_from"]]
                        .rename(columns={"effective_from": "b"}),
                        rates[["disposal_site_id", "material", "effective_to"]]
                        .rename(columns={"effective_to": "b"})]).dropna()
    bounds["b"] = pd.to_datetime(bounds.b)
    first = rates.groupby(["disposal_site_id", "material"]).effective_from.min().rename("first")
    bounds = bounds.merge(first, on=["disposal_site_id", "material"])
    bounds = bounds[bounds.b > pd.to_datetime(bounds["first"])]  # ignore the series start
    periods = rates.groupby(["disposal_site_id", "material"]).size().rename("n_periods")
    j = df[["service_id", "disposal_site_id", "material"]].assign(qd=qd)
    near = j.merge(bounds, on=["disposal_site_id", "material"], how="left")
    near["days"] = (near.qd - near.b).abs().dt.days
    min_days = near.groupby("service_id").days.min().reindex(df.service_id).to_numpy()
    f["near_rate_change"] = np.where(np.isnan(min_days), 0, ramp(np.nan_to_num(min_days), 14))
    f["week_edge"] = qd.dt.day_of_week.isin([0, 6]).astype(float).to_numpy()
    n_per = j.merge(periods, on=["disposal_site_id", "material"], how="left").n_periods
    f["multi_period_rate"] = (n_per.fillna(0) > 1).astype(float).to_numpy()

    f["null_discount"] = df.discount_pct.isna().astype(float)
    f["missing_rate"] = (df.quote_status == "UNPRICEABLE").astype(float)
    f["unit_conversion"] = (df.volume_unit == "gal").astype(float)
    combo = df.container_class + "|" + df.material + "|" + df.segment
    share = combo.map(combo.value_counts(normalize=True))
    f["rare_config"] = ramp(share, 0.02)

    # proximity features are undefined for unpriceable quotes
    unpriced = df.quote_status == "UNPRICEABLE"
    for col in ["near_min_charge", "near_large_account", "near_margin_floor"]:
        f.loc[unpriced, col] = 0.0
    f[FEATURES] = f[FEATURES].fillna(0.0)
    f["legacy_final_price"] = df.final_price
    return f


# --- score (section 4) --------------------------------------------------------
def score(features: pd.DataFrame, multipliers: dict[str, float]) -> pd.DataFrame:
    out = features.copy()
    impact = 1 + np.log10(1 + out.legacy_final_price.fillna(0) / 100)
    out["impact"] = impact
    out["risk"] = sum(FAMILY_WEIGHT[c] * multipliers[c] * out[c] for c in FEATURES)
    out["score"] = out.impact * (out.risk + NO_FEATURE_FLOOR)
    return out


# --- selection (section 5) ----------------------------------------------------
def select(scored: pd.DataFrame, budget: int) -> list[str]:
    ranked = scored.sort_values(["score", "service_id"], ascending=[False, True])
    selected: list[str] = []
    taken: set[str] = set()
    coverage_target = math.ceil(budget / 2)
    queues = {c: [s for s in ranked.loc[ranked[c] > 0, "service_id"]] for c in FEATURES}
    pos = dict.fromkeys(FEATURES, 0)
    while len(selected) < coverage_target:
        progressed = False
        for c in FEATURES:
            if len(selected) >= coverage_target:
                break
            q = queues[c]
            while pos[c] < len(q) and q[pos[c]] in taken:
                pos[c] += 1
            if pos[c] < len(q):
                selected.append(q[pos[c]])
                taken.add(q[pos[c]])
                progressed = True
        if not progressed:
            break
    for s in ranked.service_id:
        if len(selected) >= budget:
            break
        if s not in taken:
            selected.append(s)
            taken.add(s)
    return selected


def build_scores(raw_dir: Path = RAW_DIR, scan: dict | None = None) -> pd.DataFrame:
    scan = scan if scan is not None else lineage_scan()
    return score(compute_features(raw_dir), lineage_multipliers(scan))


if __name__ == "__main__":
    scan = lineage_scan()
    out = ROOT / "prereg" / "lineage_scan.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(scan, indent=2))
    s = build_scores(scan=scan)
    print(json.dumps(lineage_multipliers(scan), indent=2))
    print(s[FEATURES].gt(0).mean().round(3).to_string())
    print(s[["impact", "risk", "score"]].describe().round(2))
