"""Write the G5 search record `faults/v3/G5_search.csv` (protocol §5.2).

Input: `faults/v3/G5_search_raw/issues.jsonl.gz`, every issue returned by the §5.2
queries on 2026-12-08 (2,060 unique issues; the per-query counts are in
`query_log_bug.json` and `query_log_typebug.json` beside it).

Screening had two stages.

* Stage 1, by title. Every title was read. The reason recorded for an issue excluded at
  this stage is the first of the rules in `STAGE1` that its title matches, or, if none
  matches, the residual reason. The rules only name the reason; the decision to exclude
  was made by reading the title.
* Stage 2, full text. The issues in `STAGE2` were read in full (report and labels). Each
  has its own decision and reason.

python scripts/v3_g5_record.py
"""
from __future__ import annotations

import gzip
import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "faults" / "v3" / "G5_search_raw" / "issues.jsonl.gz"
OUT = ROOT / "faults" / "v3" / "G5_search.csv"
SEARCH_DATE = "2026-12-08"

INC = "include"
EXC = "exclude"

# Stage 2: read in full. key -> (decision, mechanism, reason)
STAGE2 = {
    "U875": (INC, "G5-NUMSCALE",
             "Silent wrong output: cast(... as numeric) takes the dialect's default precision "
             "and scale, decimal(10,0) on Databricks, so values are rounded to integers or "
             "become null. Confirmed by vendor documentation (Databricks CAST rules, cited "
             "from Databricks support in the report). Construct in the project: the "
             "decimal(6, 3) casts in staging."),
    "C7778": (INC, "G5-NULLPRED",
              "Silent wrong output: a predicate written as not(comparison) evaluates to "
              "null when one side is null, and the row is dropped (SQL three-valued logic). "
              "Filed by a maintainer and closed as completed with a fix. Construct in the "
              "project: the null-guarded range predicate on effective_to in "
              "int_service_costs."),
    "U986": (INC, "G5-NULLPRED",
             "Silent wrong output: equal_rowcount compares a count with the null from the "
             "unmatched side of a join; the comparison is unknown and the test passes. Closed "
             "as completed with a fix. Same mechanism as C7778."),
    "U1143": (INC, "G5-NULLPRED",
              "As U986 for fewer_rows_than: a comparison with null falls through the case "
              "expression. Closed as completed with a fix."),
    "U342": (EXC, "",
             "Same mechanism as C7778 (not(expression) with a null). Open and stale, with no "
             "maintainer confirmation; C7778 carries the mechanism."),
    "C10430": (EXC, "",
               "Same mechanism as U875 (an unparameterised number takes scale 0), but it "
               "arises from a model contract on an incremental model; neither feature is "
               "used in the project. Recorded as corroboration of U875."),
    "C14622": (EXC, "",
               "Rounding to a declared contract scale; closed by the maintainers as "
               "user configuration, and it arises from model contracts, which the project "
               "does not use."),
    "U553": (EXC, "", "Compile error (unknown type numeric on Athena), not silent output."),
    "U294": (EXC, "", "Operator precedence produces a database error on Redshift, not silent "
                      "output."),
    "U621": (EXC, "", "deduplicate loses rows when order-by columns are null (Spark nulls "
                      "first). The project has no window functions, ordering or natural join."),
    "U713": (EXC, "", "deduplicate natural join drops rows with null columns. The project has "
                      "no natural join and joins only on non-null keys."),
    "U749": (EXC, "", "As U713."),
    "U814": (EXC, "", "As U621."),
    "U824": (EXC, "", "Deprecation proposal for the deduplicate natural join (U713); no new "
                      "mechanism."),
    "U659": (EXC, "", "mutually_exclusive_ranges test ordering with zero-length ranges; a "
                      "dbt-utils test macro with window functions, no construct in the project."),
    "U981": (EXC, "", "As U659."),
    "U927": (EXC, "", "As U659 (feature request for equal start and end dates)."),
    "U414": (EXC, "", "recency compares a date with a datetime threshold that carries the "
                      "current time of day. The project has no current-time threshold."),
    "U482": (EXC, "", "datediff on timestamptz raises a database error on Redshift, not "
                      "silent output; no timestamptz in the project."),
    "C4747": (EXC, "", "Session time-zone conversion of timestamptz to date on Postgres; no "
                       "timestamptz or time zone in the project."),
    "C6453": (EXC, "", "Type name reported by column metadata, not query output."),
    "C11365": (EXC, "", "Jinja None for null values passed between models (a question; "
                        "closed as duplicate), not query output."),
    "C13941": (EXC, "", "Fusion panic on a Redshift super column; a crash."),
    "C17150": (EXC, "", "Fusion static analysis infers a wrong type for unit-test fixtures; "
                        "unit tests and static analysis are not used."),
    "C17276": (EXC, "", "As C17150 (TRUNC)."),
    "C17282": (EXC, "", "Fusion returns timestamps wrongly by precision; no timestamps in the "
                        "project."),
    "C17354": (EXC, "", "Fusion local compute divides fixed-point numbers in double; local "
                        "compute is not used, and the project computes money in double."),
}

