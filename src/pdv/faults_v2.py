"""v2 faults: per-seed data, scoped blind mutants (G1) and per-seed ground truth.

Implements docs/preregistration_v2.md sections 4, 5 and 9.1. This module never runs a
validation strategy: it only runs mutants and compares them with ledger-adjusted legacy.

python -m pdv.faults_v2 data SEED [SEED ...]  # write data for the seeds named
python -m pdv.faults_v2 draw pilot         # pilot draw (section 9.1)
python -m pdv.faults_v2 draw G1 N CAP      # confirmatory draw, n = N, cap = CAP
python -m pdv.faults_v2 run dryrun_v1      # v1 faults on seed 540 (dry run)
python -m pdv.faults_v2 catalogs           # write the fixed G2 and G4 catalogs
"""
from __future__ import annotations

import gzip
import math
import re
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import yaml

from pdv import faults, generate_data, legacy_engine, new_engine
from pdv.io import RAW_DIR, ROOT, normalize_quotes

SEEDS = [540, 5401, 5402, 5403, 5404]
PILOT_SEED = 5499
G1_MUTATION_SEED = 5450
PILOT_MUTATION_SEED = 5440
SCOPE_TYPES = ["none", "attribute", "date_window"]
SCOPE_PROBS = [0.2, 0.5, 0.3]
LOW_INCIDENCE_SHARE = 0.02
VALID_SEED_SHARE = 0.6           # valid on >= 3 of 5 seeds
PILOT_LOW_TARGET = 30
PILOT_MAX_DRAWS = 600
BATCH = 8                        # mutants run in parallel; classified in draw order

V2_DATA = ROOT / "data" / "v2"
V2_RESULTS = ROOT / "results" / "v2"
V2_BUILD = ROOT / "build" / "v2"
V2_CATALOGS = ROOT / "faults" / "v2"

# Fault sets: which seeds they run on and where their faults come from.
SETS = {
    "pilot": {"seeds": [PILOT_SEED], "draw_seed": PILOT_MUTATION_SEED},
    "G1": {"seeds": SEEDS, "draw_seed": G1_MUTATION_SEED},
    "G2": {"seeds": SEEDS, "catalog": V2_CATALOGS / "G2_dialect.yaml"},
    "G4": {"seeds": SEEDS, "catalog": V2_CATALOGS / "G4_key.yaml"},
    "G3": {"seeds": SEEDS, "catalog": V2_CATALOGS / "G3_hand.yaml"},
    "dryrun_v1": {"seeds": [540], "catalog": [faults.CATALOG, faults.BLIND_CATALOG]},
}


# --- data (section 4) ---------------------------------------------------------
def data_dir(seed: int) -> Path:
    """Seed 540 is the v1 data in data/raw, which v2 never rewrites."""
    return RAW_DIR if seed == 540 else V2_DATA / f"seed_{seed}"


def write_seed_data(seed: int) -> Path:
    out = data_dir(seed)
    if seed == 540:
        return out
    params = yaml.safe_load((ROOT / "params" / "cost_inputs.yaml").read_text())
    params["seed"] = seed
    generate_data.write(generate_data.generate(params), out)
    return out


def baseline(seed: int) -> tuple[pd.DataFrame, Path]:
    """Ledger-adjusted legacy output and the unmutated dbt warehouse for one seed."""
    ref = legacy_engine.price_all(data_dir(seed), fix_known_defects=True)
    work = V2_BUILD / "baseline" / f"seed_{seed}"
    if not (work / "warehouse.duckdb").exists():
        new_engine.run_and_test(work, data_dir(seed))
    return ref, work


