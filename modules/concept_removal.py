"""
Removing a concept chip — without searching again.

The curator can remove a matched concept that the search should not have
used, such as a stray match (*masker* also matches *maskers (transparanten)*,
a mask used on photographic transparencies). The objects that came into the
pool *only* through that concept are then hidden; nothing is queried again.

Hiding can only take objects away, never add them. So a removal must only
narrow the search, which holds when:
  - each keyword word keeps at least one concept: the last concept left for
    a word cannot be removed (removing it would drop the word from the
    search, which makes it wider). To search without the word, the curator
    removes it from the keywords;
  - the requirements stay as they were when the search ran: removing
    concepts never changes a word's kind, so never merges two words into an
    either/or (modules/query_generation/concept_query.py requirements()).
Themes are not removable: the pool does not record what an object depicts.

What each query asked for is kept per source as *requirements*: a list of
requirements, each a list of terms {uri, feature, from}. A term is the concept
the query asked for (with everything below it) and `from` the searched
concepts it stands for: for your search a concept stands for itself; for a
broader alternative a parent stands for the concepts that climbed to it. A
term is gone once everything in its `from` is removed.

An object is hidden when every query that found it now fails it: for some
requirement, the object has a type, place or material below a gone term and
none below the terms left. Queries without requirements (the theme query)
never fail an object.
"""

SEARCHED_FEATURES = ("type", "place", "material")


def _words(concept: dict) -> list[str]:
    return concept.get("words") or [concept["feature"]]


def removable(concepts: list, removed) -> set[str]:
    """The URIs of the concepts that can be removed now: a type, place or
    material, not removed yet, and not the last one left for any of its
    keyword words."""
    removed = set(removed)
    left: dict[str, int] = {}
    for c in concepts:
        if c["feature"] in SEARCHED_FEATURES and c["uri"] not in removed:
            for w in _words(c):
                left[w] = left.get(w, 0) + 1
    return {c["uri"] for c in concepts
            if c["feature"] in SEARCHED_FEATURES and c["uri"] not in removed
            and all(left[w] >= 2 for w in _words(c))}


def concept_states(concepts: list, removed) -> list[dict]:
    """The concepts for the page, each with "removed" and "removable"."""
    removed = set(removed)
    can = removable(concepts, removed)
    return [{**c, "removed": c["uri"] in removed, "removable": c["uri"] in can} for c in concepts]


def terms(reqs: dict) -> list[list[dict]]:
    """Requirements {key: {feature: [concept URIs]}} (requirements()) as term
    lists, each concept standing for itself."""
    return [[{"uri": u, "feature": f, "from": [u]} for f, uris in req.items() for u in uris]
            for req in reqs.values()]


def hidden_ids(items, checks: dict, removed, hierarchy) -> set[str]:
    """
    The ids of the items that came in only through removed concepts.
    items: pool items, each with "sources" (the ids of the queries that found
    it) and "properties" {type_uris, place_uris, material_uris}; checks:
    {source id: requirements as term lists}; hierarchy: narrower_closure(uri).
    """
    removed = set(removed)
    if not removed:
        return set()
    failing: dict[str, list[tuple[dict, dict]]] = {}
    for source_id, reqs in (checks or {}).items():
        for req in reqs:
            gone = [t for t in req if set(t["from"]) <= removed]
            if gone:
                left = [t for t in req if not set(t["from"]) <= removed]
                failing.setdefault(source_id, []).append((_below(gone, hierarchy), _below(left, hierarchy)))

    def fails(item, source_id):
        props = item.get("properties") or {}
        for gone, left in failing.get(source_id, []):
            through_gone = any(u in gone.get(f, ()) for f in gone for u in props.get(f"{f}_uris") or [])
            still = any(u in left.get(f, ()) for f in left for u in props.get(f"{f}_uris") or [])
            if through_gone and not still:
                return True
        return False

    return {item["id"] for item in items
            if item.get("sources") and all(fails(item, s) for s in item["sources"])}


def _below(term_list: list, hierarchy) -> dict[str, set]:
    """{feature: every concept at or below the terms of that feature}."""
    out: dict[str, set] = {}
    for t in term_list:
        out.setdefault(t["feature"], set()).update(hierarchy.narrower_closure(t["uri"]))
    return out
