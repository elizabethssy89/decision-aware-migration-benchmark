"""Record or verify SHA-256 hashes of the pre-registered protocol.

python -m pdv.freeze record      # v1: once, before any fault is written
python -m pdv.freeze verify      # v1: any time; non-zero exit if a frozen file changed
python -m pdv.freeze record-v2   # v2: once, before registration (preregistration_v2.md 12)
python -m pdv.freeze verify-v2   # v2: any time
python -m pdv.freeze list-v3     # v3: print the files the freeze would cover, write nothing
python -m pdv.freeze record-v3   # v3: once, before registration (preregistration_v3.md 12)
python -m pdv.freeze verify-v3   # v3: any time
"""
from __future__ import annotations

import datetime as dt
import hashlib
import sys
from pathlib import Path

from pdv.io import RAW_TABLES, ROOT

FREEZE_FILE = ROOT / "prereg" / "FREEZE.txt"
FROZEN = (["docs/preregistration.md", "docs/pricing_rules.md", "docs/change_ledger.md",
           "src/pdv/risk.py", "src/pdv/legacy_engine.py", "src/pdv/io.py",
           "src/pdv/generate_data.py", "params/cost_inputs.yaml",
           "prereg/lineage_scan.json"]
          + [f"data/raw/{t}.csv" for t in RAW_TABLES])

# v2: the protocol, everything v1 froze, the dbt project and S1 suite it reuses, the v2
# code (faults, strategies, analysis, power), the fixed catalogs, and the pilot inputs
# and outputs that set n and the cap.
FREEZE_V2_FILE = ROOT / "prereg" / "FREEZE_v2.txt"


def frozen_v2() -> list[str]:
    def files(pattern: str) -> list[str]:
        return sorted(p.relative_to(ROOT).as_posix() for p in ROOT.glob(pattern) if p.is_file())
    return (["docs/preregistration_v2.md"] + FROZEN
            + ["dbt_pricing/dbt_project.yml", "dbt_pricing/profiles.yml"]
            + files("dbt_pricing/models/**/*") + files("dbt_pricing/macros/**/*")
            + [f"src/pdv/{m}.py" for m in ("compare", "new_engine", "strategies", "faults",
                                            "experiment", "explanatory", "faults_v2",
                                            "experiment_v2")]
            + ["pyproject.toml", "results/power_v2_primary.csv"]
            + files("faults/v2/*.yaml") + files("results/v2/pilot/*")
            + files("data/v2/seed_5499/*.csv"))


# v3: the protocol; every file v2 froze, at its current state (the v3 run reuses them);
# the two pdv modules v3 adds to the reused code (budget_model for H5, reference for the
# baseline check); the new code and its scripts; the public extracts with their raw
# downloads; the pilot and pool-check datasets; the G5 catalog, its search record and the
# pilot catalog; and the pilot outputs that set n, the cap and H5's chosen designs.
# Named files and fixed directories only: the confirmatory run adds files under
# data/v3, faults/v3 and results/v3, and those must not count as changes.
FREEZE_V3_FILE = ROOT / "prereg" / "FREEZE_v3.txt"


def frozen_v3() -> list[str]:
    def files(pattern: str) -> list[str]:
        return sorted(p.relative_to(ROOT).as_posix() for p in ROOT.glob(pattern)
                      if p.is_file() and "__pycache__" not in p.parts)
    reused = [f for f in frozen_v2() if f != "docs/preregistration_v2.md"]
    out = (["docs/preregistration_v3.md", "docs/preregistration_v2.md"] + reused
           + ["src/pdv/__init__.py", "src/pdv/budget_model.py", "src/pdv/reference.py",
              "src/pdv/freeze.py"]
           + files("src/pdv3/*.py") + files("scripts/v3_*.py")
           + files("data/v3/public/**/*")
           + files("data/v3/seed_5699/*") + files("data/v3/check_a/*")
           + files("data/v3/check_b/*")
           + ["faults/v3/G5.yaml", "faults/v3/G5_search.csv", "faults/v3/pilot_drawn.yaml"]
           + files("faults/v3/G5_search_raw/**/*")
           + ["results/v3/baseline_check.csv"] + files("results/v3/pilot/*"))
    return list(dict.fromkeys(out))          # keep order, drop duplicates


def sha256(rel: str) -> str:
    # normalise line endings so the hash is the same on Windows and Unix checkouts
    return hashlib.sha256((ROOT / rel).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def current(files: list[str] = FROZEN) -> dict[str, str]:
    return {rel: sha256(rel) for rel in files}


def recorded(path: Path = FREEZE_FILE) -> dict[str, str]:
    rows = [line.split("  ", 1) for line in path.read_text(encoding="utf-8").splitlines()
            if line and not line.startswith("#")]
    return {rel: h for h, rel in rows}


def record(files: list[str] = FROZEN, path: Path = FREEZE_FILE,
           title: str = "Pre-registration freeze", verify: str = "verify") -> None:
    stamp = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    lines = [f"# {title}, recorded {stamp}",
             f"# Format: sha256  path (CRLF normalised to LF). Verify: python -m pdv.freeze {verify}"]
    lines += [f"{h}  {rel}" for rel, h in current(files).items()]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def changed(files: list[str] = FROZEN, path: Path = FREEZE_FILE) -> list[str]:
    """Frozen files whose hash differs, plus files added to or dropped from the list."""
    rec, cur = recorded(path), current(files)
    return sorted({rel for rel in files if rec.get(rel) != cur[rel]} | (set(rec) - set(files)))


def changed_v2() -> list[str]:
    return changed(frozen_v2(), FREEZE_V2_FILE)


def changed_v3() -> list[str]:
    return changed(frozen_v3(), FREEZE_V3_FILE)


if __name__ == "__main__":
    cmd = sys.argv[1:]
    if cmd == ["record"]:
        record()
        print(f"recorded {len(FROZEN)} files to {FREEZE_FILE}")
    elif cmd == ["record-v2"]:
        record(frozen_v2(), FREEZE_V2_FILE, "v2 pre-registration freeze", "verify-v2")
        print(f"recorded {len(frozen_v2())} files to {FREEZE_V2_FILE}")
    elif cmd == ["list-v3"]:
        for rel in frozen_v3():
            print(rel)
        print(f"{len(frozen_v3())} files; nothing written", file=sys.stderr)
    elif cmd == ["record-v3"]:
        if FREEZE_V3_FILE.exists():
            sys.exit(f"refused: {FREEZE_V3_FILE} exists; a re-record must be logged first")
        record(frozen_v3(), FREEZE_V3_FILE, "v3 pre-registration freeze", "verify-v3")
        print(f"recorded {len(frozen_v3())} files to {FREEZE_V3_FILE}")
    else:
        bad = (changed_v2() if cmd == ["verify-v2"] else
               changed_v3() if cmd == ["verify-v3"] else changed())
        print("intact" if not bad else "CHANGED: " + ", ".join(bad))
        sys.exit(1 if bad else 0)
