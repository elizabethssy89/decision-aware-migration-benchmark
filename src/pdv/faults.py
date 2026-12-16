"""Fault injection: hand-written catalog, blind mutation generator, and ground truth.

python -m pdv.faults run [ID ...]  # inject faults not yet run (or the given ids)
python -m pdv.faults blind-fill    # top up blind mutants until 30 are valid, run them
"""
from __future__ import annotations

import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from pdv import legacy_engine, new_engine
from pdv.compare import diff_quotes
from pdv.io import ROOT, normalize_quotes

CATALOG = ROOT / "faults" / "catalog.yaml"
BLIND_CATALOG = ROOT / "faults" / "blind_catalog.yaml"
RESULTS = ROOT / "results" / "fault_ground_truth.csv"
FAULT_BUILD = ROOT / "build" / "faults"
BLIND_SEED = 540
BLIND_COUNT = 40
BLIND_MIN_VALID = 30
BLIND_BATCH = 10


# --- catalogs -----------------------------------------------------------------
def load_catalog(path: Path = CATALOG) -> list[dict]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))["faults"]


def apply_edits(project_dir: Path, edits: list[dict]) -> None:
    """Apply `find/replace` edits (exactly one match each) or `offset` edits in place."""
    by_file: dict[str, list[dict]] = {}
    for e in edits:
        by_file.setdefault(e["file"], []).append(e)
    for rel, file_edits in by_file.items():
        path = project_dir / rel
        text = path.read_text(encoding="utf-8")
        # offset edits refer to the original text: apply from the end backwards
        for e in sorted([e for e in file_edits if "offset" in e], key=lambda e: -e["offset"]):
            start, end = e["offset"], e["offset"] + len(e["original"])
            if text[start:end] != e["original"]:
                raise ValueError(f"{rel}@{start}: expected {e['original']!r}")
            text = text[:start] + e["replace"] + text[end:]
        for e in [e for e in file_edits if "find" in e]:
            n = text.count(e["find"])
            if n != 1:
                raise ValueError(f"{rel}: find string occurs {n} times: {e['find']!r}")
            text = text.replace(e["find"], e["replace"])
        path.write_text(text, encoding="utf-8")


# --- blind mutation generator (preregistration section 7) ---------------------
_EXCLUDED = re.compile(r"--[^\n]*|\{#.*?#\}|\{\{.*?\}\}|\{%.*?%\}|'[^']*'", re.S)
_NUMERIC_COLUMNS = [
    "quantity", "pickups_per_week", "discount_pct", "labor_rate_per_hour",
    "min_monthly_charge", "volume_value", "minutes_per_lift", "monthly_rental",
    "density_lb_per_yd3", "margin_pct", "rate_per_ton", "price_per_gal", "fill_factor",
    "gal_per_yd3", "disposal_cost", "haul_cost", "rental_cost", "fuel_steps",
    "fuel_step_pct", "monthly_lifts", "volume_yd3", "base_cost", "discounted_price",
]


def _excluded_mask(text: str) -> np.ndarray:
    mask = np.zeros(len(text), dtype=bool)
    for m in _EXCLUDED.finditer(text):
        mask[m.start():m.end()] = True
    return mask


def _matching_paren(text: str, open_idx: int) -> int:
    depth = 0
    for i in range(open_idx, len(text)):
        depth += {"(": 1, ")": -1}.get(text[i], 0)
        if depth == 0:
            return i
    raise ValueError("unbalanced parentheses")


def _split_top_level(args: str) -> list[str]:
    parts, depth, cur = [], 0, ""
    for ch in args:
        depth += {"(": 1, ")": -1}.get(ch, 0)
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    return parts + [cur]


def mutation_sites(project_dir: Path = new_engine.DBT_PROJECT) -> list[dict]:
    files = sorted(list((project_dir / "models").rglob("*.sql"))
                   + list((project_dir / "macros").rglob("*.sql")))
    sites = []
    for path in files:
        rel = path.relative_to(project_dir).as_posix()
        text = path.read_text(encoding="utf-8")
        mask = _excluded_mask(text)

        def add(start, original, replace, operator):
            if not mask[start:start + len(original)].any():
                sites.append({"file": rel, "offset": start, "original": original,
                              "replace": replace, "operator": operator})

        # relational-operator boundary swap
        for m in re.finditer(r"<=|>=|<>|<|>", text):
            swap = {"<": "<=", "<=": "<", ">": ">=", ">=": ">"}.get(m.group())
            if swap:
                add(m.start(), m.group(), swap, "ror")
        # dropped coalesce
        for m in re.finditer(r"\bcoalesce\(", text):
            close = _matching_paren(text, m.end() - 1)
            original = text[m.start():close + 1]
            first = _split_top_level(text[m.end():close])[0].strip()
            add(m.start(), original, first, "drop_coalesce")
        # join-type change
        for m in re.finditer(r"\bleft\s+join\b", text):
            add(m.start(), m.group(), "join", "join_type")
        for m in re.finditer(r"(?<!left )\bjoin\b", text):
            add(m.start(), m.group(), "left join", "join_type")
        # constant +/- one unit of the last digit
        for m in re.finditer(r"(?<![\w.])\d+(?:\.\d+)?(?![\w.])", text):
            lit = m.group()
            dec = len(lit.split(".")[1]) if "." in lit else 0
            unit = 10 ** -dec
            for sign in (+1, -1):
                v = float(lit) + sign * unit
                if v < 0:
                    continue
                add(m.start(), lit, f"{v:.{dec}f}", "constant")
        # swapped column: replace one reference with the next numeric column in the file
        present = [c for c in _NUMERIC_COLUMNS if re.search(rf"\b{c}\b", text)]
        for i, col in enumerate(present):
            if len(present) < 2:
                break
            other = present[(i + 1) % len(present)]
            for m in re.finditer(rf"(?<!as )\b{col}\b", text):
                add(m.start(), col, other, "swap_column")
    return sites


