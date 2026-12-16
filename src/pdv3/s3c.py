"""S3c, the complementary score (protocol §6.3).

1. Blocks: quotes partitioned into market × ISO-week blocks; empty blocks are dropped.
2. Order: the blocks, sorted by (market, ISO year, ISO week), are permuted with a
   generator seeded with (5660, data seed).
3. Coverage: for budget B, one quote from each of the first B blocks in that order;
   if B exceeds the number of blocks, the next round takes a second quote from each
   block in the same order, and so on.
4. Quote within a block: the largest boundary closeness, the maximum of the four v2
   features near_min_charge, near_large_account, near_margin_floor and near_fuel_step,
   computed by `pdv.risk.compute_features` unchanged (no family weights, lineage
   multipliers or impact). Ties, including blocks where every value is 0, are broken by
   a random order seeded with (5660, data seed, market number, ISO year, ISO week).

Like `pdv.risk`, this module reads only raw inputs and legacy outputs; it never imports
fault code.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from pdv import risk
from pdv.io import load_raw

ORDER_SEED = 5660
BOUNDARY = ["near_min_charge", "near_large_account", "near_margin_floor", "near_fuel_step"]


def blocks(raw_dir: Path, data_seed: int, features: pd.DataFrame | None = None) -> pd.DataFrame:
    """One row per quote: its block, the block's position in the seeded order, and its
    rank within the block (0 = taken first)."""
    raw = load_raw(raw_dir)
    f = features if features is not None else risk.compute_features(raw_dir)
    svc = raw["services"][["service_id", "customer_id", "quote_date"]].merge(
        raw["customers"][["customer_id", "market_id"]], on="customer_id")
    iso = pd.to_datetime(svc.quote_date).dt.isocalendar()
    df = pd.DataFrame({"service_id": svc.service_id, "market_id": svc.market_id,
                       "iso_year": iso.year.astype(int).to_numpy(),
                       "iso_week": iso.week.astype(int).to_numpy()})
    df = df.merge(f[["service_id", *BOUNDARY]], on="service_id")
    df["closeness"] = df[BOUNDARY].max(axis=1)

    keys = df[["market_id", "iso_year", "iso_week"]].drop_duplicates().sort_values(
        ["market_id", "iso_year", "iso_week"]).reset_index(drop=True)
    perm = np.random.default_rng([ORDER_SEED, data_seed]).permutation(len(keys))
    keys["block_order"] = np.empty(len(keys), dtype=int)
    keys.loc[perm, "block_order"] = np.arange(len(keys))
    df = df.merge(keys, on=["market_id", "iso_year", "iso_week"])

    parts = []
    for (m, y, w), g in df.groupby(["market_id", "iso_year", "iso_week"], sort=True):
        g = g.sort_values("service_id")
        rng = np.random.default_rng([ORDER_SEED, data_seed, int(m[1:]), int(y), int(w)])
        tie = rng.permutation(len(g))
        order = np.lexsort((tie, -g.closeness.to_numpy()))
        g = g.iloc[order].copy()
        g["rank_in_block"] = np.arange(len(g))
        parts.append(g)
    return pd.concat(parts, ignore_index=True)


def select(blk: pd.DataFrame, budget: int) -> list[str]:
    """The first `budget` quotes in coverage order: round r takes rank r of each block,
    blocks in their seeded order."""
    ordered = blk.sort_values(["rank_in_block", "block_order"])
    return list(ordered.service_id.head(budget))


def selections(raw_dir: Path, data_seed: int, budgets: list[int],
               features: pd.DataFrame | None = None) -> dict[int, list[str]]:
    blk = blocks(raw_dir, data_seed, features)
    return {b: select(blk, b) for b in budgets}
