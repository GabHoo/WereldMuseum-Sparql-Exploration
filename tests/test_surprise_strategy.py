"""
Tests for SurpriseStrategy, the feed's chunk picker, on synthetic vectors.

Run: python -m pytest tests/
"""
from collections import Counter

import numpy as np

from modules.base import SelectionHistory
from modules.sampling import group_weights
from modules.selection.surprise_strategy import SurpriseStrategy
from tests.test_rerank_strategy import FakeEmbedding, _clusters


def _pool(vectors, alt_prefix="b", s=0.3, tau=1.0):
    """Items as /search annotates them: cluster 'b' came from an alternative query."""
    ids = list(vectors)
    groups = ["alt" if i.startswith(alt_prefix) else "q0" for i in ids]
    weights = group_weights(groups, s)
    return [{"id": i, "title": i, "properties": {"title": i},
             "sampling": {"group": g, "pi": weights[g], "tau": tau, "z": 0.0}}
            for i, g in zip(ids, groups)]


def _strategy(emb, seed=0, **kw):
    return SurpriseStrategy(emb, view="fused", wait=0.0, rng=np.random.default_rng(seed), **kw)


def test_chunks_keep_the_surprise_share():
    vecs = _clusters({"a": 200, "b": 200, "c": 200})       # a, c: main query; b: alternative
    pool = _pool(vecs, s=0.3)
    strat = _strategy(FakeEmbedding(vecs), duplicate_threshold=1.01)
    history, counts = SelectionHistory(), Counter()
    for _ in range(20):
        chunk = strat.select(pool, 10, history)
        history.seen += [i["id"] for i in chunk]
        counts.update(i["sampling"]["group"] for i in chunk)
    assert abs(counts["alt"] / 200 - 0.3) < 0.08


def test_never_repeats_and_skips_rejected():
    vecs = _clusters({"a": 15, "b": 15})
    pool = _pool(vecs)
    strat = _strategy(FakeEmbedding(vecs), duplicate_threshold=1.01)
    history = SelectionHistory(rejected=["a0", "a1"])
    shown = []
    while chunk := strat.select(pool, 7, history):
        shown += [i["id"] for i in chunk]
        history.seen += [i["id"] for i in chunk]
    assert len(shown) == len(set(shown)) == 28
    assert "a0" not in shown and "a1" not in shown


def test_feedback_pulls_similar_objects_into_the_next_chunk():
    vecs = _clusters({"a": 40, "c": 40, "b": 40})
    pool = _pool(vecs, s=0.0, tau=0.3)                     # no alternatives in play
    history = SelectionHistory(seen=["a0"], accepted=["a0"])
    hits = []
    for seed in range(10):
        strat = _strategy(FakeEmbedding(vecs), seed=seed, feedback_weight=0.1, duplicate_threshold=1.01)
        chunk = strat.select(pool, 10, history)
        hits.append(sum(i["id"].startswith("a") for i in chunk))
        assert strat.last_debug["mode"] == "feedback"
    assert np.mean(hits) > 7                               # random would give ~3.3


def test_feedback_does_not_erase_the_alternatives():
    vecs = _clusters({"a": 100, "b": 100})
    pool = _pool(vecs, s=0.3, tau=0.3)
    history = SelectionHistory(seen=["a0", "a1"], accepted=["a0", "a1"])   # kept only main-query objects
    counts = Counter()
    for seed in range(20):
        chunk = _strategy(FakeEmbedding(vecs), seed=seed, duplicate_threshold=1.01).select(pool, 10, history)
        counts.update(i["sampling"]["group"] for i in chunk)
    assert abs(counts["alt"] / 200 - 0.3) < 0.08


def _spread(names, dim=16, seed=1):
    """Independent random unit vectors: no two are near-duplicates."""
    rng = np.random.default_rng(seed)
    out = {}
    for name in names:
        v = rng.normal(size=dim)
        out[name] = (v / np.linalg.norm(v)).astype(np.float32)
    return out


def test_near_duplicates_are_spread_out():
    base = _spread(["base"])["base"]
    vecs = {f"dup{i}": base.copy() for i in range(6)}
    vecs.update(_spread([f"x{i}" for i in range(10)]))
    pool = _pool(vecs, s=0.0)
    strat = _strategy(FakeEmbedding(vecs))
    chunk = strat.select(pool, 8, SelectionHistory())
    assert len(chunk) == 8
    assert sum(i["id"].startswith("dup") for i in chunk) == 1


def test_duplicates_are_replaced_from_the_same_group():
    """A refused near-duplicate gives its slot to the next object of its own group,
    so the surprise share holds even when one group is full of near-identical objects."""
    base = _spread(["base"], seed=5)["base"]
    vecs = {f"a{i}": base.copy() for i in range(100)}          # main query: one big series
    vecs.update(_spread([f"a_other{i}" for i in range(100)], seed=6))
    vecs.update(_spread([f"b{i}" for i in range(100)], seed=7))  # alternative
    pool = _pool(vecs, s=0.3)
    counts = Counter()
    for seed in range(20):
        chunk = _strategy(FakeEmbedding(vecs), seed=seed).select(pool, 10, SelectionHistory())
        counts.update(i["sampling"]["group"] for i in chunk)
    assert abs(counts["alt"] / 200 - 0.3) < 0.08


def test_without_embedding_it_still_samples_by_group():
    vecs = _clusters({"a": 50, "b": 50})
    pool = _pool(vecs, s=1.0)
    chunk = _strategy(None).select(pool, 10, SelectionHistory(accepted=["a0"]))
    assert all(i["sampling"]["group"] == "alt" for i in chunk)
