"""
Surprise-aware sampling (documentation/README.md §5.2) — pure numpy.

Every object belongs to one group: the curator's own query (q0) or one of the
alternative queries. With surprise s the groups get weights

    π(q0) = 1 − s,     π(alternative) = s / (number of alternatives)

and objects are ordered in two levels:

    within a group   by relevance at temperature τ: a sample without
                     replacement from softmax(z / τ) over the group, drawn
                     with the Gumbel-top-k trick (Kool et al. 2019):
                     key_i = z_i / τ + G_i, G_i ~ Gumbel(0, 1), sort by key
    across groups    every position picks a group with probability π
                     (renormalised over the groups that still have objects)
                     and takes that group's next object

    τ(s) = τ_min + s · (τ_max − τ_min)

So at every position, in every chunk of the feed, an object comes from the
alternatives with probability s, whatever the groups' sizes: thousands of
main-query objects do not drown a few hundred alternative ones, and a third
alternative query does not raise the alternatives' total share. (A single
Gumbel-top-k over p_i = π_g · softmax_g(z/τ) would keep the share s only for
the first draw: each group's mass sits on its few most relevant objects, so
once those are drawn the mix drifts toward whichever group has more left.)

The order is the order objects are shown in, so alternatives are spread
through the feed instead of collecting at the bottom.

A group with weight 0 is not left out completely: it gets a tiny weight
(_FLOOR), so its objects come only after every other group is exhausted.
"""
import numpy as np

from modules.alternative_queries.base import MAIN

_FLOOR = 1e-12


def group_weights(groups: list, s: float, main: str = MAIN) -> dict:
    """π per group present in `groups` (see module docstring). Without
    alternatives the main query gets everything, whatever s is."""
    present = list(dict.fromkeys(groups))
    alternatives = [g for g in present if g != main]
    if not alternatives:
        return {g: 1.0 for g in present}
    s = min(max(s, 0.0), 1.0)
    weights = {g: s / len(alternatives) for g in alternatives}
    if main in present:
        weights[main] = 1.0 - s
    return weights


def temperature(s: float, tau_min: float, tau_max: float) -> float:
    s = min(max(s, 0.0), 1.0)
    return tau_min + s * (tau_max - tau_min)


def within_group_orders(scores: np.ndarray, groups: list, tau: float,
                        rng: np.random.Generator) -> dict:
    """{group: object indices}, each group a Gumbel-top-k sample without
    replacement from softmax(score / τ) over its objects (most likely first)."""
    scores = np.asarray(scores, dtype=np.float64)
    groups_arr = np.asarray(groups, dtype=object)
    tau = max(tau, 1e-6)
    orders = {}
    for g in dict.fromkeys(groups):
        idx = np.flatnonzero(groups_arr == g)
        keys = scores[idx] / tau + rng.gumbel(size=len(idx))
        orders[g] = [int(i) for i in idx[np.argsort(-keys, kind="stable")]]
    return orders


def surprise_order(scores: np.ndarray, groups: list, weights: dict, tau: float,
                   rng: np.random.Generator, n: int | None = None, accept=None) -> list:
    """
    Indices of the objects in sampled order (all of them, or the first n):
    each position draws a group with probability π among the groups that
    still have objects, then takes that group's next object.

    accept(index) -> bool, optional: when it refuses a group's next object
    (e.g. a near-duplicate of one already picked), the same group's following
    object is tried, so every position still comes from the group drawn and
    the shares hold. Refused objects are appended last, only to fill up to n.
    """
    if not len(scores):
        return []
    orders = within_group_orders(scores, groups, tau, rng)
    names = list(orders)
    w = np.array([max(weights.get(g, 0.0), _FLOOR) for g in names], dtype=np.float64)
    left = np.array([len(orders[g]) for g in names])
    pos = np.zeros(len(names), dtype=int)
    total = len(scores) if n is None else min(n, len(scores))
    out, refused = [], []
    while len(out) < total:
        active = left > pos
        if not active.any():
            break
        p = np.where(active, w, 0.0)
        k = int(rng.choice(len(names), p=p / p.sum()))
        while pos[k] < left[k]:
            index = orders[names[k]][pos[k]]
            pos[k] += 1
            if accept is None or accept(index):
                out.append(index)
                break
            refused.append(index)
    return out + refused[: total - len(out)]
