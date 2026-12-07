"""
Tests for the thesaurus matcher (modules/concept_matching/thesaurus_matcher.py):
every match is kept, except one below another match of the same word, and
each concept says which words matched it. On tiny thesaurus files shaped like
the real cases (no endpoint needed).

Run: python -m pytest tests/
"""
from modules.concept_matching.thesaurus_matcher import ThesaurusMatcher

# concept, prefLabel, broad (parent), altLabels
ROWS = [
    # "japan": the country under East Asia, and two Japanese styles below
    # "Japanse stijlen en perioden", which matches too.
    ("oost-azie", "Oost-Azië", "", ""),
    ("japan", "Japan", "oost-azie", ""),
    ("japanse-stijlen", "Japanse stijlen en perioden", "archipel", ""),
    ("edo", "Japanse Edo-periode", "japanse-stijlen", ""),
    ("meiji", "Japanse Meiji-periode", "japanse-stijlen", ""),
    # "goud": the material and gold weights are below "goud en goudlegering".
    ("goud-legering", "goud en goudlegering", "metaal", ""),
    ("goud", "goud", "goud-legering", ""),
    ("goudgewichten", "goudgewichten", "goud-legering", ""),
    # "masker": the masks below "maskers (kleding)", and sculpture masks
    # elsewhere, with no other match next to them.
    ("maskers", "maskers (kleding)", "kleding", ""),
    ("dansmaskers", "dansmaskers", "maskers", ""),
    ("gezichtsmaskers", "gezichtsmaskers", "maskers", ""),
    ("maskers-beeld", "maskers (beeldhouwwerk)", "beeldhouwwerken", ""),
    # "java": an alternative label; two Javanese styles under "Indonesisch",
    # which does not match the word.
    ("jawa", "Jawa", "indonesie", "Java"),
    ("javaans", "Javaans", "indonesisch", ""),
    ("klassiek-javaans", "Klassieke Javaanse periode", "indonesisch", ""),
    # "helmmasker" has two parents; through one of them it is below a mask.
    ("helmmaskers", "helmmaskers", "hoofddeksels", ""),
    ("helmmaskers", "helmmaskers", "maskers", ""),
]


def _matcher(tmp_path):
    csv = tmp_path / "thesaurus.csv"
    csv.write_text("concept,prefLabel,broad,altLabels\n"
                   + "".join(",".join(row) + "\n" for row in ROWS), encoding="utf-8")
    return ThesaurusMatcher(thesaurus_files=[str(csv)])


def _uris(matcher, words):
    return {c["uri"] for c in matcher.match(words)}


def test_a_match_below_another_match_is_left_out(tmp_path):
    # Edo and Meiji are below "Japanse stijlen en perioden"; Japan is not below a match.
    assert _uris(_matcher(tmp_path), "Japan") == {"japanse-stijlen", "japan"}
    assert _uris(_matcher(tmp_path), "goud") == {"goud-legering"}


def test_a_match_with_no_match_next_to_it_is_kept(tmp_path):
    # The vote that used to collapse matches dropped the sculpture masks: no
    # other match shared their parent.
    assert _uris(_matcher(tmp_path), "masker") == {"maskers", "maskers-beeld"}


def test_nothing_climbs_to_a_concept_the_word_does_not_match(tmp_path):
    # The vote used to climb to "Indonesisch", the parent the two styles share.
    assert _uris(_matcher(tmp_path), "java") == {"jawa", "javaans", "klassiek-javaans"}


def test_below_a_match_through_any_parent(tmp_path):
    assert "helmmaskers" not in _uris(_matcher(tmp_path), "masker")


def test_each_concept_says_which_words_matched_it(tmp_path):
    words = {c["uri"]: c["words"] for c in _matcher(tmp_path).match("masker, Japan, maskers")}
    assert words == {"maskers": ["masker", "maskers"], "maskers-beeld": ["masker", "maskers"],
                     "japan": ["japan"], "japanse-stijlen": ["japan"]}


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
    assert entry["parent"] == "kleding"          # the one the chat's neighbourhood uses


def test_features_come_from_the_top_category_in_the_files(tmp_path):
    m = _category_matcher(tmp_path)
    assert [m._feature_for(u) for u in ("maskers", "ghana", "obj")] == ["type", "place", "type"]
    assert m._feature_for("uiting") == "context"   # its own label names a place category: only the top counts
    assert m._feature_for("unknown") == "type"     # not in the files and no endpoint: the default
