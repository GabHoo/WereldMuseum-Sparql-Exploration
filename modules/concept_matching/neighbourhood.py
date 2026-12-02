"""
ThesaurusNeighbourhood — the thesaurus terms around what the curator is
doing, as compact text for the chat assistant (modules/curation_assistant.py).

The thesaurus has ~23,000 concepts, far too many to send to a language
model, so the assistant gets only a neighbourhood:
  - the concepts in play: the search's matched concepts, then the types,
    places and materials of the kept objects, most frequent first;
  - for each: its broader term, a few narrower terms and a few related
    terms (other children of the same parent);
  - themes (Functie en Context) whose label matches a word of the
    description.
Every term is a preferred label, so a search the assistant builds from them
matches in the ThesaurusMatcher. Each concept's feature comes from its top
category in the CSV itself: no endpoint needed.

Grouping nodes such as "maskers naar vorm" (masks by form) are skipped: as
a keyword they would match nothing useful (README.md in this folder).

    ThesaurusNeighbourhood.from_files(*KEYWORD_MATCHING_THESAURUS_FILES)
        .describe(searched=[…uris], kept=[…uris], description="…")  →  text
"""
from collections import Counter, defaultdict

from modules.concept_matching.thesaurus_matcher import _CATEGORY_FEATURE_MAP, _load_thesaurus
from modules.words import split_words, stem, word_matcher

FEATURES = ("type", "place", "material", "context")
HEADINGS = {
    "type":     "Types",
    "place":    "Places and cultures",
    "material": "Materials and techniques",
    "context":  "Themes (no object has a theme as its type: use them as words, next to a place)",
}
PER_FEATURE = {"type": 4, "place": 3, "material": 3, "context": 3}   # concepts in play shown per feature
N_NARROWER, N_RELATED, N_DESCRIPTION_THEMES = 5, 6, 8

# Words of a description that say nothing about its subject (English and Dutch).
_GENERIC = {
    "about", "also", "been", "from", "have", "into", "over", "that", "their", "them", "there",
    "these", "they", "this", "those", "what", "when", "where", "which", "with", "were", "show",
    "shows", "exhibition", "object", "objects", "museum", "collection", "people", "through",
    "deze", "door", "maar", "naar", "over", "worden", "wordt", "werd", "zijn", "laten", "zien",
    "tentoonstelling", "objecten", "voorwerpen", "collectie", "mensen", "tussen",
    "life", "living", "today", "leven", "vandaag",
}


def _grouping(label: str) -> bool:
    """A node that only groups its children ("kleding naar functie")."""
    return " naar " in label


def _spread(items: list, n: int) -> list:
    """At most n items, evenly spread over the (sorted) list, so a long list
    is not cut off after the A's."""
    if len(items) <= n:
        return items
    return [items[round(i * (len(items) - 1) / (n - 1))] for i in range(n)] if n > 1 else items[:1]


