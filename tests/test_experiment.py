"""Statistics helpers, strategy mechanics and fault-effect determinism."""
import numpy as np
import pandas as pd
import pytest

from pdv import experiment, faults, legacy_engine, strategies


def test_wilson_interval_known_value():
    lo, hi = experiment.wilson(5, 24)
    assert lo == pytest.approx(0.0924, abs=1e-4) and hi == pytest.approx(0.4047, abs=1e-4)


def test_mcnemar_counts_only_discordant_pairs():
    a = pd.Series([True, True, False, False])
    b = pd.Series([True, False, False, True])
    r = experiment.mcnemar_exact(a, b)
    assert (r["only_first"], r["only_second"]) == (1, 1)


def test_s2_samples_are_reproducible_and_without_replacement():
    ids = [f"s{i}" for i in range(500)]
    a, b = strategies.s2_samples(ids, [50]), strategies.s2_samples(ids, [50])
    assert np.array_equal(a[50], b[50])
    assert all(len(set(row)) == 50 for row in a[50])


def test_s1_passes_on_identical_output():
    ref = legacy_engine.price_all(fix_known_defects=True)
    checks = strategies.s1_checks(ref, ref.copy(), 0, strategies.market_of_service())
    assert checks.passed.all()


@pytest.mark.parametrize("fault_id", ["B2", "E1"])
def test_effects_do_not_depend_on_row_order(fault_id):
    ref = legacy_engine.price_all(fix_known_defects=True)
    q = faults.load_fault_quotes(fault_id)
    assert faults.ground_truth(ref, q) == faults.ground_truth(ref, q.sample(frac=1, random_state=7))


def test_detect_model_edge_cases():
    from pdv import explanatory
    assert explanatory.p_detect_random(0, 100) == 0
    assert explanatory.p_detect_random(5964, 1) == 1
    assert explanatory.p_detect_random(10, 5964) == pytest.approx(1)


def test_budget_rule_is_minimal():
    from pdv import explanatory
    b = explanatory.budget_needed(60)
    assert explanatory.p_detect_random(60, b) >= 0.95 > explanatory.p_detect_random(60, b - 1)
