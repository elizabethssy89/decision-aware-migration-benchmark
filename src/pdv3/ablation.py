"""Exploratory feature ablation (protocol §9.1; added 2026-12-11, not tested, not in Holm).

S3 and S3c differ in three ways at once: features, impact weighting and coverage. The five
variants below separate them at B = 50.

  A  S3               the v2 score, unchanged (pdv.risk).
  B  S3_sens_only     the v2 pipeline (family weights, lineage multipliers, impact,
                      selection rule) with only the S1-sensitive features.
  C  S3_minus_sens    the v2 pipeline without the S1-sensitive features.
  D  blind_global     the S1-blind features only (S3c's boundary closeness), no impact,
                      top B quotes over the whole dataset, no blocks.
  E  S3c              the S1-blind features with block coverage (pdv3.s3c).

The feature classes are fixed by what S1 counts, not by any fault data:
  * S1-sensitive: features defined by a property S1 counts directly, the quote's status
    (missing_rate: legacy status UNPRICEABLE) and a null field (null_discount);
  * S1-blind: the four decision-boundary features of S3c (protocol §6.3);
  * the other five v2 features are in neither class and stay in A and C.

D differs from E only in coverage; C differs from A only in the S1-sensitive features;
B and C bracket A.

Like pdv.risk and pdv3.s3c, this module reads only raw inputs and legacy outputs; it never
imports fault code. pdv.risk is used unchanged: a feature is removed by setting it to 0
before scoring, which removes its term from the risk sum and empties its coverage queue.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from pdv import risk
from pdv3 import s3c

S1_SENSITIVE = ["missing_rate", "null_discount"]
S1_BLIND = list(s3c.BOUNDARY)
NEUTRAL = [c for c in risk.FEATURES if c not in S1_SENSITIVE + S1_BLIND]
VARIANTS = ["S3", "S3_sens_only", "S3_minus_sens", "blind_global", "S3c"]
GLOBAL_SEED = 5661


def _rescored(features: pd.DataFrame, multipliers: dict[str, float],
              keep: list[str]) -> pd.DataFrame:
    f = features[["service_id", *risk.FEATURES, "legacy_final_price"]].copy()
    for c in risk.FEATURES:
        if c not in keep:
            f[c] = 0.0
    return risk.score(f, multipliers)


def blind_global(features: pd.DataFrame, data_seed: int, budget: int) -> list[str]:
    """Top `budget` quotes by boundary closeness over the whole dataset. Ties, including
    quotes with closeness 0, are broken by a permutation seeded with (5661, data seed)
    over the quotes sorted by service_id."""
    f = features[["service_id", *S1_BLIND]].sort_values("service_id").reset_index(drop=True)
    closeness = f[S1_BLIND].max(axis=1).to_numpy()
    tie = np.random.default_rng([GLOBAL_SEED, data_seed]).permutation(len(f))
    order = np.lexsort((tie, -closeness))
    return list(f.service_id.iloc[order[:budget]])


def selections(features: pd.DataFrame, multipliers: dict[str, float], s3_sel: list[str],
               s3c_sel: list[str], data_seed: int, budget: int) -> dict[str, list[str]]:
    """The five variants' selections at one budget. `features` is the frame from
    pdv.risk.compute_features (or a scored frame holding the same columns)."""
    sens = risk.select(_rescored(features, multipliers, S1_SENSITIVE), budget)
    minus = risk.select(_rescored(features, multipliers, S1_BLIND + NEUTRAL), budget)
    return {"S3": list(s3_sel), "S3_sens_only": sens, "S3_minus_sens": minus,
            "blind_global": blind_global(features, data_seed, budget), "S3c": list(s3c_sel)}
