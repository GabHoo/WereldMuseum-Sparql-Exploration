"""
Tests for ConceptQuery's expanded find queries and BroaderAlternatives, on a
small fake thesaurus and collection (no endpoint needed).

Run: python -m pytest tests/
"""
import re

from modules.alternative_queries.broader import BroaderAlternatives
from modules.query_generation.concept_query import ConceptQuery, requirements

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
    """Answers find queries in the expanded VALUES form over OBJECTS: every
    requirement (the number after the variable, ?type0, ?place1) must hold,
    each through any of its features (the UNION of a keyword's features)."""

    def __init__(self):
        self.queries = []

    def execute(self, sparql):
        self.queries.append(sparql)
        assert "narrower*" not in sparql
        reqs: dict[str, dict[str, set]] = {}
        for feature, n, body in re.findall(r"VALUES \?(type|place)(\d+) \{([^}]*)\}", sparql):
            reqs.setdefault(n, {})[feature] = set(re.findall(r"<([^>]+)>", body))
        limit = int(re.search(r"LIMIT (\d+)", sparql).group(1))
        hits = [oid for oid, (t, p) in OBJECTS.items()
                if all(t in req.get("type", ()) or p in req.get("place", ()) for req in reqs.values())]
        return [{"artifact": oid} for oid in hits[:limit]]


def _qg():
    return ConceptQuery(matcher=None, hierarchy=FakeHierarchy(), limit=50)


def test_expanded_query_lists_concepts_and_limit():
    q = _qg().query_for([{"type": ["masks"]}, {"place": ["ivory_coast"]}])
    assert "narrower*" not in q
    assert "<masks>" in q and "<dance_masks>" in q and "<headdress>" not in q
    assert "LIMIT 50" in q
    ids = [r["artifact"] for r in FakeKB().execute(q)]
    assert ids == ["m1", "m2"]


def test_without_hierarchy_the_endpoint_walks_the_tree():
    q = ConceptQuery(matcher=None, limit=10).query_for([{"type": ["masks"]}])
    assert "skos:narrower*" in q and "LIMIT 10" in q


def _alternatives(min_new=1, max_levels=3):
    kb = FakeKB()
    return BroaderAlternatives(_qg(), FakeHierarchy(), kb, limit=50, min_new=min_new,
                               max_levels=max_levels), kb


CONCEPTS = [{"uri": "masks", "label": "masks", "feature": "type", "words": ["masker"]},
            {"uri": "ivory_coast", "label": "ivory coast", "feature": "place", "words": ["ivoorkust"]}]


def test_one_alternative_per_word_with_siblings_only():
    alt, _ = _alternatives()
    sources = {s.id: s for s in alt.generate(CONCEPTS, main_ids={"m1", "m2"})}
    assert set(sources) == {"broader:masker", "broader:ivoorkust"}
    # Sibling types of masks (headdress) at the same place; never masks themselves.
    assert sources["broader:masker"].ids == ["h1"]
    assert sources["broader:masker"].concepts == [{"uri": "by_function", "label": "BY_FUNCTION"}]
    # Masks from a sibling place (liberia), not from ivory_coast.
    assert sources["broader:ivoorkust"].ids == ["l1", "l2"]
    assert sources["broader:ivoorkust"].label.startswith("broader ivoorkust: GUINEA_COAST")


def test_climbs_until_enough_new_objects():
    alt, _ = _alternatives(min_new=2)
    sources = {s.id: s for s in alt.generate(CONCEPTS, main_ids={"m1", "m2"})}
    # One level up gives 1 new object (h1) < 2: climb to clothing, which adds the jewellery.
    t = sources["broader:masker"]
    assert t.detail["levels_up"] == 2
    assert set(t.ids) == {"h1", "j1", "j2"}


def test_never_climbs_to_a_top_concept():
    alt, kb = _alternatives(min_new=100)
    sources = {s.id: s for s in alt.generate(CONCEPTS, main_ids={"m1", "m2"})}
    # type: by_function, then clothing; "root" is a top concept and is never queried.
    assert sources["broader:masker"].detail["levels_up"] == 2
    assert not any("<root>" in q or "<places>" in q for q in kb.queries)


def test_single_feature_query_still_gets_an_alternative():
    alt, _ = _alternatives()
    sources = alt.generate([{"uri": "masks", "label": "masks", "feature": "type", "words": ["masker"]}],
                           main_ids={"m1", "m2", "l1", "l2", "s1"})
    assert [s.id for s in sources] == ["broader:masker"]
    assert sources[0].ids == ["h1"]


def test_parent_inside_the_original_is_skipped():
    # Both masks and dance_masks matched: dance_masks' parent (masks) broadens nothing.
    concepts = [{"uri": "masks", "label": "m", "feature": "type"},
                {"uri": "dance_masks", "label": "d", "feature": "type"}]
    alt, _ = _alternatives()
    (source,) = alt.generate(concepts, main_ids={"m1", "m2", "l1", "l2", "s1"})
    assert [c["uri"] for c in source.concepts] == ["by_function"]


# ── One requirement per keyword word ──────────────────────────────────────────

def _c(uri, feature, *words):
    return {"uri": uri, "label": uri, "feature": feature, "words": list(words)}


