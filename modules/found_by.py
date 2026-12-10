"""
Why a card is in your feed: the keywords that brought it in, and through what.

The page shows this on every card, in place of the query's name. Whichever
query found an object, it gets:

  - concepts: the matched concepts the object is catalogued under: its type,
    place or material is the concept or a concept below it, or its picture
    depicts the theme or one below it. Each with the keyword words that
    matched the concept, and the object's own value when it sits below the
    concept:
        kris, Java  →  kris: kristal (loodglas)      (a stray, removable with ×)
                       java: Jawa, its place Midden-Java
        hope        →  hope: merawanhout             (through its other name, Hopea)
        slavernij   →  slavernij: kolonialisme en slavernij, its picture
                       shows leven en werken als tot slaafgemaakte
  - words: the words the text query looked up (modules/text_query/) that
    its title or description uses, under the same rule, with the text
    around the first one:
        angst       →  "angst" in its description: …uit angst voor…

Removed and excluded concepts are not given: excluded ones here, removed
ones by the page, which leaves them out (modules/concept_removal.py).
"""
import re

from modules.words import split_words, stem, word_pattern

# The object's field that holds each feature's concepts.
FIELDS = {"type": "type_uris", "place": "place_uris", "material": "material_uris", "context": "depicts_uris"}
SNIPPET = 50   # characters of text on each side of the word


def found_by(items: list, concepts: list, text_source: dict | None, hierarchy, keywords: str) -> None:
    """
    Set item["found_by"] = {"concepts": [...], "words": [...]} on every item
    (module docstring).
    concepts    : the matched concepts the search used [{uri, label, feature, words}]
    text_source : the text query's summary ({words, whole_collection?}), or None
    hierarchy   : narrower_closure(uri) and label(uri) (modules/concept_hierarchy.py)
    """
    below: dict[tuple[str, str], list[dict]] = {}   # (field, uri at or below) → the matched concepts
    for c in concepts:
        field = FIELDS.get(c["feature"])
        if field:
            for uri in hierarchy.narrower_closure(c["uri"]):
                below.setdefault((field, uri), []).append(c)
    patterns = _patterns(text_source, keywords)
    for item in items:
        item["found_by"] = {"concepts": _concepts(item, below, hierarchy), "words": _words(item, patterns)}


def _concepts(item: dict, below: dict, hierarchy) -> list[dict]:
    props = item.get("properties") or {}
    found: dict[str, dict] = {}
    for field in FIELDS.values():
        for uri in props.get(field) or []:
            for c in below.get((field, uri), []):
                entry = found.setdefault(c["uri"], {"uri": c["uri"], "label": c["label"], "feature": c["feature"],
                                                    "words": c.get("words") or [], "own": []})
                if uri != c["uri"]:
                    own = hierarchy.label(uri)
                    if own and own not in entry["own"] and own != c["label"]:
                        entry["own"].append(own)
    return list(found.values())


def _patterns(text_source: dict | None, keywords: str) -> list[tuple[str, object]]:
    """[(the keyword word as typed, its pattern)] for the words the text query
    looked up: stems, at a word start for the whole collection."""
    if not text_source or not text_source.get("words"):
        return []
    typed = {}
    for w in split_words(keywords):
        typed.setdefault(stem(w), w)
    word_start = bool(text_source.get("whole_collection"))
    return [(typed.get(s, s), word_pattern(s, word_start)) for s in text_source["words"]]


def _words(item: dict, patterns: list) -> list[dict]:
    """[{word, field, before, match, after}]: each word's first use, in its
    title, else its description."""
    if not patterns:
        return []
    props = item.get("properties") or {}
    texts = [("title", item.get("title") or props.get("title") or "")]
    texts += [("description", d) for d in props.get("description") or [] if isinstance(d, str)]
    out = []
    for word, pattern in patterns:
        for field, text in texts:
            m = pattern.search(text)
            if m:
                out.append({"word": word, "field": field, **_snippet(text, m.start(), m.end())})
                break
    return out


def _snippet(text: str, start: int, end: int) -> dict:
    """The text around [start, end): the match itself, and up to SNIPPET
    characters on each side, cut at a space and marked with … when cut."""
    a, b = max(0, start - SNIPPET), min(len(text), end + SNIPPET)
    if a > 0:
        space = text.find(" ", a, start)
        a = space + 1 if space != -1 else a
    if b < len(text):
        space = text.rfind(" ", end, b)
        b = space if space != -1 else b
    one_line = lambda s: re.sub(r"\s+", " ", s)   # line breaks as spaces, the spaces around the word kept
    return {"before": ("…" if a > 0 else "") + one_line(text[a:start]),
            "match": text[start:end],
            "after": one_line(text[end:b]) + ("…" if b < len(text) else "")}
