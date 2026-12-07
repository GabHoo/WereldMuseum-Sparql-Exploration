"""
ThesaurusMatcher — maps free-text keywords to thesaurus concept URIs.

Algorithm (from the original KeywordMatching; see README.md in this folder):
  1. Split the prompt into words, drop filler words (modules/words.py).
  2. For each word, collect every concept with a label that contains it: a
     word of 5+ letters anywhere in the label, a shorter word only at the
     start of a word in it (so "rouw" no longer matches "vrouwen").
  3. Collapse each word's matches to a coherent superconcept by walking the
     `broad` column upward while two or more matches share a parent. A
     concept whose label *is* the word is kept as well, unless a kept
     concept already contains it: "japan" keeps Japan, not only the
     "Japanse stijlen en perioden" its partial matches collapse to.
  4. Classify each resulting URI into a feature dimension by walking up
     the thesaurus files to its top-level category: type, place, material,
     or context (themes). Only a concept that is not in the files is looked
     up on the endpoint (skos:broader*).

Configure via .env:
    CONCEPT_MATCHER=thesaurus
    KEYWORD_MATCHING_THESAURUS_FILES=path/to/t1.csv,path/to/t2.csv,...
    SPARQL_ENDPOINT_URL=...   (step 4, only for concepts not in the files)

The thesaurus CSV format is graph-agnostic: columns
concept, prefLabel, broad, altLabels (altLabels separated by " | ").
"""
import csv
import pathlib

from modules.base import ConceptMatcher
from modules.words import split_words, word_matcher


_ANCESTOR_QUERY = """
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
SELECT ?label WHERE {{
  <{uri}> skos:broader* ?ancestor .
  ?ancestor skos:prefLabel ?label .
}}
"""

# Top-level thesaurus category label → feature key used in query feature dicts.
# Match is case-insensitive substring so minor label variations don't break it.
_CATEGORY_FEATURE_MAP = {
    "objecttrefwoord":       "type",
    "culturele herkomst":    "place",
    "geografische herkomst": "place",
    "materiaal en techniek": "material",
    # Themes such as begrafenis, rouwritueel, familie. Objects never have them
    # as their type (only as what they depict, crm:P138_represents), so the
    # find queries ignore them and the text query looks them up as words.
    "functie en context":    "context",
}

_DEFAULT_FEATURE = "type"  # when the endpoint is unset or the lookup fails


