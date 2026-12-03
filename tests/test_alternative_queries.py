"""
Tests for ConceptQuery's expanded find queries and BroaderAlternatives, on a
small fake thesaurus and collection (no endpoint needed).

Run: python -m pytest tests/
"""
import re

from modules.alternative_queries.broader import BroaderAlternatives
from modules.query_generation.concept_query import ConceptQuery

# A small hierarchy:  root ─ clothing ─┬─ by_function ─┬─ masks ── dance_masks
#                                      │               └─ headdress
#                                      └─ jewellery
#                     places ─ westafrica ─┬─ guinea_coast ─┬─ ivory_coast
#                                          │                └─ liberia
#                                          └─ sahel
TREE = {
    "root": ["clothing"], "clothing": ["by_function", "jewellery"],
    "by_function": ["masks", "headdress"], "masks": ["dance_masks"],
    "places": ["westafrica"], "westafrica": ["guinea_coast", "sahel"],
    "guinea_coast": ["ivory_coast", "liberia"],
}
PARENT = {child: parent for parent, kids in TREE.items() for child in kids}

# object id → (type, place)
OBJECTS = {
    "m1": ("masks", "ivory_coast"), "m2": ("dance_masks", "ivory_coast"),
    "h1": ("headdress", "ivory_coast"),                        # sibling type, same place
    "j1": ("jewellery", "ivory_coast"), "j2": ("jewellery", "ivory_coast"),
    "l1": ("masks", "liberia"), "l2": ("dance_masks", "liberia"),   # same type, sibling place
    "s1": ("masks", "sahel"),
}


class FakeHierarchy:
    def narrower_closure(self, uri):
        out = [uri]
        for kid in TREE.get(uri, []):
            out += self.narrower_closure(kid)
        return out

    def expand(self, uris):
        return list(dict.fromkeys(x for u in uris for x in self.narrower_closure(u)))

    def parents(self, uri):
        p = PARENT.get(uri)
        return [{"uri": p, "label": p.upper(), "top": p not in PARENT}] if p else []


class FakeKB:
    """Answers find queries in the expanded VALUES form over OBJECTS."""

    def __init__(self):
        self.queries = []

    def execute(self, sparql):
        self.queries.append(sparql)
        assert "narrower*" not in sparql
        wanted = {var: set(re.findall(r"<([^>]+)>", body))
                  for var, body in re.findall(r"VALUES \?(\w+) \{([^}]*)\}", sparql)}
        limit = int(re.search(r"LIMIT (\d+)", sparql).group(1))
        hits = [oid for oid, (t, p) in OBJECTS.items()
                if t in wanted.get("type", {t}) and p in wanted.get("place", {p})]
        return [{"artifact": oid} for oid in hits[:limit]]


def _qg():
    return ConceptQuery(matcher=None, hierarchy=FakeHierarchy(), limit=50)


def test_expanded_query_lists_concepts_and_limit():
    q = _qg().query_for({"type": ["masks"], "place": ["ivory_coast"]})
    assert "narrower*" not in q
    assert "<masks>" in q and "<dance_masks>" in q and "<headdress>" not in q
    assert "LIMIT 50" in q
    ids = [r["artifact"] for r in FakeKB().execute(q)]
    assert ids == ["m1", "m2"]


def test_without_hierarchy_the_endpoint_walks_the_tree():
    q = ConceptQuery(matcher=None, limit=10).query_for({"type": ["masks"]})
    assert "skos:narrower*" in q and "LIMIT 10" in q


def _alternatives(min_new=1, max_levels=3):
    kb = FakeKB()
    return BroaderAlternatives(_qg(), FakeHierarchy(), kb, limit=50, min_new=min_new,
                               max_levels=max_levels), kb


CONCEPTS = [{"uri": "masks", "label": "masks", "feature": "type"},
            {"uri": "ivory_coast", "label": "ivory coast", "feature": "place"}]


def test_one_alternative_per_feature_with_siblings_only():
    alt, _ = _alternatives()
    sources = {s.id: s for s in alt.generate(CONCEPTS, main_ids={"m1", "m2"})}
    assert set(sources) == {"broader:type", "broader:place"}
    # Sibling types of masks (headdress) at the same place; never masks themselves.
    assert sources["broader:type"].ids == ["h1"]
    assert sources["broader:type"].concepts == [{"uri": "by_function", "label": "BY_FUNCTION"}]
    # Masks from a sibling place (liberia), not from ivory_coast.
    assert sources["broader:place"].ids == ["l1", "l2"]
    assert sources["broader:place"].label.startswith("broader place: GUINEA_COAST")


def test_climbs_until_enough_new_objects():
    alt, _ = _alternatives(min_new=2)
    sources = {s.id: s for s in alt.generate(CONCEPTS, main_ids={"m1", "m2"})}
    # One level up gives 1 new object (h1) < 2: climb to clothing, which adds the jewellery.
    t = sources["broader:type"]
    assert t.detail["levels_up"] == 2
    assert set(t.ids) == {"h1", "j1", "j2"}


def test_never_climbs_to_a_top_concept():
    alt, kb = _alternatives(min_new=100)
    sources = {s.id: s for s in alt.generate(CONCEPTS, main_ids={"m1", "m2"})}
    # type: by_function, then clothing; "root" is a top concept and is never queried.
    assert sources["broader:type"].detail["levels_up"] == 2
    assert not any("<root>" in q or "<places>" in q for q in kb.queries)


def test_single_feature_query_still_gets_an_alternative():
    alt, _ = _alternatives()
    sources = alt.generate([{"uri": "masks", "label": "masks", "feature": "type"}],
                           main_ids={"m1", "m2", "l1", "l2", "s1"})
    assert [s.id for s in sources] == ["broader:type"]
    assert sources[0].ids == ["h1"]


def test_parent_inside_the_original_is_skipped():
    # Both masks and dance_masks matched: dance_masks' parent (masks) broadens nothing.
    concepts = [{"uri": "masks", "label": "m", "feature": "type"},
                {"uri": "dance_masks", "label": "d", "feature": "type"}]
    alt, _ = _alternatives()
    (source,) = alt.generate(concepts, main_ids={"m1", "m2", "l1", "l2", "s1"})
    assert [c["uri"] for c in source.concepts] == ["by_function"]
