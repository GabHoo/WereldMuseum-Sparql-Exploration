"""
SurpriseStrategy — picks the feed's next chunk (SELECTION=surprise;
documentation/README.md §7.1).

The same rule as the search's sampling (modules/sampling.py), applied to the
unseen part of the working pool with a score that shifts from the text
relevance to the curator's feedback as feedback accumulates:

    score_i = (1 − α) · z_i + α · zf_i,     α = |F| / (|F| + feedback_weight)

    z_i   text relevance (item["sampling"]["z"], written by /search)
    zf_i  feedback score, standardised over the candidates that have a
          vector: Rocchio or kNN on the Embedding module's vectors, kept
          objects pull, objects marked not relevant push (as RerankStrategy)
    F     the encoded feedback objects (kept + not relevant)

The group weights π and the temperature τ stay as the search set them, so
feedback never erases the surprise: objects from the alternative queries keep
appearing at rate s, ranked by what the curator kept.

Only the future changes: cards already shown stay; each chunk is drawn from
the unseen objects with the scores at that moment.

Within a chunk, near-duplicates are skipped (cosine above
duplicate_threshold, or identical title/type/material/place/date/maker);
skipped objects only fill the chunk when nothing else is left.

Reads item["sampling"] = {"group", "pi", "tau", "z"}; without it (e.g. a pool
from elsewhere) every object is in one group with z = 0, so selection is
random until there is feedback.
"""
import logging
from collections import Counter

import numpy as np

from modules.alternative_queries.base import MAIN
from modules.base import SelectionHistory, SelectionStrategy
from modules.sampling import surprise_order
from modules.selection.rerank_strategy import _score_knn, _score_rocchio

log = logging.getLogger(__name__)

_DUPLICATE_FIELDS = ("title", "type", "material", "place", "date", "maker")


def _standardise(x: np.ndarray) -> np.ndarray:
    std = float(x.std()) if len(x) else 0.0
    return (x - x.mean()) / std if std > 1e-9 else np.zeros_like(x)