# Stage 1: reasons for titles excluded on reading. First match wins.
STAGE1 = [
    (r"fusion|\bv2 bug|\[v2|vsce|\blsp\b|\blint\b|static.analysis|local compute|"
     r"dbt-jinja|typejinja|dbt0\d{3}|dbt1\d{3}|dbt9\d{3}|\bpanic",
     "dbt Fusion engine or editor tooling, not the query output of the project's SQL"),
    (r"snapshot|incremental|microbatch|python model|\bseed|unit.?test|contract|semantic|"
     r"metric|saved.?quer|exposure|freshness|materialized.?view|dynamic table|\budf|"
     r"ephemeral|\bclone\b|store.failures|persist_docs",
     "feature not used by the project"),
    (r"bigquery|snowflake|redshift|databricks|spark|athena|presto|trino|sql ?server|"
     r"synapse|fabric|clickhouse|exasol|vertica|duckdb|motherduck|postgres|\bmssql|\btsql|"
     r"azure|\bbq\b|iceberg|\bsnow\]|\bdbrx\b",
     "adapter-specific behaviour with no construct in the project"),
    (r"slow|performance|memory|timeout|hang|concurren|threads|parallel",
     "performance or concurrency, not silent wrong output"),
    (r"error|exception|crash|fail|traceback|unable|cannot|can't|not work|doesn't work|"
     r"does not work|broken|breaks|invalid|not found|missing|unhandled|keyerror|typeerror",
     "an error, crash or failure, not silent wrong output"),
    (r"parse|parsing|compil|jinja|macro|yaml|yml|config|selector|select|--|state:|"
     r"manifest|catalog|artifact|run_results|\blogs?\b|docs|deps|package|install|version|"
     r"profile|target|env|cli|command|deprecat|warning|retry|defer|hook|test",
     "dbt tooling (parsing, configuration, CLI, artifacts, docs or tests), not the query "
     "output of the project's SQL"),
]
RESIDUAL = ("title describes no silently wrong query output in a SQL construct the "
            "project uses")


def stage1_reason(title: str) -> str:
    t = title.lower()
    for pat, reason in STAGE1:
        if re.search(pat, t):
            return reason
    return RESIDUAL


# ---------------------------------------------------------------------------------------
# Documentation sources (protocol §5.2, amendment of 2026-12-08). Pages saved in
# G5_search_raw/docs/ (manifest.csv: URL, access date, SHA-256); read as plain text.
DOCS = ROOT / "faults" / "v3" / "G5_search_raw" / "docs"
DOC_QUERY = "protocol §5.2 amendment 2026-12-08: fixed page list"
MS = "https://learn.microsoft.com/en-us/sql/t-sql/"
V = "?view=sql-server-ver17"
SAME = "same result in the project's DuckDB SQL"

