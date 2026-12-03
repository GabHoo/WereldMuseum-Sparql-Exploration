"""
BroaderAlternatives — one alternative query per searched feature: that
feature's concept replaced by its broader concept, the other features kept.

"masker, Ivoorkust" (type = maskers, place = Ivoorkust) gives
    broader type : objects from Ivoorkust of a type next to maskers
                   (under the same parent, kleding naar functie)
    broader place: masks from a place next to Ivoorkust (under Guinee-kust)

Each alternative asks for the broader concept *minus* the original one (the
siblings and everything below them), so its LIMIT is spent on objects the
main query did not find. One step up can add almost nothing (kleding naar
functie ∧ Ivoorkust adds 1 object to the 63 masks), so the climb continues
one level at a time until the alternative adds at least `min_new` objects,
for at most `max_levels` levels, and never to a top concept (a root of the
hierarchy, which would mean "any type"). A query with a single feature
("masker") still gets an alternative, unlike dropping the constraint.

Configure via .env:
    ALTERNATIVE_QUERIES=broader
    ALTERNATIVE_LIMIT=500          # artifacts per alternative query
    ALTERNATIVE_MIN_NEW=50         # climb until an alternative adds this many
    ALTERNATIVE_MAX_LEVELS=3
"""
import logging
from concurrent.futures import ThreadPoolExecutor

from modules.alternative_queries.base import AlternativeQueries, Source
from modules.query_generation.concept_query import by_feature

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
        features = by_feature(concepts)
        if not features:
            return []
        with ThreadPoolExecutor(len(features), thread_name_prefix="broader") as pool:
            results = list(pool.map(lambda f: self._safe_climb(f, features, main_ids), features))
        return [s for s in results if s is not None]

    # ── Private ───────────────────────────────────────────────────────────────

    def _safe_climb(self, feature: str, features: dict, main_ids: set) -> Source | None:
        try:
            return self._climb(feature, features, main_ids)
        except Exception:
            log.exception("Broader alternative for %s failed; skipped", feature)
            return None

    def _climb(self, feature: str, features: dict, main_ids: set) -> Source | None:
        """Climb `feature` one level at a time until the query adds min_new new objects."""
        h = self._hierarchy
        original = set(h.expand(features[feature]))
        # The other features stay as searched, expanded once.
        others = {f: h.expand(uris) for f, uris in features.items() if f != feature}

        current, best = features[feature], None
        for level in range(1, self.max_levels + 1):
            # A parent inside the original (e.g. "Ivoorkust" when both it and
            # "Ivoorkust: regionaal" were matched) broadens nothing.
            parents = {p["uri"]: p for uri in current for p in h.parents(uri)
                       if not p["top"] and p["uri"] not in original}
            if not parents:
                break                      # at the top of the hierarchy
            current = list(parents)
            siblings = [x for x in h.expand(current) if x not in original]
            if not siblings:
                continue                   # the parent only contains the original: climb on
            query_features = {f: (siblings if f == feature else others[f]) for f in features}
            sparql = self._qg.query_for_expanded(query_features, limit=self.limit)
            ids = [r["artifact"] for r in self._kb.execute(sparql) if r.get("artifact")]
            new = [i for i in ids if i not in main_ids]
            best = (level, list(parents.values()), sparql, ids, len(new))
            if len(new) >= self.min_new:
                break

        if best is None:
            return None
        level, parents, sparql, ids, n_new = best
        if n_new == 0:
            return None
        labels = [p["label"] or p["uri"].rsplit("/", 1)[-1] for p in parents]
        shown = ", ".join(labels[:3]) + (f" +{len(labels) - 3}" if len(labels) > 3 else "")
        return Source(
            id=f"broader:{feature}",
            label=f"broader {feature}: {shown}{_LEVEL_WORDS.get(level, '')}",
            sparql=sparql,
            ids=ids,
            feature=feature,
            concepts=[{"uri": p["uri"], "label": p["label"]} for p in parents],
            detail={"levels_up": level, "new": n_new},
        )
