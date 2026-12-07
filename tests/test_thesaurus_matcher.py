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


# ── Classifying from the files (no endpoint) ──────────────────────────────────

# Five top categories under one root that is not in the files, as in the Wereld
# Museum export; "streek" has two parents, one under a theme that names a place
# category in its own label.
CATEGORY_ROWS = [
    ("obj", "Objecttrefwoord", "root", ""),
    ("geo", "Geografische Herkomst", "root", ""),
    ("fc", "Functie en Context", "root", ""),
    ("maskers", "maskers (kleding)", "obj", ""),
    ("ghana", "Ghana", "geo", ""),
    ("uiting", "uiting van culturele herkomst", "fc", ""),
    ("kleding", "kleding naar functie", "obj", ""),
    ("streek", "streekgebonden mode", "uiting", ""),
    ("streek", "streekgebonden mode", "kleding", ""),
]


def _category_matcher(tmp_path):
    csv = tmp_path / "categories.csv"
    csv.write_text("concept,prefLabel,broad,altLabels\n"
                   + "".join(",".join(row) + "\n" for row in CATEGORY_ROWS), encoding="utf-8")
    return ThesaurusMatcher(thesaurus_files=[str(csv)])   # no endpoint


def test_every_parent_is_kept(tmp_path):
    entry = _category_matcher(tmp_path).thesaurus["streek"]
    assert entry["parents"] == ["uiting", "kleding"]
    assert entry["parent"] == "kleding"          # the collapse keeps using one parent, as before


def test_features_come_from_the_top_category_in_the_files(tmp_path):
    m = _category_matcher(tmp_path)
    assert [m._feature_for(u) for u in ("maskers", "ghana", "obj")] == ["type", "place", "type"]
    assert m._feature_for("uiting") == "context"   # its own label names a place category: only the top counts
    assert m._feature_for("unknown") == "type"     # not in the files and no endpoint: the default
