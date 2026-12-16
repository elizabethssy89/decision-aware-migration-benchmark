"""v2 fault scoping, quota rules and analysis statistics (no dbt runs)."""
import numpy as np
import pandas as pd
import pytest

from pdv import experiment_v2, faults_v2

COLS = {"fct_quotes": ["service_id", "final_price"],
        "stg_services": ["service_id", "material", "quote_date"],
        "stg_fuel_index": ["region", "week_start", "price_per_gal"],
        "stg_pricing_constants": ["gal_per_yd3"]}
VOCAB = {"columns": COLS, "values": {"market_id": ["M01", "M02"], "segment": ["A"],
                                     "material": ["MSW"], "container_class": ["ROLL_OFF"]},
         "weeks": ["2024-01-01", "2024-01-08"]}


def test_scope_options_never_look_up_through_the_mutated_model():
    opts = faults_v2.scope_options("stg_services", COLS["stg_services"])
    assert opts["attribute"] == [("material", "direct")]       # lookups read stg_services
    assert opts["date_window"] == [("quote_date", "direct")]
    fct = faults_v2.scope_options("fct_quotes", COLS["fct_quotes"])
    assert {h for _, h in fct["attribute"]} == {"lookup"} and len(fct["attribute"]) == 4
    assert faults_v2.scope_options("stg_pricing_constants", COLS["stg_pricing_constants"]) == \
        {"attribute": [], "date_window": []}
    assert faults_v2.scope_options("stg_fuel_index", COLS["stg_fuel_index"])["date_window"] == \
        [("week_start", "direct")]


def test_predicate_and_wrapper_text():
    p = faults_v2.predicate({"type": "attribute", "column": "market_id", "how": "lookup",
                             "value": "M0'1"})
    assert "ref('stg_customers')" in p and "'M0''1'" in p and p.startswith("service_id in (")
    sql = faults_v2.scoped_sql("select 1 as x", "select 2 as x", "x = 1")
    assert sql.count("coalesce(x = 1, false)") == 2 and "union all" in sql


def test_draws_are_reproducible_and_without_repeats():
    a = faults_v2.draw_mutants(7, 60, VOCAB, "T")
    b = faults_v2.draw_mutants(7, 60, VOCAB, "T")
    assert a == b
    keys = {(m["edits"][0]["file"], m["edits"][0]["offset"], m["edits"][0]["replace"],
             tuple(sorted(m["scope"].items()))) for m in a}
    assert len(keys) == 60
    # a model without scope columns, or a macro, always gets scope none
    for m in a:
        model = faults_v2.model_of(m["edits"][0]["file"])
        if model is None or model not in COLS:
            assert m["scope"] == {"type": "none"}


def test_g2_scan_finds_the_documented_constructs():
    sites = faults_v2.g2_sites()
    by = {}
    for s in sites:
        by.setdefault(s["candidate"], []).append(s)
    assert {s["original"] for s in by["G2-DIV"]} == {"//", "x.quantity * x.pickups_per_week * 52.0 / 12.0"}
    assert [s["replace"] for s in by["G2-DIV"] if s["original"] != "//"] == \
        ["(x.quantity * x.pickups_per_week * 52) // 12"]
    assert len(by["G2-WEEK"]) == 1 and "interval 6 day" in by["G2-WEEK"][0]["replace"]
    assert all(s["replace"].startswith("lower(") for s in by["G2-CASE"])
    assert not any("<=" in s["original"] or ">=" in s["original"] for s in by["G2-CASE"])


def test_g4_faults_and_crosswalk():
    g4 = faults_v2.g4_faults(VOCAB | {"columns": {"fct_quotes": ["service_id"]}})
    assert [f["id"] for f in g4] == ["K1A", "K1W", "K2", "K3"]
    assert [f["key_pattern"]["crosswalk"] for f in g4] == [True, True, False, True]
    assert faults_v2.g4_faults(VOCAB | {"columns": {"fct_quotes": ["service_id"]}}) == g4
    for f in g4:
        sql = faults_v2.key_sql("select 1 as service_id", f["key_pattern"])
        assert sql.startswith("with __pdv_base as (")
    q = pd.DataFrame({"service_id": ["S1", "K-S1", "S2"]})
    assert faults_v2.crosswalk(q).service_id.tolist() == ["S1", "S1", "S2"]


def _gt(rows):
    return pd.DataFrame(rows, columns=["fault_id", "seed", "status", "decision_changed_quotes",
                                       "n_quotes", "abs_price_dev"])


