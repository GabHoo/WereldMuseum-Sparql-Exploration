from modules.alternative_queries.base import AlternativeQueries, Source


class MyAlternativeQueries(AlternativeQueries):
    """
    Stub — copy this file, rename the class, implement generate(), then:
      1. Add an entry to REGISTRY["alternative_queries"] in config.py
         (and a branch in _build_alternative_queries if it needs arguments)
      2. Set ALTERNATIVE_QUERIES=<your-key> in .env

    Ideas (documentation/README.md §4): provenance (same collector or
    acquisition), curated sets (la:member_of), concepts near the description.
    """

    def generate(self, concepts: list, main_ids: set) -> list[Source]:
        """
        concepts : [{uri, label, feature}] matched from the curator's keywords
        main_ids : artifact URIs the main query already found
        Return one Source per alternative query, ids filled, label readable.
        """
        raise NotImplementedError
