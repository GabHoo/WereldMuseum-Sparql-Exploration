"""
Tests for the sampling (modules/sampling.py), pure numpy: SAMPLING=pooled
and SAMPLING=by_query.

Run: python -m pytest tests/
"""
import math

import numpy as np
import pytest

from modules.sampling import (by_query_order, group_weights, pooled_order, sample_order,
                              temperature)


def _pools(n_main=1000, n_alt=200, seed=0):
    """Scores with a few very relevant objects per group, main group first."""
    rng = np.random.default_rng(seed)
    scores = np.concatenate([rng.normal(size=n_main) * 1.5, rng.normal(size=n_alt) * 1.5])
    groups = ["q0"] * n_main + ["alt"] * n_alt
    return scores, groups


# ── Both methods ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("method", ["pooled", "by_query"])
def test_order_is_a_permutation(method):
    scores, groups = _pools(50, 20)
    order = sample_order(method, scores, groups, 0.4, np.random.default_rng(1))
    assert sorted(order) == list(range(70))


@pytest.mark.parametrize("method", ["pooled", "by_query"])
def test_same_seed_same_order(method):
    scores, groups = _pools(100, 40)
    a = sample_order(method, scores, groups, 0.3, np.random.default_rng(7))
    b = sample_order(method, scores, groups, 0.3, np.random.default_rng(7))
    assert a == b


def test_unknown_method_is_refused():
    with pytest.raises(ValueError):
        sample_order("best", np.zeros(3), ["q0"] * 3, 0.5, np.random.default_rng(0))


# ── pooled ───────────────────────────────────────────────────────────────────

def test_temperature():
    assert temperature(0, 1.0) == 0
    assert temperature(0.5, 1.0) == 1.0
    assert temperature(0.75, 1.0) == 3.0
    assert math.isinf(temperature(1, 1.0))


def test_pooled_zero_surprise_sorts_by_relevance():
    scores = np.array([0.1, 3.0, -2.0, 1.5, 0.7])
    assert pooled_order(scores, 0.0, 1.0, np.random.default_rng(0)) == [1, 3, 4, 0, 2]


def test_pooled_surprise_flattens_the_order():
    """The first chunk's mean relevance falls as s rises; at s = 1 it is the pool's mean."""
    scores, _ = _pools(1000, 0)
    means = []
    for s in (0.0, 0.25, 0.5, 0.75, 1.0):
        firsts = [scores[pooled_order(scores, s, 1.0, np.random.default_rng(seed))[:30]].mean()
                  for seed in range(30)]
        means.append(np.mean(firsts))
    assert all(a > b for a, b in zip(means, means[1:]))
    assert abs(means[-1] - scores.mean()) < 0.15


def test_pooled_full_surprise_ignores_relevance():
    scores, _ = _pools(1000, 0)
    top = set(np.argsort(-scores)[:100])          # the 10 % most relevant
    shares = [len(top & set(pooled_order(scores, 1.0, 1.0, np.random.default_rng(seed))[:100])) / 100
              for seed in range(30)]
    assert abs(np.mean(shares) - 0.1) < 0.03      # as many as chance gives


def test_pooled_ignores_the_groups():
    scores, groups = _pools(50, 20)
    a = sample_order("pooled", scores, groups, 0.4, np.random.default_rng(3))
    b = sample_order("pooled", scores, ["q0"] * 70, 0.4, np.random.default_rng(3))
    assert a == b


# ── by_query ─────────────────────────────────────────────────────────────────

def test_group_weights():
    assert group_weights(["q0", "q0"], 0.7) == {"q0": 1.0}            # no alternatives: all main
    w = group_weights(["q0", "a", "b", "a"], 0.3)
    assert w["q0"] == 0.7 and abs(w["a"] - 0.15) < 1e-12 and abs(w["b"] - 0.15) < 1e-12
    assert group_weights(["q0", "a"], 2.0) == {"a": 1.0, "q0": 0.0}   # s clamped to [0, 1]


def test_share_holds_at_every_position():
    """The alternatives' share is s in the first chunk *and* far into the order."""
    scores, groups = _pools()
    s = 0.3
    shares_early, shares_late = [], []
    for seed in range(20):
        order = by_query_order(scores, groups, s, np.random.default_rng(seed))
        alt = np.array([groups[i] == "alt" for i in order])
        shares_early.append(alt[:30].mean())
        shares_late.append(alt[270:300].mean())
    assert abs(np.mean(shares_early) - s) < 0.06
    assert abs(np.mean(shares_late) - s) < 0.06


def test_sample_of_300_has_about_s_alternatives():
    scores, groups = _pools()
    counts = []
    for seed in range(30):
        order = by_query_order(scores, groups, 0.3, np.random.default_rng(seed))[:300]
        counts.append(sum(groups[i] == "alt" for i in order))
    assert 80 <= np.mean(counts) <= 100          # 90 expected
    assert np.std(counts) < 12                    # binomial: ~8


def test_each_query_gives_its_most_relevant_first():
    scores, groups = _pools(100, 40)
    order = by_query_order(scores, groups, 0.5, np.random.default_rng(0))
    for g in ("q0", "alt"):
        mine = [scores[i] for i in order if groups[i] == g]
        assert mine == sorted(mine, reverse=True)


def test_zero_surprise_keeps_alternatives_last():
    scores, groups = _pools(30, 10)
    order = by_query_order(scores, groups, 0.0, np.random.default_rng(0))
    assert all(groups[i] == "q0" for i in order[:30])
    assert all(groups[i] == "alt" for i in order[30:])


def test_full_surprise_keeps_main_last():
    scores, groups = _pools(30, 10)
    order = by_query_order(scores, groups, 1.0, np.random.default_rng(0))
    assert all(groups[i] == "alt" for i in order[:10])


def test_exhausted_group_hands_its_slots_on():
    scores, groups = _pools(100, 5)
    order = by_query_order(scores, groups, 0.5, np.random.default_rng(0))[:60]
    assert sum(groups[i] == "alt" for i in order) == 5   # all of them, then main fills up


# ── Two sides: q0 and the text query share 1 − s ─────────────────────────────

MAIN_SIDE = ("q0", "text")


def test_main_side_shares_one_minus_s():
    w = group_weights(["q0", "text", "a", "b"], 0.5, MAIN_SIDE)
    assert w == {"q0": 0.25, "text": 0.25, "a": 0.25, "b": 0.25}
    assert group_weights(["q0", "text"], 0.0, MAIN_SIDE) == {"q0": 0.5, "text": 0.5}
    w = group_weights(["q0", "text", "a"], 0.2, MAIN_SIDE)
    assert abs(w["q0"] - 0.4) < 1e-12 and abs(w["text"] - 0.4) < 1e-12 and abs(w["a"] - 0.2) < 1e-12


def test_text_query_takes_over_when_q0_runs_out():
    """Ghana: q0 has 3 objects. After them, the main side's share goes to the text query."""
    rng = np.random.default_rng(0)
    groups = ["q0"] * 3 + ["text"] * 200 + ["alt"] * 200
    scores = rng.normal(size=len(groups))
    shares = []
    for seed in range(20):
        order = sample_order("by_query", scores, groups, 0.3, np.random.default_rng(seed), main_side=MAIN_SIDE)
        first = [groups[i] for i in order[:100]]
        assert first.count("q0") == 3
        shares.append(first.count("alt") / 100)
    assert abs(np.mean(shares) - 0.3) < 0.05
