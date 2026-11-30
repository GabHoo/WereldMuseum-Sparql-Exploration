"""
Tests for RerankStrategy on synthetic vectors (no model needed).

Run: python -m pytest tests/  or  python -m tests.test_rerank_strategy
"""
import random

import numpy as np

from modules.base import SelectionHistory
from modules.selection.rerank_strategy import RerankStrategy, _score_knn, _score_rocchio

DIM = 16


class FakeEmbedding:
    """The parts of EmbeddingService the strategy uses, over fixed vectors (None = not encoded yet)."""

    def __init__(self, vectors: dict, view: str = "fused"):
        self.encoder = type("Encoder", (), {"views": (view,)})()
        self._vectors = vectors

    def vector(self, item_id, view):
        return self._vectors.get(item_id)

    def matrix(self, ids, view):
        found = [i for i in ids if self._vectors.get(i) is not None]
        if not found:
            return [], np.zeros((0, 0), dtype=np.float32)
        return found, np.stack([self._vectors[i] for i in found])

    def wait(self, ids, timeout=None):
        return True


def _clusters(sizes: dict, seed: int = 0) -> dict:
    """{id: unit vector}: one tight cluster per name, ids '<name><i>'."""
    rng = np.random.default_rng(seed)
    out = {}
    for name, size in sizes.items():
        centre = rng.normal(size=DIM)
        for i in range(size):
            v = centre + 0.1 * rng.normal(size=DIM)
            out[f"{name}{i}"] = (v / np.linalg.norm(v)).astype(np.float32)
    return out


def _strategy(rep, **kw):
    # duplicate_threshold > 1: the synthetic clusters are tight enough to count as near-duplicates
    kw = {"wait": 0.0, "duplicate_threshold": 1.01, "rng": random.Random(0), **kw}
    return RerankStrategy(rep, **kw)


def _pool(vectors, order=None):
    """Pool items in the given id order (the sampled order), with distinct metadata."""
    ids = order or list(vectors)
    return [{"id": i, "title": i, "properties": {"title": i}} for i in ids]


def _ids(batch):
    return [item["id"] for item in batch]


# ── Pure helpers ──────────────────────────────────────────────────────────────

def test_rocchio_ranks_positive_cluster_first():
    vecs = _clusters({"a": 5, "b": 5})
    ids = list(vecs)
    mat = np.stack([vecs[i] for i in ids])
    scores = _score_rocchio(mat, mat[:1], np.zeros((0, 0)), beta=1.0, gamma=0.25)
    top = {ids[j] for j in np.argsort(-scores)[:5]}
    assert top == {f"a{i}" for i in range(5)}


def test_negatives_push_items_down():
    vecs = _clusters({"a": 3, "b": 3})
    mat = np.stack(list(vecs.values()))
    pos = mat[:1]
    without = _score_rocchio(mat, pos, np.zeros((0, 0)), 1.0, 0.25)
    with_neg = _score_rocchio(mat, pos, mat[3:4], 1.0, 0.25)
    # b items are pushed down more than a items
    assert (without[3:] - with_neg[3:]).min() > (without[:3] - with_neg[:3]).max()


def test_knn_serves_two_themes():
    vecs = _clusters({"a": 4, "b": 4, "c": 4})
    ids = list(vecs)
    mat = np.stack(list(vecs.values()))
    pos = np.stack([vecs["a0"], vecs["b0"]])
    scores = _score_knn(mat, pos, np.zeros((0, 0)), 1.0, 0.25, k=1)
    top = {ids[j][0] for j in np.argsort(-scores)[:8]}
    assert top == {"a", "b"}


# ── Without feedback: the sampled order ──────────────────────────────────────

def test_without_feedback_it_follows_the_sampled_order():
    vecs = _clusters({"a": 10, "b": 10})
    order = [f"b{i}" for i in range(10)] + [f"a{i}" for i in range(10)]
    strategy = _strategy(FakeEmbedding(vecs))
    batch = strategy.select(_pool(vecs, order), 5, SelectionHistory(seen=["b0"]))
    assert _ids(batch) == ["b1", "b2", "b3", "b4", "b5"]
    assert strategy.last_debug["mode"] == "order"


def test_fallbacks_keep_the_sampled_order():
    vecs = _clusters({"a": 10})
    pool = _pool(vecs)
    no_rep = RerankStrategy(None, rng=random.Random(0))
    assert _ids(no_rep.select(pool, 3, SelectionHistory(seen=["a0"], accepted=["a0"]))) == ["a1", "a2", "a3"]
    assert no_rep.last_debug == {"mode": "order", "reason": "no embedding", "skipped_duplicates": 0,
                                 "ids": ["a1", "a2", "a3"]}
    not_encoded = _strategy(FakeEmbedding({**vecs, "a0": None}))
    not_encoded.select(pool, 3, SelectionHistory(seen=["a0"], accepted=["a0"]))
    assert not_encoded.last_debug["reason"] == "feedback not encoded yet"


