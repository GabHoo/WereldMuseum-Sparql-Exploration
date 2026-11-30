"""
RerankStrategy — decides which of the working pool's unseen objects the feed
shows next (documentation/README.md §7.1). In the feed it runs inside
SurpriseMix, which first gives each slot of a chunk to a query group (share s
to the alternative queries), then asks this strategy to fill each group's
slots (select(..., among=<the group's ids>)).

Without feedback it follows the sampled order: the pool comes from /search in
the order the surprise sampling drew (by text score at temperature τ), so the
first unseen objects are the ones the sampling put first.

With feedback the order shifts toward what the curator kept, using the
Embedding module's object vectors (EMBEDDING=metadata_text | multimodal, in
the EMBEDDING_VIEW space; with multimodal the fused image + text vectors):

    score_c = (1 − α) · prior_c + α · zf_c,      α = |F| / (|F| + prior_weight)

    prior_c  the candidate's place in the sampled order, standardised (earlier
             is higher), so without feedback the score keeps that order
    zf_c     the feedback score, standardised over the candidates that have a
             vector (0 for the ones still being encoded):
               rocchio  c · (beta·centroid(P) − gamma·centroid(N))
               knn      mean top-k sim(c, P) − gamma · mean top-k sim(c, N)
                        (better when the curator collects several themes)
    F        the encoded feedback objects: P = history.accepted, every kept
             object (also from earlier queries); N = history.rejected − P,
             the objects explicitly marked not relevant (gamma < beta).
             cross_query=False keeps only the P and N objects in the pool.

So one keep moves the order a quarter of the way (prior_weight 3), three
keeps half way, nine keeps three quarters.

A chunk of n with feedback: a share `explore` of it (rounded at random, so
0.1 gives one card in ten on average) is drawn at random from the
candidates, so feedback keeps coming from the whole pool; the rest are the
highest scores. The chunk is shuffled, so ranked and explored objects cannot
be told apart by position. Scores are written to item["score"].

Near-duplicates are never shown in the same chunk: a candidate whose vector
has cosine above duplicate_threshold with one already picked, or with the
same title, type, material, place, date and maker, is skipped for the next
one (skipped objects only fill the chunk when nothing else is left).

Negatives are never shown again, also under a later query. The strategy
waits at most `wait` seconds for the feedback objects' own vectors (app.py
prioritises the chunk on screen, so they are usually ready).

Usage (CLI, offline simulation against the sampled order and random):
    python -m modules.selection.rerank_strategy <pool.json | export.json | runs.log> \\
        [--target <concept URI>] [--batches 8] [--n 10] [--runs 5] [--neg-rate 0.3]
"""
import logging
import random
import sys

import numpy as np

from modules.base import SelectionHistory, SelectionStrategy

log = logging.getLogger(__name__)

_DUPLICATE_FIELDS = ("title", "type", "material", "place", "date", "maker")


# ── Scoring (pure numpy) ──────────────────────────────────────────────────────

def _unit(vec: np.ndarray) -> np.ndarray:
    norm = np.linalg.norm(vec)
    return vec / norm if norm > 0 else vec


def _score_rocchio(cands: np.ndarray, pos: np.ndarray, neg: np.ndarray,
                   beta: float, gamma: float) -> np.ndarray:
    """cands m × d, pos p × d, neg q × d (p or q may be 0) → scores (m,)."""
    query = np.zeros(cands.shape[1], dtype=np.float32)
    if len(pos):
        query += beta * _unit(pos.mean(axis=0))
    if len(neg):
        query -= gamma * _unit(neg.mean(axis=0))
    return cands @ query


def _mean_top_k(sims: np.ndarray, k: int) -> np.ndarray:
    """Row-wise mean of the k largest values of sims (m × p)."""
    k = min(k, sims.shape[1])
    return np.sort(sims, axis=1)[:, -k:].mean(axis=1)


