"""
ConceptHierarchy — SKOS hierarchy lookups on the knowledge base, cached.

Used by ConceptQuery to expand a concept into itself and everything below it
before querying (much faster than writing `skos:narrower*` into the find
query: 0.2–1 s instead of 26 s or a timeout on the Wereld Museum endpoint),
and by the broader alternative queries to climb the hierarchy.

Only standard SKOS (skos:narrower, skos:broader, skos:prefLabel) is used, so
it works on any graph whose concepts are a SKOS hierarchy. Results are cached
for the server's lifetime: the vocabulary does not change while it runs.
"""
import threading
from concurrent.futures import ThreadPoolExecutor

from modules.base import KnowledgeBase

_PREFIX = "PREFIX skos: <http://www.w3.org/2004/02/skos/core#>\n"


class ConceptHierarchy:
    def __init__(self, knowledge_base: KnowledgeBase):
        self._kb = knowledge_base
        self._lock = threading.Lock()
        self._closure: dict[str, list[str]] = {}
        self._parents: dict[str, list[dict]] = {}

    def narrower_closure(self, uri: str) -> list[str]:
        """uri and every concept below it (skos:narrower*), uri first."""
        with self._lock:
            cached = self._closure.get(uri)
        if cached is not None:
            return cached
        rows = self._kb.execute(_PREFIX + f"SELECT DISTINCT ?x WHERE {{ <{uri}> skos:narrower* ?x }}")
        found = [r["x"] for r in rows if r.get("x")]
        closure = [uri] + [x for x in found if x != uri]
        with self._lock:
            self._closure[uri] = closure
        return closure

    def expand(self, uris: list[str]) -> list[str]:
        """The union of the closures of uris, without duplicates, in a stable order."""
        uris = list(dict.fromkeys(uris))
        if len(uris) == 1:
            return self.narrower_closure(uris[0])
        with ThreadPoolExecutor(min(8, len(uris) or 1)) as pool:
            closures = list(pool.map(self.narrower_closure, uris))
        return list(dict.fromkeys(x for closure in closures for x in closure))

    def parents(self, uri: str) -> list[dict]:
        """
        The concepts directly above uri: [{"uri", "label", "top"}], where
        label is the skos:prefLabel (or None) and top is True when the parent
        has no parent itself (a root of the hierarchy).
        """
        with self._lock:
            cached = self._parents.get(uri)
        if cached is not None:
            return cached
        rows = self._kb.execute(_PREFIX + f"""
            SELECT ?b (SAMPLE(?l) AS ?label) (COUNT(?bb) AS ?up) WHERE {{
              <{uri}> skos:broader ?b .
              OPTIONAL {{ ?b skos:prefLabel ?l }}
              OPTIONAL {{ ?b skos:broader ?bb }}
            }} GROUP BY ?b""")
        parents = [
            {"uri": r["b"], "label": r.get("label"), "top": int(r.get("up", "0") or 0) == 0}
            for r in rows if r.get("b")
        ]
        with self._lock:
            self._parents[uri] = parents
        return parents
