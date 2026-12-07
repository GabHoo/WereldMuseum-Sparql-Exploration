"""
ThemeQuery — a query on the main side, next to the curator's own query q0
and the text query: the objects that *depict* the themes the keywords
matched. See README.md in this folder.

Themes (the thesaurus's Functie en Context concepts, such as "slavernij" or
"begrafenis") are never an object's type, so q0 cannot search on them. The
museum does record them as what an object shows. Like the text query, it
runs at every surprise level and shares the main side (1 − s) with q0
(modules/sampling.py).
"""
from abc import ABC, abstractmethod

from modules.alternative_queries.base import Source

THEME = "theme"   # source id of the theme query


class ThemeQuery(ABC):
    @abstractmethod
    def generate(self, concepts: list) -> Source | None:
        """
        Build and run the theme query for the keywords' matched concepts.

        concepts : [{uri, label, feature}] (ConceptQuery.concepts); the
                   themes among them have feature "context"
        Returns its Source (id THEME, side MAIN_SIDE, ids filled, a label the
        page can show), or None when the keywords match no theme or the
        query fails. Never raises: a failing theme query must not stop the
        search.
        """
