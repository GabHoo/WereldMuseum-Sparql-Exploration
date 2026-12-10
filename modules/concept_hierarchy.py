"""
ConceptHierarchy — SKOS hierarchy lookups, cached: from the thesaurus files
when the concept is in them, otherwise on the knowledge base.

Used by ConceptQuery to expand a concept into itself and everything below it
before querying (much faster than writing `skos:narrower*` into the find
query: 0.2–1 s instead of 26 s or a timeout on the Wereld Museum endpoint),
by the text and theme queries, and by the broader alternative queries to
climb the hierarchy.

The thesaurus files (the ThesaurusMatcher's, {uri: {parents, labels}}) hold
the same hierarchy as the endpoint, every parent included (a concept with
several parents has one row per parent). Looking it up there takes
milliseconds instead of one endpoint query per concept, and keeps a search
from sending the endpoint many queries at once, which it sometimes answers
with 503 (busy). A concept that is not in the files is looked up on the
endpoint with standard SKOS (skos:narrower, skos:broader, skos:prefLabel), so
it also works on any graph whose concepts are a SKOS hierarchy, with or
without files. Results are cached for the server's lifetime.
"""
import threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

from modules.base import KnowledgeBase

_PREFIX = "PREFIX skos: <http://www.w3.org/2004/02/skos/core#>\n"


class ConceptHierarchy:
    def __init__(self, knowledge_base: KnowledgeBase, thesaurus: dict | None = None):
        """thesaurus: {uri: {"parents": [uri, …], "labels": [preferred, …]}}
        (thesaurus_matcher._load_thesaurus), or None for the endpoint only."""
        self._kb = knowledge_base
        self._thesaurus = thesaurus or {}
        self._children: dict[str, list[str]] = defaultdict(list)
        for uri, entry in self._thesaurus.items():
            for parent in entry.get("parents") or ([entry["parent"]] if entry.get("parent") else []):
                self._children[parent].append(uri)
        self._lock = threading.Lock()
        self._closure: dict[str, list[str]] = {}
        self._parents: dict[str, list[dict]] = {}

    def narrower_closure(self, uri: str) -> list[str]:
        """uri and every concept below it (skos:narrower*), uri first."""
        with self._lock:
            cached = self._closure.get(uri)
        if cached is not None:
            return cached
        if uri in self._thesaurus:
            closure, todo = [uri], [uri]
            seen = {uri}
            while todo:
                for child in self._children.get(todo.pop(), []):
                    if child not in seen:
                        seen.add(child)
                        closure.append(child)
                        todo.append(child)
        else:
            rows = self._kb.execute(_PREFIX + f"SELECT DISTINCT ?x WHERE {{ <{uri}> skos:narrower* ?x }}")
            found = [r["x"] for r in rows if r.get("x")]
            closure = [uri] + [x for x in found if x != uri]
        with self._lock:
            self._closure[uri] = closure
        return closure

    def label(self, uri: str) -> str | None:
        """The concept's preferred label from the thesaurus files; None when
        it is not in them (no endpoint query: used for every card,
        modules/found_by.py)."""
        labels = self._thesaurus.get(uri, {}).get("labels")
        return labels[0] if labels else None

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
        is a root of the hierarchy. From the files, a root is a concept with
        no parent in the files: for the Wereld Museum, the five top
        categories (Objecttrefwoord, Geografische Herkomst, …), which sit
        under one root concept that is not in the files. Climbing to them
        would mean "any type" or "any place".
        """
        with self._lock:
            cached = self._parents.get(uri)
        if cached is not None:
            return cached
        if uri in self._thesaurus:
            parents = [{"uri": p,
                        "label": self._thesaurus[p]["labels"][0] if p in self._thesaurus else None,
                        "top": not any(pp in self._thesaurus for pp in self._thesaurus.get(p, {}).get("parents", []))}
                       for p in self._thesaurus[uri].get("parents", [])]
            with self._lock:
                self._parents[uri] = parents
            return parents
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
