"""
TextRelevance — how well each candidate's metadata matches the curator's
description (stage 2, documentation/README.md §5.1).

Each candidate becomes one line of text (the Artifact fields in `fields`,
joined as by metadata_linearization), embedded once with a multilingual
sentence-transformer and cached per object id; the description is embedded
per search. Relevance is the cosine similarity, standardised over the
candidates (z-scores) so the sampling temperature works on a fixed scale.

Thinly documented objects get less reliable scores; sampling by the raw
score would bury them, which repeats the documentation gap. So each z-score is shrunk
toward 0 (the pool mean) in proportion to how short its text is:
    z ← λ · z,   λ = words / (words + length_prior)
With length_prior = 25 a 5-word record keeps 17 % of its score, a 75-word
record 75 %.

Cost (mpnet, Apple MPS): ~3 s per 1,000 new objects; cached ones are free.
Changing the description only embeds that one sentence again.
"""
import threading
from collections import OrderedDict

import numpy as np

from modules.selection.utils import metadata_linearization

DEFAULT_FIELDS = "title,type,material,place,intended_use,description"


class TextRelevance:
    def __init__(self, model_name: str, fields: str = DEFAULT_FIELDS, length_prior: float = 25.0,
                 cache_size: int = 50_000, batch_size: int = 64):
        self._model_name = model_name
        self._text = metadata_linearization(fields)
        self.length_prior = length_prior
        self._cache: OrderedDict[str, np.ndarray] = OrderedDict()
        self._cache_size = cache_size
        self._batch_size = batch_size
        self._lock = threading.Lock()          # the cache
        self._encode_lock = threading.Lock()   # one encode at a time on the device

    @property
    def model(self):
        from modules.embedding.sentence_model import load_sentence_model
        return load_sentence_model(self._model_name)   # loaded once, shared with other modules

    def text(self, item: dict) -> str:
        return self._text(item)

    def scores(self, description: str, items: list) -> tuple[np.ndarray, np.ndarray]:
        """
        (r, z) for items, in order: r the cosine similarity to the
        description, z the standardised and length-shrunk score used for
        sampling. Without a description both are zeros (uniform).
        """
        n = len(items)
        if not n or not description.strip():
            return np.zeros(n, dtype=np.float32), np.zeros(n, dtype=np.float32)
        mat = self.vectors(items)
        with self._encode_lock:
            query = self.model.encode([description], normalize_embeddings=True,
                                      show_progress_bar=False)[0].astype(np.float32)
        r = mat @ query
        std = float(r.std())
        z = (r - r.mean()) / std if std > 1e-9 else np.zeros(n, dtype=np.float32)
        words = np.array([len(self.text(item).split()) for item in items], dtype=np.float32)
        z = z * (words / (words + self.length_prior))
        return r.astype(np.float32), z.astype(np.float32)

    def vectors(self, items: list) -> np.ndarray:
        """n × d matrix of the items' text vectors; encodes the ones not cached yet."""
        with self._lock:
            found = {item["id"]: self._cache[item["id"]] for item in items if item["id"] in self._cache}
            for item_id in found:
                self._cache.move_to_end(item_id)
        missing = list({item["id"]: item for item in items if item["id"] not in found}.values())
        if missing:
            texts = [self.text(item) or "(untitled)" for item in missing]
            with self._encode_lock:
                vecs = self.model.encode(texts, batch_size=self._batch_size,
                                         normalize_embeddings=True, show_progress_bar=False)
            new = {item["id"]: np.asarray(vec, dtype=np.float32) for item, vec in zip(missing, vecs)}
            found.update(new)
            with self._lock:
                self._cache.update(new)
                while len(self._cache) > self._cache_size:
                    self._cache.popitem(last=False)
        return np.stack([found[item["id"]] for item in items]).astype(np.float32)
