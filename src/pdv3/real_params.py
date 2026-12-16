"""Parameter tables of a v3 dataset from the public extracts (protocol §4.1).

Reads only `data/v3/public/` and `params/cost_inputs.yaml` (for the tables v3 keeps from
v2). For 12 metros in market order M01..M12 it returns the tables the frozen engines
read, in the v2 schema:

* fuel_index      EIA weekly diesel, every extracted region;
* materials       EPA densities;
* markets         region = the metro's fuel region, labour = k × OEWS wage,
                  min_monthly_charge = the value in force on 2025-01-01 (rule 5);
* disposal_rates  the published rates with their change dates (rules 3-4);
* containers, segments, pricing_constants: v2 values, unchanged (rental_v2).

Building rules that the extracts leave open (protocol §4.1, "Building the tables"):

* A rate period with no published start, or one that starts after 2023-01-01 and is
  the first known for its site and material, starts on 2023-01-01, the v2 series start.
  The last known period stays open. The quotes (2024-01-08..2025-12-22) therefore
  always find a rate.
* A material with no published rate gets the MSW rate of each period × the v2 ratio
  (rule 3), rounded half-up to the cent.
* If several minimum-charge rows have no dates, the one in force on 2025-01-01 is the
  one read from the earliest evidence dated on or after 2025-01-01 (the date in the
  saved file's name), which is how the search record inferred it.
"""
from __future__ import annotations

import csv
import re
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pandas as pd
import yaml

from pdv.io import ROOT

PUB = ROOT / "data" / "v3" / "public"
SERIES_START = "2023-01-01"
ON_DATE = "2025-01-01"
MATERIALS = ["MSW", "RECYCLING", "ORGANICS", "CND"]
# rule 3: v2 midpoint ratios to MSW
RATIO = {"RECYCLING": Decimal(40) / Decimal(65), "ORGANICS": Decimal("47.5") / Decimal(65),
         "CND": Decimal(70) / Decimal(65)}


def cents(x) -> float:
    return float(Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _read(name: str) -> pd.DataFrame:
    return pd.read_csv(PUB / name, dtype=str, keep_default_na=False)


def pool() -> pd.DataFrame:
    """Complete metros (a metro's latest search row counts), sorted by CBSA code."""
    s = _read("metro_search.csv")
    last = s.groupby("cbsa", sort=False).tail(1)
    return last[last.outcome == "complete"].sort_values("cbsa").reset_index(drop=True)


def loading_factor() -> float:
    with open(PUB / "loading_factor.csv", encoding="utf-8") as f:
        return float({r["name"]: r["value"] for r in csv.DictReader(f)}["k"])


def _v2_params() -> dict:
    return yaml.safe_load((ROOT / "params" / "cost_inputs.yaml").read_text())


def _evidence_date(saved_file: str) -> str | None:
    m = re.search(r"_(\d{4})-?(\d{2})-?(\d{2})\b", saved_file.rsplit(".", 1)[0])
    return f"{m[1]}-{m[2]}-{m[3]}" if m else None


def _covers(row, day: str) -> bool:
    return (row.effective_from or "0000") <= day and (not row.effective_to or day < row.effective_to)


def min_charge_on(rows: pd.DataFrame, day: str = ON_DATE) -> float:
    """The minimum monthly charge in force on `day` (rule 5)."""
    cand = [r for r in rows.itertuples() if _covers(r, day)]
    if len(cand) > 1:
        dated = sorted((d, r.Index) for r in cand
                       if (d := _evidence_date(r.saved_file)) and d >= day)
        if not dated:
            raise ValueError(f"cannot tell which minimum charge is in force on {day}")
        cand = [rows.loc[dated[0][1]]]
    if not cand:
        raise ValueError(f"no minimum charge in force on {day}")
    return float(cand[0].value)


def _periods(rows: pd.DataFrame) -> list[tuple[str, str | None, float]]:
    """Ordered (from, to, rate) periods of one site × material."""
    rows = rows.sort_values("effective_from")
    if rows.effective_from.duplicated().any():
        raise ValueError(f"two rates share a start date: {rows.to_dict('records')}")
    out = []
    recs = list(rows.itertuples())
    for i, r in enumerate(recs):
        frm = r.effective_from
        if i == 0 and (not frm or frm > SERIES_START):
            frm = SERIES_START
        to = recs[i + 1].effective_from if i + 1 < len(recs) else None
        out.append((frm, to, float(r.value)))
    return out


def tables(cbsas: list[str]) -> dict[str, pd.DataFrame]:
    """Parameter tables for 12 metros; cbsas[i] becomes market M{i+1:02d}."""
    if len(cbsas) != 12 or len(set(cbsas)) != 12:
        raise ValueError("a dataset needs 12 distinct metros")
    p = pool().set_index("cbsa")
    missing = set(cbsas) - set(p.index)
    if missing:
        raise ValueError(f"not in the pool: {sorted(missing)}")
    rates = _read("metro_rates.csv")
    wages = _read("oews_537081_by_metro.csv").set_index("cbsa").mean_hourly_wage
    k = loading_factor()
    v2 = _v2_params()

    market_rows, rate_rows = [], []
    for i, cbsa in enumerate(cbsas, start=1):
        mid, site = f"M{i:02d}", f"S{i:02d}"
        r = rates[rates.cbsa == cbsa]
        market_rows.append({
            "market_id": mid, "market_name": p.loc[cbsa, "metro"],
            "region": p.loc[cbsa, "fuel_region"], "disposal_site_id": site,
            "labor_rate_per_hour": cents(Decimal(str(k)) * Decimal(wages[cbsa])),
            "min_monthly_charge": min_charge_on(r[r.item == "min_monthly_charge"]),
        })
        disp = r[r.table == "disposal_rates"]
        msw = _periods(disp[disp.item == "MSW"])
        for material in MATERIALS:
            own = disp[disp.item == material]
            periods = (_periods(own) if len(own) else
                       [(f, t, cents(Decimal(str(v)) * RATIO[material])) for f, t, v in msw])
            for frm, to, v in periods:
                rate_rows.append({"disposal_site_id": site, "material": material,
                                  "rate_per_ton": v, "effective_from": frm, "effective_to": to})

    fuel = _read("eia_diesel_weekly.csv")[["region", "week_start", "price_per_gal"]]
    fuel["price_per_gal"] = fuel.price_per_gal.astype(float)
    dens = _read("epa_density.csv")[["material", "density_lb_per_yd3"]]
    dens["density_lb_per_yd3"] = dens.density_lb_per_yd3.astype(float)
    c = v2["constants"]
    return {
        "pricing_constants": pd.DataFrame([{key: c[key] for key in (
            "gal_per_yd3", "fill_factor", "fuel_base_price", "fuel_step", "fuel_step_pct",
            "approval_margin_floor", "large_account_threshold")}]),
        "fuel_index": fuel.reset_index(drop=True),
        "materials": dens,
        "containers": pd.DataFrame([
            {"container_code": code, "container_class": v[0], "volume_value": v[1],
             "volume_unit": v[2], "minutes_per_lift": v[3], "monthly_rental": v[4]}
            for code, v in v2["containers"].items()]),
        "segments": pd.DataFrame([{"segment": s, "margin_pct": m}
                                  for s, m in v2["segments"].items()]),
        "markets": pd.DataFrame(market_rows),
        "disposal_rates": pd.DataFrame(rate_rows),
    }


if __name__ == "__main__":
    pl = pool()
    print(len(pl), "metros; k =", loading_factor())
    t = tables(list(pl.cbsa[:12]))
    print(t["markets"].to_string())
    print(t["disposal_rates"].head(12).to_string())
