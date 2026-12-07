"""
DepictedThemes — the theme query (THEME_QUERY=depicts): the objects that
depict one of the themes the keywords matched, or a theme below it.
README.md in this folder explains why.

"ongelijkheid" matches the theme "sociale ongelijkheid"; with every theme
below it, 259 objects depict one: prints, costume dolls, a treatise on the
legal status of enslaved people, …

In the Wereld Museum data an object shows one visual item per depicted
subject, and that item represents a concept:

    ?object crm:P65_shows_visual_item ?visual .   ?visual crm:P138_represents ?theme .

(The visual item that holds an object's photo is a different one and
represents nothing.) Like the main query's patterns, this path is the data
model's (CIDOC-CRM / Linked Art); another graph may need another pattern
(_QUERY below).

The query is not limited to the searched places: a picture's production
place is where it was made (a print of a Surinamese plantation printed in
Amsterdam), not what it shows, so a place filter would drop exactly these.
The sets are small (one theme: at most ~1,200 objects) and the description
orders them.

Configure via .env:
    THEME_QUERY=depicts             # empty: no theme query
    THEME_QUERY_LIMIT=1000          # default POOL_LIMIT
"""
import logging
import time

from modules.alternative_queries.base import MAIN_SIDE, Source
from modules.theme_query.base import THEME, ThemeQuery

log = logging.getLogger(__name__)

THEME_FEATURE = "context"   # the ThesaurusMatcher's feature for themes
RETRY_AFTER = 1.5           # seconds; the endpoint sometimes answers 503 when it is busy

_QUERY = """PREFIX crm: <http://www.cidoc-crm.org/cidoc-crm/>
SELECT DISTINCT ?artifact WHERE {{
  VALUES ?theme {{ {themes} }}
  ?visual crm:P138_represents ?theme .
  ?artifact crm:P65_shows_visual_item ?visual .
}}
LIMIT {limit}
"""


class DepictedThemes(ThemeQuery):
    def __init__(self, hierarchy, knowledge_base, limit: int = 1000, retry_after: float = RETRY_AFTER):
        self._hierarchy = hierarchy        # ConceptHierarchy: each theme and every theme below it
        self._kb = knowledge_base
        self.limit = limit
        self._retry_after = retry_after

    @staticmethod
    def themes(concepts: list) -> list[dict]:
        """The matched themes, without duplicates."""
        return list({c["uri"]: c for c in concepts if c.get("feature") == THEME_FEATURE}.values())

    def query(self, theme_uris: list[str]) -> str:
        """The find query for these themes, each expanded with every theme below it."""
        expanded = self._hierarchy.expand(theme_uris)
        return _QUERY.format(themes=" ".join(f"<{u}>" for u in expanded), limit=self.limit)

    def generate(self, concepts: list) -> Source | None:
        themes = self.themes(concepts)
        if not themes:
            return None
        # One retry: a busy endpoint answers 503 to some of the parallel
        # queries of a search (the expansion asks one query per theme). The
        # hierarchy caches what it got, so the retry only asks the rest.
        for attempt in (1, 2):
            try:
                sparql = self.query([t["uri"] for t in themes])
                rows = self._kb.execute(sparql)
                break
            except Exception:
                if attempt == 2:
                    log.exception("Theme query for %s failed; skipped", [t.get("label") for t in themes])
                    return None
                time.sleep(self._retry_after)
        ids = list(dict.fromkeys(r["artifact"] for r in rows if r.get("artifact")))
        labels = [t["label"] for t in themes if t.get("label")]
        return Source(
            id=THEME,
            label=f"depicts: {', '.join(labels)}",
            sparql=sparql,
            ids=ids,
            side=MAIN_SIDE,
            concepts=[{"uri": t["uri"], "label": t.get("label")} for t in themes],
        )
