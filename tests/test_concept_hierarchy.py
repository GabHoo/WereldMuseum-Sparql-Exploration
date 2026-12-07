"""
Tests for ConceptHierarchy (modules/concept_hierarchy.py): narrower concepts
and parents from the thesaurus files, the endpoint only for concepts that are
not in them. No endpoint needed.

Run: python -m pytest tests/
"""
from modules.concept_hierarchy import ConceptHierarchy

# {uri: {parents, labels}} as thesaurus_matcher._load_thesaurus gives it.
# "obj" is a top category under a root that is not in the files; "dans" has two parents.
THESAURUS = {
    "obj":      {"parents": ["root"], "labels": ["Objecttrefwoord"]},
    "maskers":  {"parents": ["obj"], "labels": ["maskers (kleding)"]},
    "ritueel":  {"parents": ["obj"], "labels": ["rituele objecten"]},
    "dans":     {"parents": ["maskers", "ritueel"], "labels": ["dansmaskers"]},
    "helm":     {"parents": ["maskers"], "labels": ["helmmaskers"]},
    "helm-sub": {"parents": ["helm"], "labels": ["helmmaskers naar vorm"]},
}


class FakeKB:
    def __init__(self, rows=()):
        self.rows, self.queries = list(rows), []

    def execute(self, sparql):
        self.queries.append(sparql)
        return self.rows


def test_narrower_from_the_files_with_every_parent():
    kb = FakeKB()
    h = ConceptHierarchy(kb, thesaurus=THESAURUS)
    assert set(h.narrower_closure("maskers")) == {"maskers", "dans", "helm", "helm-sub"}
    assert h.narrower_closure("ritueel") == ["ritueel", "dans"]       # found under its second parent too
    assert set(h.expand(["helm", "ritueel"])) == {"helm", "helm-sub", "ritueel", "dans"}
    assert kb.queries == []                                             # no endpoint query


def test_parents_from_the_files_and_the_top_categories():
    h = ConceptHierarchy(FakeKB(), thesaurus=THESAURUS)
    assert h.parents("dans") == [{"uri": "maskers", "label": "maskers (kleding)", "top": False},
                                 {"uri": "ritueel", "label": "rituele objecten", "top": False}]
    # The category's parent lies outside the files: the category is a top, never climbed to.
    assert h.parents("maskers") == [{"uri": "obj", "label": "Objecttrefwoord", "top": True}]


def test_a_concept_not_in_the_files_is_looked_up_on_the_endpoint():
    kb = FakeKB(rows=[{"x": "other/below"}])
    h = ConceptHierarchy(kb, thesaurus=THESAURUS)
    assert h.narrower_closure("other") == ["other", "other/below"]
    assert len(kb.queries) == 1 and "skos:narrower*" in kb.queries[0]
    assert ConceptHierarchy(FakeKB(rows=[{"x": "a"}])).narrower_closure("a") == ["a"]   # no files at all
