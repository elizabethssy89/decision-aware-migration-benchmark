"""v3 parameter building, metro draws and S3c (protocol §4.1, §4.3, §6.3)."""
import numpy as np
import pandas as pd
import pytest

from pdv3 import data, real_params, s3c


def _rows(*recs):
    cols = ["value", "effective_from", "effective_to", "saved_file"]
    return pd.DataFrame([dict(zip(cols, r)) for r in recs])


def test_pool_is_17_complete_metros():
    assert len(real_params.pool()) == 17


def test_min_charge_dated_rows():
    rows = _rows(("22.15", "", "2024-07-01", "x_20240601.html"),
                 ("24.10", "2024-07-01", "", "x_20250104.html"))
    assert real_params.min_charge_on(rows) == 24.10


def test_min_charge_undated_rows_use_earliest_evidence_from_2025():
    rows = _rows(("33.33", "", "", "k_20240725.html"), ("50", "", "", "k_20250114.html"))
    assert real_params.min_charge_on(rows) == 50.0


def test_min_charge_matches_search_record_inferences():
    t = real_params.tables(list(real_params.pool().cbsa[:12])).get("markets")
    by = dict(zip(t.market_name, t.min_monthly_charge))
    assert by["Knoxville, TN"] == 50.0
    assert by["Orlando-Kissimmee-Sanford, FL"] == 36.35


def test_first_period_extends_to_series_start_and_last_stays_open():
    rows = _rows(("60.85", "2024-10-01", "", "f.html"))
    assert real_params._periods(rows) == [("2023-01-01", None, 60.85)]
    rows = _rows(("71", "2020-10-01", "2024-10-01", "a"), ("95", "2024-10-01", "", "b"))
    assert real_params._periods(rows) == [("2020-10-01", "2024-10-01", 71.0),
                                          ("2024-10-01", None, 95.0)]


def test_ratio_rates_round_half_up():
    assert real_params.cents(real_params.RATIO["RECYCLING"] * 30) == 18.46


def test_every_material_has_a_rate_for_every_site():
    t = real_params.tables(list(real_params.pool().cbsa[-12:]))["disposal_rates"]
    assert t.groupby("disposal_site_id").material.nunique().eq(4).all()


def test_metro_draw_is_deterministic_and_distinct():
    a, b = data.draw_metros(data.PILOT_SEED), data.draw_metros(data.PILOT_SEED)
    assert a == b and len(set(a)) == 12


def test_check_datasets_cover_the_pool():
    m = data.check_metros()
    assert set(m["check_a"]) | set(m["check_b"]) == set(real_params.pool().cbsa)


@pytest.mark.skipif(not (data.data_dir(data.PILOT_SEED) / "services.csv").exists(),
                    reason="pilot dataset not built")
def test_s3c_selection_is_deterministic_without_repeats():
    d = data.data_dir(data.PILOT_SEED)
    a = s3c.selections(d, data.PILOT_SEED, [10, 50])
    b = s3c.selections(d, data.PILOT_SEED, [10, 50])
    assert a == b and len(set(a[50])) == 50 and a[50][:10] == a[10]


def test_g5_catalog_matches_sites_and_record():
    import yaml
    from pdv3 import g5
    s = g5.sites()
    counts = pd.Series([x["mechanism"] for x in s]).value_counts().to_dict()
    assert counts == {"G5-NUMSCALE": 3, "G5-INTTRUNC": 3, "G5-DECSCALE": 1, "G5-NULLPRED": 1}
    cat = yaml.safe_load(g5.CATALOG.read_text(encoding="utf-8"))["faults"]
    assert [f["edits"][0]["offset"] for f in cat] == [x["offset"] for x in s]
    rec = pd.read_csv(g5.SEARCH, dtype=str, keep_default_na=False)
    assert len(rec) == rec.key.nunique() == 2201      # 2,060 issues + 141 documentation items
    included = set(rec.loc[rec.decision == "include", "url"])
    assert all(set(m.issues) <= included for m in g5.MECHANISMS)


def test_ranking_reversal_estimate_and_label():
    from pdv3 import experiment as e
    b = e.PRIMARY_B
    # Two faults per stratum, one dataset each. S3 wins where S1 detects, S3c where it misses.
    obs = pd.DataFrame({
        "fault_id": ["L1", "L2", "L3", "H1", "H2", "H3"],
        "seed": [1] * 6,
        "S1": [1, 0, 1, 1, 0, 1],
        f"S3_{b}": [1.0, 0.0, 1.0, 1.0, 0.0, 1.0],
        f"S3c_{b}": [0.0, 1.0, 0.5, 0.0, 1.0, 0.5],
    })
    cls = pd.Series({"L1": "low", "L2": "low", "L3": "low",
                     "H1": "high", "H2": "high", "H3": "high"})
    r = e.ranking_reversal(obs, cls, h4_supported=True)
    assert r["E_t_S3"] == pytest.approx(2 / 3)
    assert r["E_t_S3c"] == pytest.approx(0.5)
    assert r["E_1ms_t_S3"] == pytest.approx(0.0)
    assert r["E_1ms_t_S3c"] == pytest.approx(1 / 3)
    assert r["standalone_S3c_minus_S3"]["est"] == pytest.approx(-1 / 6)
    assert r["incremental_S3c_minus_S3"]["est"] == pytest.approx(1 / 3)
    assert r["label"] == "ranking reversal"
    assert e.ranking_reversal(obs, cls, h4_supported=False)["label"] == \
        "no incremental advantage established"
    assert e.ranking_reversal(obs, cls, h4_supported=None)["label"] == "not determined"


