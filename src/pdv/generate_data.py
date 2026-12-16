"""Generate the synthetic benchmark inputs (all records are labelled synthetic).

Usage: python -m pdv.generate_data [--out data/raw] [--params params/cost_inputs.yaml]
"""
from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[2]


def _date(x) -> dt.date:
    return x if isinstance(x, dt.date) else dt.date.fromisoformat(str(x))


def generate(params: dict) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(params["seed"])
    c = params["constants"]

    pricing_constants = pd.DataFrame([{
        "gal_per_yd3": c["gal_per_yd3"],
        "fill_factor": c["fill_factor"],
        "fuel_base_price": c["fuel_base_price"],
        "fuel_step": c["fuel_step"],
        "fuel_step_pct": c["fuel_step_pct"],
        "approval_margin_floor": c["approval_margin_floor"],
        "large_account_threshold": c["large_account_threshold"],
    }])

    # Fuel index: weekly random walk per region, 3-decimal prices.
    start, end = _date(params["fuel"]["start_monday"]), _date(params["fuel"]["end_monday"])
    weeks = pd.date_range(start, end, freq="7D").date
    fuel_rows = []
    for region, level in params["fuel"]["regions"].items():
        walk = level + np.cumsum(rng.normal(0, params["fuel"]["weekly_sd"], len(weeks)))
        for wk, p in zip(weeks, walk):
            fuel_rows.append({"region": region, "week_start": wk,
                              "price_per_gal": round(float(max(p, 2.5)), 3)})
    fuel_index = pd.DataFrame(fuel_rows)

    materials = pd.DataFrame([{"material": m, "density_lb_per_yd3": d}
                              for m, d in params["materials"].items()])

    containers = pd.DataFrame([
        {"container_code": code, "container_class": v[0], "volume_value": v[1],
         "volume_unit": v[2], "minutes_per_lift": v[3], "monthly_rental": v[4]}
        for code, v in params["containers"].items()])

    segments = pd.DataFrame([{"segment": s, "margin_pct": m}
                             for s, m in params["segments"].items()])

    # Markets: one disposal site each.
    mk = params["markets"]
    regions = list(params["fuel"]["regions"])
    markets = pd.DataFrame([{
        "market_id": f"M{i:02d}",
        "market_name": f"Synthetic Market {i:02d}",
        "region": regions[(i - 1) % len(regions)],
        "disposal_site_id": f"S{i:02d}",
        "labor_rate_per_hour": round(float(rng.uniform(*mk["labor_rate_range"])), 2),
        "min_monthly_charge": float(rng.choice(np.arange(mk["min_charge_range"][0],
                                                         mk["min_charge_range"][1] + 1, 5))),
    } for i in range(1, mk["count"] + 1)])

    # Disposal rates: SCD2 periods per site x material.
    change_dates = [_date(d) for d in params["disposal_fee_change_dates"]]
    lo_pct, hi_pct = params["disposal_fee_change_pct"]
    rate_rows = []
    for _, m in markets.iterrows():
        for material, (lo, hi) in params["disposal_fee_ranges"].items():
            if material == "ORGANICS" and m.market_id in params["markets_without_organics"]:
                continue
            rate = float(rng.uniform(lo, hi))
            # Not every site changes on every date.
            bounds = [dt.date(2023, 1, 1)] + [d for d in change_dates if rng.random() < 0.7]
            for k, frm in enumerate(bounds):
                if k > 0:
                    rate *= 1 + float(rng.uniform(lo_pct, hi_pct))
                to = bounds[k + 1] if k + 1 < len(bounds) else None
                rate_rows.append({"disposal_site_id": m.disposal_site_id, "material": material,
                                  "rate_per_ton": round(rate, 2),
                                  "effective_from": frm, "effective_to": to})
    disposal_rates = pd.DataFrame(rate_rows)

    # Customers and services.
    vol = params["volume"]
    seg_names = segments.segment.tolist()
    customers = pd.DataFrame({
        "customer_id": [f"SYN-C{i:06d}" for i in range(1, vol["customers"] + 1)],
        "market_id": rng.choice(markets.market_id, vol["customers"]),
        "segment": rng.choice(seg_names, vol["customers"], p=[0.6, 0.3, 0.1]),
        "is_synthetic": True,
    })

    q_lo, q_hi = (_date(d) for d in vol["quote_date_range"])
    span = (q_hi - q_lo).days
    container_mix = {
        "SMALL_BIZ": (["CART64", "CART96", "FL2", "FL4", "FL6"], [0.2, 0.3, 0.25, 0.15, 0.1]),
        "MID_MARKET": (["CART96", "FL4", "FL6", "FL8", "RO20"], [0.1, 0.3, 0.3, 0.2, 0.1]),
        "NATIONAL": (["FL6", "FL8", "RO20", "RO30"], [0.25, 0.35, 0.2, 0.2]),
    }
    material_p = {"MSW": 0.6, "RECYCLING": 0.25, "ORGANICS": 0.07, "CND": 0.08}
    svc_rows, n = [], 0
    for _, cust in customers.iterrows():
        for _ in range(int(rng.integers(vol["services_per_customer"][0],
                                        vol["services_per_customer"][1] + 1))):
            n += 1
            codes, probs = container_mix[cust.segment]
            code = str(rng.choice(codes, p=probs))
            cls = code[:2]
            if cls == "CA":
                qty, pickups = int(rng.integers(1, 5)), 1
            elif cls == "FL":
                qty, pickups = int(rng.integers(1, 4)), int(rng.integers(1, 7))
            else:
                qty, pickups = 1, int(rng.integers(1, 3))
            material = "CND" if cls == "RO" and rng.random() < 0.5 else \
                str(rng.choice(list(material_p), p=list(material_p.values())))
            discount = None if rng.random() < 0.3 else \
                float(rng.choice([0.0, 0.05, 0.10, 0.15, 0.20, 0.25], p=[0.3, 0.25, 0.2, 0.12, 0.08, 0.05]))
            svc_rows.append({
                "service_id": f"SYN-S{n:07d}",
                "customer_id": cust.customer_id,
                "container_code": code,
                "material": material,
                "quantity": qty,
                "pickups_per_week": pickups,
                "discount_pct": discount,
                "quote_date": q_lo + dt.timedelta(days=int(rng.integers(0, span + 1))),
            })
    services = pd.DataFrame(svc_rows)

    return {
        "pricing_constants": pricing_constants, "fuel_index": fuel_index,
        "materials": materials, "containers": containers, "segments": segments,
        "markets": markets, "disposal_rates": disposal_rates,
        "customers": customers, "services": services,
    }


def write(tables: dict[str, pd.DataFrame], out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_csv(out / f"{name}.csv", index=False)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--params", default=ROOT / "params" / "cost_inputs.yaml", type=Path)
    ap.add_argument("--out", default=ROOT / "data" / "raw", type=Path)
    args = ap.parse_args()
    params = yaml.safe_load(args.params.read_text())
    tables = generate(params)
    write(tables, args.out)
    for k, v in tables.items():
        print(f"{k:20s} {len(v):>6d} rows")


if __name__ == "__main__":
    main()
