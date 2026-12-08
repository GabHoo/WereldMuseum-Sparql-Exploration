"""
Search sessions — the server's memory of one search (DESIGN.md §9).

A search builds a candidate pool of up to a few thousand objects, far too
many to send to the browser and back with every scroll. So /search keeps it
here under a random search_id and the browser only receives what it shows:

    server (SearchSession)                browser
    ──────────────────────                ───────
    inputs, seed, concepts, sources       search_id, inputs, seed
    every candidate item + its sources,   the cards shown so far
      group and relevance                 history: seen / kept / not relevant
    the sampled order of all candidates   the selection (full kept items)
    n_working: how many of them form
      the working pool
    layout: the map's positions
    searched, removed, hidden, excluded:
      what your search asked for, the
      concepts the curator removed, the
      objects that hides, the concepts
      the search left out
      (concept_removal.py)

What the curator decided never lives here: it comes with every request, as
before. The session is only read while scrolling (the strategy writes a score
on each item, under the session's lock); it changes when the working pool is
topped up from the candidates.

SessionStore keeps the most recent sessions in memory (LRU) and every session
on disk, so a server restart loses nothing: <dir>/<search_id>.json, written
atomically (temp file + rename), deleted after max_age_days. If a session is
gone anyway, /feed/next answers 410 and the page re-runs the search with the
same inputs and seed, which gives the same working pool.

Concurrency: Flask serves requests on threads. Different searches never share
a session. Within one, each request holds session.lock while it reads or
changes it (milliseconds); slow work (SPARQL, encoding) happens before
taking the lock. get() loads a session from disk under the store's lock, so
two requests always get the same object (and the same lock).
"""
import json
import logging
import pathlib
import re
import threading
import time
import uuid
from collections import OrderedDict

log = logging.getLogger(__name__)

_ID_RE = re.compile(r"^[0-9a-f]{32}$")
_FIELDS = ("id", "inputs", "seed", "concepts", "sources", "items", "order", "n_working",
           "sparql", "query_features", "created", "layout",
           "searched", "removed", "hidden", "excluded")   # what is saved to disk


class SearchSession:
    def __init__(self, id: str, inputs: dict, seed: int, concepts: list, sources: list,
                 items: dict, order: list, n_working: int, sparql: str = "",
                 query_features: dict | None = None, created: float | None = None,
                 layout: dict | None = None, searched: list | None = None,
                 removed: list | None = None, hidden=None, excluded: list | None = None):
        self.id = id
        self.inputs = inputs              # {keywords, description, surprise}
        self.seed = seed
        self.concepts = concepts          # matched concepts with labels
        self.sources = sources            # [Source.summary()], q0 first
        self.items = items                # {id: pool item} for every candidate
        self.order = order                # candidate ids in sampled order
        self.n_working = n_working        # the first n_working of order form the working pool
        self.sparql = sparql              # the main query q0
        self.query_features = query_features or {}
        self.created = created or time.time()
        self.layout = layout or {}        # the map: {id: [x, y]}, in the order placed (modules/map_layout.py)
        self.searched = searched or []    # your search's requirements [{feature: [concept URIs]}]
        self.removed = list(removed or [])   # concept URIs the curator removed, by hiding
        self.hidden = set(hidden or [])   # ids of the objects catalogued only under them
        self.excluded = list(excluded or [])   # concept URIs removed by searching again without them
        self.lock = threading.RLock()

    def working(self) -> list:
        """The working pool: the first n_working candidates, without the hidden ones."""
        return [self.items[i] for i in self.order[: self.n_working] if i not in self.hidden]

    @property
    def n_candidates(self) -> int:
        """Every candidate, hidden ones included (n_working counts positions in order)."""
        return len(self.order)

    @property
    def n_visible(self) -> int:
        """The candidates that are not hidden."""
        return len(self.order) - len(self.hidden)

    def grow(self, n: int) -> list:
        """Add the next n candidates (in sampled order) to the working pool; returns them."""
        new_ids = self.order[self.n_working: self.n_working + n]
        self.n_working += len(new_ids)
        return [self.items[i] for i in new_ids]

    def to_dict(self) -> dict:
        d = {k: getattr(self, k) for k in _FIELDS}
        d["hidden"] = sorted(self.hidden)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "SearchSession":
        return cls(**{k: d.get(k) for k in _FIELDS})


class SessionStore:
    def __init__(self, cache_dir: str | None = None, max_in_memory: int = 20, max_age_days: float = 7):
        self._dir = pathlib.Path(cache_dir) if cache_dir else None
        self._mem: OrderedDict[str, SearchSession] = OrderedDict()
        self._max = max(1, max_in_memory)
        self._max_age = max_age_days * 86400
        self._lock = threading.Lock()
        if self._dir:
            self._dir.mkdir(parents=True, exist_ok=True)
            self._delete_old()

    @staticmethod
    def new_id() -> str:
        return uuid.uuid4().hex

    @staticmethod
    def valid_id(search_id) -> bool:
        """Only ids this store could have made: never a path."""
        return isinstance(search_id, str) and bool(_ID_RE.match(search_id))

    def put(self, session: SearchSession) -> None:
        """Add a new session (memory and disk)."""
        self.save(session)
        with self._lock:
            self._remember(session)

    def get(self, search_id: str) -> SearchSession | None:
        if not self.valid_id(search_id):
            return None
        with self._lock:
            session = self._mem.get(search_id)
            if session is not None:
                self._mem.move_to_end(search_id)
                return session
            session = self._load(search_id)
            if session is not None:
                self._remember(session)
            return session

    def save(self, session: SearchSession) -> None:
        """Write the session to disk (no-op without a directory)."""
        if not self._dir:
            return
        with session.lock:
            text = json.dumps(session.to_dict(), ensure_ascii=False)
        path = self._dir / f"{session.id}.json"
        tmp = path.with_suffix(f".{threading.get_ident()}.tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)   # atomic: a reader never sees half a file

    # ── Private ───────────────────────────────────────────────────────────────

    def _remember(self, session: SearchSession) -> None:
        self._mem[session.id] = session
        self._mem.move_to_end(session.id)
        while len(self._mem) > self._max:
            self._mem.popitem(last=False)   # still on disk

    def _load(self, search_id: str) -> SearchSession | None:
        if not self._dir:
            return None
        path = self._dir / f"{search_id}.json"
        try:
            return SearchSession.from_dict(json.loads(path.read_text(encoding="utf-8")))
        except FileNotFoundError:
            return None
        except (OSError, ValueError, TypeError):
            log.warning("Unreadable search session %s; treated as expired", path)
            return None

    def _delete_old(self) -> None:
        cutoff = time.time() - self._max_age
        for path in self._dir.glob("*.json"):
            try:
                if path.stat().st_mtime < cutoff:
                    path.unlink()
            except OSError:
                pass
