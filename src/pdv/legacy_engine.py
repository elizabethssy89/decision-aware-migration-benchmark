"""Legacy engine: stands in for the pre-migration R / VBA / SQL stack.

Structure mirrors a typical legacy pipeline: SQL extracts and lookups (SQLite here),
dataframe calculations in floating point (the R step), and a final pricing macro
(the VBA step). It carries two known defects documented in
docs/legacy_known_defects.md; `fix_known_defects=True` turns them off.
"""
from __future__ import annotations

import math
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

from pdv.io import RAW_DIR, load_raw, normalize_quotes

# --- SQL step: extract and as-of lookups ------------------------------------
EXTRACT_SQL = """
SELECT s.service_id, s.quantity, s.pickups_per_week, s.discount_pct, s.quote_date,
       s.material, c.segment, m.region, m.labor_rate_per_hour, m.min_monthly_charge,
       k.volume_value, k.volume_unit, k.minutes_per_lift, k.monthly_rental,
       mat.density_lb_per_yd3, seg.margin_pct,
       (SELECT r.rate_per_ton FROM disposal_rates r
         WHERE r.disposal_site_id = m.disposal_site_id AND r.material = s.material
           AND r.effective_from <= s.quote_date
           AND (r.effective_to IS NULL OR s.quote_date < r.effective_to)) AS rate_per_ton,
       (SELECT f.price_per_gal FROM fuel_index f
         WHERE f.region = m.region AND f.week_start <= s.quote_date
           AND s.quote_date < date(f.week_start, '+7 days')) AS fuel_price
FROM services s
JOIN customers c ON c.customer_id = s.customer_id
JOIN markets m ON m.market_id = c.market_id
JOIN containers k ON k.container_code = s.container_code
JOIN materials mat ON mat.material = s.material
JOIN segments seg ON seg.segment = c.segment
"""


def _extract(raw_dir: Path) -> tuple[pd.DataFrame, dict]:
    tables = load_raw(raw_dir)
    con = sqlite3.connect(":memory:")
    for name, df in tables.items():
        df.to_sql(name, con, index=False)
    df = pd.read_sql(EXTRACT_SQL, con)
    k = tables["pricing_constants"].iloc[0].to_dict()
    con.close()
    return df, k


# --- R step: vectorised calculations in double precision --------------------
def _calculate(df: pd.DataFrame, k: dict, fix_known_defects: bool) -> pd.DataFrame:
    vol = np.where(df.volume_unit == "gal", df.volume_value / k["gal_per_yd3"], df.volume_value)
    lifts = df.quantity * df.pickups_per_week * 52 / 12
    tons = vol * k["fill_factor"] * df.density_lb_per_yd3 * lifts / 2000
    df["disposal"] = tons * df.rate_per_ton
    df["haul"] = lifts * df.minutes_per_lift / 60 * df.labor_rate_per_hour
    df["rental"] = df.quantity * df.monthly_rental
    df["base"] = df.disposal + df.haul + df.rental
    df["discounted"] = df.base * (1 + df.margin_pct) * (1 - df.discount_pct.fillna(0))
    if fix_known_defects:
        # exact steps: work in tenths of a cent to avoid binary-float floor errors
        diff = (df.fuel_price * 1000).round() - round(k["fuel_base_price"] * 1000)
        steps = np.floor_divide(diff, round(k["fuel_step"] * 1000))
    else:
        # L2: floating-point floor; 3.800 -> 7.999999... -> 7 steps
        steps = np.floor((df.fuel_price - k["fuel_base_price"]) / k["fuel_step"])
    df["fuel_steps"] = np.maximum(0, steps)
    df["fuel"] = df.discounted * df.fuel_steps * k["fuel_step_pct"]
    df["subtotal"] = df.discounted + df.fuel
    return df


# --- VBA step: final pricing macro -------------------------------------------
def _vba_round(x: float) -> float:
    # L1: VBA Round() is banker's rounding on a binary double
    return round(x, 2)


def _half_up(x: float) -> float:
    return math.floor(x * 100 + 0.5 + 1e-9) / 100


def _finalize(df: pd.DataFrame, k: dict, fix_known_defects: bool) -> pd.DataFrame:
    rnd = _half_up if fix_known_defects else _vba_round
    rows = []
    for r in df.itertuples(index=False):
        if pd.isna(r.rate_per_ton):
            rows.append({"service_id": r.service_id, "quote_status": "UNPRICEABLE"})
            continue
        price = rnd(r.subtotal)
        min_applied = price < r.min_monthly_charge
        if min_applied:
            price = r.min_monthly_charge
        approval = ((r.discounted - r.base) / r.discounted < k["approval_margin_floor"]
                    or price >= k["large_account_threshold"])
        rows.append({
            "service_id": r.service_id, "quote_status": "PRICED",
            "disposal_cost": rnd(r.disposal), "haul_cost": rnd(r.haul),
            "rental_cost": rnd(r.rental), "fuel_amount": rnd(r.fuel),
            "fuel_steps": int(r.fuel_steps), "final_price": price,
            "min_charge_applied": min_applied, "requires_approval": approval,
        })
    return pd.DataFrame(rows)


def intermediates(raw_dir: Path = RAW_DIR, fix_known_defects: bool = False) -> pd.DataFrame:
    """Per-service extract plus R-step values, as a migration team would have pre-migration."""
    df, k = _extract(raw_dir)
    return _calculate(df, k, fix_known_defects)


def price_all(raw_dir: Path = RAW_DIR, fix_known_defects: bool = False) -> pd.DataFrame:
    df, k = _extract(raw_dir)
    df = _calculate(df, k, fix_known_defects)
    return normalize_quotes(_finalize(df, k, fix_known_defects).reindex(
        columns=["service_id", "quote_status", "disposal_cost", "haul_cost", "rental_cost",
                 "fuel_amount", "fuel_steps", "final_price", "min_charge_applied",
                 "requires_approval"]))


if __name__ == "__main__":
    print(price_all().head())