def generate_blind(seed: int = BLIND_SEED, n: int = BLIND_COUNT, extra: int = 0) -> list[dict]:
    """First `n` sites drawn uniformly (seed); then `extra` more from the remaining sites
    in a second seeded order (seed + 1), used only to top up to BLIND_MIN_VALID."""
    sites = mutation_sites()
    picks = sorted(np.random.default_rng(seed).choice(len(sites), size=n, replace=False))
    rest = [i for i in range(len(sites)) if i not in set(picks)]
    order = np.random.default_rng(seed + 1).permutation(rest)
    picks = list(picks) + list(order[:extra])
    faults = []
    for k, idx in enumerate(picks, 1):
        s = sites[idx]
        faults.append({
            "id": f"X{k:02d}", "category": "X_blind", "operator": s["operator"],
            "batch": "initial" if k <= n else "top_up",
            "title": f"{s['operator']}: {s['original']!r} -> {s['replace']!r} in {s['file']}",
            "edits": [{k2: s[k2] for k2 in ("file", "offset", "original", "replace")}],
        })
    return faults


def write_blind_catalog(extra: int = 0) -> list[dict]:
    faults = generate_blind(extra=extra)
    header = (f"# Blind mutants: {BLIND_COUNT} drawn uniformly (seed {BLIND_SEED}) from "
              f"{len(mutation_sites())} sites, plus {extra} top-up mutants (seed {BLIND_SEED + 1})\n"
              f"# added in batches of {BLIND_BATCH} until >= {BLIND_MIN_VALID} run and are "
              "non-equivalent.\n# Generated by `python -m pdv.faults blind-fill`; do not edit "
              "by hand. Offsets refer to the unmutated dbt project.\n")
    BLIND_CATALOG.write_text(header + yaml.safe_dump({"faults": faults}, sort_keys=False,
                                                     allow_unicode=True), encoding="utf-8")
    return faults


# --- running faults and ground truth -----------------------------------------
def _normalize_mutant(df: pd.DataFrame) -> pd.DataFrame:
    # a mutant can emit non-integer fuel steps; mark them -1 so they register as a diff
    steps = pd.to_numeric(df["fuel_steps"], errors="coerce")
    df["fuel_steps"] = steps.where(steps.isna() | (steps == steps.round()), -1)
    return normalize_quotes(df)


def run_fault(fault: dict) -> dict:
    base = FAULT_BUILD / fault["id"]
    project = new_engine.copy_project(base / "project")
    try:
        apply_edits(project, fault["edits"])
    except ValueError as exc:
        return {"status": "patch_error", "error": str(exc)}
    try:
        new_engine.run(base / "work", project_dir=project, command="run")
        quotes = _normalize_mutant(new_engine.read_quotes(base / "work", normalize=False))
        new_engine._dbt("test", base / "work", project)
        failing = new_engine.failing_tests(base / "work")
    except Exception as exc:  # compile or runtime failure of the mutant
        return {"status": "run_error", "error": f"{type(exc).__name__}: {exc}"[:300]}
    quotes.to_csv(base / "quotes.csv", index=False)
    return {"status": "ok", "quotes": quotes, "failing_tests": failing}