# ── With feedback ─────────────────────────────────────────────────────────────

def test_feedback_steers_next_batch():
    vecs = _clusters({"a": 20, "b": 20})
    order = [f"b{i}" for i in range(20)] + [f"a{i}" for i in range(20)]   # sampled order favours b
    history = SelectionHistory(accepted=["a0"], rejected=["b0"], seen=["a0", "b0"])
    batch = _strategy(FakeEmbedding(vecs), prior_weight=0.1).select(_pool(vecs, order), 10, history)
    assert len(batch) == 10
    assert all(item["id"].startswith("a") for item in batch)


def test_feedback_weight_grows_with_the_feedback():
    vecs = _clusters({"a": 20, "b": 20})
    strategy = _strategy(FakeEmbedding(vecs), prior_weight=3.0)
    for kept, alpha in ((["a0"], 0.25), (["a0", "a1", "a2"], 0.5), ([f"a{i}" for i in range(9)], 0.75)):
        strategy.select(_pool(vecs), 5, SelectionHistory(accepted=kept, seen=kept))
        assert strategy.last_debug["alpha"] == alpha


def test_one_keep_only_nudges_the_order():
    """With the default prior weight, one keep does not overturn the sampled order."""
    vecs = _clusters({"a": 20, "b": 20})
    order = [f"b{i}" for i in range(20)] + [f"a{i}" for i in range(20)]
    history = SelectionHistory(accepted=["a0"], seen=["a0"])
    batch = _strategy(FakeEmbedding(vecs)).select(_pool(vecs, order), 10, history)
    assert all(item["id"].startswith("b") for item in batch)


def test_surprise_share_continues_the_sampled_order():
    """With feedback, a share s of the chunk is the next objects in the sampled
    order (b…), whatever the feedback; the rest follows the keep (a…)."""
    vecs = _clusters({"a": 20, "b": 20})
    order = [f"b{i}" for i in range(20)] + [f"a{i}" for i in range(20)]
    strategy = _strategy(FakeEmbedding(vecs), prior_weight=0.01)
    batch = strategy.select(_pool(vecs, order), 10, SelectionHistory(accepted=["a0"], seen=["a0"]),
                            surprise=0.2)
    assert len(batch) == 10
    assert strategy.last_debug["surprise_ids"] == ["b0", "b1"]
    assert all(i.startswith("a") for i in strategy.last_debug["ranked_ids"])


def test_surprise_share_is_rounded_at_random():
    vecs = _clusters({"a": 40, "b": 40})
    counts = []
    for seed in range(200):
        strategy = _strategy(FakeEmbedding(vecs), rng=random.Random(seed))
        strategy.select(_pool(vecs), 3, SelectionHistory(accepted=["a0"], seen=["a0"]), surprise=0.1)
        counts.append(len(strategy.last_debug["surprise_ids"]))
    assert set(counts) == {0, 1}
    assert abs(np.mean(counts) - 0.3) < 0.1


def test_full_surprise_ignores_the_feedback():
    vecs = _clusters({"a": 20, "b": 20})
    order = [f"b{i}" for i in range(20)] + [f"a{i}" for i in range(20)]
    strategy = _strategy(FakeEmbedding(vecs), prior_weight=0.01)
    batch = strategy.select(_pool(vecs, order), 10, SelectionHistory(accepted=["a0"], seen=["a0"]),
                            surprise=1.0)
    assert set(_ids(batch)) == {f"b{i}" for i in range(10)}
    assert strategy.last_debug["mode"] == "order"


def test_same_seed_same_chunk():
    vecs = _clusters({"a": 20, "b": 20})
    history = SelectionHistory(accepted=["a0"], seen=["a0", "b0"])
    chunks = [_ids(_strategy(FakeEmbedding(vecs), rng=random.Random(instance)).select(
                  _pool(vecs), 8, history, seed=42, surprise=0.4))
              for instance in (1, 2)]
    assert chunks[0] == chunks[1]


def test_kept_under_earlier_query_counts_as_positive():
    vecs = _clusters({"a": 20, "b": 20})
    # b0 was kept under an earlier query: the browser sends it in accepted
    batch = _strategy(FakeEmbedding(vecs), prior_weight=0.01).select(
        _pool(vecs), 5, SelectionHistory(accepted=["b0"], seen=["b0"]))
    assert all(item["id"].startswith("b") for item in batch)