def test_each_word_brings_its_type_place_and_material_concepts():
    concepts = [_c("masks", "type", "masker"), _c("headdress", "type", "masker"),
                _c("liberia", "place", "masker"),          # a stray place of the word
                _c("ivory_coast", "place", "ivoorkust"),
                _c("funeral", "context", "masker")]         # themes: no requirement
    assert requirements(concepts, FakeHierarchy()) == {
        "masker": {"type": ["masks", "headdress"], "place": ["liberia"]},
        "ivoorkust": {"place": ["ivory_coast"]},
    }


def test_words_of_the_same_kind_are_alternatives():
    # "masker, sieraad": two types, neither below the other: one requirement, either.
    concepts = [_c("masks", "type", "masker"), _c("jewellery", "type", "sieraad"),
                _c("ivory_coast", "place", "ivoorkust")]
    assert requirements(concepts, FakeHierarchy()) == {
        "masker, sieraad": {"type": ["masks", "jewellery"]},
        "ivoorkust": {"place": ["ivory_coast"]},
    }


def test_a_word_s_kind_is_the_feature_most_of_its_concepts_have():
    # "rivier": many places and one type is a place word, so it joins another place word.
    concepts = [_c("liberia", "place", "rivier"), _c("sahel", "place", "rivier"), _c("masks", "type", "rivier"),
                _c("ivory_coast", "place", "ivoorkust")]
    assert list(requirements(concepts, FakeHierarchy())) == ["rivier, ivoorkust"]


def test_types_within_each_other_stay_alternatives():
    # "gereedschap, werktuig": related type words overlap in the hierarchy, and mean either.
    concepts = [_c("masks", "type", "masker"), _c("clothing", "type", "kleding")]
    assert list(requirements(concepts, FakeHierarchy())) == ["masker, kleding"]


def test_places_within_each_other_narrow_instead():
    # "rivier, Suriname": a place of one word is below a place of the other: both must hold.
    concepts = [_c("liberia", "place", "rivier"), _c("sahel", "place", "rivier"),
                _c("guinea_coast", "place", "guinee")]
    assert list(requirements(concepts, FakeHierarchy())) == ["rivier", "guinee"]
    # without a hierarchy that cannot be seen: the same kind is always either
    assert list(requirements(concepts)) == ["rivier, guinee"]


def test_two_words_of_the_same_kind_are_one_query_and_one_alternative():
    concepts = [_c("masks", "type", "masker"), _c("headdress", "type", "hoofdtooi")]
    q = _qg().query_for(list(requirements(concepts, FakeHierarchy()).values()))
    assert [r["artifact"] for r in FakeKB().execute(q)] == ["m1", "m2", "h1", "l1", "l2", "s1"]
    alt, _ = _alternatives()
    (source,) = alt.generate(concepts, main_ids={"m1", "m2", "h1", "l1", "l2", "s1"})
    assert source.id == "broader:masker, hoofdtooi"
    assert source.ids == ["j1", "j2"]      # clothing next to masks and headdresses


def test_without_words_each_feature_is_one_requirement():
    concepts = [{"uri": "masks", "feature": "type"}, {"uri": "headdress", "feature": "type"},
                {"uri": "liberia", "feature": "place"}]
    assert requirements(concepts) == {"type": {"type": ["masks", "headdress"]}, "place": {"place": ["liberia"]}}


def test_a_word_is_met_by_any_of_its_concepts_whatever_the_feature():
    # "rivier": a river place or a river type, not both at once.
    q = _qg().query_for([{"type": ["headdress"], "place": ["liberia"]}])
    assert "UNION" in q
    assert [r["artifact"] for r in FakeKB().execute(q)] == ["h1", "l1", "l2"]


def test_every_word_must_hold_each_with_its_own_variables():
    # Two type words: an object needs a type of each, not one type in both lists.
    q = _qg().query_for([{"type": ["masks"]}, {"type": ["jewellery"]}])
    assert "?type0" in q and "?type1" in q and "UNION" not in q
    assert [r["artifact"] for r in FakeKB().execute(q)] == []          # no object here is both
    q = _qg().query_for([{"type": ["masks"]}, {"type": ["clothing"]}])
    assert [r["artifact"] for r in FakeKB().execute(q)] == ["m1", "m2", "l1", "l2", "s1"]   # masks are clothing
    # A place word within a place word: masks or headdresses from guinea_coast, i.e. its places.
    q = _qg().query_for([{"type": ["masks"], "place": ["liberia"]}, {"place": ["guinea_coast"]}])
    assert [r["artifact"] for r in FakeKB().execute(q)] == ["m1", "m2", "l1", "l2"]


def test_a_word_with_several_features_climbs_each_and_asks_for_any():
    concepts = [{"uri": "masks", "label": "masks", "feature": "type", "words": ["x"]},
                {"uri": "ivory_coast", "label": "ivory coast", "feature": "place", "words": ["x"]}]
    alt, _ = _alternatives()
    (source,) = alt.generate(concepts, main_ids={"m1", "m2"})
    assert source.id == "broader:x" and source.feature == "type, place"
    assert {c["uri"] for c in source.concepts} == {"by_function", "guinea_coast"}
    # a sibling type (headdress) or a sibling place (liberia), never masks or ivory_coast themselves
    assert source.ids == ["h1", "l1", "l2"]
