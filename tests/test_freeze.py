"""Fails if any pre-registered file changed after the freeze. A legitimate change must
be logged in docs/preregistration.md section 9 and the freeze re-recorded."""
from pdv import freeze


def test_preregistration_freeze_intact():
    assert freeze.changed() == []


def test_v2_preregistration_freeze_intact():
    assert freeze.changed_v2() == []


def test_v3_freeze_list_is_complete_and_stable():
    files = freeze.frozen_v3()
    assert len(files) == len(set(files))
    assert all((freeze.ROOT / f).is_file() for f in files)
    for must in ("docs/preregistration_v3.md", "src/pdv/budget_model.py", "src/pdv/reference.py",
                 "src/pdv3/s3c.py", "src/pdv3/ablation.py", "src/pdv3/experiment.py",
                 "faults/v3/G5.yaml", "faults/v3/G5_search.csv", "faults/v3/pilot_drawn.yaml",
                 "results/v3/pilot/budget_fit.json", "results/v3/baseline_check.csv",
                 "data/v3/public/sources.csv", "pyproject.toml"):
        assert must in files, must
    # every file v2 froze is covered, so the reused code is hash-checked
    assert set(freeze.frozen_v2()) <= set(files)
    # nothing the confirmatory run will create
    assert not [f for f in files if f.startswith(("results/v3/G1v3", "results/v3/G5",
                                                  "faults/v3/G1v3"))]
    assert not [f for f in files if f.startswith("data/v3/seed_") and
                not f.startswith("data/v3/seed_5699/")]


def test_v3_preregistration_freeze_intact():
    import pytest
    if not freeze.FREEZE_V3_FILE.exists():
        pytest.skip("v3 not frozen yet")
    assert freeze.changed_v3() == []
