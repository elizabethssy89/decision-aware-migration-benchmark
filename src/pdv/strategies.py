"""Validation strategies S1-S3 (docs/preregistration.md section 6).

Every strategy compares the new system's output with the ledger-adjusted legacy
output (legacy run with known defects L1, L2 switched off).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from pdv import risk
from pdv.io import MONEY_COLUMNS, QUOTE_COLUMNS, load_raw

S1_REL_TOL = 0.001          # 0.1% relative tolerance on sums
S1_EXACT_ABS_TOL = 0.005    # sensitivity analysis: "exact" up to half a cent
S2_REPLICATES = 200
S2_SEED = 540


def market_of_service(raw: dict[str, pd.DataFrame] | None = None) -> pd.Series:
    raw = raw or load_raw()
    m = raw["services"][["service_id", "customer_id"]].merge(
        raw["customers"][["customer_id", "market_id"]], on="customer_id")
    return m.set_index("service_id").market_id


# --- S1: data-level reconciliation ---------------------------------------------
def s1_checks(ref: pd.DataFrame, out: pd.DataFrame, failing_dbt_tests: int,
              markets: pd.Series, exact: bool = False) -> pd.DataFrame:
    """Return one row per check with `passed`. The suite is fixed by the protocol."""
    checks = []

    def count(name, a, b):
        checks.append({"check": name, "ref": a, "new": b, "passed": a == b})

    def total(name, a, b):
        if exact:
            ok = abs(a - b) < S1_EXACT_ABS_TOL
        else:
            ok = abs(a - b) <= S1_REL_TOL * abs(a) if a != 0 else abs(b) < S1_EXACT_ABS_TOL
        checks.append({"check": name, "ref": a, "new": b, "passed": bool(ok)})

    count("row_count", len(ref), len(out))
    for status in ["PRICED", "UNPRICEABLE"]:
        count(f"status_count:{status}", int((ref.quote_status == status).sum()),
              int((out.quote_status == status).sum()))
    for col in QUOTE_COLUMNS[1:]:
        count(f"null_count:{col}", int(ref[col].isna().sum()), int(out[col].isna().sum()))
    count("distinct_service_id", ref.service_id.nunique(), out.service_id.nunique())
    rm, om = ref.service_id.map(markets), out.service_id.map(markets)
    for col in MONEY_COLUMNS:
        total(f"sum:{col}", float(ref[col].sum()), float(out[col].sum()))
        rs, os_ = ref[col].groupby(rm).sum(), out[col].groupby(om).sum()
        for mkt in sorted(markets.unique()):
            total(f"sum:{col}:{mkt}", float(rs.get(mkt, 0.0)), float(os_.get(mkt, 0.0)))
    checks.append({"check": "dbt_schema_tests", "ref": 0, "new": failing_dbt_tests,
                   "passed": failing_dbt_tests == 0})
    return pd.DataFrame(checks)


# --- S2b: random quote sample; S3: decision-risk selection ----------------------
def s2_samples(universe: list[str], budgets: list[int] = risk.BUDGETS,
               replicates: int = S2_REPLICATES, seed: int = S2_SEED) -> dict[int, np.ndarray]:
    """Common random numbers: the same 200 samples per budget are used for every fault."""
    rng = np.random.default_rng(seed)
    ids = np.array(sorted(universe))
    return {b: np.array([rng.choice(len(ids), size=b, replace=False)
                         for _ in range(replicates)]) for b in budgets}


def s3_selections(scored: pd.DataFrame, budgets: list[int] = risk.BUDGETS) -> dict[int, list[str]]:
    return {b: risk.select(scored, b) for b in budgets}


def detects(affected_ids: set[str], inspected) -> bool:
    return any(s in affected_ids for s in inspected)
