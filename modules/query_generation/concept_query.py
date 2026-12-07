"""
ConceptQuery — turns matched concepts into a SPARQL query.

This module only decides *what to fetch* for a set of concepts. Deciding
*which concepts the user meant* is delegated to a ConceptMatcher
(modules/concept_matching/), injected via config, so matchers and query
templates can be swapped independently.

Example: "masker" → the matcher returns one concept,
    {"uri": …/termmaster10069604, "label": "maskers (kleding)", "feature": "type"}
→ the query asks for artifacts whose type is that concept or any narrower
one; at most `limit` URIs. It does not ask for an image: checking the image
path for thousands of matches makes the endpoint time out ("masker": 2,148
matches, 57 s timeout with the check, 1–12 s without). Objects without an
image link are dropped after their metadata is fetched (app.py _build_pool),
~5 % for masks. Several concepts of one
feature are alternatives (OR, one VALUES list); different features must all
hold (AND, one block each), e.g. type = masks AND material = wood.

With a ConceptHierarchy (the default from config), each concept is expanded
into itself and everything below it *before* querying, and the query lists
those concepts directly. Writing `skos:narrower*` into the query instead
(without a hierarchy) gives the same results but is far slower on the Wereld
Museum endpoint: 26 s instead of 0.2 s for "masker, Ivoorkust", and broader
concepts time out.

Configure via .env:
    QUERY_GENERATION=concept_query
    CONCEPT_MATCHER=thesaurus
    POOL_LIMIT=1000          # artifacts per find query
"""
from modules.base import ConceptMatcher, QueryGeneration

# Find query: returns only the URIs of matching artifacts. Their metadata is
# fetched afterwards by ArtifactFetcher, so LIMIT counts artifacts, not rows.
# {required_pattern} is filled with one anchor block per feature. No image
# check here (see the module docstring).
_SELECT_TEMPLATE = """
    PREFIX la:   <https://linked.art/ns/terms/>
    PREFIX crm:  <http://www.cidoc-crm.org/cidoc-crm/>
    PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
    SELECT DISTINCT ?artifact
    WHERE {{
      {required_pattern}
    }}
    LIMIT {limit}
"""

# Per-feature anchor, concepts already expanded: {uri_values} lists every
# concept to match. Keys are the shared feature names, which are also
# Artifact field names (modules/artifact.py).
_EXPANDED_PATTERNS = {
    "type": (
        "VALUES ?type {{ {uri_values} }}\n"
        "      ?artifact crm:P2_has_type ?type ."
    ),
    "material": (
        "VALUES ?material {{ {uri_values} }}\n"
        "      ?artifact crm:P45_consists_of ?material ."
    ),
    "place": (
        "VALUES ?place {{ {uri_values} }}\n"
        "      ?production crm:P7_took_place_at ?place .\n"
        "      ?artifact crm:P108i_was_produced_by ?production ."
    ),
}

# Per-feature anchor that lets the endpoint walk the hierarchy itself
# (skos:narrower*). Used only without a ConceptHierarchy.
_PATH_PATTERNS = {
    "type": (
        "VALUES ?chosenType {{ {uri_values} }}\n"
        "      ?chosenType skos:narrower* ?specificType .\n"
        "      ?artifact crm:P2_has_type ?specificType ."
    ),
    "material": (
        "VALUES ?chosenMat {{ {uri_values} }}\n"
        "      ?chosenMat skos:narrower* ?specificMat .\n"
        "      ?artifact crm:P45_consists_of ?specificMat ."
    ),
    "place": (
        "VALUES ?chosenPlace {{ {uri_values} }}\n"
        "      ?chosenPlace skos:narrower* ?specificPlace .\n"
        "      ?artifact crm:P108i_was_produced_by ?prod .\n"
        "      ?prod crm:P7_took_place_at ?specificPlace ."
    ),
}

# Themes (the feature "context", e.g. slavernij, begrafenis) are never an
# object's type, so the find query leaves them out. The museum records them as
# what an object depicts: the object shows a visual item that represents the
# theme (another visual item holds its photo). The theme query asks for the
# objects that depict any of the given themes, each with every theme below it
# (DESIGN.md §4). Graph-specific, like the patterns above.
THEME_FEATURE = "context"
_DEPICTS_TEMPLATE = """
    PREFIX crm:  <http://www.cidoc-crm.org/cidoc-crm/>
    PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
    SELECT DISTINCT ?artifact
    WHERE {{
      {themes}
      ?visual crm:P138_represents ?theme .
      ?artifact crm:P65_shows_visual_item ?visual .
    }}
    LIMIT {limit}
"""


def feature_blocks(features: dict[str, list[str]]) -> list[str]:
    """One required graph pattern per feature, for {feature: [every concept
    to match]} (already expanded). Also used by the text query."""
    return [_EXPANDED_PATTERNS[f].format(uri_values=_values(uris)) for f, uris in features.items()]


