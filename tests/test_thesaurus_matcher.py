"""
Tests for the thesaurus matcher's collapse to shared parents
(modules/concept_matching/thesaurus_matcher.py), on a tiny thesaurus file
shaped like the real cases (no endpoint needed).

Run: python -m pytest tests/
"""
from modules.concept_matching.thesaurus_matcher import ThesaurusMatcher

# concept, prefLabel, broad (parent), altLabels
ROWS = [
    # "japan": the country under East Asia, and two Japanese styles that share
    # a parent. The collapse used to keep only that parent and drop Japan.
    ("oost-azie", "Oost-Azië", "", ""),
    ("japan", "Japan", "oost-azie", ""),
    ("japanse-stijlen", "Japanse stijlen en perioden", "archipel", ""),
    ("edo", "Japanse Edo-periode", "japanse-stijlen", ""),
    ("meiji", "Japanse Meiji-periode", "japanse-stijlen", ""),
    # "goud": the material is below the parent the matches collapse to, so
    # keeping it as well would add nothing.
    ("goud-legering", "goud en goudlegering", "metaal", ""),
    ("goud", "goud", "goud-legering", ""),
    ("goudgewichten", "goudgewichten", "goud-legering", ""),
    # "masker": no label is the word itself; the collapse is unchanged.
    ("maskers", "maskers (kleding)", "kleding", ""),
    ("dansmaskers", "dansmaskers", "maskers", ""),
    ("gezichtsmaskers", "gezichtsmaskers", "maskers", ""),
    # "java": an alternative label that is the word counts too
    ("jawa", "Jawa", "indonesie", "Java"),
    ("javaans", "Javaans", "indonesisch", ""),
    ("klassiek-javaans", "Klassieke Javaanse periode", "indonesisch", ""),
]


def _matcher(tmp_path):
    csv = tmp_path / "thesaurus.csv"
    csv.write_text("concept,prefLabel,broad,altLabels\n"
                   + "".join(",".join(row) + "\n" for row in ROWS), encoding="utf-8")
    return ThesaurusMatcher(thesaurus_files=[str(csv)])


def _uris(matcher, words):
    return {c["uri"] for c in matcher.match(words)}


def test_the_concept_the_word_names_is_kept(tmp_path):
    # Collapsed to the styles' shared parent, plus Japan itself.
    assert _uris(_matcher(tmp_path), "Japan") == {"japanse-stijlen", "japan"}


def test_an_exact_match_below_a_kept_concept_adds_nothing(tmp_path):
    assert _uris(_matcher(tmp_path), "goud") == {"goud-legering"}


def test_partial_matches_still_collapse(tmp_path):
    assert _uris(_matcher(tmp_path), "masker") == {"maskers"}


def test_an_alternative_label_can_be_the_exact_match(tmp_path):
    assert _uris(_matcher(tmp_path), "java") == {"indonesisch", "jawa"}
