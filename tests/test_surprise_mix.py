"""
Tests for SurpriseMix, which keeps the surprise share in every feed chunk
around any strategy, on synthetic vectors.

Run: python -m pytest tests/
"""
import random
from collections import Counter

import numpy as np

from modules.base import SelectionHistory
from modules.sampling import group_weights
from modules.selection.clustering import KMeansClusterer
from modules.selection.clustering_strategy import ClusteringStrategy
from modules.selection.random_strategy import RandomStrategy
from modules.selection.rerank_strategy import RerankStrategy
from modules.selection.surprise_mix import SurpriseMix
from tests.test_rerank_strategy import FakeEmbedding, _clusters, _spread


def _pool(vectors, order=None, alt_prefix="b", s=0.3):
    """Items as /search annotates them, in sampled order: cluster 'b' came from an alternative query."""
    ids = order or list(vectors)
    groups = ["alt" if i.startswith(alt_prefix) else "q0" for i in ids]
    weights = group_weights(groups, s)
    return [{"id": i, "title": i, "properties": {"title": i},
             "sampling": {"group": g, "pi": weights[g], "tau": 1.0, "z": 0.0}}
            for i, g in zip(ids, groups)]


def _rerank(emb, seed=0, **kw):
    kw = {"wait": 0.0, "explore": 0.0, "duplicate_threshold": 1.01, **kw}
    return RerankStrategy(emb, view="fused", rng=random.Random(seed), **kw)


def _mix(strategy, seed=0):
    return SurpriseMix(strategy, rng=np.random.default_rng(seed))


def test_chunks_keep_the_surprise_share():
    vecs = _clusters({"a": 200, "b": 200, "c": 200})       # a, c: main query; b: alternative
    pool = _pool(vecs, s=0.3)
    mix = _mix(_rerank(FakeEmbedding(vecs)))
    history, counts = SelectionHistory(), Counter()
    for _ in range(20):
        chunk = mix.select(pool, 10, history)
        history.seen += [i["id"] for i in chunk]
        counts.update(i["sampling"]["group"] for i in chunk)
    assert abs(counts["alt"] / 200 - 0.3) < 0.08


def test_never_repeats_and_skips_rejected():
    vecs = _clusters({"a": 15, "b": 15})
    pool = _pool(vecs)
    mix = _mix(_rerank(FakeEmbedding(vecs)))
    history = SelectionHistory(rejected=["a0", "a1"])
    shown = []
    while chunk := mix.select(pool, 7, history):
        shown += [i["id"] for i in chunk]
        history.seen += [i["id"] for i in chunk]
    assert len(shown) == len(set(shown)) == 28
    assert "a0" not in shown and "a1" not in shown


def test_single_group_goes_straight_to_the_strategy():
    vecs = _clusters({"a": 20})
    pool = _pool(vecs, s=0.0)
    mix = _mix(_rerank(FakeEmbedding(vecs)))
    chunk = mix.select(pool, 5, SelectionHistory())
    assert [i["id"] for i in chunk] == ["a0", "a1", "a2", "a3", "a4"]   # the sampled order
    assert mix.last_debug["mode"] == "order" and mix.last_debug["groups"] == {"q0": 5}


def test_feedback_pulls_similar_objects_into_the_next_chunk():
    vecs = _clusters({"a": 40, "c": 40, "b": 40})
    order = [f"c{i}" for i in range(40)] + [f"b{i}" for i in range(40)] + [f"a{i}" for i in range(40)]
    pool = _pool(vecs, order, s=0.0)                      # no alternatives in play
    mix = _mix(_rerank(FakeEmbedding(vecs), prior_weight=0.1))
    chunk = mix.select(pool, 10, SelectionHistory(seen=["a0"], accepted=["a0"]))
    assert sum(i["id"].startswith("a") for i in chunk) == 10
    assert mix.last_debug["mode"] == "feedback"