# --- scopes (section 5.1) -----------------------------------------------------
# Attribute scopes: column -> (dbt model holding its distinct values, lookup SQL that maps
# a value to service ids, models that lookup reads).
ATTRIBUTES = {
    "market_id": ("stg_markets", ["stg_services", "stg_customers"],
                  "select s.service_id from {{{{ ref('stg_services') }}}} s join "
                  "{{{{ ref('stg_customers') }}}} c on c.customer_id = s.customer_id "
                  "where c.market_id = {v}"),
    "segment": ("stg_segments", ["stg_services", "stg_customers"],
                "select s.service_id from {{{{ ref('stg_services') }}}} s join "
                "{{{{ ref('stg_customers') }}}} c on c.customer_id = s.customer_id "
                "where c.segment = {v}"),
    "material": ("stg_materials", ["stg_services"],
                 "select service_id from {{{{ ref('stg_services') }}}} where material = {v}"),
    "container_class": ("stg_containers", ["stg_services", "stg_containers"],
                        "select s.service_id from {{{{ ref('stg_services') }}}} s join "
                        "{{{{ ref('stg_containers') }}}} k on k.container_code = s.container_code "
                        "where k.container_class = {v}"),
}
DATE_COLUMNS = ["quote_date", "week_start"]
DATE_LOOKUP = ("select service_id from {{{{ ref('stg_services') }}}} "
               "where date_trunc('week', quote_date) = {v}")


def _lit(v) -> str:
    return "'" + str(v).replace("'", "''") + "'"


def scope_vocabulary(seed: int = 540) -> dict:
    """Model output columns and scope values, read from the unmutated seed-540 warehouse."""
    _, work = baseline(seed)
    con = duckdb.connect(str(work / "warehouse.duckdb"), read_only=True)
    cols: dict[str, list[str]] = {}
    for model, col in con.execute("select table_name, column_name from information_schema.columns "
                                  "where table_schema = 'main' order by table_name, ordinal_position"
                                  ).fetchall():
        cols.setdefault(model, []).append(col)
    values = {a: sorted(str(v) for (v,) in con.execute(
                  f"select distinct {a} from main.{src} where {a} is not null").fetchall())
              for a, (src, _, _) in ATTRIBUTES.items()}
    weeks = sorted(str(v) for (v,) in con.execute(
        "select distinct cast(date_trunc('week', quote_date) as date) from main.stg_services"
    ).fetchall())
    con.close()
    return {"columns": cols, "values": values, "weeks": weeks}


def scope_options(model: str, columns: list[str]) -> dict[str, list[tuple[str, str]]]:
    """For each scope type, the (column, how) pairs usable in this model: `direct` on its
    own output, or `lookup` through service_id when the lookup does not read the model."""
    attr = []
    for a, (_, reads, _) in ATTRIBUTES.items():
        if a in columns:
            attr.append((a, "direct"))
        elif "service_id" in columns and model not in reads:
            attr.append((a, "lookup"))
    date = [(c, "direct") for c in DATE_COLUMNS if c in columns]
    if not date and "service_id" in columns and model != "stg_services":
        date = [("quote_date", "lookup")]
    return {"attribute": attr, "date_window": date}


def predicate(scope: dict) -> str:
    col, how, v = scope["column"], scope["how"], scope["value"]
    if scope["type"] == "attribute":
        return (f"{col} = {_lit(v)}" if how == "direct"
                else f"service_id in ({ATTRIBUTES[col][2].format(v=_lit(v))})")
    if how == "direct":
        return f"date_trunc('week', {col}) = date {_lit(v)}"
    return f"service_id in ({DATE_LOOKUP.format(v='date ' + _lit(v))})"


def scoped_sql(original: str, mutated: str, pred: str) -> str:
    """Rows matching the scope come from the mutated model, all others from the original."""
    return ("-- v2 scoped mutant: mutated rows where the scope holds, original rows elsewhere\n"
            f"with __pdv_mutated as (\n{mutated}\n),\n__pdv_original as (\n{original}\n)\n"
            f"select * from __pdv_mutated where coalesce({pred}, false)\n"
            "union all\n"
            f"select * from __pdv_original where not coalesce({pred}, false)\n")


# --- drawing G1 mutants (section 5.1) -----------------------------------------
def model_of(file: str) -> str | None:
    return None if file.startswith("macros/") else file.rsplit("/", 1)[-1].removesuffix(".sql")


