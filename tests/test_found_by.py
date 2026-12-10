"""
Tests for why a card is in the feed (modules/found_by.py).

Run: python -m pytest tests/
"""
from modules.found_by import found_by

LABELS = {"kris": "krissen", "kris_hilt": "krisheften", "crystal": "kristal (loodglas)",
          "java": "Java", "central_java": "Midden-Java", "slavery": "slavernij", "trade": "slavenhandel"}
BELOW = {"kris": ["kris", "kris_hilt"], "java": ["java", "central_java"], "slavery": ["slavery", "trade"]}


class Hierarchy:
    def narrower_closure(self, uri):
        return BELOW.get(uri, [uri])

    def label(self, uri):
        return LABELS.get(uri)


KRIS = {"uri": "kris", "label": "krissen", "feature": "type", "words": ["kris"]}
CRYSTAL = {"uri": "crystal", "label": "kristal (loodglas)", "feature": "type", "words": ["kris"]}
JAVA = {"uri": "java", "label": "Java", "feature": "place", "words": ["java"]}
SLAVERY = {"uri": "slavery", "label": "slavernij", "feature": "context", "words": ["slavernij"]}


def _item(oid, title="", description=(), **uris):
    return {"id": oid, "title": title,
            "properties": {"title": title, "description": list(description), **uris}}


def test_concepts_the_object_is_catalogued_under_with_its_own_value():
    hilt = _item("hilt", type_uris=["kris_hilt"], place_uris=["central_java"])
    glass = _item("glass", type_uris=["crystal"], place_uris=["java"])
    found_by([hilt, glass], [KRIS, CRYSTAL, JAVA], None, Hierarchy(), "kris, Java")
    assert hilt["found_by"]["concepts"] == [
        {"uri": "kris", "label": "krissen", "feature": "type", "words": ["kris"], "own": ["krisheften"]},
        {"uri": "java", "label": "Java", "feature": "place", "words": ["java"], "own": ["Midden-Java"]},
    ]
    # kris came in through the stray: the card says so.
    assert [(c["label"], c["own"]) for c in glass["found_by"]["concepts"]] == [("kristal (loodglas)", []), ("Java", [])]
    assert hilt["found_by"]["words"] == []


def test_themes_through_what_the_picture_shows():
    print_ = _item("print", depicts_uris=["trade", "guyana"])
    other = _item("other", depicts_uris=["guyana"])
    found_by([print_, other], [SLAVERY], None, Hierarchy(), "slavernij")
    assert print_["found_by"]["concepts"] == [
        {"uri": "slavery", "label": "slavernij", "feature": "context", "words": ["slavernij"], "own": ["slavenhandel"]}]
    assert other["found_by"]["concepts"] == []


def test_looked_up_words_with_the_text_around_them():
    text = {"words": ["angst"], "whole_collection": True}
    fear = _item("fear", title="Beeld", description=["Gemaakt uit angst voor de geesten van de voorouders."])
    catch = _item("catch", title="Vangst van de dag")                 # inside a word: not at a word start
    titled = _item("titled", title="Angst", description=["angst"])    # the title first
    found_by([fear, catch, titled], [], text, Hierarchy(), "angst")
    assert fear["found_by"]["words"] == [{"word": "angst", "field": "description", "before": "Gemaakt uit ",
                                          "match": "angst", "after": " voor de geesten van de voorouders."}]
    assert catch["found_by"]["words"] == []
    assert titled["found_by"]["words"][0]["field"] == "title"


def test_words_are_shown_as_typed_and_long_texts_are_cut():
    # The text query looks for stems ("amulet"); the card shows the word you typed.
    long = "x " * 60 + "beschermingsamulet tegen kwade geesten" + " y" * 60
    item = _item("a", description=[long])
    found_by([item], [], {"words": ["amulet"]}, Hierarchy(), "amuletten, Suriname")
    w = item["found_by"]["words"][0]
    assert w["word"] == "amuletten" and w["match"] == "amulet"
    assert w["before"].startswith("…") and w["before"].endswith("beschermings")
    assert w["after"].endswith("…") and len(w["before"]) <= 52 and len(w["after"]) <= 52


def test_a_pool_cached_before_depicts_uris_is_fetched_again(tmp_path):
    import json
    from modules.artifact import Artifact
    from modules.preload import PoolCache
    cache = PoolCache(str(tmp_path))
    cache.put("q", [Artifact(id="a", title="t", depicts_uris=["slavery"])])
    assert cache.get("q")[0].depicts_uris == ["slavery"]
    path = next(tmp_path.glob("*.json"))
    data = json.loads(path.read_text())
    del data["artifacts"][0]["depicts_uris"]     # as written before the field existed
    path.write_text(json.dumps(data))
    assert cache.get("q") is None
