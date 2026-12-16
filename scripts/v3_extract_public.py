"""Turn the downloaded public files into tidy v3 extracts (protocol §4.1).

Inputs (data/v3/public/raw/, downloaded once, hashed in sources.csv):
  eia_psw18vwall.xls                 EIA weekly retail on-highway diesel, all areas
  census_cbsa_est2024_alldata.csv    Census Vintage 2024 CBSA population estimates
  bls_oews_537081_api.json           BLS OEWS 53-7081 via API (scripts/v3_fetch_oews.py)
  epa_volume_to_weight_2016.pdf      EPA volume-to-weight conversion factors memo

Outputs (data/v3/public/):
  eia_diesel_weekly.csv     week_start, region, price_per_gal  (2023-12-25 .. 2025-12-29)
  epa_density.csv           material, density_lb_per_yd3, the memo row it comes from
  sources.csv               one row per raw file: source, URL, access date, SHA-256

Usage:  python -I scripts/v3_extract_public.py
"""
import csv
import hashlib
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
PUB = ROOT / "data" / "v3" / "public"
RAW = PUB / "raw"
START, END = "2023-12-25", "2025-12-29"  # same weeks as the v2 fuel index
ACCESSED = "2026-12-01"

# EIA column prefix -> region code used by v3 (PADD and sub-PADD).
EIA_REGIONS = {
    "Weekly U.S. No 2 Diesel": "US",
    "Weekly East Coast No 2 Diesel": "PADD1",
    "Weekly New England (PADD 1A)": "PADD1A",
    "Weekly Central Atlantic (PADD 1B)": "PADD1B",
    "Weekly Lower Atlantic (PADD 1C)": "PADD1C",
    "Weekly Midwest No 2 Diesel": "PADD2",
    "Weekly Gulf Coast No 2 Diesel": "PADD3",
    "Weekly Rocky Mountain No 2 Diesel": "PADD4",
    "Weekly West Coast No 2 Diesel": "PADD5",
    "Weekly California No 2 Diesel": "PADD5_CA",
    "Weekly West Coast (PADD 5) Except California": "PADD5_XCA",
}

# EPA memo (April 2016), "commercial, uncompacted (loose)" rows (decided 2026-12-01).
# Rule: use the CalRecycle 2014 commercial-sector study (memo source 21) wherever it
# has a row; the memo has no commercial C&D row, so C&D uses the composite C&D row.
EPA_ROWS = [
    ("MSW", 138, "p.5, Municipal Solid Waste > MSW - Commercial > "
                 "'Commercial - all waste, uncompacted', cubic yard, source 21"),
    ("RECYCLING", 58, "p.2, Commingled Recyclable Material > Containers (Food/beverage, "
                      "Glass), Corrugated Containers and Paper > 'Commercial Recyclables', "
                      "cubic yard, source 21"),
    ("ORGANICS", 135, "p.3, Food > 'Organics - commercial', cubic yard, source 21"),
    ("CND", 417, "p.6, C&D > Remainder/Composite > 'Construction and Demolition', "
                 "cubic yard, source 18 (no commercial C&D row exists)"),
]

SOURCES = [
    ("eia_psw18vwall.xls", "U.S. EIA, Weekly Retail On-Highway Diesel Prices, all areas",
     "https://www.eia.gov/petroleum/gasdiesel/xls/psw18vwall.xls",
     "U.S. Government work; EIA data may be used and redistributed"),
    ("census_cbsa_est2024_alldata.csv", "U.S. Census Bureau, Vintage 2024 CBSA population "
     "estimates", "https://www2.census.gov/programs-surveys/popest/datasets/2020-2024/"
     "metro/totals/cbsa-est2024-alldata.csv", "U.S. Government work"),
    ("bls_oews_537081_api.json", "BLS OEWS, May 2025 (latest release at extraction), "
     "occupation 53-7081, mean hourly wage by MSA, via public API v1",
     "https://api.bls.gov/publicAPI/v1/timeseries/data/", "U.S. Government work"),
    ("epa_volume_to_weight_2016.pdf", "U.S. EPA, Volume-to-Weight Conversion Factors "
     "(memorandum, April 2016)", "https://www.epa.gov/sites/default/files/2016-04/"
     "documents/volume_to_weight_conversion_factors_memorandum_04192016_508fnl.pdf",
     "U.S. Government work"),
]


def sha256(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def diesel():
    d = pd.read_excel(RAW / "eia_psw18vwall.xls", sheet_name="Data 1", header=2,
                      engine="xlrd")
    cols = {}
    for c in d.columns[1:]:
        code = [v for k, v in EIA_REGIONS.items() if c.startswith(k)]
        if len(code) != 1:
            raise SystemExit(f"unmapped EIA column: {c}")
        cols[c] = code[0]
    d = d[(d.Date >= START) & (d.Date <= END)].rename(columns=cols)
    long = d.melt(id_vars="Date", var_name="region", value_name="price_per_gal")
    long["week_start"] = long.Date.dt.date
    long = long[["week_start", "region", "price_per_gal"]].sort_values(
        ["region", "week_start"])
    n_weeks = long.week_start.nunique()
    if n_weeks != 106 or long.price_per_gal.isna().any():
        raise SystemExit(f"diesel extract incomplete: {n_weeks} weeks")
    long.to_csv(PUB / "eia_diesel_weekly.csv", index=False, lineterminator="\n")
    return len(long)


def density():
    with open(PUB / "epa_density.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["material", "density_lb_per_yd3", "epa_2016_row"])
        w.writerows(EPA_ROWS)


def sources():
    with open(PUB / "sources.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["file", "source", "url", "accessed", "licence", "sha256"])
        for name, src, url, lic in SOURCES:
            w.writerow([f"raw/{name}", src, url, ACCESSED, lic, sha256(RAW / name)])


def main():
    n = diesel()
    density()
    sources()
    print(f"diesel rows {n}; densities {len(EPA_ROWS)}; sources {len(SOURCES)}")


if __name__ == "__main__":
    main()
