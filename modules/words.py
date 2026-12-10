"""
Words — how the curator's keywords become words, and when a word matches a
text. One rule for both places that match words:
  - the thesaurus matcher: keyword words against concept labels
    (modules/concept_matching/thesaurus_matcher.py);
  - the text query: keyword words against object titles and descriptions
    (modules/text_query/).

Splitting: on whitespace and , ; : /, lower-cased, filler words dropped.
"masker, Ivoorkust" gives ["masker", "ivoorkust"].

Matching. A word of 5 or more letters matches anywhere in the text, so it
also finds Dutch compounds that end in it: "masker" in "dansmaskers",
"amulet" in "beschermingsamulet". A shorter word matches only at the start
of a word, because short words hide inside longer ones:

    "rouw"  matches  "rouwritueel", "uiting van rouw"   not "vrouwen", "Grouw"
    "graf"  matches  "grafbeeld", "graf"                 not "fotografie"
    "mali"  matches  "Mali"                              not "Somalië"

A word that matches no concept at all ("afgunst") is looked up by the text
query in every record of the collection, at a word start only (word_start
in regex_for): reading the whole collection, a word hidden inside others
("angst" in "vangst") would bring thousands of stray records.

Stems (text query only). Thesaurus labels and keywords are usually plural,
records often singular, so the text query looks for a simple stem: a Dutch
plural ending is cut off ("amuletten" → "amulet", "maskers" → "masker",
"geesten" → "geest"). It is a rough cut, not a full stemmer: "graven" →
"grav" also finds "gravure".
"""
import re
from typing import Callable

MIN_ANYWHERE = 5   # words this long match anywhere; shorter ones at a word start
FILLER_WORDS = {"and", "the", "a", "an", "of", "in", "to", "with", "for", "from",
                "en", "de", "het", "een", "van", "met", "voor", "uit"}


def split_words(text: str) -> list[str]:
    """Lower-cased words of `text`, split on whitespace and , ; : /, without filler words."""
    words = [w.lower() for w in re.split(r"[\s,;:/]+", text.strip()) if w]
    return [w for w in words if w not in FILLER_WORDS]


def word_matcher(word: str) -> Callable[[str], bool]:
    """A test text → bool for `word` under the rule above (case-insensitive)."""
    word = word.lower()
    if len(word) >= MIN_ANYWHERE:
        return lambda text: word in text.lower()
    pattern = word_pattern(word)
    return lambda text: pattern.search(text) is not None


def word_pattern(word: str, word_start: bool = False) -> re.Pattern:
    """`word` as a case-insensitive pattern under the rule above; with
    word_start, only at a word start (as regex_for). Used to find where a
    record uses the word (modules/found_by.py)."""
    escaped = re.escape(word.lower())
    anywhere = len(word) >= MIN_ANYWHERE and not word_start
    return re.compile(escaped if anywhere else r"(?<!\w)" + escaped, re.IGNORECASE)


def stem(word: str) -> str:
    """The word without a Dutch plural ending: -en (and a doubled consonant
    before it) or -s. Short words are left alone."""
    w = word.lower()
    if len(w) > 5 and w.endswith("en"):
        w = w[:-2]
        if len(w) > 3 and w[-1] == w[-2] and w[-1] not in "aeiou":
            w = w[:-1]          # amulett(en) → amulet
    elif len(w) > 4 and w.endswith("s") and not w.endswith("ss") and w[-2] not in "aeiou":
        w = w[:-1]              # masker(s) → masker
    return w


def regex_for(words: list[str], word_start: bool = False) -> str:
    """
    One XPath regular expression (SPARQL REGEX, used with the "i" flag) that
    matches any of `words` under the rule above, escaped for a SPARQL string
    literal; with word_start, every word only at a word start. Characters
    other than letters, digits and hyphens are dropped from each word, so a
    keyword can never change the query.
    """
    parts = []
    for word in words:
        clean = re.sub(r"[^\w\-]", "", word.lower())
        if not clean:
            continue
        parts.append(clean if len(clean) >= MIN_ANYWHERE and not word_start else r"(^|\W)" + clean)
    return "|".join(parts).replace("\\", "\\\\")
