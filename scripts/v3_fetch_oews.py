"""Fetch OEWS mean hourly wages for occupation 53-7081 by metro (v3 protocol §4.1).

The BLS flat files refuse scripted downloads, so the public API v1 (no key) is used.
Series id: OEUM + 7-digit area (00 + CBSA) + industry 000000 + occupation 537081 +
data type 03 (mean hourly wage). The API returns only the latest OEWS release.

Input:  data/v3/public/raw/census_cbsa_est2024_alldata.csv (metro list and population)
Output: data/v3/public/raw/bls_oews_537081_api.json   (raw API responses)
        data/v3/public/oews_537081_by_metro.csv      (one row per metro)

Usage:  python -I scripts/v3_fetch_oews.py
"""
import csv
import json
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUB = ROOT / "data" / "v3" / "public"
CENSUS = PUB / "raw" / "census_cbsa_est2024_alldata.csv"
RAW_OUT = PUB / "raw" / "bls_oews_537081_api.json"
OUT = PUB / "oews_537081_by_metro.csv"
API = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
BATCH = 25  # API v1 limit per request


def metros():
    with open(CENSUS, encoding="latin-1", newline="") as f:
        rows = [r for r in csv.DictReader(f)
                if r["LSAD"] == "Metropolitan Statistical Area"]
    rows.sort(key=lambda r: -int(r["POPESTIMATE2024"]))
    return [{"rank": i + 1, "cbsa": r["CBSA"], "name": r["NAME"],
             "pop2024": int(r["POPESTIMATE2024"])} for i, r in enumerate(rows)]


def series_id(cbsa):
    return f"OEUM00{cbsa}000000537081" + "03"


def fetch(ids):
    body = json.dumps({"seriesid": ids}).encode()
    req = urllib.request.Request(API, data=body, headers={
        "Content-Type": "application/json", "User-Agent": "research-data-download"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def main():
    ms = metros()
    raw = []
    for i in range(0, len(ms), BATCH):
        ids = [series_id(m["cbsa"]) for m in ms[i:i + BATCH]]
        resp = fetch(ids)
        if resp.get("status") != "REQUEST_SUCCEEDED":
            raise SystemExit(f"API error at batch {i // BATCH}: {resp.get('message')}")
        raw.append(resp)
        time.sleep(1)
    # LF on every OS, so the SHA-256 in sources.csv does not depend on the platform
    RAW_OUT.write_text(json.dumps(raw, indent=1) + "\n", encoding="utf-8", newline="\n")

    found = {}
    for resp in raw:
        for s in resp["Results"]["series"]:
            for d in s["data"]:
                if d.get("latest") == "true":
                    found[s["seriesID"]] = (d["year"], d["value"])
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["pop_rank", "cbsa", "metro", "pop2024", "series_id",
                    "oews_year", "mean_hourly_wage"])
        for m in ms:
            sid = series_id(m["cbsa"])
            year, val = found.get(sid, ("", ""))
            if val in ("-", "*", "#"):
                val = ""  # suppressed or not available
            w.writerow([m["rank"], m["cbsa"], m["name"], m["pop2024"], sid, year, val])
    n = sum(1 for v in found.values() if v[1] not in ("-", "*", "#"))
    print(f"{len(ms)} metros, {n} with a published wage -> {OUT}")


if __name__ == "__main__":
    main()
