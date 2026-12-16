"""Properties the pre-registered scorer and selection rule must satisfy."""
import json
from pathlib import Path

import pytest

from pdv import risk
from pdv.io import ROOT


@pytest.fixture(scope="module")
def scored():
    scan = json.loads((ROOT / "prereg" / "lineage_scan.json").read_text())
    return risk.build_scores(scan=scan)


def test_scorer_never_touches_fault_code():
    imports = [line for line in Path(risk.__file__).read_text().lower().splitlines()
               if line.strip().startswith(("import ", "from "))]
    assert not [line for line in imports if "fault" in line]


def test_frozen_lineage_scan_matches_current_unmutated_project():
    frozen = json.loads((ROOT / "prereg" / "lineage_scan.json").read_text())
    assert risk.lineage_scan(work_dir=ROOT / "build" / "test_lineage") == frozen


def test_features_in_unit_interval(scored):
    f = scored[risk.FEATURES]
    assert f.notna().all().all()
    assert ((f >= 0) & (f <= 1)).all().all()


def test_scoring_is_deterministic(scored):
    scan = json.loads((ROOT / "prereg" / "lineage_scan.json").read_text())
    again = risk.build_scores(scan=scan)
    assert again.score.equals(scored.score)


@pytest.mark.parametrize("budget", risk.BUDGETS)
def test_selection_size_and_uniqueness(scored, budget):
    picked = risk.select(scored, budget)
    assert len(picked) == budget
    assert len(set(picked)) == budget


def test_coverage_pass_reaches_every_active_feature(scored):
    picked = set(risk.select(scored, 100))
    chosen = scored[scored.service_id.isin(picked)]
    for c in risk.FEATURES:
        if (scored[c] > 0).any():
            assert (chosen[c] > 0).any(), c
