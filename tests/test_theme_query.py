"""
Tests for the theme query (ConceptQuery.themes / theme_query in
modules/query_generation/concept_query.py) and for the SPARQL endpoint's
retry on a busy endpoint (modules/knowledge_base/sparql_endpoint.py).
No endpoint needed.

Run: python -m pytest tests/
"""
import urllib.error

import pytest

import modules.knowledge_base.sparql_endpoint as sparql_endpoint
from modules.query_generation.concept_query import ConceptQuery

SLAVERY = {"uri": "c:slavernij", "label": "slavernij", "feature": "context"}
ABOLITION = {"uri": "c:afschaffing", "label": "afschaffing van slavernij", "feature": "context"}
SURINAME = {"uri": "p:suriname", "label": "Suriname", "feature": "place"}
MASKS = {"uri": "t:maskers", "label": "maskers (kleding)", "feature": "type"}


class FakeHierarchy:
    def expand(self, uris):
        return list(uris) + [u + "/below" for u in uris]


def _values(query, var):
    return sorted(query.split(f"VALUES ?{var} {{")[1].split("}")[0].split())


def test_only_themes_count_as_themes():
    assert ConceptQuery.themes([SURINAME, MASKS]) == []
    assert ConceptQuery.themes([SURINAME, SLAVERY, ABOLITION, SLAVERY]) == [SLAVERY, ABOLITION]


def test_objects_depicting_the_themes_and_the_themes_below_them():
    query = ConceptQuery(matcher=None, hierarchy=FakeHierarchy(), limit=50).theme_query([SLAVERY, ABOLITION])
    assert _values(query, "theme") == ["<c:afschaffing/below>", "<c:afschaffing>",
                                       "<c:slavernij/below>", "<c:slavernij>"]
    assert "crm:P138_represents ?theme" in query and "crm:P65_shows_visual_item ?visual" in query
    assert "P7_took_place_at" not in query            # not limited to a place
    assert query.rstrip().endswith("LIMIT 50")


def test_with_a_place_only_objects_made_there_or_showing_it():
    query = ConceptQuery(matcher=None, hierarchy=FakeHierarchy(), limit=50).theme_query(
        [SLAVERY], places=[["p:suriname"]])
    assert _values(query, "themePlace0") == ["<p:suriname/below>", "<p:suriname>"]
    assert "crm:P7_took_place_at ?themePlace0" in query            # made there
    assert "crm:P138_represents ?themePlace0" in query             # or its picture shows it
    assert "UNION" in query


def test_the_places_are_the_place_words_not_a_strays_place():
    from modules.query_generation.concept_query import place_requirements
    kris = {"uri": "t:kris", "label": "krissen", "feature": "type", "words": ["kris"]}
    krisa = {"uri": "p:krisa", "label": "Krisa", "feature": "place", "words": ["kris"]}      # kris is a type word
    java = {"uri": "p:java", "label": "Jawa", "feature": "place", "words": ["java"]}
    theme = {**SLAVERY, "words": ["slavernij"]}
    assert place_requirements([kris, krisa, java, theme]) == [["p:java"]]
    assert place_requirements([kris, theme]) == []                 # no place: the whole collection
    china = {"uri": "p:china", "label": "China", "feature": "place", "words": ["china"]}
    assert place_requirements([java, china]) == [["p:java", "p:china"]]   # either, as in your search


def test_the_place_words_name_those_places():
    """When the theme query finds nothing in your places, its cards from
    anywhere say "not from" these words."""
    from modules.query_generation.concept_query import place_words
    kris = {"uri": "t:kris", "label": "kris", "feature": "type", "words": ["kris"]}
    krisa = {"uri": "p:krisa", "label": "Krisa", "feature": "place", "words": ["kris"]}
    java = {"uri": "p:java", "label": "Java", "feature": "place", "words": ["java"]}
    china = {"uri": "p:china", "label": "China", "feature": "place", "words": ["china"]}
    assert place_words([kris, krisa, java, china]) == ["java", "china"]
    assert place_words([kris, krisa]) == []


def test_without_a_hierarchy_the_endpoint_walks_it():
    query = ConceptQuery(matcher=None, hierarchy=None, limit=50).theme_query([SLAVERY])
    assert _values(query, "chosenTheme") == ["<c:slavernij>"]
    assert "?chosenTheme skos:narrower* ?theme ." in query


class FakeWrapper:
    """Stands in for SPARQLWrapper: answers with the queued errors, then a result."""
    errors: list = []
    calls = 0

    def __init__(self, url):
        pass

    def setQuery(self, q): pass
    def setReturnFormat(self, f): pass
    def setTimeout(self, t): pass
    def setMethod(self, m): pass

    def query(self):
        FakeWrapper.calls += 1
        if FakeWrapper.errors:
            raise FakeWrapper.errors.pop(0)
        return self

    def convert(self):
        return {"results": {"bindings": [{"artifact": {"value": "o1"}}]}}


def _http_error(code):
    return urllib.error.HTTPError("http://endpoint", code, "busy", {}, None)


@pytest.fixture
def endpoint(monkeypatch):
    monkeypatch.setattr(sparql_endpoint, "SPARQLWrapper", FakeWrapper)
    FakeWrapper.calls = 0
    return sparql_endpoint.SPARQLEndpoint("http://endpoint", retry_after=0)


def test_a_busy_endpoint_gets_a_second_chance(endpoint):
    FakeWrapper.errors = [_http_error(503)]
    assert endpoint.execute("SELECT …") == [{"artifact": "o1"}]
    assert FakeWrapper.calls == 2


def test_a_second_503_and_other_errors_are_raised(endpoint):
    FakeWrapper.errors = [_http_error(503), _http_error(503)]
    with pytest.raises(urllib.error.HTTPError):
        endpoint.execute("SELECT …")
    FakeWrapper.calls, FakeWrapper.errors = 0, [_http_error(504)]   # a timeout: no retry
    with pytest.raises(urllib.error.HTTPError):
        endpoint.execute("SELECT …")
    assert FakeWrapper.calls == 1
