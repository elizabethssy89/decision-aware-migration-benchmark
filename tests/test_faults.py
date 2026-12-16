"""Fault catalogs must apply cleanly to the unmutated project and meet section 7."""
import pandas as pd
import pytest

from pdv import faults, new_engine
from pdv.io import ROOT

HAND = faults.load_catalog()
BLIND = faults.load_catalog(faults.BLIND_CATALOG)


@pytest.mark.parametrize("fault", HAND + BLIND, ids=lambda f: f["id"])
def test_fault_applies_to_unmutated_project(fault, tmp_path):
    project = new_engine.copy_project(tmp_path / "p")
    faults.apply_edits(project, fault["edits"])


def test_hand_written_catalog_meets_section_7():
    cats = pd.Series([f["category"] for f in HAND]).value_counts()
    assert len(HAND) >= 21
    assert len(cats) == 7 and (cats >= 3).all()


def test_blind_catalog_is_reproducible():
    extra = len(BLIND) - faults.BLIND_COUNT
    regenerated = faults.generate_blind(extra=extra)
    assert [f["edits"] for f in regenerated] == [f["edits"] for f in BLIND]


def test_ground_truth_meets_section_7():
    gt = pd.read_csv(faults.RESULTS)
    hand = gt[gt.category != "X_blind"]
    blind = gt[gt.category == "X_blind"]
    assert len(gt) == len(HAND) + len(BLIND)
    assert (hand.status == "ok").all(), "every hand-written fault must change some output"
    assert (blind.status == "ok").sum() >= faults.BLIND_MIN_VALID
