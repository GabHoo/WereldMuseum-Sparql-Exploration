import random

from modules.base import SelectionHistory, SelectionStrategy
from modules.selection.utils import unseen


class RandomStrategy(SelectionStrategy):
    """
    Baseline selection: pick n unseen items at random.
    Ignores the curator's feedback and the sampled order; rerank and
    clustering are the strategies that use them. No embedding needed.
    """

    def __init__(self, rng: random.Random | None = None):
        self._rng = rng or random.Random()

    def select(self, pool: list, n: int, history: SelectionHistory, among=None,
               seed: int | None = None) -> list:
        rng = random.Random(seed) if seed is not None else self._rng
        rejected = set(history.rejected)
        cands = [item for item in unseen(pool, history, among) if item["id"] not in rejected]
        return rng.sample(cands, min(n, len(cands)))
