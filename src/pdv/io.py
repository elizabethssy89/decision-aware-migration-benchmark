"""Shared input loading and the common quote output schema."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw"

RAW_TABLES = ["pricing_constants", "fuel_index", "materials", "containers", "segments",
              "markets", "disposal_rates", "customers", "services"]

QUOTE_COLUMNS = ["service_id", "quote_status", "disposal_cost", "haul_cost", "rental_cost",
                 "fuel_amount", "fuel_steps", "final_price", "min_charge_applied",
                 "requires_approval"]
MONEY_COLUMNS = ["disposal_cost", "haul_cost", "rental_cost", "fuel_amount", "final_price"]
DECISION_COLUMNS = ["quote_status", "min_charge_applied", "requires_approval", "fuel_steps"]


def load_raw(raw_dir: Path = RAW_DIR, as_text: bool = False) -> dict[str, pd.DataFrame]:
    """Load every raw CSV. `as_text=True` keeps values as strings (for Decimal use)."""
    kw = {"dtype": str, "keep_default_na": False} if as_text else {}
    return {t: pd.read_csv(raw_dir / f"{t}.csv", **kw) for t in RAW_TABLES}


def normalize_quotes(df: pd.DataFrame) -> pd.DataFrame:
    """Coerce any engine's output to the common schema so outputs are comparable."""
    out = df[QUOTE_COLUMNS].copy()
    for col in MONEY_COLUMNS:
        out[col] = pd.to_numeric(out[col], errors="coerce").round(2)
    out["fuel_steps"] = pd.to_numeric(out["fuel_steps"], errors="coerce").astype("Int64")
    for col in ["min_charge_applied", "requires_approval"]:
        out[col] = out[col].map(lambda v: None if pd.isna(v) else
                                str(v).strip().lower() in ("true", "1")).astype("boolean")
    out["quote_status"] = out["quote_status"].astype(str)
    return out.sort_values("service_id").reset_index(drop=True)
