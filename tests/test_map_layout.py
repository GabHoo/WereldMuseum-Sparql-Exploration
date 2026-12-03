"""
Tests for the map layout (modules/map_layout.py): the projection, small
pools, and late arrivals placed without moving what is placed.

Run: python -m pytest tests/
"""
import numpy as np

from modules.map_layout import extend, first_layout_size, place_near, project


def _clusters(n_per=15, d=32, seed=0):
    """Two well separated groups of vectors: rows 0..n_per-1 and n_per..2n_per-1."""
    rng = np.random.default_rng(seed)
    a, b = np.zeros(d), np.zeros(d)
    a[0], b[1] = 1, 1
    return np.vstack([a + 0.05 * rng.normal(size=(n_per, d)), b + 0.05 * rng.normal(size=(n_per, d))])


def test_project_separates_groups_within_bounds_and_is_repeatable():
    vecs = _clusters()
    xy = project(vecs, seed=3)
    assert xy.shape == (30, 2) and np.isfinite(xy).all()
    assert np.abs(xy).max() <= 1 + 1e-9 and np.isclose(np.abs(xy).max(), 1)
    a, b = xy[:15].mean(axis=0), xy[15:].mean(axis=0)
    spread = max(np.linalg.norm(xy[:15] - a, axis=1).mean(), np.linalg.norm(xy[15:] - b, axis=1).mean())
    assert np.linalg.norm(a - b) > 2 * spread
    assert np.allclose(project(vecs, seed=3), xy)


def test_small_pools_get_a_layout():
    assert project(np.zeros((0, 8))).shape == (0, 2)
    assert np.allclose(project(np.ones((1, 8))), 0)
    for n in (2, 3, 9):   # below TSNE_MIN: PCA
        xy = project(_clusters(n_per=5)[:n])
        assert xy.shape == (n, 2) and np.isfinite(xy).all() and np.abs(xy).max() <= 1 + 1e-9
    assert np.allclose(project(np.ones((4, 8))), 0)   # identical vectors: all in the middle


def test_place_near_lands_among_the_most_similar():
    vecs = _clusters()
    xy = np.vstack([np.tile([-0.8, 0.0], (15, 1)), np.tile([0.8, 0.0], (15, 1))])
    new = _clusters(seed=1)[[0, 20]]          # one like the first group, one like the second
    placed = place_near(new, vecs, xy)
    assert placed[0][0] < -0.7 and placed[1][0] > 0.7


def test_extend_waits_for_the_first_layout_then_only_adds():
    vecs = _clusters()                         # a working pool of 30
    ids = [f"o{i}" for i in range(30)]
    assert first_layout_size(30) == 20 and first_layout_size(3) == 3
    assert extend({}, ids[:10], vecs[:10], total=30) == {}           # too few vectors yet

    ready = list(range(0, 30, 2)) + [1, 3, 5, 7, 9]               # 20 of 30, from both groups
    positions = extend({}, [ids[i] for i in ready], vecs[ready], total=30, seed=1)
    assert len(positions) == 20
    before = {k: list(v) for k, v in positions.items()}

    late = extend(positions, ids, vecs, total=30, seed=1)          # all 30 vectors now
    assert set(late) == set(ids) - set(positions)
    positions.update(late)
    assert all(positions[k] == v for k, v in before.items())       # nothing placed moved
    assert extend(positions, ids, vecs, total=30) == {}            # nothing left to place

    # A late arrival lands nearer its own group than the other one.
    first = np.array([positions[f"o{i}"] for i in range(0, 15, 2)]).mean(axis=0)
    second = np.array([positions[f"o{i}"] for i in range(16, 30, 2)]).mean(axis=0)
    p = np.array(positions["o11"])                                 # group one, placed late
    assert np.linalg.norm(p - first) < np.linalg.norm(p - second)


def test_extend_waits_for_anchor_vectors():
    vecs = _clusters()
    positions = {"o0": [0.5, 0.5]}             # placed earlier; its vector is not back yet
    assert extend(positions, ["o1"], vecs[[1]], total=30) == {}