def draw_mutants(seed: int, count: int, vocab: dict, prefix: str) -> list[dict]:
    """The first `count` mutants of the seeded draw order. Identical mutants (same site
    and scope) are not drawn twice: a repeat is skipped and the draw continues."""
    sites = faults.mutation_sites()
    rng = np.random.default_rng(seed)
    out, seen = [], set()
    while len(out) < count:
        site = sites[int(rng.integers(len(sites)))]
        stype = str(rng.choice(SCOPE_TYPES, p=SCOPE_PROBS))
        model = model_of(site["file"])
        opts = scope_options(model, vocab["columns"].get(model, [])) if model else {}
        scope = {"type": "none"}
        if stype != "none" and opts.get(stype):
            col, how = opts[stype][int(rng.integers(len(opts[stype])))]
            pool = vocab["values"][col] if stype == "attribute" else vocab["weeks"]
            scope = {"type": stype, "column": col, "how": how,
                     "value": pool[int(rng.integers(len(pool)))]}
        key = (site["file"], site["offset"], site["replace"], tuple(sorted(scope.items())))
        if key in seen:
            continue
        seen.add(key)
        where = "" if scope["type"] == "none" else f" [scope {scope['column']} = {scope['value']}]"
        out.append({
            "id": f"{prefix}{len(out) + 1:04d}", "category": "G1_scoped",
            "operator": site["operator"], "scope": scope,
            "title": f"{site['operator']}: {site['original']!r} -> {site['replace']!r} "
                     f"in {site['file']}{where}",
            "edits": [{k: site[k] for k in ("file", "offset", "original", "replace")}],
        })
    return out


# --- G2: documented dialect differences (section 5.2) ----------------------------
# Column types as cast in staging; a numeric literal "52.0" is read as T-SQL int 52.
INT_COLUMNS = {"quantity", "pickups_per_week"}
STRING_COLUMNS = {"service_id", "customer_id", "market_id", "segment", "material",
                  "container_code", "container_class", "region", "disposal_site_id",
                  "volume_unit"}
G2_SOURCES = {
    "G2-DIV": "learn.microsoft.com/.../divide-transact-sql; docs.snowflake.com/.../operators-arithmetic",
    "G2-WEEK": "learn.microsoft.com/.../datediff-transact-sql, set-datefirst-transact-sql; "
               "docs.snowflake.com/.../functions-date-time",
    "G2-CASE": "learn.microsoft.com/ef/core/miscellaneous/collations-and-case-sensitivity; "
               "docs.snowflake.com/.../collation",
}
_FACTOR = r"[\w.]+"
_INT_LITERAL = re.compile(r"\d+(?:\.0+)?")


def _is_int_factor(tok: str) -> bool:
    return bool(_INT_LITERAL.fullmatch(tok)) or tok.rsplit(".", 1)[-1] in INT_COLUMNS


def _as_int(tok: str) -> str:
    return tok.split(".")[0] if _INT_LITERAL.fullmatch(tok) else tok


def g2_sites(project_dir: Path = new_engine.DBT_PROJECT) -> list[dict]:
    """Text scan of the unmutated models for the three applicable G2 candidates."""
    sites = []
    for path in sorted((project_dir / "models").rglob("*.sql")):
        rel = path.relative_to(project_dir).as_posix()
        text = path.read_text(encoding="utf-8")
        mask = faults._excluded_mask(text)

        def add(m, replace, cand):
            if not mask[m.start()]:
                sites.append({"file": rel, "offset": m.start(), "original": m.group(),
                              "replace": replace, "candidate": cand})

        # G2-DIV (a): a product of integer-typed factors divided by an integer literal
        # truncates in T-SQL.
        for m in re.finditer(rf"({_FACTOR}(?:\s*\*\s*{_FACTOR})*)\s*/\s*({_FACTOR})", text):
            if "//" in m.group():
                continue
            left = re.split(r"\s*\*\s*", m.group(1))
            if all(_is_int_factor(t) for t in left) and _INT_LITERAL.fullmatch(m.group(2)):
                lhs = " * ".join(_as_int(t) for t in left)
                add(m, f"({lhs}) // {_as_int(m.group(2))}", "G2-DIV")
        # G2-DIV (b): integer division written for one engine returns a decimal in the other.
        for m in re.finditer(r"//", text):
            add(m, "/", "G2-DIV")
        # G2-WEEK: a Monday-to-Sunday week window becomes Sunday-to-Saturday.
        for m in re.finditer(r"(\w+)\.week_start <= (\w+)\.quote_date\s+and\s+\2\.quote_date "
                             r"< \1\.week_start \+ interval 7 day", text):
            f, x = m.group(1), m.group(2)
            add(m, f"{f}.week_start - interval 1 day <= {x}.quote_date\n    and "
                   f"{x}.quote_date < {f}.week_start + interval 6 day", "G2-WEEK")
        # G2-CASE: every string equality compared case-insensitively.
        for m in re.finditer(r"([\w.]+) = ([\w.]+|'[^']*')", text):
            a, b = m.group(1), m.group(2)
            if a.rsplit(".", 1)[-1] in STRING_COLUMNS or b.rsplit(".", 1)[-1] in STRING_COLUMNS:
                add(m, f"lower({a}) = lower({b})", "G2-CASE")
    return sites