def test_classify_validity_incidence_and_decision_only():
    gt = _gt([("A", s, "ok", 10, 1000, 0.0) for s in range(3)]          # low, decision-only
             + [("A", s, "ok", 0, 1000, 0.0) for s in range(3, 5)]
             + [("B", s, "ok", 500, 1000, 5.0) for s in range(5)]      # high
             + [("C", s, "ok", 5, 1000, 1.0) for s in range(2)]        # valid on 2 of 5 only
             + [("C", s, "run_error", np.nan, np.nan, np.nan) for s in range(2, 5)])
    c = faults_v2.classify(gt, 5).set_index("fault_id")
    assert c.loc["A", "valid"] and c.loc["A", "incidence_class"] == "low"
    assert c.loc["A", "incidence"] == pytest.approx(0.01) and c.loc["A", "decision_only"]
    assert c.loc["B", "incidence_class"] == "high" and not c.loc["B", "decision_only"]
    assert not c.loc["C", "valid"] and c.loc["C", "valid_seeds"] == 2


def test_quotas_stop_when_both_classes_are_full():
    cls = pd.DataFrame({"fault_id": list("abcdef"),
                        "valid": [True, True, False, True, True, True],
                        "incidence_class": ["low", "low", "", "high", "low", "high"]})
    out, met = faults_v2.apply_quotas(cls, list("abcdef"), 1, 2)
    assert met
    assert out.use.tolist() == ["kept", "over_quota", "invalid", "kept", "over_quota", "kept"]
    out, met = faults_v2.apply_quotas(cls, list("abcdef"), 4, None)   # only 3 low exist
    assert not met and (out.use == "kept").sum() == 5               # all valid kept
    out, met = faults_v2.apply_quotas(cls, list("abcdef"), 1, None)
    assert met and out.use.tolist()[1:] == ["after_stop"] * 5


def test_holm_adjustment():
    adj = experiment_v2.holm({"a": 0.01, "b": 0.04, "c": 0.03, "d": float("nan")})
    assert adj == {"a": pytest.approx(0.03), "c": pytest.approx(0.06), "b": pytest.approx(0.06)}


def _strat(low, high):
    return (pd.Series(list(low) + list(high)),
            pd.Series(["low"] * len(low) + ["high"] * len(high)))


def test_stratified_estimator_uses_fixed_weights():
    low, high = np.array([0.0, 0.5, 1.0]), np.array([0.0, 0.0, 0.1, 0.1, 0.3])
    m = experiment_v2.strat_moments(low, high)
    a, b = low.var(ddof=1) / 12, high.var(ddof=1) / 20
    assert m["est"] == pytest.approx(0.5 * low.mean() + 0.5 * high.mean())   # not the pooled mean
    assert m["se"] == pytest.approx(np.sqrt(a + b))
    assert m["df"] == pytest.approx((a + b) ** 2 / (a * a / 2 + b * b / 4))
    assert experiment_v2.strat_moments(np.array([1.0]), high) is None       # stratum < 2


def test_delta_test_readings():
    rng = np.random.default_rng(0)
    big = experiment_v2.delta_test(*_strat([0.0] * 50 + [0.9] * 50, [0.0] * 100))
    assert big["reading"] == "mean gain exceeds the SESOI"
    # point estimate above 0.02, but neither the SESOI claim nor equivalence is shown
    mid = experiment_v2.delta_test(*_strat([0.0] * 180 + [0.6] * 20, [0.0] * 200))
    assert mid["mean_delta"] > experiment_v2.SESOI and mid["significant"] and not mid["above_sesoi"]
    assert mid["reading"] == "mean gain above zero; practical importance not established"
    small = experiment_v2.delta_test(*_strat(0.005 + rng.normal(0, 0.01, 200),
                                             0.005 + rng.normal(0, 0.01, 200)))
    assert small["reading"] == "mean gain above zero, within the equivalence range"
    flat = experiment_v2.delta_test(*_strat(rng.normal(0, 0.01, 200), rng.normal(0, 0.01, 200)))
    assert not flat["significant"] and flat["reading"] == "mean difference within the equivalence range"
    noisy = experiment_v2.delta_test(*_strat([0.0] * 5 + [-0.9, 0.9], [0.0] * 6))
    assert noisy["reading"].startswith("insufficient evidence")
    assert experiment_v2.delta_test(*_strat([0.5], [0.0] * 5))["reading"].startswith("not estimable")
    lo, hi = big["bootstrap95"]
    assert lo <= big["mean_delta"] <= hi
