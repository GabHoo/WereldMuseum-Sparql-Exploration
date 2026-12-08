"""
WordsInRecords — the text query (TEXT_QUERY=words): the curator's keywords
looked up as words in the objects' titles and descriptions, within the
searched places and materials. README.md in this folder explains why.

"amuletten, Suriname" gives
    constraint  place = Suriname (and every place below it)
    words       amulet          ("amuletten" without its plural ending)
    finds       objects from Suriname whose title or description mentions an
                amulet, whatever their type: e.g. white clay "used to anoint
                amulets", typed as a magical object, not as an amulet.

Steps:
  1. Split the keywords into words (modules/words.py) and match each word on
     its own with the ConceptMatcher. A word whose concepts are mostly
     places or materials is a *constraint*; every other word, whether it
     matched type concepts or nothing at all, is a *word to look for*.
  2. No word to look for: no text query. No constraint: the query would
     read the text of the whole collection (~40 s, whatever the words), so
     only the words that are not in the thesaurus are looked up there, at a
     word start ("afgunst": 54 objects in 37 s; at a word start, because
     "angst" anywhere would also find 2,977 objects with "vangst" or
     "ontvangst"); without such words, no text query.
  3. The query: the constraint words as q0 asks for them (each word, or
     words of the same kind together, is a requirement: "Suriname, hout"
     wood AND Suriname, "Japan, China" either), their concepts expanded
     with every concept below them, AND a title or description
     matching any of the words' stems (modules/words.py: 5+ letters
     anywhere, shorter at a word start).

Configure via .env:
    TEXT_QUERY=words               # empty: no text query
    TEXT_QUERY_FIELDS=title,description   # Artifact fields to search in
    TEXT_QUERY_LIMIT=1000          # default POOL_LIMIT
"""
import json
import logging
import pathlib

from modules.alternative_queries.base import MAIN_SIDE, Source
from modules.query_generation.concept_query import requirement_blocks, requirements
from modules.text_query.base import TEXT, TextQuery
from modules.words import regex_for, split_words, stem

log = logging.getLogger(__name__)

CONSTRAINT_FEATURES = ("place", "material")

_QUERY = """{prefixes}
SELECT DISTINCT ?artifact WHERE {{
  {constraints}
  {texts}
  FILTER(REGEX(STR(?value), "{regex}", "i"))
}}
LIMIT {limit}
"""