def _score_knn(cands: np.ndarray, pos: np.ndarray, neg: np.ndarray,
               beta: float, gamma: float, k: int) -> np.ndarray:
    """Like _score_rocchio, but against the k nearest P / N items instead of their centroids."""
    scores = np.zeros(len(cands), dtype=np.float32)
    if len(pos):
        scores += beta * _mean_top_k(cands @ pos.T, k)
    if len(neg):
        scores -= gamma * _mean_top_k(cands @ neg.T, k)
    return scores


def _standardise(x: np.ndarray) -> np.ndarray:
    std = float(x.std()) if len(x) else 0.0
    return (x - x.mean()) / std if std > 1e-9 else np.zeros_like(x)


# ── Strategy ──────────────────────────────────────────────────────────────────

class RerankStrategy(SelectionStrategy):
    def __init__(self, embedding=None, view: str = "fused", scoring: str = "rocchio",
                 beta: float = 1.0, gamma: float = 0.5, k: int = 3, prior_weight: float = 3.0,
                 explore: float = 0.1, duplicate_threshold: float = 0.97, wait: float = 1.0,
                 cross_query: bool = True, rng: random.Random | None = None):
        if scoring not in ("rocchio", "knn"):
            raise ValueError(f"Unknown RERANK_SCORING: {scoring!r} (rocchio | knn)")
        if embedding is None:
            log.warning("SELECTION=rerank without EMBEDDING: the feed keeps the sampled order")
        elif view not in embedding.encoder.views:
            raise ValueError(f"EMBEDDING_VIEW={view!r} is not computed by this embedding "
                             f"{list(embedding.encoder.views)}")
        self.emb = embedding
        self.view = view
        self.scoring = scoring
        self.beta, self.gamma, self.k = beta, gamma, k
        self.prior_weight = prior_weight
        self.explore = explore
        self.duplicate_threshold = duplicate_threshold
        self.wait = wait
        self.cross_query = cross_query
        self._rng = rng or random.Random()
        self.last_debug: dict = {}   # what the last select() did, for the run log

    def select(self, pool: list, n: int, history: SelectionHistory, among=None,
               seed: int | None = None) -> list:
        rng = random.Random(seed) if seed is not None else self._rng
        excluded = set(history.seen) | set(history.rejected)
        cands = [item for item in pool
                 if item["id"] not in excluded and (among is None or item["id"] in among)]
        n = min(n, len(cands))
        if n <= 0:
            self.last_debug = {"mode": "empty"}
            return []

        zf, alpha, info = self._feedback_scores(pool, cands, history)
        accept, refused = self._duplicate_filter(cands)
        if alpha == 0:
            picked = self._take(range(len(cands)), n, accept, refused)
            self.last_debug = {"mode": "order", **info, "skipped_duplicates": len(refused),
                               "ids": [cands[i]["id"] for i in picked]}
            return [cands[i] for i in picked]

        prior = _standardise(-np.arange(len(cands), dtype=np.float64))
        score = (1 - alpha) * prior + alpha * zf
        for item, value in zip(cands, score):
            item["score"] = round(float(value), 4)

        x = self.explore * n
        n_explore = min(n, int(x) + (rng.random() < x - int(x)))
        ranked = self._take(np.argsort(-score, kind="stable"), n - n_explore, accept, refused)
        taken = set(ranked)
        rest = [i for i in range(len(cands)) if i not in taken]
        rng.shuffle(rest)
        explored = self._take(rest, n_explore, accept, rest)   # random, also without duplicates

        self.last_debug = {
            "mode":         "feedback",
            "scoring":      self.scoring,
            "view":         self.view,
            "alpha":        round(alpha, 3),
            **info,
            "skipped_duplicates": len(refused),
            "ranked_ids":   [cands[i]["id"] for i in ranked],
            "explored_ids": [cands[i]["id"] for i in explored],
            "score_range":  [round(float(score.min()), 4), round(float(score.max()), 4)],
        }
        chunk = [cands[i] for i in ranked + explored]
        rng.shuffle(chunk)
        return chunk

    # ── Private ───────────────────────────────────────────────────────────────

    def _feedback_scores(self, pool: list, cands: list, history: SelectionHistory) -> tuple:
        """(zf per candidate, α, debug info). α = 0 when there is nothing to score on."""
        zf = np.zeros(len(cands), dtype=np.float64)
        if self.emb is None:
            return zf, 0.0, {"reason": "no embedding"}
        pos_ids, neg_ids = self._feedback(pool, history)
        if not pos_ids and not neg_ids:
            return zf, 0.0, {"reason": "no feedback"}
        self.emb.wait(pos_ids + neg_ids, self.wait)
        pos, neg = self._stack(pos_ids), self._stack(neg_ids)
        counts = {"n_pos": len(pos), "n_neg": len(neg)}
        if not len(pos) and not len(neg):
            return zf, 0.0, {"reason": "feedback not encoded yet",
                             "n_pos": len(pos_ids), "n_neg": len(neg_ids)}
        enc_ids, mat = self.emb.matrix([item["id"] for item in cands], self.view)
        if not enc_ids:
            return zf, 0.0, {"reason": "candidates not encoded yet", **counts, "coverage": 0.0}
        if self.scoring == "knn":
            raw = _score_knn(mat, pos, neg, self.beta, self.gamma, self.k)
        else:
            raw = _score_rocchio(mat, pos, neg, self.beta, self.gamma)
        index = {item["id"]: i for i, item in enumerate(cands)}
        for item_id, value in zip(enc_ids, _standardise(np.asarray(raw, dtype=np.float64))):
            zf[index[item_id]] = value
        n_feedback = len(pos) + len(neg)
        alpha = n_feedback / (n_feedback + self.prior_weight)
        return zf, alpha, {**counts, "coverage": round(len(enc_ids) / len(cands), 3)}

    def _feedback(self, pool: list, history: SelectionHistory) -> tuple:
        """(positive ids, negative ids), each without duplicates."""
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
        """The vectors of the ids that are encoded, as an array (0 rows if none)."""
        vecs = [v for v in (self.emb.vector(i, self.view) for i in ids) if v is not None]
        return np.stack(vecs) if vecs else np.zeros((0, 0), dtype=np.float32)

    @staticmethod
    def _take(order, n: int, accept, fallback: list) -> list:
        """The first n indices of `order` that accept() lets through; when
        `order` runs out, filled up from `fallback` (e.g. the refused
        near-duplicates)."""
        picked = []
        for i in order:
            if len(picked) >= n:
                break
            if accept(int(i)):
                picked.append(int(i))
        if len(picked) < n:
            picked += [i for i in fallback if i not in picked][: n - len(picked)]
        return picked

    def _duplicate_filter(self, cands: list) -> tuple:
        """
        (accept, refused): accept(i) is False when cands[i] is a near-duplicate
        of a candidate accepted before in this chunk (cosine above
        duplicate_threshold, or the same title, type, material, place, date and
        maker); refused collects those indices.
        """
        picked_vecs, picked_keys, refused = [], set(), []

        def accept(i: int) -> bool:
            item = cands[i]
            key = self._duplicate_key(item)
            vec = self.emb.vector(item["id"], self.view) if self.emb is not None else None
            near = bool(vec is not None and picked_vecs
                        and max(float(v @ vec) for v in picked_vecs) > self.duplicate_threshold)
            if (any(key) and key in picked_keys) or near:   # objects without metadata never match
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


