"""
AlternativeQueries — the parallel queries a search runs when surprise s > 0.

Each one is a *source*: a find query next to the curator's own (q0), with a
label the page shows so the curator can see why an object is in the pool.
The sampling (modules/sampling.py) gives the alternative sources together a
share s of the working pool, whatever they retrieve, so implementations only
decide *what* to look for. See documentation/README.md §4.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

MAIN = "q0"   # source id of the curator's own query


@dataclass
class Source:
    id: str                 # unique within a search: "q0", "broader:place", …
    label: str              # shown to the curator, e.g. "broader place: Guinee-kust"
    sparql: str             # the find query that was run
    ids: list = field(default_factory=list)   # artifact URIs found, in result order
    feature: str | None = None                # the feature this source varies, if any
    concepts: list = field(default_factory=list)   # [{uri, label}] it searched on instead
    detail: dict = field(default_factory=dict)     # anything else worth logging

    def summary(self) -> dict:
        """JSON-safe description without the id list, for the page and the run log."""
        return {"id": self.id, "label": self.label, "feature": self.feature,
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