def effects(ref: pd.DataFrame, out: pd.DataFrame) -> pd.DataFrame:
    """Per-service effect of a fault: `ref` is ledger-adjusted legacy, `out` the mutated
    new system. Duplicated service ids count as affected and as decision changes, and
    each extra row adds its price to the deviation (it would be billed twice).
    Of duplicated rows, the one kept for comparison is the first by (service_id,
    final_price) under a stable sort, so the result does not depend on input order."""
    out = out.sort_values(["service_id", "final_price"], kind="mergesort",
                          na_position="last").reset_index(drop=True)
    dup_mask = out.service_id.duplicated(keep="first")
    extra_price = out[dup_mask].groupby("service_id").final_price.sum()
    d = diff_quotes(ref, out[~dup_mask])
    is_dup = d.service_id.isin(extra_price.index)
    # price deviation: both priced -> delta; one side null -> the non-null price
    pa = d[["service_id"]].merge(ref[["service_id", "final_price"]], how="left").final_price
    pb = d[["service_id"]].merge(out[~dup_mask][["service_id", "final_price"]],
                                 how="left").final_price
    delta = (pb.fillna(0) - pa.fillna(0)).where(pa.notna() | pb.notna(), 0)
    extra = d.service_id.map(extra_price).fillna(0).to_numpy()
    return pd.DataFrame({
        "service_id": d.service_id,
        "affected": d.any_diff | is_dup,
        "decision": d.decision_diff | is_dup,
        "price_changed": d.final_price,
        "missing": d.missing_in_b,
        "extra_rows": d.service_id.map(out[dup_mask].service_id.value_counts()).fillna(0)
                      .astype(int).to_numpy(),
        "delta": delta.to_numpy() + extra,
        "abs_delta": delta.abs().to_numpy() + extra,
    })


def ground_truth(ref: pd.DataFrame, out: pd.DataFrame) -> dict:
    e = effects(ref, out)
    return {
        "rows_out": len(out), "extra_rows": int(e.extra_rows.sum()),
        "missing_rows": int(e.missing.sum()),
        "affected_quotes": int(e.affected.sum()),
        "decision_changed_quotes": int(e.decision.sum()),
        "price_changed_quotes": int(e.price_changed.sum()),
        "abs_price_dev": round(float(e.abs_delta.sum()), 2),
        "net_price_dev": round(float(e.delta.sum()), 2),
        "ref_total_price": round(float(ref.final_price.sum()), 2),
    }


def load_fault_quotes(fault_id: str) -> pd.DataFrame:
    return normalize_quotes(pd.read_csv(FAULT_BUILD / fault_id / "quotes.csv"))


def run_all(ids: list[str] | None = None, workers: int = 4) -> pd.DataFrame:
    """Run the given fault ids (default: those not yet in the results file) and merge."""
    faults = load_catalog() + load_catalog(BLIND_CATALOG)
    prev = pd.read_csv(RESULTS) if RESULTS.exists() else pd.DataFrame({"fault_id": []})
    todo = [f for f in faults if (f["id"] in ids if ids else f["id"] not in set(prev.fault_id))]
    ref = legacy_engine.price_all(fix_known_defects=True)
    with ThreadPoolExecutor(workers) as pool:
        outcomes = list(pool.map(run_fault, todo))
    rows = []
    for f, o in zip(todo, outcomes):
        row = {"fault_id": f["id"], "category": f["category"], "title": f["title"],
               "status": o["status"], "error": o.get("error", "")}
        if o["status"] == "ok":
            gt = ground_truth(ref, o["quotes"])
            row.update(gt)
            row["dbt_tests_failing"] = len(o["failing_tests"])
            if gt["affected_quotes"] == 0:
                row["status"] = "equivalent"
        rows.append(row)
    new = pd.DataFrame(rows, columns=None if rows else ["fault_id"])
    order = {f["id"]: i for i, f in enumerate(faults)}
    df = pd.concat([prev[~prev.fault_id.isin(new.fault_id)], new], ignore_index=True)
    df = df[df.fault_id.isin(order)].sort_values("fault_id", key=lambda c: c.map(order))
    RESULTS.parent.mkdir(exist_ok=True)
    df.to_csv(RESULTS, index=False)
    return df.reset_index(drop=True)


def blind_fill() -> pd.DataFrame:
    """Top up the blind set in seeded batches until BLIND_MIN_VALID mutants are valid."""
    extra = len(load_catalog(BLIND_CATALOG)) - BLIND_COUNT if BLIND_CATALOG.exists() else 0
    write_blind_catalog(extra)
    res = run_all()
    while ((res.category == "X_blind") & (res.status == "ok")).sum() < BLIND_MIN_VALID:
        extra += BLIND_BATCH
        write_blind_catalog(extra)
        res = run_all()
    return res


SUMMARY_COLUMNS = ["fault_id", "status", "affected_quotes", "decision_changed_quotes",
                   "abs_price_dev", "net_price_dev", "extra_rows", "dbt_tests_failing"]

if __name__ == "__main__":
    cmd, args = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else ("run", [])
    pd.set_option("display.width", 200)
    if cmd == "blind-fill":
        res = blind_fill()
    elif cmd == "run":
        res = run_all(ids=args or None)
    else:
        sys.exit(f"unknown command {cmd}")
    print(res[[c for c in SUMMARY_COLUMNS if c in res]].to_string(index=False))
    print(res.groupby("category").status.value_counts().unstack(fill_value=0))