def test_cross_query_off_ignores_kept_outside_pool():
    vecs = _clusters({"a": 10, "b": 10})
    pool = [p for p in _pool(vecs) if p["id"] != "b0"]   # b0 came from an earlier query
    strategy = _strategy(FakeEmbedding(vecs), cross_query=False)
    strategy.select(pool, 5, SelectionHistory(accepted=["b0"]))
    assert strategy.last_debug["mode"] == "order"


def test_negatives_are_never_shown():
    vecs = _clusters({"a": 10, "b": 10})
    # b1..b3 were marked not relevant under an earlier query, so never seen here
    history = SelectionHistory(accepted=["a0"], rejected=["b1", "b2", "b3"], seen=["a0"])
    batch = _strategy(FakeEmbedding(vecs)).select(_pool(vecs), 19, history, surprise=1.0)
    assert not {"b1", "b2", "b3"} & set(_ids(batch))
    assert len(batch) == 16


def test_cross_query_off_ignores_negatives_outside_pool():
    vecs = _clusters({"a": 10, "b": 10})
    pool = [p for p in _pool(vecs) if p["id"] != "b0"]   # b0 came from an earlier query
    history = SelectionHistory(rejected=["b0"])
    on = _strategy(FakeEmbedding(vecs))
    on.select(pool, 5, history)
    assert on.last_debug["n_neg"] == 1
    off = _strategy(FakeEmbedding(vecs), cross_query=False)
    off.select(pool, 5, history)
    assert off.last_debug["mode"] == "order"


def test_positive_wins_over_negative():
    vecs = _clusters({"a": 10, "b": 10})
    strategy = _strategy(FakeEmbedding(vecs))
    strategy.select(_pool(vecs), 5, SelectionHistory(accepted=["a0"], rejected=["a0", "b0"], seen=["a0"]))
    assert strategy.last_debug["n_pos"] == 1
    assert strategy.last_debug["n_neg"] == 1


def test_unencoded_candidates_keep_their_place_in_the_order():
    vecs = _clusters({"a": 10})
    vecs.update({f"x{i}": None for i in range(10)})   # still queued for encoding
    strategy = _strategy(FakeEmbedding(vecs))
    batch = strategy.select(_pool(vecs), 15, SelectionHistory(accepted=["a0"], seen=["a0"]))
    assert len(batch) == 15
    assert strategy.last_debug["coverage"] == round(9 / 19, 3)
    assert {"x0", "x1"} <= set(_ids(batch))       # early in the order, no vector yet: still shown


def test_scores_are_written_to_items():
    vecs = _clusters({"a": 5, "b": 5})
    pool = _pool(vecs, [f"b{i}" for i in range(5)] + [f"a{i}" for i in range(5)])
    _strategy(FakeEmbedding(vecs), prior_weight=0.1).select(pool, 3, SelectionHistory(accepted=["a0"], seen=["a0"]))
    scores = {p["id"]: p.get("score") for p in pool}
    assert scores["a1"] > scores["b1"]
    assert scores["a0"] is None                      # seen: not a candidate


# ── Near-duplicates ──────────────────────────────────────────────────────────

def _spread(names, dim=DIM, seed=1):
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
    batch = _strategy(FakeEmbedding(vecs), duplicate_threshold=0.97).select(_pool(vecs), 8, SelectionHistory())
    assert len(batch) == 8
    assert sum(i.startswith("dup") for i in _ids(batch)) == 1


def test_identical_metadata_counts_as_duplicate():
    vecs = _spread([f"x{i}" for i in range(6)])
    pool = _pool(vecs)
    for item in pool[:3]:
        item["properties"] = {"title": "Masker", "place": "Ivoorkust"}
    batch = _strategy(FakeEmbedding(vecs)).select(pool, 4, SelectionHistory())
    assert _ids(batch) == ["x0", "x3", "x4", "x5"]


def test_duplicates_fill_up_when_nothing_else_is_left():
    base = _spread(["base"])["base"]
    vecs = {f"dup{i}": base.copy() for i in range(4)}
    batch = _strategy(FakeEmbedding(vecs), duplicate_threshold=0.97).select(_pool(vecs), 3, SelectionHistory())
    assert len(batch) == 3


def test_surprise_cards_skip_duplicates_too():
    base = _spread(["base"])["base"]
    vecs = {f"dup{i}": base.copy() for i in range(6)}
    vecs.update(_spread([f"x{i}" for i in range(10)]))
    history = SelectionHistory(seen=["x0"], accepted=["x0"])
    strategy = _strategy(FakeEmbedding(vecs), duplicate_threshold=0.97)
    batch = strategy.select(_pool(vecs), 8, history, surprise=1.0)   # every card a surprise card
    assert len(batch) == 8
    assert sum(i.startswith("dup") for i in _ids(batch)) <= 1


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in globals().items() if name.startswith("test_")]
    for name, fn in tests:
        fn()
        print(f"ok  {name}")
    print(f"{len(tests)} passed")
