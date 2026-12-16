"""Baseline invariants: before any fault is injected, the three systems must agree
except for differences explained by the change ledger."""
import pytest

from pdv import legacy_engine, new_engine, reference
from pdv.compare import diff_quotes
from pdv.io import ROOT


@pytest.fixture(scope="module")
def outputs():
    return {
        "oracle": reference.price_all(),
        "legacy": legacy_engine.price_all(),
        "legacy_fixed": legacy_engine.price_all(fix_known_defects=True),
        "new": new_engine.run(ROOT / "build" / "test_baseline"),
    }


def test_new_engine_matches_spec(outputs):
    assert not diff_quotes(outputs["oracle"], outputs["new"]).any_diff.any()


def test_legacy_matches_spec_once_known_defects_fixed(outputs):
    assert not diff_quotes(outputs["oracle"], outputs["legacy_fixed"]).any_diff.any()


def test_all_legacy_differences_are_explained_by_ledger(outputs):
    raw = diff_quotes(outputs["legacy"], outputs["new"])
    unexplained = diff_quotes(outputs["legacy_fixed"], outputs["new"])
    assert raw.any_diff.sum() > 0, "known defects should be visible in the baseline"
    assert not unexplained.any_diff.any()


def test_benchmark_has_decision_boundaries(outputs):
    q = outputs["oracle"]
    priced = q[q.quote_status == "PRICED"]
    assert (q.quote_status == "UNPRICEABLE").sum() > 0
    assert priced.min_charge_applied.sum() > 0
    assert priced.requires_approval.sum() > 0
