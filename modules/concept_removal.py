"""
Removing a concept chip — without searching again.

The curator can remove a matched concept, such as a stray match (*kris* also
matches *kristal (loodglas)*, crystal glass). The objects catalogued under it
are then hidden; no query is run or changed.

An object is hidden when its type, place or material is the removed concept
or below it, and it is catalogued under no other concept of the same keyword
(of the same requirement of your search: words of the same kind share one,
concept_query.requirements()), whichever query found it:
  - *kris, Java* without *kristal*: a crystal glass from Java goes, also when
    the text query found it through the word "kris" in "kristal"; a kris hilt
    of crystal glass stays, it is also catalogued as a kris hilt;
  - *masker, hoofdtooi* without *maskers (beeldhouwwerk)*: a sculpted mask
    that is also a headdress stays.
Only the concepts count, not the queries: what a broader alternative found
by climbing from a removed concept (its siblings) stays.

Two concepts can't be removed:
  - the last concept left for a keyword word: the search would hide nearly
    everything it asked for that word. To search without the word, the
    curator takes it out of the keywords and searches again;
  - themes: the pool does not record what an object depicts.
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


def hidden_ids(items, searched: list, removed, hierarchy) -> set[str]:
    """
    The ids of the items catalogued under a removed concept and under no
    other concept of the same requirement (module docstring).
    items: pool items with "properties" {type_uris, place_uris, material_uris};
    searched: your search's requirements [{feature: [concept URIs]}]
    (requirements(), as the search ran); hierarchy: narrower_closure(uri).
    """
    removed = set(removed)
    if not removed:
        return set()
    pairs = []   # per requirement with a removed concept: (below the removed ones, below the others)
    for req in searched or []:
        gone = [(f, u) for f, uris in req.items() for u in uris if u in removed]
        if gone:
            left = [(f, u) for f, uris in req.items() for u in uris if u not in removed]
            pairs.append((_below(gone, hierarchy), _below(left, hierarchy)))

    def catalogued_only_under_removed(item):
        props = item.get("properties") or {}
        for gone, left in pairs:
            under_gone = any(u in gone[f] for f in gone for u in props.get(f"{f}_uris") or [])
            under_left = any(u in left[f] for f in left for u in props.get(f"{f}_uris") or [])
            if under_gone and not under_left:
                return True
        return False

    return {item["id"] for item in items if catalogued_only_under_removed(item)}


def _below(concepts: list[tuple[str, str]], hierarchy) -> dict[str, set]:
    """{feature: every concept at or below the given (feature, uri) concepts}."""
    out: dict[str, set] = {}
    for feature, uri in concepts:
        out.setdefault(feature, set()).update(hierarchy.narrower_closure(uri))
    return out
