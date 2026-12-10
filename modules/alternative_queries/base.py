"""
AlternativeQueries — the parallel queries a search runs when surprise s > 0.

Each one is a *source*: a find query next to the curator's own (q0), with a
label the page shows so the curator can see why an object is in the pool.
Every source is on one of two *sides* (Source.side):
  main      the curator's own query q0, the text query (modules/text_query/)
            and the theme query: together they get the share 1 − s of the feed
  surprise  the alternative queries made here, and the theme query from
            anywhere when it found nothing in your places (app.py):
            together they get the share s
The sampling (modules/sampling.py) splits each side's share equally over its
sources, whatever they retrieve, so implementations only decide *what* to
look for. See README.md in this folder and DESIGN.md §4.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

MAIN = "q0"           # source id of the curator's own query
THEME = "theme"       # source id of the theme query: objects that depict the matched themes
THEME_ANYWHERE = "theme:anywhere"   # the theme query again without your places, when it found nothing in them
MAIN_SIDE = "main"    # Source.side of q0 and the text query
SURPRISE_SIDE = "surprise"


@dataclass
class Source:
    id: str                 # unique within a search: "q0", "broader:ivoorkust", …
    label: str              # shown to the curator, e.g. "broader ivoorkust: Guinee-kust"
    sparql: str             # the find query that was run
    ids: list = field(default_factory=list)   # artifact URIs found, in result order
    feature: str | None = None                # the feature(s) this source varies, if any: "place", "place, type"
    concepts: list = field(default_factory=list)   # [{uri, label}] it searched on instead
    detail: dict = field(default_factory=dict)     # anything else worth logging
    side: str = SURPRISE_SIDE                      # MAIN_SIDE or SURPRISE_SIDE (module docstring)

    def summary(self) -> dict:
        """JSON-safe description without the id list, for the page and the run log."""
        return {"id": self.id, "label": self.label, "side": self.side, "feature": self.feature,
                "concepts": self.concepts, "found": len(self.ids), **self.detail}


class AlternativeQueries(ABC):
    @abstractmethod
    def generate(self, concepts: list, main_ids: set) -> list[Source]:
        """
        Build and run the alternative queries for one search.

        concepts : the matched concepts of the curator's keywords,
                   [{uri, label, feature}] (ConceptQuery.concepts)
        main_ids : the artifact URIs the main query q0 found
        Returns the sources that found something new (not in main_ids), each
        with its ids filled. Never raises for a single failing query: skip it.
        """
