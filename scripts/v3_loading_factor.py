"""Set the v3 loading factor k from the metro pool's wages (protocol §4.1, "Loading factor").

loaded rate (metro) = k × OEWS mean hourly wage (metro), with one k for all metros.
k is chosen so that the median loaded rate over the pool equals $102.50, the median of
the v2 range ($85–120), and rounded to two decimals. It uses wages only.

Inputs (data/v3/public/):
  metro_search.csv           the pool: metros whose latest row per CBSA is complete
  oews_537081_by_metro.csv   OEWS 53-7081 mean hourly wage by metro

Output (data/v3/public/):
  loading_factor.csv         k, how it was computed, and the SHA-256 of both inputs

Usage:  python -I scripts/v3_loading_factor.py
"""
import csv
import hashlib
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUB = ROOT / "data" / "v3" / "public"
TARGET = 102.50  # median of the v2 labor_rate_per_hour range, $85–120


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pool():
    latest = {}
    with open(PUB / "metro_search.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            latest[row["cbsa"]] = row  # pass-2 rows come later; a metro's latest row counts
    return sorted(c for c, r in latest.items() if r["outcome"] == "complete")


def main():
    cbsas = pool()
    with open(PUB / "oews_537081_by_metro.csv", encoding="utf-8") as f:
        wage = {r["cbsa"]: r["mean_hourly_wage"] for r in csv.DictReader(f)}
    wage = {c: float(wage[c]) for c in cbsas}  # pool metros all have a wage (§4.1)
    wages = [wage[c] for c in cbsas]
    median = statistics.median(wages)
    k = round(TARGET / median, 2)
    rows = [
        ("k", f"{k:.2f}"),
        ("target_median_loaded_rate", f"{TARGET:.2f}"),
        ("pool_size", str(len(cbsas))),
        ("pool_cbsas", ";".join(cbsas)),
        ("median_wage", f"{median:.2f}"),
        ("median_loaded_rate_after_rounding", f"{k * median:.2f}"),
        ("min_loaded_rate", f"{k * min(wages):.2f}"),
        ("max_loaded_rate", f"{k * max(wages):.2f}"),
        ("sha256_metro_search_csv", sha256(PUB / "metro_search.csv")),
        ("sha256_oews_537081_by_metro_csv", sha256(PUB / "oews_537081_by_metro.csv")),
    ]
    with open(PUB / "loading_factor.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["name", "value"])
        w.writerows(rows)
    print(f"pool {len(cbsas)}; median wage {median:.2f}; k {k:.2f}")


if __name__ == "__main__":
    main()