def g2_faults() -> list[dict]:
    out = []
    for k, s in enumerate(g2_sites(), 1):
        out.append({"id": f"D{k:02d}", "category": "G2_dialect", "operator": s["candidate"],
                    "source": G2_SOURCES[s["candidate"]],
                    "title": f"{s['candidate']}: {s['original']!r} -> {s['replace']!r} in {s['file']}",
                    "edits": [{k2: s[k2] for k2 in ("file", "offset", "original", "replace")}]})
    return out


# --- G4: key-identity faults (section 5.5) ----------------------------------------
G4_SCOPE_SEED = 5480
KEY_PREFIX = "K-"
FCT = "models/marts/fct_quotes.sql"


def g4_faults(vocab: dict) -> list[dict]:
    """The four G4 faults. Scope values drawn with G4_SCOPE_SEED by the section 5.1 rules."""
    rng = np.random.default_rng(G4_SCOPE_SEED)
    opts = scope_options("fct_quotes", vocab["columns"]["fct_quotes"])
    col, how = opts["attribute"][int(rng.integers(len(opts["attribute"])))]
    attr = {"type": "attribute", "column": col, "how": how,
            "value": vocab["values"][col][int(rng.integers(len(vocab["values"][col])))]}

    def week():
        c, h = opts["date_window"][0]
        return {"type": "date_window", "column": c, "how": h,
                "value": vocab["weeks"][int(rng.integers(len(vocab["weeks"])))]}

    spec = [("K1A", "K1", attr, True, "duplicate under a new key (attribute scope)"),
            ("K1W", "K1", week(), True, "duplicate under a new key (parallel-run week)"),
            ("K2", "K2", week(), False, "key collision after a sequence restart"),
            ("K3", "K3", {"type": "none"}, True, "re-key of rows with a null key column")]
    return [{"id": fid, "category": "G4_key", "operator": pat, "edits": [],
             "key_pattern": {"pattern": pat, "scope": scope, "crosswalk": cw},
             "title": f"{pat}: {title}" + ("" if scope["type"] == "none"
                                          else f" [scope {scope['column']} = {scope['value']}]")}
            for fid, pat, scope, cw, title in spec]


def key_sql(original: str, kp: dict) -> str:
    """fct_quotes wrapped so that keys change as the pattern says (section 5.5)."""
    base = f"with __pdv_base as (\n{original}\n)"
    new_key = f"'{KEY_PREFIX}' || service_id"
    if kp["pattern"] == "K1":
        return (f"{base}\nselect * from __pdv_base\nunion all\n"
                f"select * replace ({new_key} as service_id) from __pdv_base\n"
                f"where coalesce({predicate(kp['scope'])}, false)\n")
    if kp["pattern"] == "K2":
        return (f"{base},\n__pdv_all as (select service_id, row_number() over (order by service_id)"
                f" as rn from __pdv_base),\n"
                f"__pdv_hit as (select service_id, row_number() over (order by service_id) as rn"
                f" from __pdv_base where coalesce({predicate(kp['scope'])}, false)),\n"
                "__pdv_map as (select h.service_id as old_id, a.service_id as new_id\n"
                "    from __pdv_hit h join __pdv_all a on a.rn = h.rn)\n"
                "select b.* replace (coalesce(m.new_id, b.service_id) as service_id)\n"
                "from __pdv_base b left join __pdv_map m on m.old_id = b.service_id\n")
    if kp["pattern"] == "K3":
        return (f"{base}\nselect * replace (case when service_id in (select service_id from "
                "{{ ref('stg_services') }} where discount_pct is null) "
                f"then {new_key} else service_id end as service_id) from __pdv_base\n")
    raise ValueError(f"unknown key pattern {kp['pattern']}")


def crosswalk(quotes: pd.DataFrame) -> pd.DataFrame:
    """Map new keys back to legacy keys (the crosswalk of section 5.5)."""
    out = quotes.copy()
    out["service_id"] = out.service_id.str.removeprefix(KEY_PREFIX)
    return out


