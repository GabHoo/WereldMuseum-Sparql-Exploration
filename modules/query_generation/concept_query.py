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
~5 % for masks.

An object must meet every requirement (AND, one block each). A requirement
is one keyword word, or several words of the same kind (requirements()), and
is met by any of its concepts, whatever their feature (OR: one VALUES list
per feature, joined by UNION when it has several):
    "masker, Ivoorkust"  type in masks AND place in Ivoorkust
    "masker, hoofdtooi"  type in masks OR headdresses (the same kind)
    "rivier"             place in one of the river places OR type in river
                         views, river boats, …
    "rivier, Suriname"   the same AND place in Suriname: objects from a
                         Surinamese river (those places are below Suriname,
                         so the words narrow each other), or river pictures
                         made in Suriname
Each requirement has its own variables, so two requirements never have to
share a value. A stray concept only widens its own word; it never adds a
requirement of its own. Themes (feature context) are left out (see below).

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
# {required_pattern} is filled with one block per requirement (keyword word).
# No image check here (see the module docstring).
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
# concept to match, {n} numbers the requirement, so each requirement has its
# own variables. Keys are the shared feature names, which are also Artifact
# field names (modules/artifact.py).
_EXPANDED_PATTERNS = {
    "type": (
        "VALUES ?type{n} {{ {uri_values} }}\n"
        "      ?artifact crm:P2_has_type ?type{n} ."
    ),
    "material": (
        "VALUES ?material{n} {{ {uri_values} }}\n"
        "      ?artifact crm:P45_consists_of ?material{n} ."
    ),
    "place": (
        "VALUES ?place{n} {{ {uri_values} }}\n"
        "      ?production{n} crm:P7_took_place_at ?place{n} .\n"
        "      ?artifact crm:P108i_was_produced_by ?production{n} ."
    ),
}

# Per-feature anchor that lets the endpoint walk the hierarchy itself
# (skos:narrower*). Used only without a ConceptHierarchy.
_PATH_PATTERNS = {
    "type": (
        "VALUES ?chosenType{n} {{ {uri_values} }}\n"
        "      ?chosenType{n} skos:narrower* ?specificType{n} .\n"
        "      ?artifact crm:P2_has_type ?specificType{n} ."
    ),
    "material": (
        "VALUES ?chosenMat{n} {{ {uri_values} }}\n"
        "      ?chosenMat{n} skos:narrower* ?specificMat{n} .\n"
        "      ?artifact crm:P45_consists_of ?specificMat{n} ."
    ),
    "place": (
        "VALUES ?chosenPlace{n} {{ {uri_values} }}\n"
        "      ?chosenPlace{n} skos:narrower* ?specificPlace{n} .\n"
        "      ?artifact crm:P108i_was_produced_by ?prod{n} .\n"
        "      ?prod{n} crm:P7_took_place_at ?specificPlace{n} ."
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
      ?artifact crm:P65_shows_visual_item ?visual .{places}
    }}
    LIMIT {limit}