def test_feedback_does_not_erase_the_alternatives():
    vecs = _clusters({"a": 100, "b": 100})
    pool = _pool(vecs, s=0.3)
    history = SelectionHistory(seen=["a0", "a1"], accepted=["a0", "a1"])   # kept only main-query objects
    counts = Counter()
    for seed in range(20):
        mix = _mix(_rerank(FakeEmbedding(vecs), seed=seed, prior_weight=0.1), seed=seed)
        chunk = mix.select(pool, 10, history)
        counts.update(i["sampling"]["group"] for i in chunk)
        assert mix.last_debug["mode"] == "feedback"
    assert abs(counts["alt"] / 200 - 0.3) < 0.08


def test_alternative_slots_go_to_the_alternatives_most_like_the_keeps():
    vecs = _clusters({"a": 30, "b": 30, "d": 30})           # b, d: two clusters inside the alternative
    order = [f"a{i}" for i in range(30)] + [f"d{i}" for i in range(30)] + [f"b{i}" for i in range(30)]
    pool = _pool(vecs, order, alt_prefix=("b", "d"), s=0.5)
    mix = _mix(_rerank(FakeEmbedding(vecs), prior_weight=0.01))
    chunk = mix.select(pool, 10, SelectionHistory(accepted=["b0"], seen=["b0"]))   # kept from the alternative
    alt = [i["id"] for i in chunk if i["sampling"]["group"] == "alt"]
    assert alt and all(i.startswith("b") for i in alt)


def test_duplicates_are_replaced_from_the_same_group():
    """A refused near-duplicate gives its slot to the next object of its own group,
    so the surprise share holds even when one group is full of near-identical objects."""
    base = _spread(["base"], seed=5)["base"]
    vecs = {f"a{i}": base.copy() for i in range(100)}          # main query: one big series
    vecs.update(_spread([f"a_other{i}" for i in range(100)], seed=6))
    vecs.update(_spread([f"b{i}" for i in range(100)], seed=7))  # alternative
    pool = _pool(vecs, s=0.3)
    counts, dups = Counter(), []
    for seed in range(20):
        mix = _mix(_rerank(FakeEmbedding(vecs), seed=seed, duplicate_threshold=0.97), seed=seed)
        chunk = mix.select(pool, 10, SelectionHistory())
        counts.update(i["sampling"]["group"] for i in chunk)
        dups.append(sum(i["id"].startswith("a") and not i["id"].startswith("a_") for i in chunk))
    assert abs(counts["alt"] / 200 - 0.3) < 0.08
    assert max(dups) == 1


def test_without_embedding_it_still_mixes_by_group():
    vecs = _clusters({"a": 50, "b": 50})
    pool = _pool(vecs, s=1.0)
    chunk = _mix(RerankStrategy(None, rng=random.Random(0))).select(pool, 10, SelectionHistory(accepted=["a0"]))
    assert all(i["sampling"]["group"] == "alt" for i in chunk)


def test_works_around_the_baselines():
    vecs = _clusters({"a": 100, "b": 100, "c": 100})
    pool = _pool(vecs, s=0.3)
    emb = FakeEmbedding(vecs)
    baselines = {
        "random": lambda seed: RandomStrategy(rng=random.Random(seed)),
        "clustering": lambda seed: ClusteringStrategy(emb, KMeansClusterer(), view="fused", n_clusters=6,
                                                      wait=0.0, seed=seed),
    }
    for name, make in baselines.items():
        counts = Counter()
        for seed in range(20):
            mix = _mix(make(seed), seed=seed)
            mix.prepare(pool)
            chunk = mix.select(pool, 10, SelectionHistory(accepted=["a0"], seen=["a0"]))
            assert len(chunk) == 10, name
            counts.update(i["sampling"]["group"] for i in chunk)
        assert abs(counts["alt"] / 200 - 0.3) < 0.08, name


def test_same_seed_same_chunk():
    vecs = _clusters({"a": 60, "b": 60, "c": 60})
    pool = _pool(vecs, s=0.4)
    history = SelectionHistory(seen=["a0", "b0"], accepted=["a0"], rejected=["b1"])

    def chunk(instance_seed, call_seed):   # instance_seed: the strategies' own generators
        mix = _mix(_rerank(FakeEmbedding(vecs), seed=instance_seed, explore=0.3), seed=instance_seed)
        return [i["id"] for i in mix.select(pool, 10, history, seed=call_seed)]

    assert chunk(1, 42) == chunk(2, 42)
    assert chunk(1, 42) != chunk(1, 43)
