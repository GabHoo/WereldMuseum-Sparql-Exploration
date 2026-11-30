"""
Sampling — the order in which the candidates reach the feed
(documentation/README.md §5.2). Pure numpy.

Every candidate has a text score z (its relevance to the description,
standardised, §5.1) and a group: the query that found it. The queries are on
two sides (Source.side, modules/alternative_queries/base.py):
    main side      the curator's own query q0 and the text query
    surprise side  the alternative queries (e.g. one concept broader)
SAMPLING in .env picks one of two methods; both return the indices of all
candidates in sampled order.

by_query (default)
    Every position first draws a query: the main side together with
    probability 1 − s, the surprise side together with s, each side's share
    split equally over its queries. It then takes that query's most relevant
    object not drawn yet. A query that runs out hands its share to the other
    queries on its side (Ghana: q0 has 3 objects, then the text query has the
    main side to itself); a side that runs out hands everything to the other.
    The shares hold at every position whatever the queries' sizes, so
    thousands of main-query objects do not drown a few hundred alternative
    ones. At s = 0 the surprise side comes only after the main side is
    exhausted; at s = 1 the other way round.

        s = 0.5, q0 + text query + 2 alternatives:  25 % / 25 % / 25 % / 25 %
        s = 0.5, q0 + 2 alternatives:                50 % / 25 % / 25 %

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


def sample_order(method: str, scores: np.ndarray, groups: list, s: float, rng: np.random.Generator,
                 tau_half: float = 1.0, main_side: tuple = (MAIN,)) -> list:
    """All candidate indices in sampled order, by `method` (see the module
    docstring). main_side: the groups on the main side; every other group
    is on the surprise side."""
    if method == "pooled":
        return pooled_order(scores, s, tau_half, rng)
    if method == "by_query":
        return by_query_order(scores, groups, s, rng, main_side)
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


def group_weights(groups: list, s: float, main_side: tuple = (MAIN,)) -> dict:
    """π per group present in `groups` (before any runs out): the main-side
    groups share 1 − s, the surprise-side groups share s, equally within each
    side. When one side has no group, the other gets everything."""
    names = list(dict.fromkeys(groups))
    on_main = np.array([g in main_side for g in names])
    return dict(zip(names, _side_weights(np.ones(len(names), dtype=bool), on_main, _clamp(s))))


def by_query_order(scores: np.ndarray, groups: list, s: float, rng: np.random.Generator,
                   main_side: tuple = (MAIN,)) -> list:
    """Per position a query drawn by π, then that query's most relevant object
    left. π is recomputed over the queries that still have objects, so a query
    that runs out hands its share to the others *on its side*: the sides keep
    1 − s and s for as long as both have objects."""
    scores = np.asarray(scores, dtype=np.float64)
    if not len(scores):
        return []
    s = _clamp(s)
    groups_arr = np.asarray(groups, dtype=object)
    names = list(dict.fromkeys(groups))
    by_relevance = {}
    for g in names:
        idx = np.flatnonzero(groups_arr == g)
        by_relevance[g] = [int(i) for i in idx[np.argsort(-scores[idx], kind="stable")]]
    on_main = np.array([g in main_side for g in names])
    left = np.array([len(by_relevance[g]) for g in names])
    pos = np.zeros(len(names), dtype=int)
    out = []
    while len(out) < len(scores):
        p = _side_weights(left > pos, on_main, s)
        k = int(rng.choice(len(names), p=p))
        out.append(by_relevance[names[k]][pos[k]])
        pos[k] += 1
    return out


def _side_weights(active: np.ndarray, on_main: np.ndarray, s: float) -> np.ndarray:
    """Probabilities over the groups: 1 − s split over the active main-side
    groups, s over the active surprise-side ones; a side without active
    groups hands everything to the other (so at s = 0 the alternatives come
    only once the main side is exhausted)."""
    main, surprise = active & on_main, active & ~on_main
    p = np.zeros(len(active))
    if main.any() and surprise.any():
        p[main] = (1 - s) / main.sum()
        p[surprise] = s / surprise.sum()
    else:
        p[active] = 1.0 / active.sum()
    return p


def _clamp(s: float) -> float:
    return min(max(float(s), 0.0), 1.0)
