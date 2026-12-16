"""G5: faults reproduced from public bug reports (protocol §5.2).

The search record `faults/v3/G5_search.csv` lists every issue screened. Each included
mechanism is defined below as a text scan of the unmutated dbt project and a rewrite
of each match; it is applied once at every place its construct occurs (one fault per
site), as for G2 in v2. The scans were written from the included issues before any G5
fault was run, and no fault is chosen or dropped by its effect.

python -m pdv3.g5 sites      # list the sites of every mechanism (no fault is run)
python -m pdv3.g5 catalog    # write faults/v3/G5.yaml
"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import pandas as pd
import yaml

from pdv import faults, new_engine
from pdv.io import ROOT

CATALOG = ROOT / "faults" / "v3" / "G5.yaml"
SEARCH = ROOT / "faults" / "v3" / "G5_search.csv"


@dataclass(frozen=True)
class Mechanism:
    id: str
    title: str
    issues: tuple[str, ...]          # included issue URLs (G5_search.csv)
    pattern: str                     # regex over a model or macro file
    rewrite: Callable[[re.Match], str]


_GH = "https://github.com/dbt-labs/"
_MS = "https://learn.microsoft.com/en-us/sql/t-sql/"
_V = "?view=sql-server-ver17"
# An integer column (cast to integer in staging) or a decimal literal.
_DEC_TOK = r"(?:\w+\.(?:quantity|pickups_per_week)|\b\d+\.\d+)"

MECHANISMS: list[Mechanism] = [
    # A decimal cast takes the dialect's default precision and scale, decimal(10,0) on
    # Databricks, so the value loses its fraction. Every parameterised decimal cast.
    Mechanism(
        id="G5-NUMSCALE",
        title="decimal cast with the default precision and scale (10, 0)",
        issues=(_GH + "dbt-utils/issues/875",
                _MS + "data-types/decimal-and-numeric-transact-sql" + _V),
        pattern=r"decimal\(\s*\d+\s*,\s*\d+\s*\)",
        rewrite=lambda m: "decimal(10, 0)",
    ),
    # T-SQL gives decimal / decimal a result scale of max(6, s1 + p2 + 1) (6 here), where
    # DuckDB returns a double. Every division whose operands are only integer columns
    # (those cast to integer in staging) and decimal literals. The value is rounded to the
    # result scale, as T-SQL does when a decimal loses scale (cast and convert page).
    Mechanism(
        id="G5-DECSCALE",
        title="decimal division kept to the T-SQL result scale of 6",
        issues=(_MS + "data-types/precision-scale-and-length-transact-sql" + _V,),
        pattern=rf"({_DEC_TOK}(?:\s*\*\s*{_DEC_TOK})*\s*/\s*\d+\.\d+)",
        rewrite=lambda m: f"round({m.group(1)}, 6)",
    ),
    # T-SQL truncates numeric and float values on conversion to an integer type; DuckDB
    # rounds. Every cast to integer whose operand is an expression (casts of bare columns
    # read raw text columns, a conversion the pages do not list as truncating).
    Mechanism(
        id="G5-INTTRUNC",
        title="conversion to integer truncates instead of rounding",
        issues=(_MS + "data-types/float-and-real-transact-sql" + _V,
                _MS + "functions/cast-and-convert-transact-sql" + _V),
        pattern=r"cast\(((?!\w+\s+as\b)(?:[^()]|\((?:[^()]|\([^()]*\))*\))+?)\s+as\s+integer\)",
        rewrite=lambda m: f"cast(trunc({m.group(1)}) as integer)",
    ),
    # A comparison with a nullable operand is written without its null guard, so a null
    # makes it unknown and the row is treated as not matching. Every "(x is null or ...)".
    Mechanism(
        id="G5-NULLPRED",
        title="null guard dropped from a comparison with a nullable operand",
        issues=(_GH + "dbt/issues/7778", _GH + "dbt-utils/issues/986",
                _GH + "dbt-utils/issues/1143"),
        pattern=r"\((\w+\.\w+) is null or ([^()]*?)\)",
        rewrite=lambda m: f"({m.group(2)})",
    ),
]


def sites(project_dir: Path = new_engine.DBT_PROJECT) -> list[dict]:
    """Every match of every mechanism outside comments, Jinja blocks and string literals."""
    files = sorted(list((project_dir / "models").rglob("*.sql"))
                   + list((project_dir / "macros").rglob("*.sql")))
    out = []
    for mech in MECHANISMS:
        for path in files:
            rel = path.relative_to(project_dir).as_posix()
            text = path.read_text(encoding="utf-8")
            mask = faults._excluded_mask(text)
            for m in re.finditer(mech.pattern, text):
                if mask[m.start()]:
                    continue
                out.append({"mechanism": mech.id, "file": rel, "offset": m.start(),
                            "original": m.group(), "replace": mech.rewrite(m)})
    return out


def catalog() -> list[dict]:
    by_id = {m.id: m for m in MECHANISMS}
    out = []
    for k, s in enumerate(sites(), 1):
        mech = by_id[s["mechanism"]]
        out.append({"id": f"R{k:02d}", "category": "G5_real", "operator": mech.id,
                    "source": "; ".join(mech.issues),
                    "title": f"{mech.id}: {s['original']!r} -> {s['replace']!r} in {s['file']}",
                    "edits": [{k2: s[k2] for k2 in ("file", "offset", "original", "replace")}]})
    return out


def write_catalog() -> int:
    included = set()
    if SEARCH.exists():
        rec = pd.read_csv(SEARCH, dtype=str, keep_default_na=False)
        included = set(rec.loc[rec.decision == "include", "url"])
    for m in MECHANISMS:
        missing = set(m.issues) - included
        if missing:
            raise ValueError(f"{m.id}: issues not marked include in the search record: {missing}")
    fl = catalog()
    CATALOG.parent.mkdir(parents=True, exist_ok=True)
    CATALOG.write_text("# Generated by `python -m pdv3.g5 catalog`; do not edit. Protocol §5.2.\n"
                       + yaml.safe_dump({"faults": fl}, sort_keys=False, allow_unicode=True),
                       encoding="utf-8")
    return len(fl)


if __name__ == "__main__":
    cmd = sys.argv[1:] or ["sites"]
    if cmd == ["sites"]:
        for s in sites():
            print(s["mechanism"], s["file"], s["offset"], repr(s["original"]), "->", repr(s["replace"]))
    elif cmd == ["catalog"]:
        print(write_catalog(), "faults")
    else:
        sys.exit(__doc__)
