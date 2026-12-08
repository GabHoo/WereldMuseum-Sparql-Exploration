"""
Tests for removing a concept chip (modules/concept_removal.py): by hiding
objects (the session's hidden objects), or, for the last concept of a
keyword, by searching again without it (excluded).

Run: python -m pytest tests/
"""
import pytest

from modules.concept_removal import concept_states, hidden_ids, last_ones, removable, without
from modules.query_generation.concept_query import ConceptQuery
from modules.query_generation.concept_query import requirements
from modules.search_session import SearchSession, SessionStore
from tests.test_alternative_queries import FakeHierarchy

# "masker, Ivoorkust": masker matched masks and a stray (photo masks), ivoorkust one place.
MASKS = {"uri": "masks", "label": "masks", "feature": "type", "words": ["masker"]}
PHOTO = {"uri": "photo_masks", "label": "masks (transparencies)", "feature": "type", "words": ["masker"]}
COAST = {"uri": "ivory_coast", "label": "Ivory Coast", "feature": "place", "words": ["ivoorkust"]}
THEME = {"uri": "masquerade", "label": "masquerades", "feature": "context", "words": ["masker"]}
SEARCH = [MASKS, PHOTO, COAST, THEME]
SEARCHED = list(requirements(SEARCH).values())   # masker | ivoorkust


def _item(oid, sources, types=(), places=()):
    return {"id": oid, "sources": sources,
            "properties": {"type_uris": list(types), "place_uris": list(places)}}


def test_the_last_concept_of_a_word_is_removed_by_searching_again():
    assert removable(SEARCH, []) == {"masks", "photo_masks"}       # ivory_coast is ivoorkust's only one
    assert last_ones(SEARCH, []) == {"ivory_coast"}
    assert removable(SEARCH, ["photo_masks"]) == set()             # masks is now masker's last
    assert last_ones(SEARCH, ["photo_masks"]) == {"masks", "ivory_coast"}
    states = {c["uri"]: c for c in concept_states(SEARCH, ["photo_masks"])}
    assert states["photo_masks"]["removed"] and not states["photo_masks"]["excluded"]
    assert not states["masks"]["removable"] and states["masks"]["last"]


def test_excluded_concepts_count_as_removed():
    # masks was removed by searching again; photo_masks is then masker's last.
    states = {c["uri"]: c for c in concept_states(SEARCH, [], ["masks"])}
    assert states["masks"]["removed"] and states["masks"]["excluded"]
    assert not states["masks"]["removable"] and not states["masks"]["last"]
    assert states["photo_masks"]["last"] and not states["photo_masks"]["removable"]
    assert not states["masquerade"]["last"] and not states["masquerade"]["removable"]   # a theme
    assert [c["uri"] for c in without(SEARCH, ["masks"])] == ["photo_masks", "ivory_coast", "masquerade"]


class _Matcher:
    def match(self, text):
        return [MASKS, PHOTO, COAST]


def test_the_find_query_leaves_excluded_concepts_out():
    qg = ConceptQuery(matcher=_Matcher(), hierarchy=FakeHierarchy(), limit=10)
    assert "photo_masks" in qg.convert("masker, ivoorkust", {})
    sparql = qg.convert("masker, ivoorkust", {"excluded": ["photo_masks"]})
    assert "photo_masks" not in sparql and "masks" in sparql
    with pytest.raises(ValueError):
        qg.convert("masker, ivoorkust", {"excluded": ["masks", "photo_masks", "ivory_coast"]})


def test_themes_are_never_removable():
    assert "masquerade" not in removable(SEARCH + [{**THEME, "uri": "other_theme"}], [])


def test_objects_catalogued_under_the_removed_concept_are_hidden():
    items = [
        _item("mask", ["q0"], types=["dance_masks"], places=["ivory_coast"]),
        _item("photo", ["q0"], types=["photo_masks"], places=["ivory_coast"]),
        _item("both", ["q0"], types=["photo_masks", "masks"], places=["ivory_coast"]),   # also a mask: stays
    ]
    assert hidden_ids(items, SEARCHED, ["photo_masks"], FakeHierarchy()) == {"photo"}
    assert hidden_ids(items, SEARCHED, [], FakeHierarchy()) == set()


def test_whichever_query_found_them():
    # The text query found it through the word: it is still catalogued under the removed concept.
    items = [_item("photo", ["q0", "text"], types=["photo_masks"], places=["ivory_coast"]),
             _item("by_word", ["text"], types=["broom"], places=["ivory_coast"]),       # not under it: stays
             _item("depicts", ["theme"], types=["photo_masks"])]
    assert hidden_ids(items, SEARCHED, ["photo_masks"], FakeHierarchy()) == {"photo", "depicts"}


def test_another_keyword_of_the_same_kind_keeps_an_object():
    # "masker, hoofdtooi" is one requirement: a photo mask that is also a headdress stays.
    head = {"uri": "headdress", "label": "headdresses", "feature": "type", "words": ["hoofdtooi"]}
    searched = list(requirements([MASKS, PHOTO, head]).values())
    items = [_item("photo_headdress", ["q0"], types=["photo_masks", "headdress"]),
             _item("photo", ["q0"], types=["photo_masks"])]
    assert hidden_ids(items, searched, ["photo_masks"], FakeHierarchy()) == {"photo"}


def test_the_session_leaves_hidden_objects_out_and_saves_them(tmp_path):
    store = SessionStore(str(tmp_path))
    items = {f"o{i}": {"id": f"o{i}", "title": "", "properties": {}} for i in range(6)}
    s = SearchSession(id=store.new_id(), inputs={}, seed=1, concepts=[], sources=[], items=items,
                      order=list(items), n_working=4, searched=SEARCHED, removed=["photo_masks"], hidden={"o1"})
    assert [i["id"] for i in s.working()] == ["o0", "o2", "o3"]
    assert s.n_visible == 5 and s.n_candidates == 6
    store.put(s)
    again = SessionStore(str(tmp_path)).get(s.id)
    assert again.hidden == {"o1"} and again.removed == ["photo_masks"] and again.searched == SEARCHED
    assert again.excluded == []
    s.excluded = ["ivory_coast"]
    store.save(s)
    assert SessionStore(str(tmp_path)).get(s.id).excluded == ["ivory_coast"]
