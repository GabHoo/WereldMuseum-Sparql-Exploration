# Concept matching: keywords → thesaurus concepts

The matcher turns your keywords into concepts of the museum's thesaurus. Your search (q₀) asks for objects catalogued under them, and the broader alternatives start from them. `CONCEPT_MATCHER=thesaurus` (`thesaurus_matcher.py`) reads the thesaurus from CSV files (`KEYWORD_MATCHING_THESAURUS_FILES`; columns `concept, prefLabel, broad, altLabels`).

## Steps

1. **Split the keywords into words** on spaces and `, ; : /`, and drop filler words (`modules/words.py`). `masker, Ivoorkust` gives *masker*, *ivoorkust*.
2. **Match each word against every label**, the Dutch preferred label and the alternative labels (some English). A label matches when it *contains* the word:
   - words of 5 or more letters anywhere: *masker* matches *dansmaskers*;
   - shorter words only at the start of a word: *rouw* matches *rouwritueel* but not *kleding vervaardigd voor vrouwen* or the place *Grouw*; *mali* matches *Mali* but not *Somalië*.
3. **Collapse each word's matches to a shared parent** while two or more of them share one. *masker* matches many mask concepts, which collapse to *maskers (kleding)*.
   - **The concept the word names is always kept** (since 2 December 2026): a concept with a label that *is* the word, case ignored. It is skipped only when a concept already kept contains it: *goud* collapses to *goud en goudlegering*, which holds *goud*.
