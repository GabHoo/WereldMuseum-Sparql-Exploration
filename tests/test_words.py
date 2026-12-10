"""
Tests for the shared word rules (modules/words.py) and their use in the
thesaurus matcher, on a tiny thesaurus file (no endpoint needed).

Run: python -m pytest tests/
"""
import re

from modules.concept_matching.thesaurus_matcher import ThesaurusMatcher
from modules.words import regex_for, split_words, stem, word_matcher


def test_split_words():
    assert split_words("masker, Ivoorkust") == ["masker", "ivoorkust"]
    assert split_words("Oceanië; rouw en familie") == ["oceanië", "rouw", "familie"]   # "en" is filler


def test_long_words_match_anywhere():
    found = word_matcher("masker")
    assert found("dansmaskers") and found("Maskers (kleding)")
    assert not found("mask")


def test_short_words_match_only_at_a_word_start():
    rouw = word_matcher("rouw")
    assert rouw("rouwritueel") and rouw("uiting van rouw") and rouw("Rouwkleding")
    assert not rouw("kleding vervaardigd voor vrouwen") and not rouw("Grouw")
    assert word_matcher("graf")("grafbeeld") and not word_matcher("graf")("fotografie")
    assert word_matcher("mali")("Mali") and not word_matcher("mali")("Somalië")


def test_stem_cuts_dutch_plural_endings():
    assert stem("amuletten") == "amulet"
    assert stem("maskers") == "masker"
    assert stem("geesten") == "geest"
    assert stem("grafbeelden") == "grafbeeld"
    assert stem("begrafenis") == "begrafenis"   # -nis is not a plural
    assert stem("rouw") == "rouw"


def test_regex_for_follows_the_same_rule():
    pattern = regex_for(["amulet", "rouw"])
    assert pattern == "amulet|(^|\\\\W)rouw"          # escaped for a SPARQL string literal
    unescaped = re.compile(pattern.replace("\\\\", "\\"), re.IGNORECASE)
    assert unescaped.search("Rouwkleed") and unescaped.search("een amulet")
    assert not unescaped.search("vrouwen")


def test_regex_for_drops_characters_that_could_change_the_query():
    assert regex_for(['rouw") } DROP', "a.b*"]) == "rouwdrop|(^|\\\\W)ab"


def test_matcher_uses_the_rule(tmp_path):
    csv = tmp_path / "thesaurus.csv"
    csv.write_text(
        "concept,prefLabel,broad,altLabels\n"
        "c1,rouwritueel,,\n"
        "c2,kleding vervaardigd voor vrouwen,,\n"
        "c3,Grouw,,\n"
        "c4,dansmaskers,,\n"
        "c5,maskers (kleding),,\n"
        "c6,vaartuigen voor de visserij,,visvangst\n",
        encoding="utf-8",
    )
    matcher = ThesaurusMatcher(thesaurus_files=[str(csv)])
    assert [c["uri"] for c in matcher.match("rouw")] == ["c1"]
    assert [c["uri"] for c in matcher.match("masker")] == ["c4", "c5"]   # inside "dansmaskers" too


def test_regex_for_at_a_word_start():
    assert regex_for(["angst", "rouw"], word_start=True) == "(^|\\\\W)angst|(^|\\\\W)rouw"


def test_word_pattern_finds_where_a_record_uses_the_word():
    from modules.words import word_pattern
    assert word_pattern("masker").search("Dansmaskers uit Ivoorkust").group(0) == "masker"
    assert word_pattern("rouw").search("vrouwen in rouw").start() == 11          # short: at a word start
    assert word_pattern("angst", word_start=True).search("visvangst") is None   # the whole collection
    assert word_pattern("angst").search("visvangst") is not None
