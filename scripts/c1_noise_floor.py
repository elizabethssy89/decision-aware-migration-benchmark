"""Exploratory (post hoc, not registered): is the v2 C1 shortfall simulation noise?

C1 compared exact S2b detection probabilities with a 200-replicate simulation over all
G1 fault x seed x budget cells and required a mean absolute error below 0.01. It found
0.0116. If the simulation is correct, each simulated value is Binomial(200, p) / 200
around the exact p, so the expected absolute error of a cell is

    E|X/200 - p| = sum_k Binom(k; 200, p) |k/200 - p|.

This script averages that expectation over the same cells and compares it with the
observed error. It reads only registered outputs and does not change C1's verdict.

python scripts/c1_noise_floor.py   ->  results/v2/exploratory/c1_noise_floor.json
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import binom

ROOT = Path(__file__).resolve().parents[1]
BUDGETS = [25, 50, 100, 250, 500]
REPLICATES = 200  # S2_SIM_REPLICATES in src/pdv/experiment_v2.py


def main() -> dict:
    obs = pd.read_csv(ROOT / "results/v2/G1/strategy_observations.csv")
    k = np.arange(REPLICATES + 1)
    observed, expected = [], []
    for b in BUDGETS:
        cells = obs[[f"S2b_exact_{b}", f"S2b_sim_{b}"]].dropna()
        observed.append((cells.iloc[:, 1] - cells.iloc[:, 0]).abs().to_numpy())
        for p in cells.iloc[:, 0].to_numpy():
            expected.append(float((binom.pmf(k, REPLICATES, p) * np.abs(k / REPLICATES - p)).sum()))
    observed = np.concatenate(observed)
    out = {
        "cells": int(observed.size),
        "replicates": REPLICATES,
        "observed_mean_abs_error": float(observed.mean()),
        "expected_mean_abs_error_from_noise": float(np.mean(expected)),
        "registered_threshold": 0.01,
        "label": "exploratory, post hoc",
    }
    dest = ROOT / "results/v2/exploratory/c1_noise_floor.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    return out


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
