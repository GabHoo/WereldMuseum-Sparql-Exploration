"""
Tests for removing a concept chip without searching again
(modules/concept_removal.py, the session's hidden objects, and the climb
origins the broader alternatives record).

Run: python -m pytest tests/
"""
from modules.concept_removal import concept_states, hidden_ids, removable, terms
from modules.query_generation.concept_query import requirements
from modules.search_session import SearchSession, SessionStore
from tests.test_alternative_queries import CONCEPTS, FakeHierarchy, _alternatives

# "masker, Ivoorkust": masker matched masks and a stray (photo masks), ivoorkust one place.
MASKS = {"uri": "masks", "label": "masks", "feature": "type", "words": ["masker"]}
PHOTO = {"uri": "photo_masks", "label": "masks (transparencies)", "feature": "type", "words": ["masker"]}
COAST = {"uri": "ivory_coast", "label": "Ivory Coast", "feature": "place", "words": ["ivoorkust"]}
THEME = {"uri": "masquerade", "label": "masquerades", "feature": "context", "words": ["masker"]}
SEARCH = [MASKS, PHOTO, COAST, THEME]


def _item(oid, sources, types=(), places=()):
    return {"id": oid, "sources": sources,
            "properties": {"type_uris": list(types), "place_uris": list(places)}}


def _q0_checks(concepts=SEARCH):
    return {"q0": terms(requirements(concepts))}


def test_the_last_concept_of_a_word_cannot_be_removed():
    assert removable(SEARCH, []) == {"masks", "photo_masks"}       # ivory_coast is ivoorkust's only one
    assert removable(SEARCH, ["photo_masks"]) == set()             # masks is now masker's last
    states = {c["uri"]: c for c in concept_states(SEARCH, ["photo_masks"])}
    assert states["photo_masks"]["removed"] and not states["masks"]["removable"]


def test_themes_are_never_removable():
    assert "masquerade" not in removable(SEARCH + [{**THEME, "uri": "other_theme"}], [])


def test_objects_that_came_only_through_the_removed_concept_are_hidden():
    items = [
        _item("mask", ["q0"], types=["dance_masks"], places=["ivory_coast"]),
        _item("photo", ["q0"], types=["photo_masks"], places=["ivory_coast"]),
        _item("both", ["q0"], types=["photo_masks", "masks"], places=["ivory_coast"]),
    ]
    hidden = hidden_ids(items, _q0_checks(), ["photo_masks"], FakeHierarchy())
    assert hidden == {"photo"}
    assert hidden_ids(items, _q0_checks(), [], FakeHierarchy()) == set()


def test_an_object_another_query_still_finds_stays():
    # Found by your search through the stray, and by the text query, which
    # only required the place: the text query still holds.
    checks = {**_q0_checks(), "text": terms(requirements([COAST]))}
    items = [_item("photo", ["q0", "text"], types=["photo_masks"], places=["ivory_coast"]),
             _item("theme", ["theme"], types=["photo_masks"])]          # the theme query: never re-checked
    assert hidden_ids(items, checks, ["photo_masks"], FakeHierarchy()) == set()


def test_a_broader_alternative_records_which_concepts_it_climbed_from():
    alt, _ = _alternatives()
    sources = {s.id: s for s in alt.generate(CONCEPTS, main_ids={"m1", "m2"})}
    climbed, *others = sources["broader:masker"].requirements
    assert climbed == [{"uri": "by_function", "feature": "type", "from": ["masks"]}]
    assert others == [[{"uri": "ivory_coast", "feature": "place", "from": ["ivory_coast"]}]]


def test_removing_a_concept_hides_what_its_alternative_climbed_to():
    # broader masker asked for by_function (climbed from masks and the stray).
    checks = {"broader:masker": [
        [{"uri": "by_function", "feature": "type", "from": ["masks"]},
         {"uri": "photography", "feature": "type", "from": ["photo_masks"]}],
        [{"uri": "ivory_coast", "feature": "place", "from": ["ivory_coast"]}]]}
    items = [_item("headdress", ["broader:masker"], types=["headdress"], places=["ivory_coast"]),
             _item("negative", ["broader:masker"], types=["photography"], places=["ivory_coast"])]
    assert hidden_ids(items, checks, ["photo_masks"], FakeHierarchy()) == {"negative"}


def test_the_session_leaves_hidden_objects_out_and_saves_them(tmp_path):
    store = SessionStore(str(tmp_path))
    items = {f"o{i}": {"id": f"o{i}", "title": "", "properties": {}} for i in range(6)}
    s = SearchSession(id=store.new_id(), inputs={}, seed=1, concepts=[], sources=[], items=items,
                      order=list(items), n_working=4, removed=["photo_masks"], hidden={"o1"})
    assert [i["id"] for i in s.working()] == ["o0", "o2", "o3"]
    assert s.n_visible == 5 and s.n_candidates == 6
    store.put(s)
    again = SessionStore(str(tmp_path)).get(s.id)
    assert again.hidden == {"o1"} and again.removed == ["photo_masks"]
