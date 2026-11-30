"""
Map layout — 2D positions for the map tab (documentation/README.md §7.2).

    project(vectors, seed)            n × 2 positions in [-1, 1]: t-SNE, or PCA for small pools
    place_near(vectors, anchors, xy)  positions from the k most similar placed objects
    extend(positions, ids, vectors, total, seed)
                                      positions for the ids not placed yet

Positions never move once placed: a map that rearranges itself destroys
orientation. The first layout waits until a good part of the working pool
has vectors (first_layout_size), and projects those together. Objects whose
vector arrives later, or that join when the pool grows, are placed at the
similarity-weighted mean position of their 5 most similar placed objects,
plus a small jitter so that objects with the same neighbours do not land on
one spot.

Pure functions on numpy arrays: no model, no session. app.py's /map route
keeps the positions in the search session.
"""
import math

import numpy as np

TSNE_MIN = 10        # fewer objects: PCA (t-SNE needs perplexity < n, and is noisy on a handful)
FIRST_SHARE = 0.5    # the first layout waits for this share of the working pool
SMALL_POOL = 20      # a pool this small waits for all of its vectors
NEIGHBOURS = 5       # placed objects a late arrival is placed among
JITTER = 0.03        # spread of late arrivals around their weighted mean (map units, [-1, 1])


def first_layout_size(total: int) -> int:
    """How many vectors the first layout waits for, of a working pool of `total`."""
    if total <= SMALL_POOL:
        return total
    return max(SMALL_POOL, math.ceil(total * FIRST_SHARE))


def project(vectors: np.ndarray, seed: int = 0) -> np.ndarray:
    """
    n × 2 positions for n vectors, scaled so the layout spans [-1, 1] on its
    longer side and is centred on 0. t-SNE (cosine, via L2-normalised
    vectors) from TSNE_MIN objects up; PCA below that; 0, 1 and 2 objects get
    a fixed layout.
    """
    n = len(vectors)
    if n == 0:
        return np.zeros((0, 2))
    if n == 1:
        return np.zeros((1, 2))
    x = _normalise(np.asarray(vectors, dtype=np.float64))
    if n < TSNE_MIN:
        xy = _pca(x)
    else:
        from sklearn.manifold import TSNE   # imported here: ~1 s, only when a map is drawn
        xy = TSNE(n_components=2, perplexity=min(30.0, (n - 1) / 3), init="pca",
                  learning_rate="auto", random_state=seed % (2 ** 32)).fit_transform(x)
    xy = np.nan_to_num(np.asarray(xy, dtype=np.float64))
    return _fit(xy)


def place_near(vectors: np.ndarray, anchors: np.ndarray, anchor_xy: np.ndarray,
               k: int = NEIGHBOURS, rng: np.random.Generator | None = None) -> np.ndarray:
    """
    Positions for vectors among already placed objects: the mean position of
    each vector's k most similar anchors (cosine), weighted by similarity,
    plus a small random jitter (none without rng).
    """
    if len(vectors) == 0:
        return np.zeros((0, 2))
    sims = _normalise(np.asarray(vectors, dtype=np.float64)) @ _normalise(np.asarray(anchors, dtype=np.float64)).T
    k = min(k, sims.shape[1])
    nearest = np.argsort(-sims, axis=1, kind="stable")[:, :k]
    weights = np.take_along_axis(sims, nearest, axis=1).clip(min=0) + 1e-6
    xy = (weights[..., None] * np.asarray(anchor_xy)[nearest]).sum(axis=1) / weights.sum(axis=1, keepdims=True)
    if rng is not None:
        xy = xy + rng.normal(0, JITTER, xy.shape)
    return np.clip(xy, -1, 1)


def extend(positions: dict, ids: list, vectors: np.ndarray, total: int, seed: int = 0) -> dict:
    """
    Positions {id: [x, y]} for the ids that are not in `positions` yet.

    positions: what is placed already (never changed here)
    ids, vectors: the working-pool objects that have a vector, row by row
    total: the working pool's size

    Without any positions, nothing is placed until first_layout_size(total)
    vectors are there; then they are projected together. After that, every
    new id is placed near its most similar placed objects that have a vector.
    """
    new = [i for i, item_id in enumerate(ids) if item_id not in positions]
    if not new:
        return {}
    if not positions:
        if len(ids) < first_layout_size(total):
            return {}
        xy = project(vectors, seed)
        return {item_id: _rounded(p) for item_id, p in zip(ids, xy)}
    anchors = [i for i, item_id in enumerate(ids) if item_id in positions]
    if not anchors:
        return {}   # the placed objects' vectors are not back yet (e.g. after a restart)
    rng = np.random.default_rng([seed % (2 ** 32), len(positions)])
    xy = place_near(vectors[new], vectors[anchors],
                    np.array([positions[ids[i]] for i in anchors], dtype=np.float64), rng=rng)
    return {ids[i]: _rounded(p) for i, p in zip(new, xy)}


# ── Private ───────────────────────────────────────────────────────────────────

def _normalise(x: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(x, axis=1, keepdims=True)
    return x / np.where(norms > 0, norms, 1)


def _pca(x: np.ndarray) -> np.ndarray:
    """The first two principal components (zeros where there are fewer)."""
    centred = x - x.mean(axis=0)
    _, _, vt = np.linalg.svd(centred, full_matrices=False)
    xy = centred @ vt[:2].T
    if xy.shape[1] < 2:
        xy = np.hstack([xy, np.zeros((len(x), 2 - xy.shape[1]))])
    return xy


def _fit(xy: np.ndarray) -> np.ndarray:
    """Centre the bounding box on 0 and scale its longer side to [-1, 1]."""
    lo, hi = xy.min(axis=0), xy.max(axis=0)
    half = (hi - lo).max() / 2
    centred = xy - (lo + hi) / 2
    return centred / half if half > 0 else np.zeros_like(xy)


def _rounded(p) -> list:
    return [round(float(p[0]), 4), round(float(p[1]), 4)]