def write_fixed_catalogs() -> dict[str, int]:
    """Write G2 and G4 catalogs once, from the unmutated project and seed-540 vocabulary."""
    V2_CATALOGS.mkdir(parents=True, exist_ok=True)
    head = "# Generated by `python -m pdv.faults_v2 catalogs`; do not edit. Section {s}.\n"
    sets = {"G2": (g2_faults(), "5.2"), "G4": (g4_faults(scope_vocabulary()), "5.5")}
    for name, (fl, sec) in sets.items():
        SETS[name]["catalog"].write_text(head.format(s=sec) + yaml.safe_dump(
            {"faults": fl}, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return {k: len(v[0]) for k, v in sets.items()}


def load_set_faults(name: str) -> list[dict]:
    cat = SETS[name].get("catalog")
    paths = cat if isinstance(cat, list) else [cat]
    out = []
    for p in paths:
        for f in faults.load_catalog(p):
            out.append({**f, "scope": f.get("scope", {"type": "none"})})
    return out


# --- running a fault on every seed (section 5.4) ------------------------------
def build_project(fault: dict, dest: Path) -> Path:
    project = new_engine.copy_project(dest)
    faults.apply_edits(project, fault["edits"])
    scope = fault.get("scope", {"type": "none"})
    if scope["type"] != "none":
        rel = fault["edits"][0]["file"]
        original = (new_engine.DBT_PROJECT / rel).read_text(encoding="utf-8")
        mutated = (project / rel).read_text(encoding="utf-8")
        (project / rel).write_text(scoped_sql(original, mutated, predicate(scope)),
                                   encoding="utf-8")
    if fault.get("key_pattern"):
        original = (project / FCT).read_text(encoding="utf-8")
        (project / FCT).write_text(key_sql(original, fault["key_pattern"]), encoding="utf-8")
    return project


def quotes_path(set_name: str, fault_id: str, seed: int) -> Path:
    return V2_BUILD / set_name / fault_id / f"seed_{seed}" / "quotes.csv.gz"


def _run_once(project: Path, work: Path, seed: int) -> tuple[pd.DataFrame, list[str]]:
    # new_engine.run without its final read: that read normalizes, and normalizing fails
    # on fractional fuel steps before _normalize_mutant can mark them
    work.mkdir(parents=True, exist_ok=True)
    (work / "dbt_stdout.txt").unlink(missing_ok=True)
    new_engine.load_warehouse(work / "warehouse.duckdb", data_dir(seed))
    if new_engine._dbt("run", work, project).returncode != 0:
        log = (work / "dbt_stdout.txt").relative_to(ROOT).as_posix()
        raise new_engine.DbtRunError(f"dbt run failed; see {log}")
    raw = new_engine.read_quotes(work, normalize=False)
    # a mutant can turn fuel_steps into DECIMAL, which arrives as Python Decimal objects
    raw["fuel_steps"] = pd.to_numeric(raw["fuel_steps"].map(
        lambda v: None if pd.isna(v) else float(v)), errors="coerce")
    quotes = faults._normalize_mutant(raw)
    new_engine._dbt("test", work, project)
    return quotes, new_engine.failing_tests(work)


def run_fault(set_name: str, fault: dict, refs: dict[int, pd.DataFrame]) -> list[dict]:
    """Ground truth of one fault on every seed of its set. A run that fails is repeated
    once (section 8); quotes are kept so experiment_v2 can run the strategies."""
    base = V2_BUILD / set_name / fault["id"]
    rows = []
    try:
        project = build_project(fault, base / "project")
    except ValueError as exc:
        return [{"fault_id": fault["id"], "seed": s, "status": "patch_error",
                 "error": str(exc)[:300]} for s in refs]
    for seed, ref in refs.items():
        row = {"fault_id": fault["id"], "seed": seed}
        work = base / f"seed_{seed}" / "work"
        for attempt in (1, 2):
            try:
                quotes, failing = _run_once(project, work, seed)
                break
            except Exception as exc:
                err = f"{type(exc).__name__}: {exc}"[:300]
        else:
            rows.append({**row, "status": "run_error", "error": err})
            continue
        # G4 ground truth is per business record: new keys mapped back first (5.5)
        cw = fault.get("key_pattern", {}).get("crosswalk", False)
        gt = faults.ground_truth(ref, crosswalk(quotes) if cw else quotes)
        row.update(status="ok", error="", attempts=attempt, n_quotes=len(ref), **gt,
                   dbt_tests_failing=len(failing))
        path = quotes_path(set_name, fault["id"], seed)
        with gzip.open(path, "wt", encoding="utf-8", newline="") as fh:
            quotes.to_csv(fh, index=False)
        (path.parent / "failing_tests.txt").write_text("\n".join(failing), encoding="utf-8")
        rows.append(row)
    # keep only quotes and failing tests (~100 KB per seed); warehouses are ~4 MB each
    for seed in refs:
        shutil.rmtree(base / f"seed_{seed}" / "work", ignore_errors=True)
    return rows


def classify(gt: pd.DataFrame, n_seeds: int) -> pd.DataFrame:
    """Per fault: valid seeds, validity, incidence class and decision-only flag."""
    g = gt.copy()
    g["valid_on_seed"] = (g.status == "ok") & (g.decision_changed_quotes.fillna(0) > 0)
    g["share"] = g.decision_changed_quotes / g.n_quotes
    v = g[g.valid_on_seed]
    per = v.groupby("fault_id").agg(valid_seeds=("seed", "size"), incidence=("share", "mean"),
                                    max_abs_price_dev=("abs_price_dev", "max"))
    out = pd.DataFrame({"fault_id": g.fault_id.unique()}).merge(per, on="fault_id", how="left")
    out["valid_seeds"] = out.valid_seeds.fillna(0).astype(int)
    out["valid"] = out.valid_seeds >= math.ceil(VALID_SEED_SHARE * n_seeds)
    out["incidence_class"] = np.where(~out.valid, "", np.where(
        out.incidence < LOW_INCIDENCE_SHARE, "low", "high"))
    out["decision_only"] = out.valid & (out.max_abs_price_dev == 0)
    return out.drop(columns="max_abs_price_dev")


# --- drivers -------------------------------------------------------------------
def _paths(set_name: str) -> dict[str, Path]:
    d = V2_RESULTS / set_name
    d.mkdir(parents=True, exist_ok=True)
    return {"gt": d / "ground_truth.csv", "faults": d / "faults.csv",
            "catalog": V2_CATALOGS / f"{set_name}_drawn.yaml"}


def run_set(set_name: str, fault_list: list[dict], workers: int = 4) -> pd.DataFrame:
    """Run faults not yet in the set's ground truth (resumable) and return all rows."""
    p = _paths(set_name)
    prev = pd.read_csv(p["gt"]) if p["gt"].exists() else pd.DataFrame({"fault_id": []})
    todo = [f for f in fault_list if f["id"] not in set(prev.fault_id)]
    refs = {s: baseline(s)[0] for s in SETS[set_name]["seeds"]}
    with ThreadPoolExecutor(workers) as pool:
        rows = [r for rs in pool.map(lambda f: run_fault(set_name, f, refs), todo) for r in rs]
    gt = pd.concat([prev, pd.DataFrame(rows)], ignore_index=True)
    order = {f["id"]: i for i, f in enumerate(fault_list)}
    gt = gt[gt.fault_id.isin(order)].sort_values(
        ["fault_id", "seed"], key=lambda c: c.map(order) if c.name == "fault_id" else c)
    gt.to_csv(p["gt"], index=False)
    return gt.reset_index(drop=True)


def apply_quotas(cls: pd.DataFrame, order: list[str], low_quota: int | None,
                 high_quota: int | None) -> tuple[pd.DataFrame, bool]:
    """Walk faults in draw order; keep valid ones until their class quota is full (None =
    no quota). Returns the classification with a `use` column, and whether both are met."""
    cls = cls.set_index("fault_id").loc[order].reset_index()
    quota = {"low": low_quota, "high": high_quota}
    kept = {"low": 0, "high": 0}
    use, done_at = [], None
    for i, r in enumerate(cls.itertuples()):
        if done_at is not None:
            use.append("after_stop")
            continue
        if not r.valid:
            use.append("invalid")
        elif quota[r.incidence_class] is not None and kept[r.incidence_class] >= quota[r.incidence_class]:
            use.append("over_quota")
        else:
            kept[r.incidence_class] += 1
            use.append("kept")
        met = all(q is None or kept[c] >= q for c, q in quota.items() if q is not None) and \
            any(q is not None for q in quota.values())
        if met:
            done_at = i
    cls["use"] = use
    return cls, done_at is not None


def draw(set_name: str, n: int | None = None, cap: int | None = None,
         workers: int = 4) -> pd.DataFrame:
    """Draw mutants in seeded order, in batches, until the quotas are met or the cap is hit."""
    cfg = SETS[set_name]
    if set_name == "pilot":
        low_q, high_q, cap = PILOT_LOW_TARGET, None, PILOT_MAX_DRAWS
    else:
        low_q = high_q = n // 2
    vocab = scope_vocabulary()
    p = _paths(set_name)
    count = BATCH
    while True:
        fault_list = draw_mutants(cfg["draw_seed"], min(count, cap), vocab,
                                  prefix="P" if set_name == "pilot" else "M")
        gt = run_set(set_name, fault_list, workers)
        cls, met = apply_quotas(classify(gt, len(cfg["seeds"])),
                                [f["id"] for f in fault_list], low_q, high_q)
        if met or count >= cap:
            break
        count += BATCH
    meta = {f["id"]: f for f in fault_list}
    cls["operator"] = cls.fault_id.map(lambda i: meta[i]["operator"])
    cls["scope_type"] = cls.fault_id.map(lambda i: meta[i]["scope"]["type"])
    cls.to_csv(p["faults"], index=False)
    header = (f"# {set_name}: mutants drawn in order (mutation seed {cfg['draw_seed']}), "
              f"quotas low={low_q} high={high_q}, cap={cap}, quotas met: {met}.\n"
              "# Generated by pdv.faults_v2; do not edit. Offsets refer to the unmutated project.\n")
    p["catalog"].parent.mkdir(parents=True, exist_ok=True)
    p["catalog"].write_text(header + yaml.safe_dump({"faults": fault_list}, sort_keys=False,
                                                    allow_unicode=True), encoding="utf-8")
    return cls


def run_catalog_set(set_name: str, workers: int = 4) -> pd.DataFrame:
    """Sets with a fixed catalog (G2, G3, dryrun_v1): run all, classify, keep every valid one."""
    fault_list = load_set_faults(set_name)
    gt = run_set(set_name, fault_list, workers)
    cls = classify(gt, len(SETS[set_name]["seeds"]))
    cls["use"] = np.where(cls.valid, "kept", "invalid")
    meta = {f["id"]: f for f in fault_list}
    cls["operator"] = cls.fault_id.map(lambda i: meta[i].get("operator", meta[i]["category"]))
    cls["scope_type"] = "none"
    cls.to_csv(_paths(set_name)["faults"], index=False)
    return cls


def faults_of_set(set_name: str) -> dict[str, dict]:
    """Fault definitions by id: drawn catalog for G1/pilot, fixed catalog otherwise."""
    if "draw_seed" in SETS[set_name]:
        return {f["id"]: f for f in faults.load_catalog(_paths(set_name)["catalog"])}
    return {f["id"]: f for f in load_set_faults(set_name)}


def load_quotes(set_name: str, fault_id: str, seed: int) -> pd.DataFrame:
    return normalize_quotes(pd.read_csv(quotes_path(set_name, fault_id, seed)))


def failing_tests(set_name: str, fault_id: str, seed: int) -> list[str]:
    text = (quotes_path(set_name, fault_id, seed).parent / "failing_tests.txt").read_text(
        encoding="utf-8")
    return [t for t in text.splitlines() if t]


if __name__ == "__main__":
    cmd, args = sys.argv[1], sys.argv[2:]
    pd.set_option("display.width", 200)
    if cmd == "data":                      # only the seeds named: 5401-5404 after registration
        for s in (int(a) for a in args):
            print(s, write_seed_data(s))
    elif cmd == "draw":
        name = args[0]
        res = draw(name, *(int(a) for a in args[1:3])) if name != "pilot" else draw(name)
        print(res.groupby(["use", "incidence_class"]).size())
    elif cmd == "catalogs":
        print(write_fixed_catalogs())
    elif cmd == "run":
        res = run_catalog_set(args[0])
        print(res.groupby(["use", "incidence_class"]).size())
    else:
        sys.exit(f"unknown command {cmd}")