def by_feature(concepts: list) -> dict[str, list[str]]:
    """{feature: [concept URIs]} for the known features, in first-seen order."""
    out: dict[str, list[str]] = {}
    for c in concepts:
        if c["feature"] in _EXPANDED_PATTERNS:
            out.setdefault(c["feature"], []).append(c["uri"])
    return out


class ConceptQuery(QueryGeneration):
    """Free text → concepts (the injected ConceptMatcher) → SPARQL find query."""

    def __init__(self, matcher: ConceptMatcher, hierarchy=None, limit: int = 100):
        self._matcher = matcher
        self._hierarchy = hierarchy   # ConceptHierarchy, or None: walk the hierarchy in the query
        self.limit = limit
        self._last: tuple[str, list] | None = None  # (nl_query, concepts)

    def concepts(self, nl_query: str) -> list:
        """Every matched concept {uri, label, feature}, including unlabelled ancestors."""
        # /search calls match_concepts, get_query_features and convert with
        # the same query; run the matcher once and reuse the result.
        # Read the cache once into a local, so a concurrent request replacing
        # self._last can't hand us another query's concepts.
        last = self._last
        if last is not None and last[0] == nl_query:
            return last[1]
        concepts = self._matcher.match(nl_query)
        self._last = (nl_query, concepts)
        return concepts

    @staticmethod
    def themes(concepts: list) -> list[dict]:
        """The matched themes (feature context), without duplicates."""
        return list({c["uri"]: c for c in concepts if c.get("feature") == THEME_FEATURE}.values())

    def theme_query(self, themes: list[dict], limit: int | None = None) -> str:
        """
        The find query for the objects that depict one of these themes or a
        theme below it. Not limited to a place: a picture's production place
        is where it was made, not what it shows.
        """
        uris = [t["uri"] for t in themes]
        if self._hierarchy is None:
            pattern = f"VALUES ?chosenTheme {{ {_values(uris)} }}\n      ?chosenTheme skos:narrower* ?theme ."
        else:
            pattern = f"VALUES ?theme {{ {_values(self._hierarchy.expand(uris))} }}"
        return _DEPICTS_TEMPLATE.format(themes=pattern, limit=limit if limit is not None else self.limit)

    def match_concepts(self, nl_query: str) -> list:
        """The matched concepts that have a label: the concept chips and the
        "searched" values in the page's feature stats."""
        return [
            {"label": c["label"], "uri": c["uri"], "feature": c["feature"]}
            for c in self.concepts(nl_query)
            if c["label"] is not None
        ]

    def get_query_features(self, nl_query: str) -> dict:
        """{feature: [concept URIs]}, for the run log (and the offline RetrievalEvaluator)."""
        # All matched URIs, including unlabelled ancestors: they are part of
        # what the find query searched for.
        features: dict[str, list[str]] = {}
        for c in self.concepts(nl_query):
            features.setdefault(c["feature"], []).append(c["uri"])
        return features

    def convert(self, nl_query: str, context: dict) -> str:
        """The find query for nl_query; ValueError when no concept matches."""
        concepts = self.concepts(nl_query)
        if not concepts:
            raise ValueError(
                f"No concepts matched {nl_query!r}. "
                "Try different or simpler keywords."
            )
        features = by_feature(concepts)
        if not features:
            raise ValueError(
                f"{nl_query!r} matched only themes (such as funerals or family), "
                "not an object type, place or material, and no object found depicts "
                "them. Add a place or material: the themes are then also looked up "
                "as words in the records of that place."
            )
        return self.query_for(features)

    def query_for(self, features: dict[str, list[str]], limit: int | None = None) -> str:
        """
        The find query for {feature: [concept URIs]}: each concept matches
        itself and everything below it. With a hierarchy the concepts are
        expanded here; without one the endpoint walks skos:narrower*.
        """
        if self._hierarchy is None:
            parts = [_PATH_PATTERNS[f].format(uri_values=_values(uris)) for f, uris in features.items()]
            return self._fill(parts, limit)
        return self.query_for_expanded(
            {f: self._hierarchy.expand(uris) for f, uris in features.items()}, limit)

    def query_for_expanded(self, features: dict[str, list[str]], limit: int | None = None) -> str:
        """The find query for {feature: [every concept to match]}, nothing expanded."""
        return self._fill(feature_blocks(features), limit)

    def _fill(self, parts: list[str], limit: int | None) -> str:
        # One required block per feature → AND semantics across features.
        return _SELECT_TEMPLATE.format(
            required_pattern="\n      ".join(parts),
            limit=limit if limit is not None else self.limit,
        )


def _values(uris: list[str]) -> str:
    return " ".join(f"<{u}>" for u in uris)
