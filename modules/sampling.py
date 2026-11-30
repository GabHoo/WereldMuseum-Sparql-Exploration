"""
Sampling — the order in which the candidates reach the feed
(documentation/README.md §5.2). Pure numpy.

Every candidate has a text score z (its relevance to the description,
standardised, §5.1) and a group: the curator's own query (q0) or the
alternative query that found it. SAMPLING in .env picks one of two methods;
both return the indices of all candidates in sampled order.

by_query (default)
    Every position first draws a query: q0 with probability 1 − s, the
    alternatives share s equally (renormalised over the queries that still
    have objects). It then takes that query's most relevant object not drawn
    yet. The share s holds at every position whatever the queries' sizes, so
    thousands of main-query objects do not drown a few hundred alternative
    ones. A query with weight 0 gets a tiny weight (_FLOOR): its objects
    come only after every other query is exhausted.

pooled
    All candidates in one pool: a sample without replacement from
    softmax(z / τ(s)), drawn with the Gumbel-top-k trick (Kool et al. 2019):

        key_i = z_i / τ + G_i,   G_i ~ Gumbel(0, 1),   sort by key

        τ(s) = τ½ · s / (1 − s)

    s = 0 sorts by relevance, s = ½ samples at τ½ (SURPRISE_TAU), s = 1 is a
    uniform random order that ignores relevance. Which query found an object
    plays no part: the alternatives come in as far as their relevance (and
    their number) lets them.

The first WORKING_POOL_SIZE objects of the order form the working pool, and
the feed shows them in this order until the curator gives feedback
(modules/selection/rerank_strategy.py).
"""
import numpy as np

from modules.alternative_queries.base import MAIN

METHODS = ("by_query", "pooled")
_FLOOR = 1e-12


def sample_order(method: str, scores: np.ndarray, groups: list, s: float, rng: np.random.Generator,
                 tau_half: float = 1.0) -> list:
    """All candidate indices in sampled order, by `method` (see the module docstring)."""
    if method == "pooled":
        return pooled_order(scores, s, tau_half, rng)
    if method == "by_query":
        return by_query_order(scores, groups, s, rng)
    raise ValueError(f"Unknown SAMPLING: {method!r} ({' | '.join(METHODS)})")


def temperature(s: float, tau_half: float) -> float:
    """τ(s) = τ½ · s / (1 − s): 0 at s = 0, τ½ at s = ½, infinite at s = 1."""
    s = _clamp(s)
    return float("inf") if s >= 1 else tau_half * s / (1 - s)


def pooled_order(scores: np.ndarray, s: float, tau_half: float, rng: np.random.Generator) -> list:
    """One Gumbel-top-k sample over all candidates at temperature τ(s)."""
    scores = np.asarray(scores, dtype=np.float64)
    s = _clamp(s)
    if s == 0:
        keys = scores                                   # τ = 0: by relevance
    else:
        inverse_tau = (1 - s) / (max(tau_half, 1e-9) * s)   # 0 at s = 1: uniform
        keys = inverse_tau * scores + rng.gumbel(size=len(scores))
    return [int(i) for i in np.argsort(-keys, kind="stable")]


def group_weights(groups: list, s: float, main: str = MAIN) -> dict:
    """π per group present in `groups`: π(q0) = 1 − s, the alternatives share s.
    Without alternatives the main query gets everything, whatever s is."""
    present = list(dict.fromkeys(groups))
    alternatives = [g for g in present if g != main]
    if not alternatives:
        return {g: 1.0 for g in present}
    s = _clamp(s)
    weights = {g: s / len(alternatives) for g in alternatives}
    if main in present:
        weights[main] = 1.0 - s
    return weights


def by_query_order(scores: np.ndarray, groups: list, s: float, rng: np.random.Generator) -> list:
    """Per position a query drawn by π, then that query's most relevant object left."""
    scores = np.asarray(scores, dtype=np.float64)
    if not len(scores):
        return []
    groups_arr = np.asarray(groups, dtype=object)
    names = list(dict.fromkeys(groups))
    by_relevance = {}
    for g in names:
        idx = np.flatnonzero(groups_arr == g)
        by_relevance[g] = [int(i) for i in idx[np.argsort(-scores[idx], kind="stable")]]
    weights = group_weights(groups, s)
    w = np.array([max(weights[g], _FLOOR) for g in names], dtype=np.float64)
    left = np.array([len(by_relevance[g]) for g in names])
    pos = np.zeros(len(names), dtype=int)
    out = []
    while len(out) < len(scores):
        p = np.where(left > pos, w, 0.0)
        k = int(rng.choice(len(names), p=p / p.sum()))
        out.append(by_relevance[names[k]][pos[k]])
        pos[k] += 1
    return out


def _clamp(s: float) -> float:
    return min(max(float(s), 0.0), 1.0)
