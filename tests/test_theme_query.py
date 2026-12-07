"""
Tests for the theme query (modules/theme_query/depicted.py) with a fake
hierarchy and knowledge base (no endpoint needed).

Run: python -m pytest tests/
"""
from modules.alternative_queries.base import MAIN_SIDE
from modules.theme_query.base import THEME
from modules.theme_query.depicted import DepictedThemes

SLAVERY = {"uri": "c:slavernij", "label": "slavernij", "feature": "context"}
ABOLITION = {"uri": "c:afschaffing", "label": "afschaffing van slavernij", "feature": "context"}
SURINAME = {"uri": "p:suriname", "label": "Suriname", "feature": "place"}
MASKS = {"uri": "t:maskers", "label": "maskers (kleding)", "feature": "type"}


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


def test_no_theme_no_query():
    kb = FakeKB()
    assert DepictedThemes(FakeHierarchy(), kb).generate([SURINAME, MASKS]) is None
    assert kb.queries == []


def test_objects_depicting_the_themes_and_the_themes_below_them():
    kb = FakeKB(rows=[{"artifact": "o1"}, {"artifact": "o2"}, {"artifact": "o1"}])
    src = DepictedThemes(FakeHierarchy(), kb, limit=50).generate([SURINAME, SLAVERY, ABOLITION, SLAVERY])
    assert src.id == THEME and src.side == MAIN_SIDE
    assert src.ids == ["o1", "o2"]                                   # duplicates dropped, order kept
    assert src.label == "depicts: slavernij, afschaffing van slavernij"   # the place is not a theme
    query = kb.queries[0]
    values = query.split("VALUES ?theme {")[1].split("}")[0].split()
    assert sorted(values) == ["<c:afschaffing/below>", "<c:afschaffing>", "<c:slavernij/below>", "<c:slavernij>"]
    assert "crm:P138_represents ?theme" in query and "crm:P65_shows_visual_item ?visual" in query
    assert "p:suriname" not in query                                  # not limited to the searched place
    assert query.rstrip().endswith("LIMIT 50")


def test_a_failing_query_is_retried_once_then_skipped():
    kb = FakeKB(fail=True)
    assert DepictedThemes(FakeHierarchy(), kb, retry_after=0).generate([SLAVERY]) is None
    assert len(kb.queries) == 2


def test_a_busy_endpoint_gets_a_second_chance():
    class BusyOnce(FakeKB):
        def execute(self, sparql):
            self.queries.append(sparql)
            if len(self.queries) == 1:
                raise RuntimeError("HTTP Error 503: Service Temporarily Unavailable")
            return [{"artifact": "o1"}]
    src = DepictedThemes(FakeHierarchy(), BusyOnce(), retry_after=0).generate([SLAVERY])
    assert src.ids == ["o1"]
