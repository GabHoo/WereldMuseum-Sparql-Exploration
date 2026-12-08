"""
ThesaurusMatcher — maps free-text keywords to thesaurus concept URIs.

Algorithm (from the original KeywordMatching; see README.md in this folder):
  1. Split the prompt into words, drop filler words (modules/words.py).
  2. For each word, collect every concept with a label that contains it: a
     word of 5+ letters anywhere in the label, a shorter word only at the
     start of a word in it (so "rouw" no longer matches "vrouwen"). A word
     that begins no word in any of those labels is not in the thesaurus
     and gets no concepts: "angst" is only inside "visvangst",
     "ontvangstruimten" and "overgangstijd" (the text query then looks it
     up in the records).
  3. Keep every match. Only a match below another match of the same word is
     left out, because the one above covers it: the find queries search
     each concept and everything below it. "masker" gives "maskers
     (kleding)" (its dance masks, face masks, … are below it) next to
     "maskers (beeldhouwwerk)" and "gasmaskers". Nothing else is decided
     here: a stray match shows up as a concept the curator can see.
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
from modules.words import MIN_ANYWHERE, at_word_start, split_words, word_matcher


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
    chat's ThesaurusNeighbourhood). Missing files are silently skipped.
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


def _ancestors(uri: str, thesaurus: dict) -> set:
    """Every concept above uri in the files, through all its parents."""
    seen, todo = set(), list(thesaurus.get(uri, {}).get("parents", []))
    while todo:
        parent = todo.pop()
        if parent not in seen:
            seen.add(parent)
            todo.extend(thesaurus.get(parent, {}).get("parents", []))
    return seen


def _word_matches(word: str, thesaurus: dict) -> list:
    """
    Every concept with a label (preferred or alternative) that contains the
    word (modules/words.py: anywhere for 5+ letters, at a word start for
    shorter words), not the other way round. Words are not lemmatised:
    "houten" (wooden) matches labels containing "houten", not the material
    "hout".
    """
    found = word_matcher(word)
    return [uri for uri, entry in thesaurus.items() if any(found(label) for label in entry["labels"])]


def _umbrellas(matches: list, thesaurus: dict) -> list:
    """The matches that are not below another match (step 3): each one stands
    for itself and the matches below it."""
    matched = set(matches)
    return [uri for uri in matches if not (_ancestors(uri, thesaurus) & matched)]


def _matches_by_word(prompt: str, thesaurus: dict) -> dict:
    """{word: [concept URIs]} for every keyword word that matched something
    (steps 1–3), in the order the words were typed."""
    out: dict[str, list] = {}
    for word in split_words(prompt):
        if word not in out:
            matches = _word_matches(word, thesaurus)
            if matches and not _only_inside_words(word, matches, thesaurus):
                out[word] = _umbrellas(matches, thesaurus)
    return out


def _only_inside_words(word: str, matches: list, thesaurus: dict) -> bool:
    """Whether a word of 5+ letters begins no word in any matched label, so
    is not in the thesaurus: "angst" in "visvangst", "ontvangstruimten"."""
    return len(word) >= MIN_ANYWHERE and not any(
        at_word_start(word, label) for uri in matches for label in thesaurus[uri]["labels"])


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
        """Every concept the keywords matched (steps 1–4), each with the
        keyword words that matched it, which the find queries combine
        (requirements(), modules/query_generation/concept_query.py)."""
        words_of: dict[str, list] = {}
        for word, uris in _matches_by_word(nl_query, self._thesaurus).items():
            for uri in uris:
                words_of.setdefault(uri, []).append(word)
        return [
            {
                "uri":     uri,
                "label":   self._thesaurus[uri]["labels"][0] if uri in self._thesaurus else None,
                "feature": self._feature_for(uri),
                "words":   words_of[uri],
            }
            for uri in sorted(words_of)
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
                    print(f"    {', '.join(c['words']):12s}  {str(c['label']):40s}  {c['feature']:10s}  {c['uri']}")
            else:
                print("  → no matches")
            print()
    except KeyboardInterrupt:
        pass