class SurpriseStrategy(SelectionStrategy):
    def __init__(self, embedding=None, view: str = "fused", scoring: str = "rocchio",
                 beta: float = 1.0, gamma: float = 0.5, k: int = 3, feedback_weight: float = 3.0,
                 duplicate_threshold: float = 0.97, wait: float = 1.0, cross_query: bool = True,
                 rng: np.random.Generator | None = None):
        if scoring not in ("rocchio", "knn"):
            raise ValueError(f"Unknown RERANK_SCORING: {scoring!r} (rocchio | knn)")
        if embedding is not None and view not in embedding.encoder.views:
            raise ValueError(f"EMBEDDING_VIEW={view!r} is not computed by this embedding "
                             f"{list(embedding.encoder.views)}")
        if embedding is None:
            log.info("SELECTION=surprise without EMBEDDING: feedback does not re-rank the feed")
        self.emb = embedding
        self.view = view
        self.scoring = scoring
        self.beta, self.gamma, self.k = beta, gamma, k
        self.feedback_weight = feedback_weight
        self.duplicate_threshold = duplicate_threshold
        self.wait = wait
        self.cross_query = cross_query
        self._rng = rng or np.random.default_rng()
        self.last_debug: dict = {}

    def select(self, pool: list, n: int, history: SelectionHistory) -> list:
        excluded = set(history.seen) | set(history.rejected)
        cands = [item for item in pool if item["id"] not in excluded]
        if not cands or n <= 0:
            self.last_debug = {"mode": "empty"}
            return []

        sampling = [item.get("sampling") or {} for item in cands]
        z = np.array([s.get("z", 0.0) for s in sampling], dtype=np.float64)
        groups = [s.get("group", MAIN) for s in sampling]
        weights: dict = {}
        for g, s in zip(groups, sampling):
            weights.setdefault(g, s.get("pi", 1.0))
        tau = sampling[0].get("tau", 1.0)

        zf, alpha, n_pos, n_neg, coverage = self._feedback_scores(pool, cands, history)
        score = (1 - alpha) * z + alpha * zf
        for item, value in zip(cands, score):
            item["score"] = round(float(value), 4)

        accept, refused = self._duplicate_filter(cands)
        picked = [cands[i] for i in surprise_order(score, groups, weights, tau, self._rng, n=n, accept=accept)]
        n_skipped = len(refused)
        self.last_debug = {
            "mode":     "feedback" if alpha > 0 else "relevance",
            "alpha":    round(alpha, 3),
            "n_pos":    n_pos, "n_neg": n_neg,
            "coverage": coverage,
            "groups":   dict(Counter((item.get("sampling") or {}).get("group", MAIN) for item in picked)),
            "skipped_duplicates": n_skipped,
            "ids":      [item["id"] for item in picked],
        }
        return picked

    # ── Private ───────────────────────────────────────────────────────────────

    def _feedback_scores(self, pool: list, cands: list, history: SelectionHistory) -> tuple:
        """(zf per candidate, α, #positives, #negatives, share of candidates encoded)."""
        zf = np.zeros(len(cands), dtype=np.float64)
        if self.emb is None:
            return zf, 0.0, 0, 0, 0.0
        pos_ids, neg_ids = self._feedback_ids(pool, history)
        if not pos_ids and not neg_ids:
            return zf, 0.0, 0, 0, 0.0
        self.emb.wait(pos_ids + neg_ids, self.wait)
        pos, neg = self._stack(pos_ids), self._stack(neg_ids)
        if not len(pos) and not len(neg):
            return zf, 0.0, 0, 0, 0.0
        enc_ids, mat = self.emb.matrix([item["id"] for item in cands], self.view)
        if not enc_ids:
            return zf, 0.0, len(pos), len(neg), 0.0
        if self.scoring == "knn":
            raw = _score_knn(mat, pos, neg, self.beta, self.gamma, self.k)
        else:
            raw = _score_rocchio(mat, pos, neg, self.beta, self.gamma)
        index = {item["id"]: i for i, item in enumerate(cands)}
        for item_id, value in zip(enc_ids, _standardise(np.asarray(raw, dtype=np.float64))):
            zf[index[item_id]] = value
        n_feedback = len(pos) + len(neg)
        alpha = n_feedback / (n_feedback + self.feedback_weight)
        return zf, alpha, len(pos), len(neg), round(len(enc_ids) / len(cands), 3)

    def _feedback_ids(self, pool: list, history: SelectionHistory) -> tuple:
        kept, rejected = history.accepted, history.rejected
        if not self.cross_query:
            in_pool = {item["id"] for item in pool}
            kept = [i for i in kept if i in in_pool]
            rejected = [i for i in rejected if i in in_pool]
        pos = list(dict.fromkeys(kept))
        pos_set = set(pos)
        neg = [i for i in dict.fromkeys(rejected) if i not in pos_set]
        return pos, neg

    def _stack(self, ids: list) -> np.ndarray:
        vecs = [v for v in (self.emb.vector(i, self.view) for i in ids) if v is not None]
        return np.stack(vecs) if vecs else np.zeros((0, 0), dtype=np.float32)

    def _duplicate_filter(self, cands: list) -> tuple:
        """
        (accept, refused) for surprise_order: accept(i) is False when cands[i]
        is a near-duplicate of a candidate accepted before in this chunk
        (cosine above duplicate_threshold, or the same title, type, material,
        place, date and maker); refused collects those indices.
        """
        picked_vecs, picked_keys, refused = [], set(), []

        def accept(i: int) -> bool:
            item = cands[i]
            key = self._duplicate_key(item)
            vec = self.emb.vector(item["id"], self.view) if self.emb is not None else None
            near = bool(vec is not None and picked_vecs
                        and max(float(v @ vec) for v in picked_vecs) > self.duplicate_threshold)
            if key in picked_keys or near:
                refused.append(i)
                return False
            picked_keys.add(key)
            if vec is not None:
                picked_vecs.append(vec)
            return True

        return accept, refused

    @staticmethod
    def _duplicate_key(item: dict) -> tuple:
        props = item.get("properties", {})
        out = []
        for name in _DUPLICATE_FIELDS:
            v = props.get(name)
            vals = v if isinstance(v, list) else [v]
            out.append(tuple(sorted(str(x).strip().lower() for x in vals if x)))
        return tuple(out)
