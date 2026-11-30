from modules.base import SelectionHistory, SelectionStrategy
from modules.selection.utils import unseen


class MySelectionStrategy(SelectionStrategy):
    """
    Stub — copy this file, rename the class, implement select(), then:
      1. Add an entry to REGISTRY["selection"] in config.py
      2. If it needs constructor args, add a branch in _build_selection()
      3. Set SELECTION=<your-key> in .env

    Reusable pieces:
      modules/selection/utils.py       unseen(), largest_remainder(), metadata_linearization()
      modules/selection/clustering.py  Clusterer / KMeansClusterer
      modules/embedding/service.py     EmbeddingService: object vectors (injected by
                                       config.py, as for clustering and rerank)
    See clustering_strategy.py or rerank_strategy.py for complete examples.
    """

    def prepare(self, pool: list) -> None:
        """
        Optional. Called once per /search on the working pool, before the
        first select(), and again when the pool grows. Do per-search work here
        (embedding, clustering, scoring) and store small JSON-serialisable
        results in item["selection"]; they are saved with the search session.
        Never store vectors.
        """

    def select(self, pool: list, n: int, history: SelectionHistory, among=None,
               seed: int | None = None) -> list:
        """
        pool    : the working pool, in sampled order: items {id, title, score,
                  properties, sampling, selection?}; properties is the
                  Artifact dict (modules/artifact.py)
        n       : number of items to return
        history : SelectionHistory with
                    accepted   ids the user kept so far
                    rejected   ids the user explicitly marked not relevant
                    seen       every id shown so far (never return these)
        among   : None, or a set of ids: pick only from these. SurpriseMix
                  passes one query group's ids at a time; the rest of the pool
                  is context (e.g. kept objects from other groups still count).
        seed    : None, or an int: take every random choice of this call from
                  random.Random(seed), so the same call draws the same.

        Return up to n items from unseen(pool, history, among).
        """
        candidates = unseen(pool, history, among)
        raise NotImplementedError
