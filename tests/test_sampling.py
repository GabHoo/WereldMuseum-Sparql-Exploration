"""
Tests for the surprise-aware sampling (modules/sampling.py), pure numpy.

Run: python -m pytest tests/
"""
import numpy as np

from modules.sampling import group_weights, surprise_order, temperature, within_group_orders


def _peaked_pools(n_main=1000, n_alt=200, seed=0):
    """Scores with a few very relevant objects per group (the case where a single
    Gumbel-top-k over π·softmax drifts), main group first."""
    rng = np.random.default_rng(seed)
    scores = np.concatenate([rng.normal(size=n_main) * 1.5, rng.normal(size=n_alt) * 1.5])
    groups = ["q0"] * n_main + ["alt"] * n_alt
    return scores, groups


def test_group_weights():
    assert group_weights(["q0", "q0"], 0.7) == {"q0": 1.0}            # no alternatives: all main
    w = group_weights(["q0", "a", "b", "a"], 0.3)
    assert w["q0"] == 0.7 and abs(w["a"] - 0.15) < 1e-12 and abs(w["b"] - 0.15) < 1e-12
    assert group_weights(["q0", "a"], 2.0) == {"a": 1.0, "q0": 0.0}   # s clamped to [0, 1]


def test_temperature_interpolates():
    assert temperature(0, 0.25, 2.0) == 0.25
    assert temperature(1, 0.25, 2.0) == 2.0
    assert temperature(0.5, 0.25, 2.0) == 1.125


def test_order_is_a_permutation():
    scores, groups = _peaked_pools(50, 20)
    order = surprise_order(scores, groups, group_weights(groups, 0.4), 1.0, np.random.default_rng(1))
    assert sorted(order) == list(range(70))


def test_share_holds_at_every_position():
    """The alternatives' share is s in the first chunk *and* far into the order, not only on the first draw."""
    scores, groups = _peaked_pools()
    s = 0.3
    shares_early, shares_late = [], []
    for seed in range(20):
        order = surprise_order(scores, groups, group_weights(groups, s), 0.5, np.random.default_rng(seed))
        alt = np.array([groups[i] == "alt" for i in order])
        shares_early.append(alt[:30].mean())
        shares_late.append(alt[270:300].mean())
    assert abs(np.mean(shares_early) - s) < 0.06
    assert abs(np.mean(shares_late) - s) < 0.06


def test_sample_of_300_has_about_s_alternatives():
    scores, groups = _peaked_pools()
    counts = []
    for seed in range(30):
        order = surprise_order(scores, groups, group_weights(groups, 0.3), 0.5, np.random.default_rng(seed), n=300)
        counts.append(sum(groups[i] == "alt" for i in order))
    assert 80 <= np.mean(counts) <= 100          # 90 expected
    assert np.std(counts) < 12                    # binomial: ~8


def test_zero_surprise_keeps_alternatives_last():
    scores, groups = _peaked_pools(30, 10)
    order = surprise_order(scores, groups, group_weights(groups, 0.0), 1.0, np.random.default_rng(0))
    assert all(groups[i] == "q0" for i in order[:30])
    assert all(groups[i] == "alt" for i in order[30:])


def test_full_surprise_keeps_main_last():
    scores, groups = _peaked_pools(30, 10)
    order = surprise_order(scores, groups, group_weights(groups, 1.0), 1.0, np.random.default_rng(0))
    assert all(groups[i] == "alt" for i in order[:10])


def test_exhausted_group_hands_its_slots_on():
    scores, groups = _peaked_pools(100, 5)
    order = surprise_order(scores, groups, group_weights(groups, 0.5), 1.0, np.random.default_rng(0), n=60)
    assert len(order) == 60
    assert sum(groups[i] == "alt" for i in order) == 5   # all of them, then main fills up


def test_low_temperature_follows_relevance_within_a_group():
    scores = np.array([0.1, 3.0, -2.0, 1.5, 0.7])
    orders = within_group_orders(scores, ["g"] * 5, tau=1e-3, rng=np.random.default_rng(0))
    assert orders["g"] == [1, 3, 4, 0, 2]


def test_same_seed_same_order():
    scores, groups = _peaked_pools(100, 40)
    w = group_weights(groups, 0.3)
    a = surprise_order(scores, groups, w, 0.8, np.random.default_rng(7))
    b = surprise_order(scores, groups, w, 0.8, np.random.default_rng(7))
    assert a == b
