"""
BroaderAlternatives — one alternative query per requirement of the search
(a keyword word, or several words of the same kind: concept_query.requirements):
its concepts replaced by their broader concepts, the other requirements kept.

"masker, Ivoorkust" (masker → maskers, Ivoorkust → Ivoorkust) gives
    broader masker   : objects from Ivoorkust of a type next to maskers
                       (under the same parent, kleding naar functie)
    broader ivoorkust: masks from a place next to Ivoorkust (under Guinee-kust)

A requirement can have concepts of several features ("rivier": river places
and river views); each climbs within its own feature, and the alternative
asks for any of the broader ones, as q0 asks for any of its concepts
(modules/query_generation/concept_query.py).

Each alternative asks for the broader concepts *minus* the original ones
(the siblings and everything below them), so its LIMIT is spent on objects
the main query did not find. One step up can add almost nothing (kleding
naar functie ∧ Ivoorkust adds 1 object to the 63 masks), so the climb
continues one level at a time until the alternative adds at least `min_new`
objects, for at most `max_levels` levels, and never to a top concept (a
root of the hierarchy, which would mean "any type"). A query with a single
word ("masker") still gets an alternative, unlike dropping the constraint.

Configure via .env:
    ALTERNATIVE_QUERIES=broader
    ALTERNATIVE_LIMIT=500          # artifacts per alternative query
    ALTERNATIVE_MIN_NEW=50         # climb until an alternative adds this many
    ALTERNATIVE_MAX_LEVELS=3
"""
import logging
from concurrent.futures import ThreadPoolExecutor

from modules.alternative_queries.base import AlternativeQueries, Source
from modules.concept_removal import terms
from modules.query_generation.concept_query import requirements

log = logging.getLogger(__name__)

_LEVEL_WORDS = {1: "", 2: " (2 levels up)", 3: " (3 levels up)"}


class BroaderAlternatives(AlternativeQueries):
    def __init__(self, query_generation, hierarchy, knowledge_base, limit: int = 500,
                 min_new: int = 50, max_levels: int = 3):
        self._qg = query_generation        # ConceptQuery: builds the find queries
        self._hierarchy = hierarchy        # ConceptHierarchy
        self._kb = knowledge_base
        self.limit = limit
        self.min_new = min_new
        self.max_levels = max_levels

    def generate(self, concepts: list, main_ids: set) -> list[Source]:
        reqs = requirements(concepts, self._hierarchy)
        if not reqs:
            return []
        with ThreadPoolExecutor(len(reqs), thread_name_prefix="broader") as pool:
            results = list(pool.map(lambda w: self._safe_climb(w, reqs, main_ids), reqs))
        return [s for s in results if s is not None]

    # ── Private ───────────────────────────────────────────────────────────────

    def _safe_climb(self, word: str, reqs: dict, main_ids: set) -> Source | None:
        # word: the requirement's key, its keyword word(s): "masker" or "masker, hoofdtooi"
        try:
            return self._climb(word, reqs, main_ids)
        except Exception:
            log.exception("Broader alternative for %r failed; skipped", word)
            return None

    def _climb(self, word: str, reqs: dict, main_ids: set) -> Source | None:
        """Climb `word`'s concepts one level at a time until the query adds min_new new objects."""
        h = self._hierarchy
        original = {x for uris in reqs[word].values() for x in h.expand(uris)}
        # The other words stay as searched, expanded once.
        others = [{f: h.expand(uris) for f, uris in req.items()} for w, req in reqs.items() if w != word]

        current, best = dict(reqs[word]), None
        # Which searched concepts each concept climbed from, so that removing
        # a concept chip can hide what it brought (modules/concept_removal.py).
        origins = {u: {u} for uris in current.values() for u in uris}
        for level in range(1, self.max_levels + 1):
            # Each feature climbs on its own. A parent inside the original
            # (e.g. "Ivoorkust" when both it and "Ivoorkust: regionaal" were
            # matched) broadens nothing.
            parents, climbed = {}, {}
            for feature, uris in current.items():
                above = {}
                for uri in uris:
                    for p in h.parents(uri):
                        if not p["top"] and p["uri"] not in original:
                            above[p["uri"]] = p
                            climbed.setdefault(p["uri"], set()).update(origins[uri])
                if above:
                    parents[feature] = above
            if not parents:
                break                      # every feature is at the top of the hierarchy
            current = {f: list(above) for f, above in parents.items()}
            origins = climbed
            siblings = {f: [x for x in h.expand(uris) if x not in original] for f, uris in current.items()}
            siblings = {f: xs for f, xs in siblings.items() if xs}
            if not siblings:
                continue                   # the parents only contain the original: climb on
            sparql = self._qg.query_for_expanded([siblings] + others, limit=self.limit)
            ids = [r["artifact"] for r in self._kb.execute(sparql) if r.get("artifact")]
            new = [i for i in ids if i not in main_ids]
            climbed_terms = [{"uri": u, "feature": f, "from": sorted(origins[u])}
                             for f, above in parents.items() for u in above]
            best = (level, [p for above in parents.values() for p in above.values()], sparql, ids, len(new),
                    climbed_terms)
            if len(new) >= self.min_new:
                break

        if best is None:
            return None
        level, parents, sparql, ids, n_new, climbed_terms = best
        if n_new == 0:
            return None
        labels = [p["label"] or p["uri"].rsplit("/", 1)[-1] for p in parents]
        shown = ", ".join(labels[:3]) + (f" +{len(labels) - 3}" if len(labels) > 3 else "")
        return Source(
            id=f"broader:{word}",
            label=f"broader {word}: {shown}{_LEVEL_WORDS.get(level, '')}",
            sparql=sparql,
            ids=ids,
            feature=", ".join(reqs[word]),
            concepts=[{"uri": p["uri"], "label": p["label"]} for p in parents],
            detail={"levels_up": level, "new": n_new},
            requirements=[climbed_terms] + terms({w: req for w, req in reqs.items() if w != word}),
        )
