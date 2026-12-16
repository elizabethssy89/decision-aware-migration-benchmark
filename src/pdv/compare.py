"""Quote-level comparison between any two engine outputs."""
from __future__ import annotations

import pandas as pd

from pdv.io import DECISION_COLUMNS, MONEY_COLUMNS, QUOTE_COLUMNS


def diff_quotes(a: pd.DataFrame, b: pd.DataFrame, cent_tol: float = 0.005) -> pd.DataFrame:
    """Per-service, per-column mismatch flags (outer join on service_id).

    Money columns mismatch when they differ by >= 1 cent or when exactly one is null.
    Adds `missing_in_a`, `missing_in_b`, `any_diff` and `decision_diff`.
    """
    m = a.merge(b, on="service_id", how="outer", suffixes=("_a", "_b"), indicator=True)
    out = pd.DataFrame({"service_id": m.service_id})
    out["missing_in_a"] = m["_merge"] == "right_only"
    out["missing_in_b"] = m["_merge"] == "left_only"
    for col in QUOTE_COLUMNS[1:]:
        x, y = m[f"{col}_a"], m[f"{col}_b"]
        null_mismatch = x.isna() != y.isna()
        if col in MONEY_COLUMNS:
            val = (x.astype(float) - y.astype(float)).abs() > cent_tol
        else:
            val = x.astype(object) != y.astype(object)
        out[col] = (null_mismatch | (val.fillna(False) & x.notna() & y.notna())).astype(bool)
    flag_cols = QUOTE_COLUMNS[1:] + ["missing_in_a", "missing_in_b"]
    out["any_diff"] = out[flag_cols].any(axis=1)
    out["decision_diff"] = out[DECISION_COLUMNS + ["final_price", "missing_in_a",
                                                   "missing_in_b"]].any(axis=1)
    out["price_delta"] = (m["final_price_b"].astype(float) - m["final_price_a"].astype(float))
    return out.sort_values("service_id").reset_index(drop=True)


def summarize(d: pd.DataFrame) -> dict:
    cols = QUOTE_COLUMNS[1:] + ["missing_in_a", "missing_in_b"]
    return {"rows": len(d), "rows_any_diff": int(d.any_diff.sum()),
            "rows_decision_diff": int(d.decision_diff.sum()),
            **{c: int(d[c].sum()) for c in cols if d[c].sum()}}
