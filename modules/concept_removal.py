"""
Removing a concept chip: by hiding objects, or by searching again.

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

The last concept left for a keyword word is removed by searching again,
without it (*excluded*): the word then no longer narrows the search, which
makes it wider, and hiding can't add objects. A word left without concepts
is looked up in the records, like a word that matched nothing ("angst"
without its five strays: in every record, when there is no place or
material). Putting an excluded concept back searches again too.

After the search, themes can't be removed (yet; before it, the page's concept
check can leave any concept out): hiding by theme would use what each object
depicts (depicts_uris, fetched since 10 December 2026 for the cards'
reasons, modules/found_by.py).
"""

SEARCHED_FEATURES = ("type", "place", "material")


def _words(concept: dict) -> list[str]:
    return concept.get("words") or [concept["feature"]]


def _left_per_word(concepts: list, gone: set) -> dict[str, int]:
    left: dict[str, int] = {}
    for c in concepts:
        if c["feature"] in SEARCHED_FEATURES and c["uri"] not in gone:
            for w in _words(c):
                left[w] = left.get(w, 0) + 1
    return left


def removable(concepts: list, gone) -> set[str]:
    """The URIs of the concepts that can be removed by hiding: a type, place
    or material, not removed or excluded yet (gone), and not the last one
    left for any of its keyword words."""
    gone = set(gone)
    left = _left_per_word(concepts, gone)
    return {c["uri"] for c in concepts
            if c["feature"] in SEARCHED_FEATURES and c["uri"] not in gone
            and all(left[w] >= 2 for w in _words(c))}


def last_ones(concepts: list, gone) -> set[str]:
    """The URIs of the concepts that are the last one left for one of their
    keyword words: removing them means searching again."""
    gone = set(gone)
    left = _left_per_word(concepts, gone)
    return {c["uri"] for c in concepts
            if c["feature"] in SEARCHED_FEATURES and c["uri"] not in gone
            and any(left[w] < 2 for w in _words(c))}


def without(concepts: list, excluded) -> list:
    """The concepts the search uses: all but the excluded ones."""
    excluded = set(excluded or ())
    return [c for c in concepts if c["uri"] not in excluded]


def concept_states(concepts: list, removed, excluded=()) -> list[dict]:
    """The concepts for the page, each with
      removed   : left out, by hiding (removed) or by searching again (excluded)
      excluded  : left out of the search's queries; putting it back searches again
      removable : can be removed by hiding its objects
      last      : the last one left for its keyword: removing it searches again"""
    excluded = set(excluded or ())
    gone = set(removed) | excluded
    can, last = removable(concepts, gone), last_ones(concepts, gone)
    return [{**c, "removed": c["uri"] in gone, "excluded": c["uri"] in excluded,
             "removable": c["uri"] in can, "last": c["uri"] in last} for c in concepts]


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
