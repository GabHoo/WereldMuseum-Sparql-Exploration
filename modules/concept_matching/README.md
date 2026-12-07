# Concept matching: keywords → thesaurus concepts

The matcher turns your keywords into concepts of the museum's thesaurus. Your search (q₀) asks for objects catalogued under them, and the broader alternatives start from them. `CONCEPT_MATCHER=thesaurus` (`thesaurus_matcher.py`) reads the thesaurus from CSV files (`KEYWORD_MATCHING_THESAURUS_FILES`; columns `concept, prefLabel, broad, altLabels`).

## Steps

1. **Split the keywords into words** on spaces and `, ; : /`, and drop filler words (`modules/words.py`). `masker, Ivoorkust` gives *masker*, *ivoorkust*.
2. **Match each word against every label**, the Dutch preferred label and the alternative labels (some English). A label matches when it *contains* the word:
   - words of 5 or more letters anywhere: *masker* matches *dansmaskers*;
   - shorter words only at the start of a word: *rouw* matches *rouwritueel* but not *kleding vervaardigd voor vrouwen* or the place *Grouw*; *mali* matches *Mali* but not *Somalië*.
3. **Keep every match, except one below another match of the same word.** The one above covers it, because the find queries search each concept together with everything below it. *masker* gives *maskers (kleding)* (its dance masks, face masks, … are below it), *maskers (beeldhouwwerk)*, *gasmaskers* and six more. Nothing else is decided here: a stray match stays, visible as a chip. Until 7 December 2026 a vote collapsed the matches instead; see [below](#since-7-december-2026-no-vote-one-requirement-per-word).
4. **Classify every concept by its top category**, walking up the thesaurus files (every parent of a concept is kept; only the top's label counts). A concept that is not in the files is looked up on the endpoint (`skos:broader*`). Same results as the endpoint for all 22,967 concepts:

| Top category | Concepts | Feature | Used by the find queries |
|---|---|---|---|
| Geografische Herkomst | 10,945 | place | yes |
| Objecttrefwoord | 6,065 | type | yes |
| Culturele Herkomst | 3,288 | place | yes |
| Functie en Context | 1,291 | context | **not q₀**: themes such as *begrafenis*, *rouwritueel*, *familie*. No object has them as its type; the theme query finds the objects that depict them (`crm:P138_represents`) |
| Materiaal en techniek | 1,378 | material | yes |

## How the result is used

- **Your search (q₀)** asks for every keyword word: an object must meet each word, through any of that word's concepts, whatever their feature (`modules/query_generation/concept_query.py`).
  - *masker, Ivoorkust*: a mask type AND a place in Ivoorkust.
  - *rivier*: a river place (where the object was made) OR a river type (*riviergezichten*, *rivierschepen*, …).
  - *rivier, Suriname*: that AND Suriname: objects from Surinamese rivers (those places are below Suriname), or river pictures made in Suriname.
  - Two words of the same kind narrow too: *masker, hoofdtooi* asks for objects that are both a mask and a headdress (none).
  - Context concepts (themes) are left out: a word with only themes asks for nothing here.
  - Keywords that match only themes give q₀ nothing to search on, so it does not run; the theme query finds the objects that depict them. Only when nothing depicts them is there an error, asking for a place or material.
  - If q₀ fails (the endpoint gives up after about 57 s), the search goes on with the other queries. Only when they find nothing either does the curator get the error (`app.py` `_retrieve`).
- **The text query** (`modules/text_query/`) matches each keyword word on its own. Words whose concepts are mostly places or materials are its constraints, each one a requirement as in q₀; all other words, themes included, are looked up in the records.
- **The theme query** (built by `concept_query`, DESIGN.md §4) asks for the objects that depict the matched themes (context concepts), wherever they were made.
- **The broader alternatives** (`modules/alternative_queries/`) climb from each word's type, place and material concepts: one alternative per word.
- **The page says when a query gave nothing** (`app.py` `_search_notes`, shown under the query chips):
  - q₀ failed: its chip reads "no answer", with the error on hover;
  - q₀ found nothing: no object meets every keyword at once;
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

## Since 7 December 2026: no vote, one requirement per word

**The vote.** Step 3 used to collapse a word's matches: each round, every match voted for its parent, and the parents with two or more votes replaced them; a match whose parent got only its own vote dropped out. It came with the first KeywordMatching (3 July 2026), when every match was a type in one list and the query walked the hierarchy itself (`skos:narrower*`), so one shared ancestor kept the query short. Both reasons are gone: concepts are expanded before querying, and a match below another match is still left out.

**Why it went.** It judged by the shape of the hierarchy, not by what the word means:
- it climbed to concepts the word does not name: *rivier* became Indonesië, Zuid-Amerika and the Papua lowland (the regions its 335 river places share), *kansas* the USA, *middel* "any type". In a sample of 400 label words, 151 of the 278 collapses landed on a concept the word does not match;
- it dropped good matches with no matched neighbour: *maskers (beeldhouwwerk)* for *masker*, the material *koffie* for *koffie*, and the krisses themselves for *kris*, which became "stands by function";
- the 2 December fix (keep the concept the word names: *japan* lost *Japan*, *marokko* lost *Marokko*) is no longer needed, since nothing is dropped.

**Why one requirement per word.** With every match kept, the old rule (AND across features, OR within one) would turn a stray into a requirement: *zilver, Indonesië* would ask for silver photo prints, because *zilver* also matches photographic processes. Now a stray only widens its own word.

**Measured** on the endpoint, against the version before (q₀, at most 1,000 objects):

| Search | Before | After |
|---|---|---|
| rivier | 3 regions | 312 concepts (309 river places, 3 types); 1,000, none of them the same |
| rivier, Suriname | 1,000: anything from the 3 regions or Suriname | 812: Surinamese rivers or river pictures from Suriname |
| kris, Java | 41 kris stands | 1,294 with a kris type (krisses, their hilts, blades and sheaths, stands) and 27 of crystal glass (*kristal*), from Java |
| masker, Ivoorkust | 63 | 69: the same 63, and 6 through the mask concepts the vote dropped |
| wayang puppets | 1,000 with a wayang or a puppet type | 1,000 that match both words; none of them among the 1,000 before |
| masker, hoofdtooi | 1,000 masks or headdresses | 0 |
| inequality (*slavernij, slaven, plantage, status, Suriname*) | 4 | 0 |
| manual labour (*gereedschap, werktuig, landbouw, Japan*) | 1,000 | 26 |
| gezelligheid (*koffie, feest, samenkomst, Indonesië*) | 0, in 0.7 s | no answer: the endpoint gives up after 57 s |

Seven of the ten demo searches find the same or nearly the same objects.

**Costs, not fixed:**
- **Some searches are slower.** *zilver, Indonesië* took 2.9 s and now 21–50 s (cold); *kris, Java* 22 s and now 25–36 s; gezelligheid times out. A small type list with a large place list is slow on this endpoint whatever the rule: *feest, Indonesië* (2,291 places) times out in both versions. Asking first for the word with the fewest concepts and checking the others per object (`FILTER EXISTS`) answered these in 0.7–2.7 s (*feest, Indonesië*: 49 objects), but made manual labour time out (18 s as it is now). Not built.
- **Words of the same kind slow the broader alternatives.** Each word's alternative keeps the other words, and few objects are both: *masker, hoofdtooi* took 2.3 s and now about 100 s, one alternative timing out.
- **The alternatives also climb from strays:** *broader kris* reaches West Sepik and West Bengal from the places *Krisa* and *Krishnanagar*.
- **Many concepts per word.** *rivier* gives 312 chips; the page groups them per word and shows 6 (`templates/index.html`).

## Abstract themes: what the matcher does with them

The themes evaluation (kept locally in `documentation/evaluation/themes/`, not in the repository) searched five themes that no catalogue field encodes:
- jealousy: *afgunst, jaloezie, boze oog, Marokko*;
- father and son: *vader, zoon, erfstuk, Java*;
- inequality: *slavernij, slaven, plantage, status, Suriname*;
- manual labour: *gereedschap, werktuig, landbouw, Japan*;
- gezelligheid: *koffie, feest, samenkomst, Indonesië*.

The text query did most of the work: inequality 30 of 30 relevant, father and son 15 of 30 (the plain search 6), jealousy 10 of 26 (the plain search nothing). What follows is what the matcher contributed, good and bad.

### Fixed, then superseded: the collapse dropped the place you typed

The vote could drop the very concept the word names: `japan` kept only *Japanse stijlen en perioden*, `marokko`, `bali`, `mexico`, `peru` and `nigeria` only their regions ("X: regionaal", which sits *below* X). In the themes run, manual labour in Japan found nothing but 3 cards from the broader queries. On 2 December 2026 the matcher started keeping the concept the word names (q₀ for manual labour went from 0 objects to 1,000, the text query from 0 to 385); since 7 December nothing is dropped at all.

### Theme words match stray concepts

Most theme words match no theme at all, or a concept that has nothing to do with the theme:

| Word | Concept matched | Effect |
|---|---|---|
| *jaloezie* | *jaloezieën (bedekkingen)*: window blinds (type) | q₀ searches for window blinds |
| *samenkomst* | *ruimten voor culturele en officiële samenkomsten*: rooms for official gatherings (type) | q₀ searches for rooms |
| *koffie* | the material *koffie*, 12 coffee types (cups, pots, mills, filters, …), the places *Koffiekamp* and *Koffiehuis- schilderstijl*, two themes | q₀ asks for any of them; mostly types, so the text query looks *koffie* up as a word |
| *oog* | *oogsten*: harvesting (theme) | ignored by q₀; the theme query asks for what depicts it |
| *boze* | *kwade krachten*: evil forces (theme) | ignored by q₀; the theme query asks for what depicts it |
| *feest*, *slavernij* | five themes each (*feesten*, *volksfeesten en festivals*, …; *slavernij*, *afschaffing van slavernij*, …) | ignored by q₀; the theme query finds what depicts them (*slavernij*: 562 objects) |
| *afgunst*, *vader*, *zoon*, *erfstuk* | nothing | text-query words only |

- **A word whose only concept is a stray still asks for it.** *jaloezie* asks for window blinds, *samenkomst* for rooms. Next to a large place, such a narrow word makes q₀ too slow: gezelligheid times out (above), and until the fix in `app.py` that stopped the whole search, though the text query alone would have finished in 42 s.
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

- **The text query's constraint rule** for a word that is several things: *koffie* is a word to look for again (mostly types), but *rivier* (309 river places) is now a constraint, so it is never looked up in the records. A constraint only when *more* than half its concepts are places or materials, or let the curator mark a word as a theme.
- **Removable concept chips:** untick a stray concept and search again. Letters alone cannot tell *veren* (feathers) from *Verenigde Staten*; the curator can.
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

Tests: `tests/test_words.py` (the matching rule), `tests/test_thesaurus_matcher.py` (every match kept unless below another, the words of each concept), `tests/test_alternative_queries.py` (one requirement per word, and its broader alternative), `tests/test_curation_assistant.py` (the neighbourhood).