# Microsoft Learn: (page, item, decision, mechanism, reason). Every behaviour stated on
# each page, read in full.
MS_ITEMS = [
    ("data-types/decimal-and-numeric-transact-sql", "default precision 18 and scale 0 when "
     "decimal is written without (p, s)", INC, "G5-NUMSCALE",
     "Vendor documentation of the U875 mechanism (default scale 0). Corroboration: same "
     "mechanism and sites; T-SQL's default precision is 18, Databricks' 10, which give the "
     "same values for the project's fuel figures (below 1,000)."),
    ("data-types/decimal-and-numeric-transact-sql", "conversion to a lower scale rounds; "
     "overflow is an error, or null with ARITHABORT and ANSI_WARNINGS off", EXC, "",
     SAME + " (DuckDB also rounds); overflow is an error by default, and the project sets no "
     "session options."),
    ("data-types/decimal-and-numeric-transact-sql", "a constant with a decimal point is typed "
     "decimal with minimum precision and scale", EXC, "",
     "Typing only; its effect on division is the G5-DECSCALE item (precision, scale and "
     "length)."),
    ("data-types/precision-scale-and-length-transact-sql", "e1 / e2 on decimals has result "
     "scale max(6, s1 + p2 + 1)", INC, "G5-DECSCALE",
     "Silent difference: the project's monthly lifts (integer columns times 52.0, divided by "
     "12.0) are decimal / decimal; T-SQL keeps 6 decimal places (decimal(20, 6) here), "
     "DuckDB returns a double. Vendor documentation."),
    ("data-types/precision-scale-and-length-transact-sql", "+, -, * result precision and "
     "scale; reduction above precision 38", EXC, "",
     "Exact in both engines for the project's operands (decimal(6, 3) times an integer); no "
     "result reaches precision 38."),
    ("data-types/data-type-precedence-transact-sql", "lower-precedence operand converted to "
     "the higher type", EXC, "", SAME + " for the project's operands (int, decimal, double); "
     "the decimal division case is G5-DECSCALE."),
    ("data-types/float-and-real-transact-sql", "float is IEEE 754 binary floating point",
     EXC, "", SAME + " (double)."),
    ("data-types/float-and-real-transact-sql", "float to any integer type truncates", INC,
     "G5-INTTRUNC", "Silent difference: T-SQL truncates on conversion to integer, DuckDB "
     "rounds. Construct: the casts to integer of numeric expressions in "
     "int_fuel_surcharge. Vendor documentation (also the cast and convert page)."),
    ("data-types/int-bigint-smallint-and-tinyint-transact-sql", "integer constants converted "
     "to decimal(10, 0) when a query is autoparameterized", EXC, "",
     "Depends on whether the server autoparameterizes the query, which is not part of the "
     "SQL; the project has no integer constant in a decimal division."),
    ("data-types/int-bigint-smallint-and-tinyint-transact-sql", "integer constants above "
     "2,147,483,647 are typed decimal", EXC, "", "No such constant in the project."),
    ("data-types/date-transact-sql", "date range, formats and conversions", EXC, "",
     "The project's dates are ISO yyyy-mm-dd strings, read the same by both engines."),
    ("functions/cast-and-convert-transact-sql", "numeric to int and float to int truncate; "
     "numeric to numeric rounds", INC, "G5-INTTRUNC",
     "Corroborates the float page: conversion to int truncates. numeric to numeric rounds, "
     "as in DuckDB."),
    ("functions/cast-and-convert-transact-sql", "character conversions, styles and "
     "truncation of strings", EXC, "", "The project converts no values to strings."),
    ("functions/round-transact-sql", "ROUND rounds half away from zero; return type keeps "
     "(p, s); third argument truncates", EXC, "",
     "Half-way rule: a v2 G2 candidate, not repeated. Return type: same values. The third "
     "argument is not used."),
    ("functions/floor-transact-sql", "FLOOR of decimal(p, s) returns decimal(p, 0)", EXC, "",
     SAME + "; the project floors a double."),
    ("functions/logical-functions-greatest-transact-sql", "GREATEST ignores null arguments "
     "unless all are null; returns the highest-precedence type", EXC, "",
     SAME + " (DuckDB GREATEST also ignores nulls)."),
    ("language-elements/coalesce-transact-sql", "COALESCE returns the first non-null; "
     "subqueries may be evaluated twice", EXC, "", SAME + "; no subquery in the project."),
    ("language-elements/case-transact-sql", "CASE returns the first true branch, else the "
     "ELSE value or null; highest-precedence type", EXC, "", SAME + "."),
    ("functions/dateadd-transact-sql", "DATEADD truncates a fractional number", EXC, "",
     "The project adds the integer 7 days."),
    ("language-elements/arithmetic-operators-transact-sql", "operators and modulo", EXC, "",
     SAME + "; result types are on the precision, scale and length page."),
    ("language-elements/add-transact-sql", "+ adds numbers, or days to a date", EXC, "",
     SAME + "."),
    ("language-elements/subtract-transact-sql", "- subtracts numbers, or days from a date",
     EXC, "", SAME + "."),
    ("language-elements/multiply-transact-sql", "* returns the higher-precedence type", EXC,
     "", SAME + "."),
    ("language-elements/comparison-operators-transact-sql", "comparisons with null return "
     "UNKNOWN; with ANSI_NULLS OFF, = and <> treat null as a value", EXC, "",
     "Default (ANSI_NULLS ON) is " + SAME.replace("same result", "the same rule") + "; OFF is "
     "a non-default, deprecated session setting, and the project sets none."),
    ("queries/is-null-transact-sql", "IS [NOT] NULL", EXC, "", SAME + "."),
    ("language-elements/and-transact-sql", "three-valued AND", EXC, "", SAME + "."),
    ("language-elements/or-transact-sql", "three-valued OR", EXC, "", SAME + "."),
    ("language-elements/operator-precedence-transact-sql", "precedence levels", EXC, "",
     SAME + " for the operators the project uses."),
    ("queries/from-transact-sql", "joins (inner, left outer, cross)", EXC, "", SAME + "."),
]

