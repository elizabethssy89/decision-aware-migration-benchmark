"""Reference oracle: a line-by-line transcription of docs/pricing_rules.md.

Deliberately simple and slow: row-by-row, exact rational arithmetic (Fraction, so
52/12 and gal conversions carry no truncation), no joins.
It defines *rule correctness*; neither engine's code is consulted.
"""
from __future__ import annotations

import datetime as dt
import math
from fractions import Fraction
from pathlib import Path

import pandas as pd

from pdv.io import QUOTE_COLUMNS, RAW_DIR, load_raw, normalize_quotes



def D(x: str) -> Fraction:
    return Fraction(str(x))


def round_half_up(x: Fraction) -> Fraction:
    """Nearest cent, ties away from zero."""
    sign = -1 if x < 0 else 1
    return sign * Fraction(math.floor(abs(x) * 100 + Fraction(1, 2)), 100)


def price_all(raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    t = load_raw(raw_dir, as_text=True)
    k = {c: D(v) for c, v in t["pricing_constants"].iloc[0].items()}
    customers = t["customers"].set_index("customer_id").to_dict("index")
    markets = t["markets"].set_index("market_id").to_dict("index")
    containers = t["containers"].set_index("container_code").to_dict("index")
    density = dict(zip(t["materials"].material, t["materials"].density_lb_per_yd3.map(D)))
    margin = dict(zip(t["segments"].segment, t["segments"].margin_pct.map(D)))
    rates = t["disposal_rates"].to_dict("records")
    fuel = {(r["region"], dt.date.fromisoformat(r["week_start"])): D(r["price_per_gal"])
            for r in t["fuel_index"].to_dict("records")}

    out = []
    for s in t["services"].to_dict("records"):
        q_date = dt.date.fromisoformat(s["quote_date"])
        # 1. context
        cust = customers[s["customer_id"]]
        mkt = markets[cust["market_id"]]
        ctr = containers[s["container_code"]]
        # 2. volume
        vol = D(ctr["volume_value"])
        volume_yd3 = vol / k["gal_per_yd3"] if ctr["volume_unit"] == "gal" else vol
        # 3. lifts
        lifts = D(s["quantity"]) * D(s["pickups_per_week"]) * 52 / 12
        # 4. tons
        tons = volume_yd3 * k["fill_factor"] * density[s["material"]] * lifts / 2000
        # 5. as-of disposal rate
        matches = [r for r in rates
                   if r["disposal_site_id"] == mkt["disposal_site_id"]
                   and r["material"] == s["material"]
                   and dt.date.fromisoformat(r["effective_from"]) <= q_date
                   and (r["effective_to"] == "" or q_date < dt.date.fromisoformat(r["effective_to"]))]
        if len(matches) > 1:
            raise ValueError(f"overlapping disposal rates for {s['service_id']}")
        if not matches:
            out.append({"service_id": s["service_id"], "quote_status": "UNPRICEABLE"})
            continue
        rate = D(matches[0]["rate_per_ton"])
        # 6-9. costs
        disposal = tons * rate
        haul = lifts * D(ctr["minutes_per_lift"]) / 60 * D(mkt["labor_rate_per_hour"])
        rental = D(s["quantity"]) * D(ctr["monthly_rental"])
        base = disposal + haul + rental
        # 10-11. price
        list_price = base * (1 + margin[cust["segment"]])
        d = D(s["discount_pct"]) if s["discount_pct"] != "" else Fraction(0)
        discounted = list_price * (1 - d)
        # 12. fuel
        week = q_date - dt.timedelta(days=q_date.weekday())
        fuel_price = fuel[(mkt["region"], week)]
        steps = max(0, math.floor((fuel_price - k["fuel_base_price"]) / k["fuel_step"]))
        fuel_amount = discounted * steps * k["fuel_step_pct"]
        # 13-14. final
        rounded = round_half_up(discounted + fuel_amount)
        min_charge = D(mkt["min_monthly_charge"])
        min_applied = rounded < min_charge
        final = min_charge if min_applied else rounded
        # decisions
        approval = ((discounted - base) / discounted < k["approval_margin_floor"]
                    or final >= k["large_account_threshold"])
        out.append({
            "service_id": s["service_id"], "quote_status": "PRICED",
            "disposal_cost": float(round_half_up(disposal)), "haul_cost": float(round_half_up(haul)),
            "rental_cost": float(round_half_up(rental)),
            "fuel_amount": float(round_half_up(fuel_amount)),
            "fuel_steps": steps, "final_price": float(final),
            "min_charge_applied": min_applied, "requires_approval": approval,
        })
    df = pd.DataFrame(out).reindex(columns=QUOTE_COLUMNS)
    return normalize_quotes(df)


if __name__ == "__main__":
    q = price_all()
    print(q.head())
    print(q.quote_status.value_counts())
