"""Run the frozen v2 analysis (`python -m pdv.experiment_v2 G1 G2 G4`) with one fix,
without editing a frozen file. See prereg/DEVIATIONS_v2.md, entry D1.

The ground-truth CSVs store seeds as floats (540.0). `experiment_v2.run_g4` passes that
seed straight to `faults_v2.quotes_path`, which then looks for `seed_540.0/` instead of
`seed_540/`. The other code paths already cast the seed to int. This wrapper casts the
seed to int inside `quotes_path`; for an integer seed the returned path is unchanged.
"""
import json
import sys

from pdv import experiment_v2, faults_v2

_quotes_path = faults_v2.quotes_path


def quotes_path(set_name: str, fault_id: str, seed) -> object:
    return _quotes_path(set_name, fault_id, int(seed))


faults_v2.quotes_path = quotes_path

if __name__ == "__main__":
    res = experiment_v2.run(sys.argv[1:] or ["G1", "G2", "G4"])
    print(json.dumps({k: res[k] for k in ["false_alarms_unmutated", "P1", "C1", "G4"]
                      if k in res}, indent=2, default=float))