# SnowConvert SQL Server functional-difference messages: each message is one item.
# The reason is the first rule its description matches; OVERRIDES are read individually.
FDM_RULES = [
    (r"collat", "collation clause; the project has none (v2 G2-CASE covers collation)"),
    (r"\bset [a-z_]+|ansi_|quoted_identifier|nocount|dateformat|isolation level|"
     r"deadlock_priority|identity_insert", "session SET statement; the project sets none"),
    (r"procedure|cursor|trigger|agent job|sp_|\bjob\b|mail|execute as|replication|raiserror|"
     r"error_|goto|label|deallocate|waitfor|transaction|variable|@@procid|output parameter|"
     r"checkpoint|backup|lock", "procedural or administrative code; the project has none"),
    (r"sys\.|information_schema|catalog|metadata|serverproperty|db_name|db_id|suser|host_name|"
     r"app_name|fileproperty|object_schema_name|extended propert|create user|system table|"
     r"system-column|requests view|database name",
     "system catalog or session metadata; not used by the project"),
    (r"alter table|create table|constraint|identity|computed column|mask|encrypted|"
     r"data_compression|rowversion|default|external table|file format|synonym|filestream|"
     r"bulk insert|put command|storage integration|external data source|table-valued",
     "table DDL, loading or user-defined functions; the project's models are SELECT "
     "statements only"),
]
FDM_RESIDUAL = "function, type or syntax not used by the project"
FDM_OVERRIDES = {
    "SSC-FDM-TS0024": "CURRENT_TIMESTAMP time zone: v2 G2-TZ candidate, not repeated.",
    "SSC-FDM-TS0091": "TOP (n) row choice: v2 G2-TIES candidate, not repeated.",
    "SSC-FDM-TS0090": "'+' kept as addition where SQL Server concatenates strings; the "
                      "project adds only numbers.",
    "SSC-FDM-TS0075": "Date literals in compact digit form; the project has no date "
                      "literals, and its date strings are ISO yyyy-mm-dd.",
    "SSC-FDM-TS0145": "TO_DATE in a VALUES list reads digit-only strings as epoch offsets; "
                      "the project has no VALUES list or digit-only dates.",
    "SSC-FDM-TS0146": "Two-digit years in six-digit date strings; none in the project.",
    "SSC-FDM-TS0147": "Unseparated digit strings as dates; none in the project.",
    "SSC-FDM-TS0005": "TRY_CAST/TRY_CONVERT of non-strings; the project uses CAST only.",
    "SSC-FDM-TS0097": "bit conversion (TO_BOOLEAN); no bit type in the project.",
    "SSC-FDM-TS0063": "ISDATE; not used.",
    "SSC-FDM-TS0067": "DATENAME(TZOFFSET); not used.",
    "SSC-FDM-TS0077": "DATETIMEFROMPARTS; not used.",
    "SSC-FDM-TS0089": "HASHBYTES; not used.",
    "SSC-FDM-TS0151": "Spatial types; not used.",
    "SSC-FDM-TS0003": "XP_LOGININFO (login metadata); not used by the project.",
    "SSC-FDM-TS0011": "DEFAULT values of routine parameters; the project has no routines.",
    "SSC-FDM-TS0018": "DBCC console commands; the project has none.",
    "SSC-FDM-TS0026": "INSERT/DELETE through a temporary table; the project's models are "
                      "SELECT statements only.",
    "SSC-FDM-TS0033": "SET QUOTED_IDENTIFIER; the project sets none and quotes no "
                      "identifiers.",
    "SSC-FDM-TS0066": "External table AUTO_REFRESH (DDL); the project creates none.",
    "SSC-FDM-TS0069": "SERVERPROPERTY (server metadata); not used.",
    "SSC-FDM-TS0094": "Catalog-name comparison; the project reads no system catalog.",
    "SSC-FDM-TS0096": "INFORMATION_SCHEMA.COLUMNS; the project reads no system catalog.",
    "SSC-FDM-TS0123": "Encryption catalog; the project reads no system catalog.",
}