def _features(n=40, seed=0):
    from pdv import risk
    rng = np.random.default_rng(seed)
    f = pd.DataFrame({"service_id": [f"S{i:03d}" for i in range(n)]})
    for c in risk.FEATURES:
        f[c] = 0.0
    f.loc[:4, "missing_rate"] = 1.0            # S000-S004: S1-sensitive only
    f.loc[5:9, "null_discount"] = 1.0          # S005-S009: S1-sensitive only
    f.loc[10:14, "near_min_charge"] = rng.uniform(0.5, 1.0, 5)   # S010-S014: S1-blind
    f.loc[15:19, "rare_config"] = 1.0          # S015-S019: neutral
    f["legacy_final_price"] = 100.0
    return f


def test_ablation_variants_use_only_their_features():
    from pdv import risk
    from pdv3 import ablation
    f = _features()
    mult = {c: 1.0 for c in risk.FEATURES}
    sel = ablation.selections(f, mult, ["x"], ["y"], data_seed=1, budget=5)
    ids = lambda lo, hi: {f"S{i:03d}" for i in range(lo, hi)}
    assert set(sel["S3_sens_only"]) <= ids(0, 10)
    assert not set(sel["S3_minus_sens"]) & ids(0, 10)
    assert set(sel["blind_global"]) == ids(10, 15)
    assert sel["S3"] == ["x"] and sel["S3c"] == ["y"]
    assert ablation.selections(f, mult, [], [], 1, 5) == ablation.selections(f, mult, [], [], 1, 5)
    # the top 5 by closeness do not depend on the tie-break seed
    assert ablation.blind_global(f, 1, 12)[:5] == ablation.blind_global(f, 2, 12)[:5]
    assert set(ablation.S1_SENSITIVE + ablation.S1_BLIND + ablation.NEUTRAL) == set(risk.FEATURES)


def test_ablation_summary_levels_and_reading():
    from pdv3 import experiment as e
    b = e.PRIMARY_B
    obs = pd.DataFrame({"fault_id": ["L1", "L2", "L3", "H1", "H2", "H3"], "seed": [1] * 6,
                        "S1": [1, 0, 1, 1, 0, 0]})
    # B finds only S1-detected faults, A mostly, C fewer of them; E adds an S1-missed fault over D
    obs[f"ABL_S3_sens_only_{b}"] = [1, 0, 1, 1, 0, 0]
    obs[f"ABL_S3_{b}"] = [1, 0, 1, 1, 1, 0]
    obs[f"ABL_S3_minus_sens_{b}"] = [1, 1, 0, 0, 1, 1]
    obs[f"ABL_blind_global_{b}"] = [0, 1, 0, 0, 0, 0]
    obs[f"ABL_S3c_{b}"] = [0, 1, 0, 0, 1, 1]
    cls = pd.Series({"L1": "low", "L2": "low", "L3": "low",
                     "H1": "high", "H2": "high", "H3": "high"})
    r = e.ablation_summary(obs, cls)
    assert r["available"]
    assert r["levels"]["S3_sens_only"]["overlap_share"] == pytest.approx(1.0)
    assert r["levels"]["S3"]["overlap_share"] == pytest.approx(0.75)
    assert r["levels"]["S3_minus_sens"]["overlap_share"] == pytest.approx(0.25)
    assert r["contrasts"]["C_minus_A"]["incremental"]["est"] == pytest.approx(1 / 3)
    assert r["contrasts"]["E_minus_D"]["incremental"]["est"] == pytest.approx(1 / 3)
    assert r["reading"] == {"features": "consistent with the shared-signal mechanism",
                            "coverage": "coverage adds"}
    assert e.ablation_summary(obs.drop(columns=[f"ABL_S3c_{b}"]), cls) == {"available": False}


def test_ranking_budget_comparison_uses_each_ranking():
    from pdv3 import experiment as e
    # one fault per stratum, 1,000 quotes, 5 affected; S3c's targeted sets hit, S3's miss
    rows = []
    for f, c in (("L1", "low"), ("H1", "high")):
        r = {"fault_id": f, "seed": 1, "n_quotes": 1000, "k_differing": 5,
             "decision_changed_quotes": 500, "S1": False}
        for b in e.BT_GRID:
            if b:
                r[f"hits_{b}"], r[f"hits_S3_{b}"] = 1, 0
        rows.append(r)
    obs = pd.DataFrame(rows)
    cls = pd.Series({"L1": "low", "H1": "high"})
    res = e.ranking_budget_comparison(obs, cls)
    assert res["available"]
    hi = res[str(e.LAMBDAS[-1])]
    assert hi["S3c"]["B_T"] == 10 and hi["S3c"]["cost"] == pytest.approx(10.0)
    assert hi["S3"]["B_T"] == 0 and hi["cost_S3_minus_S3c"] > 0
    assert e.ranking_budget_comparison(obs.drop(columns=["hits_S3_10"]), cls) == {"available": False}
