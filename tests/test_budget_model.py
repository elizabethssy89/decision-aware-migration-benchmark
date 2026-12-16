import numpy as np
import pandas as pd
from scipy.special import comb

from pdv import budget_model as bm
from pdv.io import ROOT


def test_p_random_matches_hypergeometric():
    n, k, b = np.array([100, 100, 100, 10]), np.array([0, 1, 5, 10]), 7
    expected = [1 - comb(nn - kk, b, exact=True) / comb(nn, b, exact=True)
                for nn, kk in zip(n, k)]
    assert np.allclose(bm.p_random(n, k, b), expected)


def test_p_random_reproduces_registered_s2b():
    obs = pd.read_csv(ROOT / "results" / "v2" / "G1" / "strategy_observations.csv")
    got = bm.p_random(obs.n_quotes.to_numpy(), obs.k_differing.to_numpy(), 50)
    assert np.allclose(got, obs.S2b_exact_50.to_numpy(), atol=1e-9)


def test_detection_combines_s1_target_and_random():
    obs = pd.DataFrame({"S1": [True, False, False], "hits_10": [0, 2, 0],
                        "n_quotes": [100, 100, 100], "k_differing": [3, 3, 3]})
    p = bm.detection(obs, use_s1=True, bt=10, br=5)
    assert p[0] == 1 and p[1] == 1
    assert np.isclose(p[2], bm.p_random(np.array([90]), np.array([3]), 5)[0])
    assert (bm.detection(obs, use_s1=False, bt=0, br=0) == 0).all()


def test_b_star_closed_form():
    assert bm.b_star(lam=1.0, miss=1.0, d=1.0, p=0.01) == 0.0       # not worth sampling
    lam, d, p = 10.0, 60.0, 0.01
    b = bm.b_star(lam, 1.0, d, p)
    # first-order condition of B + lam * d * (1 - p)^B
    assert np.isclose(1 + lam * d * (1 - p) ** b * np.log(1 - p), 0, atol=1e-9)


def test_quadratic_loss_matches_linear_at_mean_d():
    cols = {f"hits_{b}": [0, 0] for b in bm.BT_GRID if b > 0}
    obs = pd.DataFrame({"S1": [False, False], "n_quotes": [100, 100], "k_differing": [3, 3],
                        "decision_changed_quotes": [10, 30], **cols})
    w = np.array([0.5, 0.5])
    lin, quad = bm.loss_table(obs, w, 1), bm.loss_table(obs, w, 2)
    none = (lin.use_s1 == False) & (lin.bt == 0) & (lin.br == 0)
    assert np.isclose(lin[none].loss.iloc[0], 20)                     # mean D
    assert np.isclose(quad[none].loss.iloc[0], (0.5 * 100 + 0.5 * 900) / 20)  # E[D^2]/D_bar
    one = pd.DataFrame({k: v[:1] for k, v in obs.items()})
    assert np.allclose(bm.loss_table(one, w[:1], 1).loss, bm.loss_table(one, w[:1], 2).loss)


def test_mean_size_loss_is_equal_expected_loss_scaled_by_kappa():
    """L_mean = D^2/D_bar = kappa * L_eq with kappa = E[D^2]/D_bar^2, so the mean-size
    optimum at Lam is the equal-expected-loss optimum at kappa * Lam."""
    cols = {f"hits_{b}": [0, 1, 0] for b in bm.BT_GRID if b > 0}
    obs = pd.DataFrame({"S1": [False, False, True], "n_quotes": [1000] * 3,
                        "k_differing": [3, 40, 200], "decision_changed_quotes": [5, 40, 400],
                        **cols})
    w = np.array([0.5, 0.3, 0.2])
    d = obs.decision_changed_quotes.to_numpy(float)
    kappa = (w * d ** 2).sum() / (w * d).sum() ** 2
    mean_size = bm.loss_table(obs, w, 2)
    eq = bm.loss_table(obs, w, 2, equal_expected=True)
    assert np.allclose(mean_size.loss, kappa * eq.loss)
    none = (eq.use_s1 == False) & (eq.bt == 0) & (eq.br == 0)
    assert np.isclose(eq[none].loss.iloc[0], (w * d).sum())       # same expected loss as D
    for c1 in (0.0, 50.0):
        for lam in (0.1, 1.0, 10.0):
            a, b = bm.optimum(mean_size, lam, c1), bm.optimum(eq, kappa * lam, c1)
            assert (a.use_s1, a.bt, a.br) == (b.use_s1, b.bt, b.br)
            assert np.isclose(a.cost, b.cost)
