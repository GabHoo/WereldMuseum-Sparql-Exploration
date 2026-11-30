# Concept matching: keywords → thesaurus concepts

The matcher turns your keywords into concepts of the museum's thesaurus. Your search (q₀) asks for objects catalogued under them, and the broader alternatives start from them. `CONCEPT_MATCHER=thesaurus` (`thesaurus_matcher.py`) reads the thesaurus from CSV files (`KEYWORD_MATCHING_THESAURUS_FILES`; columns `concept, prefLabel, broad, altLabels`).

## Steps

1. **Split the keywords into words** on spaces and `, ; : /`, and drop filler words (`modules/words.py`). `masker, Ivoorkust` gives *masker*, *ivoorkust*.
2. **Match each word against every label**, the Dutch preferred label and the alternative labels (some English). A label matches when it *contains* the word:
   - words of 5 or more letters anywhere: *masker* matches *dansmaskers*;
   - shorter words only at the start of a word: *rouw* matches *rouwritueel* but not *kleding vervaardigd voor vrouwen* or the place *Grouw*; *mali* matches *Mali* but not *Somalië*.
3. **Collapse each word's matches to a shared parent** while two or more of them share one. *masker* matches many mask concepts, which collapse to *maskers (kleding)*.
4. **Classify every concept by its top category**, walking `skos:broader*` on the endpoint (cached):

| Top category | Concepts | Feature | Used by the find queries |
|---|---|---|---|
| Geografische Herkomst | 10,954 | place | yes |
| Objecttrefwoord | 6,068 | type | yes |
| Culturele Herkomst | 3,294 | place | yes |
| Functie en Context | 1,447 | context | **no**: themes such as *begrafenis*, *rouwritueel*, *familie*. No object has them as its type, only as what it depicts (`crm:P138_represents`) |
| Materiaal en techniek | 1,390 | material | yes |

## How the result is used

- **Your search (q₀)** asks for objects with all features at once (type AND place AND material). Several concepts of one feature are alternatives: a type list means "any of these types". Context concepts are left out.
  - Keywords that match only themes give an error asking for a place or type: there is nothing to search on.
- **The text query** (`modules/text_query/`) matches each keyword word on its own. Words whose concepts are mostly places or materials are its constraints; all other words, themes included, are looked up in the records.
- **The broader alternatives** (`modules/alternative_queries/`) climb from the type, place and material concepts.

## Surprises to know about

- **Partial matches are kept on purpose.**
  - They catch Dutch compounds and plurals: *masker* → *maskers*, *dansmaskers*.
  - They also pull in neighbours: *familie* → *familiewapens*, *familieportretten*; *rouw* → *rouwkleding*, *rouwlinten*. Those become types in your search (any of them).
  - Words are not lemmatised: *houten* (wooden) does not match the material *hout*.
- **English alternative labels.**
  - Some English words match through them: `africa` → *Afrikaans* (the cultural origin) and *Afrika naar regio*, not the geographic *Afrika*.
  - Occasionally they match something unexpected: `family` also gives the place *Chadisch-sprekende volken*.
  - The matched concepts are shown as chips above the feed, so you can see what happened.
- **Without the endpoint** (no `SPARQL_ENDPOINT_URL`), every concept counts as a type.

Tests: `tests/test_words.py` (the matching rule).
