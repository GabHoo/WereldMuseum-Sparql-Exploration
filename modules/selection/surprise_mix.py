"""
SurpriseMix — keeps the surprise share in every feed chunk, around any
SelectionStrategy (documentation/README.md §7.1). config.py wraps the
SELECTION strategy in it, so rerank, clustering and random all get it.

A chunk of n cards has n slots. Two steps per chunk:

    1. Slots → query groups. Each slot draws a group with the probability π
       the search set (item["sampling"]["pi"]: π(q0) = 1 − s, the
       alternative queries share s). A group with no unseen objects left
       drops out and the others are renormalised, as in modules/sampling.py.
    2. Groups → objects. The wrapped strategy fills each group's slots:
       select(pool, k, history, among=<the group's unseen ids>). It sees the
       whole pool and history, so a keep from any group steers every group.

The chunk is assembled in slot order, so the alternatives are spread through
it. Without step 1, feedback would eat the surprise: after a few keeps from
the main query, the most similar unseen objects are main-query objects, and
the alternatives would sink out of view.

With a single group (s = 0, no alternative found anything, or a pool without
item["sampling"]) the call goes straight to the strategy.

With a seed, the slot draw and the seeds of the strategy's calls all come
from it: the same search at the same place in the feed, with the same keeps
and rejections, gives the same chunk.

Note for strategies that count batches (clustering's empty streak): they see
group-sized calls, not whole chunks.
"""
from collections import Counter

import numpy as np

from modules.alternative_queries.base import MAIN
from modules.base import SelectionHistory, SelectionStrategy

_FLOOR = 1e-12   # a group with π = 0 only gets slots once every other group is empty


class SurpriseMix(SelectionStrategy):
    def __init__(self, strategy: SelectionStrategy, rng: np.random.Generator | None = None):
        self.strategy = strategy
        self._rng = rng or np.random.default_rng()
        self.last_debug: dict = {}

    def prepare(self, pool: list) -> None:
        self.strategy.prepare(pool)

    def select(self, pool: list, n: int, history: SelectionHistory, among=None,
               seed: int | None = None) -> list:
        excluded = set(history.seen) | set(history.rejected)
        groups: dict = {}    # group → unseen ids, in pool order
        weights: dict = {}
        for item in pool:
            if item["id"] in excluded or (among is not None and item["id"] not in among):
                continue
            sampling = item.get("sampling") or {}
            g = sampling.get("group", MAIN)
            groups.setdefault(g, []).append(item["id"])
            weights.setdefault(g, float(sampling.get("pi", 1.0)))
        total = min(n, sum(len(ids) for ids in groups.values()))
        if total <= 0:
            self.last_debug = {"mode": "empty"}
            return []

        if len(groups) == 1:
            chunk = self.strategy.select(pool, n, history, among=among, seed=seed)
            inner = dict(getattr(self.strategy, "last_debug", None) or {})
            self.last_debug = {**inner, "groups": {next(iter(groups)): len(chunk)}}
            return chunk

        rng = np.random.default_rng(seed) if seed is not None else self._rng
        sub_seed = (lambda: int(rng.integers(2 ** 32))) if seed is not None else (lambda: None)
        slots = self._slots(groups, weights, total, rng)
        picks, inner = {}, {}
        for g, k in Counter(slots).items():
            picks[g] = list(self.strategy.select(pool, k, history, among=set(groups[g]), seed=sub_seed()))
            inner[g] = dict(getattr(self.strategy, "last_debug", None) or {})
        chunk = [picks[g].pop(0) for g in slots if picks[g]]

        missing = total - len(chunk)
        if missing > 0:   # a strategy returned fewer than asked: top up from any group
            shown = {item["id"] for item in chunk}
            rest = {i for ids in groups.values() for i in ids if i not in shown}
            chunk += self.strategy.select(pool, missing, history, among=rest, seed=sub_seed())

        modes = [d.get("mode") for d in inner.values()]
        self.last_debug = {
            "mode":     "feedback" if "feedback" in modes else (modes[0] if modes else None),
            "n_pos":    max((d.get("n_pos", 0) for d in inner.values()), default=0),
            "n_neg":    max((d.get("n_neg", 0) for d in inner.values()), default=0),
            "groups":   dict(Counter((item.get("sampling") or {}).get("group", MAIN) for item in chunk)),
            "by_group": inner,
        }
        return chunk

    @staticmethod
    def _slots(groups: dict, weights: dict, total: int, rng: np.random.Generator) -> list:
        """The group of each slot, drawn by π among the groups with unseen objects left."""
        names = list(groups)
        w = np.array([max(weights.get(g, 0.0), _FLOOR) for g in names], dtype=np.float64)
        left = np.array([len(groups[g]) for g in names])
        slots = []
        for _ in range(total):
            p = np.where(left > 0, w, 0.0)
            k = int(rng.choice(len(names), p=p / p.sum()))
            slots.append(names[k])
            left[k] -= 1
        return slots