"""
# With places in your keywords, the theme query keeps to them: an object made
# there or whose picture shows the place (a picture's production place is
# where it was made, not what it shows, so both count). {n} numbers the
# place requirement.
_THEME_PLACE = (
    "\n      {values}"
    "\n      {{ ?artifact crm:P108i_was_produced_by/crm:P7_took_place_at ?themePlace{n} . }}"
    "\n      UNION {{ ?artifact crm:P65_shows_visual_item/crm:P138_represents ?themePlace{n} . }}"
)


def requirements(concepts: list, hierarchy=None) -> dict[str, dict[str, list[str]]]:
    """
    {words: {feature: [concept URIs]}}: the requirements an object must all
    meet, each through any of its concepts, in first-seen order, keyed by
    their keyword words ("masker, hoofdtooi").

    Each keyword word (the concept's "words") brings its type, place and
    material concepts; a word with only themes or nothing brings none.
    Words of the same kind are alternatives and share one requirement;
    words of different kinds narrow each other:
      - a word's kind is the feature most of its concepts have: "masker"
        types, "rivier" (309 places, 3 types) places;
      - "masker, hoofdtooi" and "Japan, China" are each one requirement:
        either; "masker, Ivoorkust" two: both;
      - one exception, for places only: a place word that lies within
        another narrows it (needs the hierarchy). Some of rivier's places
        are below Suriname, so "rivier, Suriname" asks for both
        (Surinamese rivers), and "Java, Indonesië" for Java. Types are not
        excepted: related words such as "gereedschap, werktuig" overlap in
        the hierarchy, and are meant as either.
    A concept without "words" (a matcher that does not say) counts under its
    feature's name, so such concepts form one requirement per feature.
    """
    return {", ".join(g["words"]): g["req"] for g in _groups(concepts, hierarchy)}


def place_requirements(concepts: list, hierarchy=None) -> list[list[str]]:
    """The place concepts of the requirements whose kind is place (see
    requirements()): "slavernij, Suriname" → [[Suriname's places]];
    "Java, Indonesië" → [[Java's], [Indonesië's]]. The theme query keeps to
    them. A place matched by a word of another kind (kris → Krisa) is an
    alternative for that word, not a place you gave: left out."""
    return [g["req"]["place"] for g in _groups(concepts, hierarchy) if g["kind"] == "place"]


def place_words(concepts: list, hierarchy=None) -> list[str]:
    """The keyword words of those place requirements: "begrafenis, Ghana" →
    ["ghana"]. The theme query names them when it finds nothing there."""
    return [w for g in _groups(concepts, hierarchy) if g["kind"] == "place" for w in g["words"]]


def _groups(concepts: list, hierarchy=None) -> list[dict]:
    """The requirements, each {"kind", "words", "req", "mains"} (requirements())."""
    by_word: dict[str, dict[str, list[str]]] = {}
    for c in concepts:
        if c["feature"] not in _EXPANDED_PATTERNS:
            continue
        for word in c.get("words") or [c["feature"]]:
            uris = by_word.setdefault(word, {}).setdefault(c["feature"], [])
            if c["uri"] not in uris:
                uris.append(c["uri"])

    groups: list[dict] = []   # {"kind", "words", "req", "mains": [each word's places, for the exception]}
    for word, req in by_word.items():
        kind = _kind(req)
        group = next((g for g in groups if g["kind"] == kind
                      and not (kind == "place"
                               and any(_within_each_other(req[kind], m, hierarchy) for m in g["mains"]))),
                     None)
        if group is None:
            groups.append({"kind": kind, "words": [word], "mains": [req[kind]],
                           "req": {f: list(uris) for f, uris in req.items()}})
            continue
        group["words"].append(word)
        group["mains"].append(req[kind])
        for f, uris in req.items():
            merged = group["req"].setdefault(f, [])
            merged.extend(u for u in uris if u not in merged)
    return groups


def _kind(req: dict[str, list[str]]) -> str:
    """The feature most of a word's concepts have; on a tie, type before place before material."""
    order = list(_EXPANDED_PATTERNS)
    return max(req, key=lambda f: (len(req[f]), -order.index(f)))


def _within_each_other(a: list[str], b: list[str], hierarchy) -> bool:
    """Whether a concept of a is one of b's or below one of them, or the
    other way round. Without a hierarchy: never."""
    if hierarchy is None:
        return False
    below_a, below_b = set(hierarchy.expand(a)), set(hierarchy.expand(b))
    return any(u in below_b for u in a) or any(u in below_a for u in b)


def requirement_blocks(reqs: list[dict[str, list[str]]], patterns: dict = _EXPANDED_PATTERNS) -> list[str]:
    """
    One required graph pattern per requirement ({feature: [concepts]}):
    the feature's pattern, or the UNION of them when the requirement has
    several features. The concepts are listed as given (already expanded,
    with the default patterns). Also used by the text query.
    """
    blocks = []
    for n, req in enumerate(reqs):
        parts = [patterns[f].format(uri_values=_values(uris), n=n) for f, uris in req.items() if uris]
        if len(parts) == 1:
            blocks.append(parts[0])
        elif parts:
            blocks.append("{\n      " + "\n      } UNION {\n      ".join(parts) + "\n      }")
    return blocks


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

    def theme_query(self, themes: list[dict], limit: int | None = None, places: list | None = None) -> str:
        """
        The find query for the objects that depict one of these themes or a
        theme below it. places: the place requirements of your search
        (theme_places), each [place URIs]: the object must also be made in
        one of each requirement's places or below, or show one in a picture
        (_THEME_PLACE). Without places, the whole collection.
        """
        uris = [t["uri"] for t in themes]
        if self._hierarchy is None:
            pattern = f"VALUES ?chosenTheme {{ {_values(uris)} }}\n      ?chosenTheme skos:narrower* ?theme ."
        else:
            pattern = f"VALUES ?theme {{ {_values(self._hierarchy.expand(uris))} }}"
        blocks = []
        for n, place_uris in enumerate(places or []):
            if self._hierarchy is None:
                values = (f"VALUES ?chosenThemePlace{n} {{ {_values(place_uris)} }}\n"
                          f"      ?chosenThemePlace{n} skos:narrower* ?themePlace{n} .")
            else:
                values = f"VALUES ?themePlace{n} {{ {_values(self._hierarchy.expand(place_uris))} }}"
            blocks.append(_THEME_PLACE.format(values=values, n=n))
        return _DEPICTS_TEMPLATE.format(themes=pattern, places="".join(blocks),
                                        limit=limit if limit is not None else self.limit)

    def theme_places(self, concepts: list) -> list[list[str]]:
        """The place requirements the theme query keeps to (place_requirements)."""
        return place_requirements(concepts, self._hierarchy)

    def theme_place_words(self, concepts: list) -> list[str]:
        """The keyword words of those places (place_words)."""
        return place_words(concepts, self._hierarchy)

    def searched_requirements(self, concepts: list) -> list[dict[str, list[str]]]:
        """The find query's requirements [{feature: [concept URIs]}], kept by
        the search session to hide objects when a concept chip is removed
        (modules/concept_removal.py)."""
        return list(requirements(concepts, self._hierarchy).values())

    def match_concepts(self, nl_query: str) -> list:
        """The matched concepts that have a label: the concept chips (grouped
        by the keyword words that matched them) and the "searched" values in
        the page's feature stats."""
        return [
            {"label": c["label"], "uri": c["uri"], "feature": c["feature"], "words": c.get("words", [])}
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
        """The find query for nl_query, without the concept URIs in
        context["excluded"] (removed by the curator); ValueError when no
        concept is left."""
        excluded = set((context or {}).get("excluded") or ())
        concepts = [c for c in self.concepts(nl_query) if c["uri"] not in excluded]
        if not concepts:
            raise ValueError(
                f"No concepts matched {nl_query!r}. "
                "Try different or simpler keywords."
            )
        reqs = requirements(concepts, self._hierarchy)
        if not reqs:
            raise ValueError(
                f"{nl_query!r} matched only themes (such as funerals or family), "
                "not an object type, place or material, and no object found depicts "
                "them. Add a place or material: the themes are then also looked up "
                "as words in the records of that place."
            )
        return self.query_for(list(reqs.values()))

    def query_for(self, reqs: list[dict[str, list[str]]], limit: int | None = None) -> str:
        """
        The find query for requirements [{feature: [concept URIs]}] (one per
        keyword word, see requirements()): each concept matches itself and
        everything below it. With a hierarchy the concepts are expanded here;
        without one the endpoint walks skos:narrower*.
        """
        if self._hierarchy is None:
            return self._fill(requirement_blocks(reqs, _PATH_PATTERNS), limit)
        return self.query_for_expanded(
            [{f: self._hierarchy.expand(uris) for f, uris in req.items()} for req in reqs], limit)

    def query_for_expanded(self, reqs: list[dict[str, list[str]]], limit: int | None = None) -> str:
        """The find query for requirements [{feature: [every concept to match]}], nothing expanded."""
        return self._fill(requirement_blocks(reqs), limit)

    def _fill(self, parts: list[str], limit: int | None) -> str:
        # One required block per requirement → every requirement must hold.
        return _SELECT_TEMPLATE.format(
            required_pattern="\n      ".join(parts),
            limit=limit if limit is not None else self.limit,
        )


def _values(uris: list[str]) -> str:
    return " ".join(f"<{u}>" for u in uris)