class ThesaurusNeighbourhood:
    def __init__(self, thesaurus: dict):
        """thesaurus: {uri: {"parent": uri, "labels": [preferred, *alternative]}} (_load_thesaurus)."""
        self._t = thesaurus
        self._children: dict[str, list[str]] = defaultdict(list)
        for uri, entry in thesaurus.items():
            if entry["parent"]:
                self._children[entry["parent"]].append(uri)
        for kids in self._children.values():
            kids.sort(key=lambda u: self.label(u).lower())
        self._features: dict[str, str | None] = {}
        self._themes: list[str] | None = None

    @classmethod
    def from_files(cls, *paths: str) -> "ThesaurusNeighbourhood":
        return cls(_load_thesaurus(*paths))

    def __len__(self) -> int:
        return len(self._t)

    def label(self, uri: str) -> str:
        return self._t[uri]["labels"][0] if uri in self._t else uri

    def feature(self, uri: str) -> str | None:
        """type, place, material or context, from the concept's top category;
        None outside the thesaurus or under an unknown top category."""
        if uri not in self._features:
            top, seen = uri, set()
            while self._t.get(top, {}).get("parent") in self._t and top not in seen:
                seen.add(top)
                top = self._t[top]["parent"]
            name = self.label(top).lower() if uri in self._t else ""
            self._features[uri] = next((f for cat, f in _CATEGORY_FEATURE_MAP.items() if cat in name), None)
        return self._features[uri]

    def broader(self, uri: str) -> str | None:
        """The parent, skipping grouping nodes; None at a top category."""
        parent = self._t.get(uri, {}).get("parent")
        while parent in self._t and _grouping(self.label(parent)):
            parent = self._t[parent]["parent"]
        if parent not in self._t or self._t[parent]["parent"] not in self._t:
            return None   # a top category ("Objecttrefwoord") is no search term
        return parent

    def narrower(self, uri: str, n: int = N_NARROWER) -> list[str]:
        """Children; a grouping node is replaced by its own children."""
        out = []
        for child in self._children.get(uri, []):
            out.extend(self._children.get(child, []) if _grouping(self.label(child)) else [child])
        return _spread(out, n)

    def related(self, uri: str, n: int = N_RELATED) -> list[str]:
        """Other children of the same parent (not grouping nodes)."""
        parent = self._t.get(uri, {}).get("parent")
        siblings = [s for s in self._children.get(parent, []) if s != uri and not _grouping(self.label(s))]
        return _spread(siblings, n)

    def description_themes(self, description: str, n: int = N_DESCRIPTION_THEMES) -> list[str]:
        """Theme concepts with a label that contains a word of the description
        (the matcher's word rule, on the word without its plural ending), the
        two shortest labels per word."""
        if self._themes is None:
            self._themes = [u for u in self._t if self.feature(u) == "context"]
        found = []
        for word in split_words(description or ""):
            word = word.strip(".,!?()[]\"'“”‘’")
            if len(word) < 4 or word in _GENERIC:
                continue
            match = word_matcher(stem(word))
            hits = [u for u in self._themes if any(match(label) for label in self._t[u]["labels"])]
            found.extend(sorted(hits, key=lambda u: len(self.label(u)))[:2])
        return list(dict.fromkeys(found))[:n]

    def describe(self, searched: list, kept: list, description: str = "") -> str:
        """
        searched    : concept URIs of the current search (the matched chips)
        kept        : concept URIs of the kept objects, once per object and
                      concept, so that counts say how many objects have it
        description : the exhibition description
        Returns one line per concept in play, grouped by feature, then the
        themes of the description; "" when nothing is in the thesaurus.
        """
        counts = Counter(u for u in kept if u in self._t)
        searched = [u for u in dict.fromkeys(searched) if u in self._t]
        in_play: dict[str, list[str]] = defaultdict(list)
        for uri in searched + [u for u, _ in counts.most_common() if u not in searched]:
            feature = self.feature(uri)
            if feature:
                in_play[feature].append(uri)

        lines, shown = [], set()
        for feature in FEATURES:
            uris = in_play[feature][:PER_FEATURE[feature]]
            if uris:
                lines.append(HEADINGS[feature] + ":")
                lines.extend(self._line(u, u in searched, counts[u]) for u in uris)
                shown.update(uris)
        themes = [u for u in self.description_themes(description) if u not in shown]
        if themes:
            lines.append("Themes matching words of the description: "
                         + ", ".join(self.label(u) for u in themes))
        return "\n".join(lines)

    def _line(self, uri: str, searched: bool, kept: int) -> str:
        tags = (["searched"] if searched else []) + ([f"{kept} kept"] if kept else [])
        head = f"- {self.label(uri)}" + (f" [{', '.join(tags)}]" if tags else "")
        parts = []
        if (b := self.broader(uri)):
            parts.append(f"broader: {self.label(b)}")
        if (nar := self.narrower(uri)):
            parts.append("narrower: " + ", ".join(map(self.label, nar)))
        if (rel := self.related(uri)):
            parts.append("related: " + ", ".join(map(self.label, rel)))
        return head + (" | " + "; ".join(parts) if parts else "")
