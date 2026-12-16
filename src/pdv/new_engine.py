"""New engine runner: loads raw CSVs into DuckDB and runs the dbt project.

Each run gets its own working directory (warehouse file, dbt target and logs), and
optionally its own copy of the dbt project so mutated versions can run side by side.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import duckdb
import pandas as pd

from pdv.io import QUOTE_COLUMNS, RAW_DIR, RAW_TABLES, ROOT, normalize_quotes

DBT_PROJECT = ROOT / "dbt_pricing"
DBT_EXE = Path(sys.executable).with_name("dbt.exe" if os.name == "nt" else "dbt")


class DbtRunError(RuntimeError):
    pass


def load_warehouse(db_path: Path, raw_dir: Path = RAW_DIR) -> None:
    """Land every raw CSV as all-text tables in schema `raw` (typing happens in staging)."""
    db_path.unlink(missing_ok=True)
    con = duckdb.connect(str(db_path))
    con.execute("create schema raw")
    for t in RAW_TABLES:
        con.execute(f"create table raw.{t} as select * from read_csv(?, all_varchar = true)",
                    [str(raw_dir / f"{t}.csv")])
    con.close()


def _dbt(command: str, work_dir: Path, project_dir: Path) -> subprocess.CompletedProcess:
    env = {**os.environ, "PDV_DUCKDB_PATH": str(work_dir / "warehouse.duckdb"),
           "DBT_SEND_ANONYMOUS_USAGE_STATS": "false"}
    proc = subprocess.run(
        [str(DBT_EXE), command, "--project-dir", str(project_dir), "--profiles-dir",
         str(project_dir), "--target-path", str(work_dir / "target"), "--log-path",
         str(work_dir / "logs"), "--quiet"],
        env=env, capture_output=True, text=True)
    with open(work_dir / "dbt_stdout.txt", "a", encoding="utf-8") as fh:
        fh.write(f"== dbt {command} (exit {proc.returncode})\n{proc.stdout}{proc.stderr}\n")
    return proc


def run(work_dir: Path, raw_dir: Path = RAW_DIR, project_dir: Path = DBT_PROJECT,
        command: str = "build") -> pd.DataFrame:
    """Run dbt (`build` = run + tests) and return normalized quotes."""
    work_dir.mkdir(parents=True, exist_ok=True)
    (work_dir / "dbt_stdout.txt").unlink(missing_ok=True)
    load_warehouse(work_dir / "warehouse.duckdb", raw_dir)
    if _dbt(command, work_dir, project_dir).returncode != 0:
        log = work_dir / "dbt_stdout.txt"
        # Relative to the repo where possible, so local paths never reach result files.
        shown = log.relative_to(ROOT).as_posix() if log.is_relative_to(ROOT) else log.name
        raise DbtRunError(f"dbt {command} failed; see {shown}")
    return read_quotes(work_dir)


def read_quotes(work_dir: Path, normalize: bool = True) -> pd.DataFrame:
    con = duckdb.connect(str(work_dir / "warehouse.duckdb"), read_only=True)
    df = con.execute(f"select {', '.join(QUOTE_COLUMNS)} from main.fct_quotes").df()
    con.close()
    return normalize_quotes(df) if normalize else df


def run_and_test(work_dir: Path, raw_dir: Path = RAW_DIR,
                 project_dir: Path = DBT_PROJECT) -> tuple[pd.DataFrame, list[str]]:
    """`dbt run`, then `dbt test`; returns quotes and the names of failing tests.

    Unlike `build`, a failing test does not stop the outputs from being read, which is
    what a fault experiment needs.
    """
    run(work_dir, raw_dir, project_dir, command="run")
    _dbt("test", work_dir, project_dir)
    return read_quotes(work_dir), failing_tests(work_dir)


def failing_tests(work_dir: Path) -> list[str]:
    """Names of failing or erroring nodes in the last dbt invocation's run_results.json."""
    results = json.loads((work_dir / "target" / "run_results.json").read_text(encoding="utf-8"))
    return [r["unique_id"] for r in results["results"] if r["status"] in ("fail", "error")]


def copy_project(dest: Path) -> Path:
    """Copy the dbt project (sources only, no build artefacts) to `dest`."""
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(DBT_PROJECT, dest, ignore=shutil.ignore_patterns("target", "logs", "dbt_packages"))
    return dest


if __name__ == "__main__":
    q = run(ROOT / "build" / "baseline")
    print(q.head())
    print(q.quote_status.value_counts())