class WordsInRecords(TextQuery):
    def __init__(self, matcher, hierarchy, knowledge_base, fields_file: str,
                 fields: tuple = ("title", "description"), limit: int = 1000):
        spec = json.loads(pathlib.Path(fields_file).read_text(encoding="utf-8"))
        missing = [f for f in fields if f not in spec["fields"]]
        if missing:
            raise ValueError(f"TEXT_QUERY_FIELDS {missing} are not in {fields_file}")
        self._matcher = matcher            # ConceptMatcher
        self._hierarchy = hierarchy        # ConceptHierarchy
        self._kb = knowledge_base
        self._prefixes = "\n".join(f"PREFIX {p}: <{uri}>" for p, uri in spec.get("prefixes", {}).items())
        # Each pattern binds ?value to one text of ?artifact (artifact_fields.json).
        self._text_patterns = [spec["fields"][f] for f in fields]
        self.limit = limit

    def _concepts(self, word: str, excluded) -> list:
        """The word's concepts, without the ones the curator removed by
        searching again (excluded concept URIs)."""
        return [c for c in self._matcher.match(word) if c["uri"] not in excluded]

    def split(self, keywords: str, excluded=()) -> tuple[list, list]:
        """
        (words to look for, constraint concepts). A word is a constraint when
        at least half of the concepts it matches are places or materials:
        "Oceanië" (a place) is a constraint; "rouw" (types such as
        rouwritueel) and "grief" (nothing) are words. Words come back as
        stems, without duplicates; constraints as [{uri, label, feature,
        words}], each with the word it constrains for. Excluded concepts
        don't count.
        """
        excluded = set(excluded or ())
        words, constraints = [], []
        for word in split_words(keywords):
            concepts = self._concepts(word, excluded)
            kept = [c for c in concepts if c["feature"] in CONSTRAINT_FEATURES]
            if concepts and 2 * len(kept) >= len(concepts):
                constraints.extend({**c, "words": [word]} for c in kept)
            else:
                words.append(stem(word))
        return list(dict.fromkeys(words)), constraints

    def query(self, words: list, constraints: list) -> str:
        """The find query: every constraint word (its concepts expanded) AND a text matching any word."""
        reqs = [{f: self._hierarchy.expand(uris) for f, uris in req.items()}
                for req in requirements(constraints, self._hierarchy).values()]
        return _QUERY.format(
            prefixes=self._prefixes,
            constraints="\n  ".join(requirement_blocks(reqs)),
            texts="\n  UNION\n  ".join("{ " + p + " }" for p in self._text_patterns),
            regex=regex_for(words),
            limit=self.limit,
        )

    def unknown_words(self, keywords: str, excluded=()) -> list[str]:
        """The stems of the keyword words that have no concept: they matched
        nothing ("afgunst"), or the curator removed all of them ("angst"
        without its five strays)."""
        excluded = set(excluded or ())
        return list(dict.fromkeys(stem(w) for w in split_words(keywords) if not self._concepts(w, excluded)))

    def whole_collection_words(self, keywords: str, excluded=()) -> list[str]:
        """The words generate() looks up in every record of the collection
        (step 2): the unknown words, when there is no place or material to
        search within. The page warns that this takes about 40 s."""
        words, constraints = self.split(keywords, excluded)
        return [] if not words or constraints else self.unknown_words(keywords, excluded)

    def generate(self, keywords: str, excluded=()) -> Source | None:
        try:
            words, constraints = self.split(keywords, excluded)
            whole = [] if not words or constraints else self.unknown_words(keywords, excluded)
            if not words or not (constraints or whole):
                log.info("No text query for %r: %s", keywords,
                         "no word to look for" if not words else "no place or material to search within")
                return None
            sparql = self.query(words, constraints) if constraints else self.query_everywhere(whole)
            rows = self._kb.execute(sparql)
        except Exception:
            log.exception("Text query for %r failed; skipped", keywords)
            return None
        ids = list(dict.fromkeys(r["artifact"] for r in rows if r.get("artifact")))
        if whole:
            return Source(id=TEXT, label=f"your words in every record: {', '.join(whole)}", sparql=sparql,
                          ids=ids, side=MAIN_SIDE, detail={"words": whole, "whole_collection": True})
        return Source(
            id=TEXT,
            label=f"your words in the records: {', '.join(words)}",
            sparql=sparql,
            ids=ids,
            side=MAIN_SIDE,
            concepts=[{"uri": c["uri"], "label": c["label"]} for c in constraints],
            detail={"words": words},
        )

    def query_everywhere(self, words: list) -> str:
        """The find query over the whole collection: a title or description
        with one of the words at a word start (step 2)."""
        return _QUERY.format(
            prefixes=self._prefixes,
            constraints="",
            texts="\n  UNION\n  ".join("{ " + p + " }" for p in self._text_patterns),
            regex=regex_for(words, word_start=True),
            limit=self.limit,
        )

    def explain_skip(self, keywords: str, excluded=()) -> str | None:
        """Why generate() gave None (see its steps): the words had no place or
        material to search within, or the query failed."""
        try:
            words, constraints = self.split(keywords, excluded)
        except Exception:
            return "Looking up your words in the records failed."
        if not words:
            return None   # every keyword is a place or material: nothing to look up
        whole = [] if constraints else self.unknown_words(keywords, excluded)
        if whole:
            return (f"Looking up {', '.join(whole)} in every record of the collection failed "
                    "(the collection gives up after about a minute); try again, or add a place or material.")
        if not constraints:
            return (f"Your words ({', '.join(words)}) were not looked up in the records: "
                    "add a place or material to search within.")
        return "Looking up your words in the records failed; try again."