def fdm_items() -> list[dict]:
    text = (DOCS / "snowconvert_sqlServerFDM.txt").read_text(encoding="utf-8")
    parts = re.split(r"\n(SSC-FDM-TS\d+)¶\n", text)
    url = pd.read_csv(DOCS / "manifest.csv").set_index("name").at[
        "snowconvert_sqlServerFDM", "final_url"]
    out = []
    for i in range(1, len(parts), 2):
        code, body = parts[i], parts[i + 1]
        lines = [s for s in body.strip().split("\n")
                 if s.strip() not in ("Note", "Description¶", "Description", "")]
        title = lines[0][:200]
        desc = re.search(r"Description¶?\n(.*?)(?:\n(?:Code [Ee]xample|Example Code|Input "
                         r"Code|Best Practices)|$)", body, re.S)
        desc = (desc.group(1) if desc else body[:600]).lower()
        if code in FDM_OVERRIDES:
            reason = FDM_OVERRIDES[code]
        else:
            reason = next((r for pat, r in FDM_RULES if re.search(pat, title.lower() + " "
                                                                   + desc)), FDM_RESIDUAL)
        out.append({"key": code, "url": f"{url}#{code.lower()}", "repo": "snowconvert-docs",
                    "number": int(code[-4:]), "title": title, "created": "",
                    "state": "", "state_reason": "", "queries": DOC_QUERY, "stage": 2,
                    "decision": EXC, "mechanism": "", "reason": reason,
                    "screened": SEARCH_DATE})
    return out


def ms_items() -> list[dict]:
    return [{"key": f"MS{i:02d}", "url": MS + page + V, "repo": "learn.microsoft.com",
             "number": i, "title": item, "created": "", "state": "", "state_reason": "",
             "queries": DOC_QUERY, "stage": 2, "decision": d, "mechanism": m, "reason": r,
             "screened": SEARCH_DATE}
            for i, (page, item, d, m, r) in enumerate(MS_ITEMS, 1)]


def main() -> None:
    with gzip.open(RAW, "rt", encoding="utf-8") as f:
        rows = [json.loads(line) for line in f]
    out = []
    for r in rows:
        k = r["k"]
        if k in STAGE2:
            decision, mech, reason = STAGE2[k]
            stage = 2
        else:
            decision, mech, reason, stage = EXC, "", stage1_reason(r["title"]), 1
        out.append({"key": k, "url": r["url"], "repo": r["repo"], "number": r["number"],
                    "title": r["title"], "created": r["created"][:10],
                    "state": r["state"], "state_reason": r["state_reason"],
                    "queries": r["queries"], "stage": stage, "decision": decision,
                    "mechanism": mech, "reason": reason, "screened": SEARCH_DATE})
    missing = set(STAGE2) - {o["key"] for o in out}
    if missing:
        raise SystemExit(f"stage-2 keys not in the raw record: {missing}")
    out += fdm_items() + ms_items()
    df = pd.DataFrame(out).sort_values(["repo", "number"])
    df.to_csv(OUT, index=False, lineterminator="\n")
    print(len(df), "items;", df.repo.value_counts().to_dict(), (df.decision == INC).sum(),
          "included;",
          df[df.stage == 1].reason.value_counts().to_dict())


if __name__ == "__main__":
    main()
