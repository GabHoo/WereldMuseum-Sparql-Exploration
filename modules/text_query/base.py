"""
TextQuery — the second query on the main side, next to the curator's own
query q0: the keywords looked up as words in the objects' own texts rather
than as thesaurus concepts. See README.md in this folder.

Unlike the alternative queries it runs at every surprise level, also s = 0,
and its source shares the main side's 1 − s with q0 (modules/sampling.py).
"""
from abc import ABC, abstractmethod

from modules.alternative_queries.base import Source

TEXT = "text"   # source id of the text query


class TextQuery(ABC):
    @abstractmethod
    def generate(self, keywords: str, excluded=()) -> Source | None:
        """
        Build and run the text query for the curator's keywords, without
        the excluded concept URIs (concepts the curator removed by searching
        again, modules/concept_removal.py).

        Returns its Source (id TEXT, side MAIN_SIDE, ids filled, a label the
        page can show), or None when the query does not apply to these
        keywords or fails. Never raises: a failing text query must not stop
        the search.
        """

    def whole_collection_words(self, keywords: str, excluded=()) -> list[str]:
        """
        The words generate() will look up in every record of the collection
        (slow: ~40 s), so the page can warn before the search runs, and the
        search goes on when they match no concept. [] by default.
        """
        return []

    def explain_skip(self, keywords: str, excluded=()) -> str | None:
        """
        Why generate() returned None for these keywords, as one sentence the
        page shows above the feed; None when there is nothing to tell (e.g.
        no word to look for). Never raises.
        """
        return None