def _load_thesaurus(*paths: str) -> dict:
    """
    Load thesaurus CSV files into a dict keyed by concept URI:
    {uri: {"parent": uri, "parents": [uri, …], "labels": [preferred, *alternative]}}.
    A concept with several parents has one row per parent: "parents" holds
    them all (for walking the hierarchy), "parent" the last one (for the
    collapse in step 3, as before). Missing files are silently skipped.
    """
    result = {}
    for path in paths:
        p = pathlib.Path(path)
        if not p.exists():
            continue
        with open(p, encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                uri = row["concept"]
                parent = row.get("broad", "") or ""
                labels = [row["prefLabel"]]
                for alt in row.get("altLabels", "").split(" | "):
                    if alt.strip():
                        labels.append(alt.strip())
                parents = result[uri]["parents"] if uri in result else []
                if parent and parent not in parents:
                    parents.append(parent)
                result[uri] = {"parent": parent, "parents": parents, "labels": labels}
    return result


def _local_feature(uri: str, thesaurus: dict) -> str | None:
    """
    The feature of uri from the thesaurus files alone: walk up through every
    parent to the top concepts (those with no parent in the files: for the
    Wereld Museum, the five categories) and read the feature from a top
    concept's label. Only the top's label counts: a theme like "uiting van
    culturele herkomst" names a place category in its own label. None when
    uri is not in the files or its top is no known category.
    """
    seen, todo = set(), [uri]
    while todo:
        current = todo.pop(0)
        if current in seen or current not in thesaurus:
            continue
        seen.add(current)
        above = [p for p in thesaurus[current]["parents"] if p in thesaurus]
        if not above:   # a top concept
            label = thesaurus[current]["labels"][0].lower()
            for cat_label, feature_key in _CATEGORY_FEATURE_MAP.items():
                if cat_label in label:
                    return feature_key
        todo.extend(above)
    return None


def _get_coherent_superconcept(concepts: list, thesaurus: dict) -> set:
    """
    Generalise the concepts one word matched to their common ancestor(s).

    Each round replaces the set by the parents that two or more of its
    concepts share; a concept whose parent no other concept shares drops out.
    Stops when one concept is left or no parent is shared. E.g. "masker"
    matches many mask concepts, which collapse to "maskers (kleding)".
    Returns the original set if no two concepts share a parent.
    """
    frontier = set(concepts)
    while len(frontier) > 1:
        parents: dict[str, int] = {}
        for concept in frontier:
            parent = thesaurus.get(concept, {}).get("parent", "")
            if parent:
                parents[parent] = parents.get(parent, 0) + 1
        shared = {uri for uri, count in parents.items() if count > 1}
        if not shared:
            break
        frontier = shared
    return frontier


def _exact_matches(word: str, matches: list, thesaurus: dict) -> list:
    """The matches with a label (preferred or alternative) that is the word
    itself, case ignored: "japan" → Japan, not "Japanse stijlen en perioden"."""
    return [uri for uri in matches
            if any(label.strip().lower() == word for label in thesaurus[uri]["labels"])]


def _within(uri: str, kept: set, thesaurus: dict) -> bool:
    """Whether uri is one of `kept` or below one of them (the `broad` column)."""
    seen = set()
    while uri and uri not in seen:
        if uri in kept:
            return True
        seen.add(uri)
        uri = thesaurus.get(uri, {}).get("parent", "")
    return False


def _prompt_to_uris(prompt: str, thesaurus: dict) -> set:
    """
    Split the prompt into words, skip filler words, match each against thesaurus
    labels, and return a set of concept URIs — collapsed to coherent superconcepts
    where possible.

    A word matches a label that *contains* it (modules/words.py: anywhere
    for 5+ letters, at a word start for shorter words), not the other way
    round, and words are not lemmatised: "houten" (wooden) matches labels
    containing "houten", not the material "hout".
    """
    overall: set = set()
    for word in split_words(prompt):
        found = word_matcher(word)
        matches = [
            uri for uri, entry in thesaurus.items()
            if any(found(label) for label in entry["labels"])
        ]
        if matches:
            kept = _get_coherent_superconcept(matches, thesaurus) or set(matches)
            # The collapse keeps only parents that two or more matches share,
            # so it can drop the concept the word names: "japan" collapsed to
            # "Japanse stijlen en perioden" alone, "bali" to "Bali: regionaal"
            # (Bali's regions, not Bali). The word's own concept stays, unless
            # it is already below a kept one ("goud" in "goud en goudlegering").
            exact = [uri for uri in _exact_matches(word, matches, thesaurus)
                     if not _within(uri, kept, thesaurus)]
            overall.update(kept, exact)
    return overall


class ThesaurusMatcher(ConceptMatcher):
    """Keyword → thesaurus concepts, by label substring match (see the module docstring)."""

    def __init__(self, thesaurus_files: list = None, sparql_endpoint_url: str = "", timeout: float = 60):
        self._thesaurus = _load_thesaurus(*(thesaurus_files or []))
        self._endpoint_url = sparql_endpoint_url
        self._timeout = timeout
        self._feature_cache: dict[str, str] = {}

    @property
    def thesaurus(self) -> dict:
        """The loaded files, {uri: {parent, parents, labels}}; shared with the ConceptHierarchy."""
        return self._thesaurus

    def match(self, nl_query: str) -> list:
        uris = sorted(_prompt_to_uris(nl_query, self._thesaurus))
        return [
            {
                "uri":     uri,
                "label":   self._thesaurus[uri]["labels"][0] if uri in self._thesaurus else None,
                "feature": self._feature_for(uri),
            }
            for uri in uris
        ]

    def _feature_for(self, uri: str) -> str:
        """Which top-level category owns this concept: from the files, or
        (for a concept not in them) by walking skos:broader* on the endpoint."""
        if uri in self._feature_cache:
            return self._feature_cache[uri]
        key = _local_feature(uri, self._thesaurus)
        if key is not None:
            self._feature_cache[uri] = key
            return key
        key = _DEFAULT_FEATURE
        if self._endpoint_url:
            try:
                from SPARQLWrapper import SPARQLWrapper, JSON
                sparql = SPARQLWrapper(self._endpoint_url)
                sparql.setQuery(_ANCESTOR_QUERY.format(uri=uri))
                sparql.setReturnFormat(JSON)
                sparql.setTimeout(self._timeout)
                results = sparql.query().convert()
                # One row per ancestor label. The first label that names a
                # top-level category decides; the for/else breaks out of both
                # loops on that first hit.
                for binding in results["results"]["bindings"]:
                    label_lower = binding["label"]["value"].lower()
                    for cat_label, feature_key in _CATEGORY_FEATURE_MAP.items():
                        if cat_label in label_lower:
                            key = feature_key
                            break
                    else:
                        continue
                    break
            except Exception:
                return key   # endpoint unreachable or too slow: _DEFAULT_FEATURE, not cached, so the next search asks again
        self._feature_cache[uri] = key
        return key


if __name__ == "__main__":
    import os
    import sys
    from dotenv import load_dotenv
    load_dotenv()

    files = sys.argv[1:] or [
        "collections/wereld_museum/thesaurus1.csv",
        "collections/wereld_museum/thesaurus2.csv",
        "collections/wereld_museum/thesaurus3.csv",
    ]
    endpoint_url = os.getenv("SPARQL_ENDPOINT_URL", "")
    matcher = ThesaurusMatcher(thesaurus_files=files, sparql_endpoint_url=endpoint_url)
    print(f"Loaded {len(matcher._thesaurus)} concepts from {len(files)} file(s).")
    if endpoint_url:
        print(f"Feature classification enabled ({endpoint_url})")
    else:
        print("Feature classification disabled (set SPARQL_ENDPOINT_URL in .env to enable)")
    print()
    try:
        while True:
            prompt = input("Query: ").strip()
            if not prompt:
                continue
            concepts = matcher.match(prompt)
            if concepts:
                print(f"  matched concepts ({len(concepts)}):")
                for c in concepts:
                    print(f"    {str(c['label']):40s}  {c['feature']:10s}  {c['uri']}")
            else:
                print("  → no matches")
            print()
    except KeyboardInterrupt:
        pass