# ── CLI: offline simulation ───────────────────────────────────────────────────

_CONCEPT_FIELDS = ("type_uris", "material_uris", "place_uris")


def _load_pool(path: str) -> list:
    """A pool list, an export {meta, items}, or a run log (last search event's pool)."""
    import json
    with open(path, encoding="utf-8") as f:
        if path.endswith((".log", ".jsonl")):
            pools = [r["pool"] for r in map(json.loads, filter(str.strip, f)) if r.get("event") == "search"]
            if not pools:
                raise SystemExit(f"No search event in {path}")
            return pools[-1]
        data = json.load(f)
    return data if isinstance(data, list) else data.get("items", [])


def _concepts(item: dict) -> set:
    props = item.get("properties", {})
    return {uri for field in _CONCEPT_FIELDS for uri in props.get(field) or []}


def _simulate(strategy, embedding, view: str, pool: list, relevant: set, batches: int, n: int,
              neg_rate: float, rng: random.Random) -> list:
    """Per batch: (acceptance rate, cumulative recall, diversity of the batch).

    The simulated curator keeps every relevant item shown and marks a share
    neg_rate of the other items shown as negatives (only the clear misses).
    """
    history, kept, rows = SelectionHistory(), [], []
    for _ in range(batches):
        shown = strategy.select(pool, n, history)
        if not shown:
            break
        hits = [item for item in shown if item["id"] in relevant]
        kept += hits
        history.seen += [item["id"] for item in shown]
        history.accepted += [item["id"] for item in hits]
        misses = [item["id"] for item in shown if item["id"] not in relevant]
        history.rejected += rng.sample(misses, round(neg_rate * len(misses)))
        vecs = [v for v in (embedding.vector(item["id"], view) for item in shown) if v is not None]
        if len(vecs) >= 2:
            mat = np.stack(vecs)
            sims = mat @ mat.T
            diversity = float(1 - sims[np.triu_indices(len(vecs), 1)].mean())
        else:
            diversity = float("nan")
        rows.append((len(hits) / len(shown), len(kept) / max(len(relevant), 1), diversity))
    # Pool exhausted early: pad, so runs line up per batch.
    return rows + [(float("nan"),) * 3] * (batches - len(rows))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m modules.selection.rerank_strategy <pool.json | export.json | runs.log>"
              " [--target <concept URI>] [--batches 8] [--n 10] [--runs 5] [--neg-rate 0.3]")
        sys.exit(1)

    from collections import Counter

    from dotenv import load_dotenv
    load_dotenv()
    import os

    import config

    def _arg(name, default):
        return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default

    pool = _load_pool(sys.argv[1])
    batches, n, runs = int(_arg("--batches", 8)), int(_arg("--n", 10)), int(_arg("--runs", 5))
    neg_rate = float(_arg("--neg-rate", 0.3))
    counts = Counter(uri for item in pool for uri in _concepts(item))
    target = _arg("--target", None)
    if target is None:
        print(f"Pool: {len(pool)} items. Pick a --target concept; most common in this pool:")
        for uri, count in counts.most_common(15):
            print(f"  {count:4d}  {uri}")
        sys.exit(0)
    relevant = {item["id"] for item in pool if target in _concepts(item)}
    print(f"Pool: {len(pool)} items, {len(relevant)} relevant to {target}")
    if not relevant:
        sys.exit(1)

    key = os.getenv("EMBEDDING", "").strip() or "metadata_text"
    print(f"Loading model ({key}) …")
    embedding = config.build_embedding(key)
    print("Encoding the pool …")
    embedding.ensure(pool)
    embedding.wait([item["id"] for item in pool], timeout=None)

    from modules.selection.random_strategy import RandomStrategy
    view = config.embedding_view(key)
    kwargs = {"view": view, **config.rerank_kwargs()}
    strategies = {
        "random": lambda seed: RandomStrategy(rng=random.Random(seed)),
        "order":  lambda seed: RerankStrategy(None, rng=random.Random(seed), **kwargs),  # no feedback
        "rerank": lambda seed: RerankStrategy(embedding, rng=random.Random(seed), **kwargs),
    }
    logging.getLogger(__name__).setLevel(logging.ERROR)   # the "order" baseline's warning
    for name, make in strategies.items():
        results = np.array([_simulate(make(seed), embedding, view, pool, relevant, batches, n,
                                      neg_rate, random.Random(seed)) for seed in range(runs)])
        mean = np.nanmean(results, axis=0)
        print(f"\n── {name} (mean of {runs} runs) ──")
        print("batch  accept  recall  diversity")
        for b, (acc, rec, div) in enumerate(mean, 1):
            print(f"{b:5d}  {acc:6.2f}  {rec:6.2f}  {div:9.3f}")
