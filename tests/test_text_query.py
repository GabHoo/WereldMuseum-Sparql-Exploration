"""
Tests for the text query (modules/text_query/words_in_records.py) with a fake
matcher, hierarchy and knowledge base (no endpoint needed).

Run: python -m pytest tests/
"""
import json

from modules.alternative_queries.base import MAIN_SIDE
from modules.text_query.base import TEXT
from modules.text_query.words_in_records import WordsInRecords

# word → the concepts the matcher gives for it
CONCEPTS = {
    "suriname": [{"uri": "p:suriname", "label": "Suriname", "feature": "place"}],
    "oceanië":  [{"uri": "p:oceania", "label": "Oceanië", "feature": "place"}],
    "hout":     [{"uri": "m:hout", "label": "hout", "feature": "material"}],
    "amuletten": [{"uri": "t:amulets", "label": "amuletten", "feature": "type"}],
    # mostly types, one stray place: still a word to look for
    "family": [{"uri": f"t:f{i}", "label": "familie…", "feature": "type"} for i in range(8)]
              + [{"uri": "p:chad", "label": "Chadisch-sprekende volken", "feature": "place"}],
}


class FakeMatcher:
    def match(self, text):
        return CONCEPTS.get(text, [])


class FakeHierarchy:
    def expand(self, uris):
        return list(uris) + [u + "/below" for u in uris]


class FakeKB:
    def __init__(self, rows=None, fail=False):
        self.rows, self.fail, self.queries = rows or [], fail, []

    def execute(self, sparql):
        self.queries.append(sparql)
        if self.fail:
            raise TimeoutError("too slow")
        return self.rows


def _fields_file(tmp_path):
    path = tmp_path / "fields.json"
    path.write_text(json.dumps({
        "prefixes": {"dct": "http://purl.org/dc/terms/"},
        "fields": {"title": "?artifact dct:title ?value .",
                   "description": "?artifact <urn:desc> ?value ."},
    }), encoding="utf-8")
    return str(path)


def _query(tmp_path, kb=None):
    return WordsInRecords(FakeMatcher(), FakeHierarchy(), kb or FakeKB(), _fields_file(tmp_path), limit=50)


def test_places_and_materials_constrain_other_words_are_looked_for(tmp_path):
    words, constraints = _query(tmp_path).split("amuletten, Suriname, hout, rouw")
    assert words == ["amulet", "rouw"]                         # stems; "rouw" matched nothing here
    assert {c["uri"] for c in constraints} == {"p:suriname", "m:hout"}


def test_a_word_with_mostly_type_concepts_is_looked_for(tmp_path):
    words, constraints = _query(tmp_path).split("Oceanië, family")
    assert words == ["family"]
    assert [c["uri"] for c in constraints] == ["p:oceania"]   # not the stray Chad place


def test_query_has_constraints_text_fields_and_words(tmp_path):
    q = _query(tmp_path).query(["amulet", "rouw"], CONCEPTS["suriname"])
    assert "<p:suriname>" in q and "<p:suriname/below>" in q   # expanded as q0 does
    assert "dct:title ?value" in q and "<urn:desc> ?value" in q and "UNION" in q
    assert 'REGEX(STR(?value), "amulet|(^|\\\\W)rouw", "i")' in q
    assert "LIMIT 50" in q


def test_generate_returns_a_main_side_source(tmp_path):
    kb = FakeKB(rows=[{"artifact": "a1"}, {"artifact": "a2"}, {"artifact": "a1"}])
    src = _query(tmp_path, kb).generate("amuletten, Suriname")
    assert src.id == TEXT and src.side == MAIN_SIDE
    assert src.ids == ["a1", "a2"]
    assert src.label == "your words in the records: amulet"
    assert src.detail == {"words": ["amulet"]}


def test_no_text_query_without_words_or_without_a_place(tmp_path):
    kb = FakeKB()
    q = _query(tmp_path, kb)
    assert q.generate("Suriname") is None           # nothing to look for
    assert q.generate("amuletten") is None          # nowhere to look: the whole collection is too big
    assert kb.queries == []


def test_words_not_in_the_thesaurus_are_looked_up_in_every_record(tmp_path):
    # "rouw" matches no concept: without a place, it is looked up in the whole
    # collection, at a word start; "amuletten" (a type) is left to your search.
    kb = FakeKB(rows=[{"artifact": "o1"}])
    q = _query(tmp_path, kb)
    assert q.whole_collection_words("amuletten, rouw") == ["rouw"]
    assert q.whole_collection_words("amuletten, rouw, Suriname") == []   # a place: the usual text query
    src = q.generate("amuletten, rouw")
    assert src.ids == ["o1"] and src.detail == {"words": ["rouw"], "whole_collection": True}
    assert src.label == "your words in every record: rouw"
    assert "VALUES" not in kb.queries[0] and '"(^|\\\\W)rouw"' in kb.queries[0]


def test_a_word_whose_concepts_were_all_removed_is_looked_up_like_an_unknown_word(tmp_path):
    # "amuletten" without its one concept (removed by the curator): no
    # concept left, so it is looked up in every record, like "rouw".
    kb = FakeKB(rows=[{"artifact": "o1"}])
    q = _query(tmp_path, kb)
    assert q.whole_collection_words("amuletten") == []
    assert q.whole_collection_words("amuletten", excluded=["t:amulets"]) == ["amulet"]
    src = q.generate("amuletten", excluded=["t:amulets"])
    assert src.detail["whole_collection"] and src.ids == ["o1"]
    # With a place, the place's records only, as usual; Suriname's removal makes it a word too.
    assert q.split("amuletten, Suriname", excluded=["t:amulets"])[1][0]["uri"] == "p:suriname"
    assert "suriname" in q.split("Suriname", excluded=["p:suriname"])[0]


def test_a_failing_query_is_skipped(tmp_path):
    assert _query(tmp_path, FakeKB(fail=True)).generate("amuletten, Suriname") is None


def test_explain_skip_says_why_there_was_no_text_query(tmp_path):
    q = _query(tmp_path, FakeKB(fail=True))
    assert q.explain_skip("Suriname") is None                    # nothing to look for: nothing to tell
    note = q.explain_skip("amuletten")
    assert "amulet" in note and "add a place or material" in note
    assert "every record" in q.explain_skip("amuletten, rouw")     # the whole-collection lookup failed
    assert "failed" in q.explain_skip("amuletten, Suriname")     # words and a place: the query failed


def test_every_constraint_word_must_hold(tmp_path):
    # As in q0: each place or material word is its own requirement, so
    # "Suriname, hout" asks for wood AND Suriname, with their own variables.
    q = _query(tmp_path)
    words, constraints = q.split("amuletten, Suriname, hout")
    sparql = q.query(words, constraints)
    assert "VALUES ?place0" in sparql and "VALUES ?material1" in sparql