4. **Classify every concept by its top category**, walking up the thesaurus files (every parent of a concept is kept; only the top's label counts). A concept that is not in the files is looked up on the endpoint (`skos:broader*`). Same results as the endpoint for all 22,967 concepts:

| Top category | Concepts | Feature | Used by the find queries |
|---|---|---|---|
| Geografische Herkomst | 10,945 | place | yes |
| Objecttrefwoord | 6,065 | type | yes |
| Culturele Herkomst | 3,288 | place | yes |
| Functie en Context | 1,291 | context | **not q₀**: themes such as *begrafenis*, *rouwritueel*, *familie*. No object has them as its type; the theme query finds the objects that depict them (`crm:P138_represents`) |
| Materiaal en techniek | 1,378 | material | yes |

## How the result is used

- **Your search (q₀)** asks for objects with all features at once (type AND place AND material). Several concepts of one feature are alternatives: a type list means "any of these types". Context concepts are left out.
  - Keywords that match only themes give q₀ nothing to search on, so it does not run; the theme query finds the objects that depict them. Only when nothing depicts them is there an error, asking for a place or material.
  - If q₀ fails (the endpoint gives up after about 57 s), the search goes on with the other queries. Only when they find nothing either does the curator get the error (`app.py` `_retrieve`).
- **The text query** (`modules/text_query/`) matches each keyword word on its own. Words whose concepts are mostly places or materials are its constraints; all other words, themes included, are looked up in the records.
- **The theme query** (built by `concept_query`, DESIGN.md §4) asks for the objects that depict the matched themes (context concepts), wherever they were made.
- **The broader alternatives** (`modules/alternative_queries/`) climb from the type, place and material concepts.
- **The page says when a query gave nothing** (`app.py` `_search_notes`, shown under the query chips):
  - q₀ failed: its chip reads "no answer", with the error on hover;
  - q₀ found nothing: no object has all the concepts at once;
  - the text query did not run: no place or material to search within, or it failed.

## Surprises to know about

- **Partial matches are kept on purpose.**
  - They catch Dutch compounds and plurals: *masker* → *maskers*, *dansmaskers*.
  - They also pull in neighbours: *familie* → *familiewapens*, *familieportretten*; *rouw* → *rouwkleding*, *rouwlinten*. Those become types in your search (any of them).
  - Words are not lemmatised: *houten* (wooden) does not match the material *hout*.
- **English alternative labels.**
  - Some English words match through them: `africa` → *Afrikaans* (the cultural origin) and *Afrika naar regio*, not the geographic *Afrika*.
  - Occasionally they match something unexpected: `family` also gives the place *Chadisch-sprekende volken*.
  - The matched concepts are shown as chips above the feed, so you can see what happened.
- **A concept not in the files**, without an endpoint (no `SPARQL_ENDPOINT_URL`), counts as a type.
- **The files must match the collection's vocabulary.** They hold the same 22,967 concepts and 23,151 parent links as the endpoint (checked 7 December 2026; one wrong parent, *betelscharen*, was corrected). Export them again when the museum updates its thesaurus.

## Abstract themes: what the matcher does with them

The themes evaluation (kept locally in `documentation/evaluation/themes/`, not in the repository) searched five themes that no catalogue field encodes:
- jealousy: *afgunst, jaloezie, boze oog, Marokko*;
- father and son: *vader, zoon, erfstuk, Java*;
- inequality: *slavernij, slaven, plantage, status, Suriname*;
- manual labour: *gereedschap, werktuig, landbouw, Japan*;
- gezelligheid: *koffie, feest, samenkomst, Indonesië*.

The text query did most of the work: inequality 30 of 30 relevant, father and son 15 of 30 (the plain search 6), jealousy 10 of 26 (the plain search nothing). What follows is what the matcher contributed, good and bad.

### Fixed: the collapse dropped the place you typed

Step 3 replaces a word's matches by the parents that two or more of them share. A match whose parent no other match shares drops out, and that could be the very concept the word names. Typing a country often lost the country:

| Keyword | Kept before | Lost |
|---|---|---|
| `japan` | *Japanse stijlen en perioden* (Japanese art styles and periods) | the place *Japan* |
| `marokko` | *Marokko: regionaal* (its regions) | *Marokko* |
| `bali`, `mexico`, `peru`, `nigeria` | *Bali: regionaal*, … (the country's regions) | the country itself |

"X: regionaal" sits *below* X, so a search on it misses every object catalogued under the country itself. In the themes run, manual labour in Japan therefore found nothing but 3 cards from the broader queries.

The fix keeps the concept the word names (step 3); `tests/test_thesaurus_matcher.py`.
- *manual labour, Japan*: q₀ went from 0 objects to 1,000 (its limit), the text query from 0 to 385.
- *Marokko*: the text query would find 81 objects instead of 27.
- Unchanged: Ghana, Suriname, Indonesië, Java and China kept their place already, and every keyword of evaluations 1 and 2 matches exactly as before.
- `congo` now also gives the culture *Kongo* (its alternative label is *Congo*), next to *Centraal-Afrika*: one more place, which q₀ treats as an alternative.

**Side effect: `koffie`.** The word now also gives the material *koffie* (coffee beans), next to the kitchen tools it matched before.
- q₀ then asks for objects *made of* coffee, AND the types and the place.
- The text query treats a word as a constraint when at least half its concepts are places or materials. With one material out of two, *koffie* is now a constraint rather than a word to look for.

So a curator who means coffee as a theme (gezelligheid) gets the material instead. Not fixed; see the open points below.

### Theme words match stray concepts

Most theme words match no theme at all, or a concept that has nothing to do with the theme:

| Word | Concept matched | Effect |
|---|---|---|
| *jaloezie* | *jaloezieën (bedekkingen)*: window blinds (type) | q₀ searches for window blinds |
| *samenkomst* | *ruimten voor culturele en officiële samenkomsten*: rooms for official gatherings (type) | q₀ searches for rooms |
| *koffie* | *keukengereedschap voor het scheiden*: kitchen tools for separating (type), and now the material *koffie* | q₀ asks for kitchen tools made of coffee |
| *oog* | *oogsten*: harvesting (theme) | ignored by q₀; the theme query asks for what depicts it |
| *boze* | *kwade krachten*: evil forces (theme) | ignored by q₀; the theme query asks for what depicts it |
| *feest*, *slavernij* | five themes each (*feesten*, *volksfeesten en festivals*, …; *slavernij*, *afschaffing van slavernij*, …) | ignored by q₀; the theme query finds what depicts them (*slavernij*: 562 objects) |
| *afgunst*, *vader*, *zoon*, *erfstuk* | nothing | text-query words only |

- **A stray type narrows q₀ to the wrong objects, or makes it too slow.** Every type is a requirement next to the place. Gezelligheid asked for two odd types AND everything in Indonesia; q₀ timed out after 58 s and, until the fix in `app.py`, stopped the whole search, though the text query alone would have finished in 42 s.
- **Without a place, jealousy gave an empty feed and no message.** *jaloezie* matched a type, so the "add a place or type" error did not apply. q₀ found no window blinds, and with no place the text query did not run. The page now says both (`_search_notes`).
- **The stray concepts are visible** as chips above the feed, so a curator can see why q₀ looks odd.
- **The right themes are matched, and now used.** *slavernij*, *feesten* and *kwade krachten* are exactly the thesaurus's own themes. q₀ leaves them out, because no object has a theme as its type, but since 7 December 2026 the theme query finds the objects that depict them (DESIGN.md §4).

### Word noise

The theme words go through the same word rule as the matcher (`modules/words.py`), in the text query:
- **Phrases are split.** "boze oog" becomes *boze* and *oog*.
- **Three-letter words match too much.** *oog* (eye) matches *oogst* (harvest) and eyelets: 16 of the 26 jealousy cards came through *oog*.
- **Five letters match anywhere:** *vader* also matches *Vaderland*.
- **No word forms:** *jaloezie* does not match *jaloerse* (jealous).

### Open (not built; discuss first)

- **The text query's constraint rule** for a word that is both a material and something else (*koffie*): a constraint only when *more* than half its concepts are places or materials, or let the curator mark a word as a theme.
- **The matched themes as text-query words** too (their labels next to the typed words). Using them through what an object depicts is built: the theme query.
- **Keep quoted phrases together** ("boze oog"), and drop or warn about 3-letter words.
- **Word forms and synonyms** proposed by the chat assistant (*jaloers*, *nijd*; *erfstuk*, *pusaka*) for the curator to confirm (decision 14 in `DESIGN.md` §12).
- Elsewhere, from the same run:
  - the broader type climb reached *Objecttrefwoord*, the top of the type thesaurus, i.e. "any type" (`modules/alternative_queries/`);
  - the main side's slow runs, 44 and 52 s.

## For the chat: the thesaurus around a search

`neighbourhood.py` (`ThesaurusNeighbourhood`) gives the chat assistant the thesaurus terms near what the curator is doing, from the same CSV files:
- for each searched concept and each type, place and material of the kept objects: its broader term, a few narrower and a few related terms (siblings);
- the themes whose labels match words of the description.

Grouping nodes ("… naar …") and top categories are skipped, and each concept's feature comes from its top category in the CSV, so no endpoint is needed. See `modules/chat_model/README.md`.

Tests: `tests/test_words.py` (the matching rule), `tests/test_thesaurus_matcher.py` (the collapse and the concept the word names), `tests/test_curation_assistant.py` (the neighbourhood).
