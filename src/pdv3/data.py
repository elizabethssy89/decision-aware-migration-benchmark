"""v3 datasets (protocol §4.2-4.3) and the baseline check (§3).

Per seed: draw 12 metros from the pool, run the frozen v2 generator with that seed for
customers and services, and replace its parameter tables with the real ones
(`pdv3.real_params`). Market M01..M12 is the metro drawn first..twelfth.

python -m pdv3.data pilot             # build the pilot dataset (seed 5699)
python -m pdv3.data check             # build the pool-check datasets (see below)
python -m pdv3.data confirmatory      # seeds 5601-5605; refused before registration
python -m pdv3.data baseline NAME...  # baseline check on built datasets

Pool-check datasets. Before registration no confirmatory data may be built (protocol
preamble), so the baseline check cannot run on seeds 5601-5605 before the freeze. To
test every pool metro against the frozen code all the same, two check datasets reuse the
pilot's customers and services (generator seed 5699, no new draw) with markets mapped to
the pool metros sorted by CBSA, numbers 1-12 and 6-17. They feed no analysis and no
strategy runs on them.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from pdv import generate_data, legacy_engine, new_engine, reference
from pdv.compare import diff_quotes
from pdv.io import ROOT
from pdv3 import real_params

PILOT_SEED = 5699
CONFIRMATORY_SEEDS = [5601, 5602, 5603, 5604, 5605]
N_METROS = 12
V3_DATA = ROOT / "data" / "v3"
V3_BUILD = ROOT / "build" / "v3"
V3_RESULTS = ROOT / "results" / "v3"
FREEZE_V3 = ROOT / "prereg" / "FREEZE_v3.txt"
REPLACED = ["pricing_constants", "fuel_index", "materials", "containers", "segments",
            "markets", "disposal_rates"]


def draw_metros(seed: int) -> list[str]:
    """12 CBSA codes in draw order, from the pool sorted by CBSA code."""
    cbsas = list(real_params.pool().cbsa)
    rng = np.random.default_rng(seed)
    return [cbsas[i] for i in rng.choice(len(cbsas), size=N_METROS, replace=False)]


def check_metros() -> dict[str, list[str]]:
    cbsas = list(real_params.pool().cbsa)
    return {"check_a": cbsas[:N_METROS], "check_b": cbsas[-N_METROS:]}


def build(seed: int, cbsas: list[str]) -> dict[str, pd.DataFrame]:
    params = yaml.safe_load((ROOT / "params" / "cost_inputs.yaml").read_text())
    params["seed"] = seed
    t = generate_data.generate(params)
    t.update(real_params.tables(cbsas))
    return t


def data_dir(name: str | int) -> Path:
    return V3_DATA / (f"seed_{name}" if isinstance(name, int) else name)


def write_dataset(name: str | int, seed: int, cbsas: list[str]) -> Path:
    out = data_dir(name)
    generate_data.write(build(seed, cbsas), out)
    (out / "metros.json").write_text(json.dumps(
        {"generator_seed": seed, "markets": {f"M{i:02d}": c for i, c in enumerate(cbsas, 1)}},
        indent=2) + "\n", encoding="utf-8")
    return out


def baseline_check(name: str | int) -> dict:
    """Unmutated dbt project vs ledger-adjusted legacy (and the exact reference)."""
    raw = data_dir(name)
    work = V3_BUILD / "baseline" / raw.name
    new, failing = new_engine.run_and_test(work, raw)
    legacy = legacy_engine.price_all(raw, fix_known_defects=True)
    oracle = reference.price_all(raw)
    d_legacy = diff_quotes(legacy, new)
    d_oracle = diff_quotes(oracle, new)
    q = oracle
    res = {
        "dataset": raw.name, "quotes": len(q),
        "differences_vs_legacy_fixed": int(d_legacy.any_diff.sum()),
        "differences_vs_reference": int(d_oracle.any_diff.sum()),
        "unpriceable": int((q.quote_status == "UNPRICEABLE").sum()),
        "min_charge_applied": int(q.min_charge_applied.fillna(False).sum()),
        "requires_approval": int(q.requires_approval.fillna(False).sum()),
        "dbt_tests_failing": len(failing),
    }
    res["pass"] = res["differences_vs_legacy_fixed"] == 0 and res["differences_vs_reference"] == 0
    if not res["pass"]:
        bad = d_legacy[d_legacy.any_diff].head(20)
        bad.to_csv(V3_RESULTS / f"baseline_diffs_{raw.name}.csv", index=False)
    return res


def main(argv: list[str]) -> None:
    cmd, args = argv[0], argv[1:]
    if cmd == "pilot":
        print(write_dataset(PILOT_SEED, PILOT_SEED, draw_metros(PILOT_SEED)))
    elif cmd == "check":
        for name, cbsas in check_metros().items():
            print(write_dataset(name, PILOT_SEED, cbsas))
    elif cmd == "confirmatory":
        if not FREEZE_V3.exists():
            sys.exit("refused: no confirmatory v3 data before the freeze and registration")
        for s in CONFIRMATORY_SEEDS:
            print(write_dataset(s, s, draw_metros(s)))
    elif cmd == "baseline":
        V3_RESULTS.mkdir(parents=True, exist_ok=True)
        rows = [baseline_check(int(a) if a.isdigit() else a) for a in args]
        df = pd.DataFrame(rows)
        # the pre-freeze checks are frozen; after the freeze, rows go to a separate file
        path = V3_RESULTS / ("baseline_check_confirmatory.csv" if FREEZE_V3.exists()
                             else "baseline_check.csv")
        if path.exists():
            prev = pd.read_csv(path)
            df = pd.concat([prev[~prev.dataset.isin(df.dataset)], df], ignore_index=True)
        df.to_csv(path, index=False)
        print(df.to_string(index=False))
    else:
        sys.exit(f"unknown command {cmd}")


if __name__ == "__main__":
    main(sys.argv[1:])
