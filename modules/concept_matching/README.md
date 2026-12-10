# Concept matching: keywords → thesaurus concepts

The matcher turns your keywords into concepts of the museum's thesaurus. Your search (q₀) asks for objects catalogued under those concepts, and the broader alternatives start from them. `CONCEPT_MATCHER=thesaurus` (`thesaurus_matcher.py`) reads the thesaurus from CSV files (`KEYWORD_MATCHING_THESAURUS_FILES`; columns `concept, prefLabel, broad, altLabels`).

In short: **the matcher finds every concept whose label contains one of your words, and decides almost nothing.** It keeps the matches; your search then combines them by one rule: words of the **same kind** are alternatives, words of **different kinds** must all hold.

## Words used here

| Word | Meaning | Example |
|---|---|---|
| **keyword word** | one word of what you typed, after splitting | `masker, Ivoorkust` → *masker*, *ivoorkust* |
| **concept** | an entry of the thesaurus, with a URI and labels | *maskers (kleding)* |
| **feature** | what a concept says about an object, from its top category: **type**, **place**, **material** or **theme** (context) | *maskers (kleding)* is a type, *Ivoorkust* a place |
| **match** | a concept whose label contains a keyword word | *masker* matches *dansmaskers* |
| **stray match** | a match the word does not mean; letters alone can't tell | *masker* also matches *maskers (transparanten)*, a mask used on photographic transparencies; *kris* the places *Krisa* and *Krishnanagar* |
| **umbrella** | a match with another match of the same word below it. Only the umbrella is kept, since searching a concept includes everything below it | *maskers (kleding)* covers *dansmaskers* |
| **kind** of a word | the feature most of its concepts have | *masker*: type; *rivier* (309 places, 3 types): place |
| **requirement** | what an object must meet: one keyword word, or several words of the same kind together. It is met by any of its concepts | *masker, hoofdtooi* is one requirement: a mask or a headdress |
| **concept chips** | the matched concepts, shown above the feed under "Concepts:", one row per kind: **type**, **place** and **material** (what your search asks for) and **theme** (what the theme query asks for: teal, like its cards). Within a row, grouped per keyword word with their number (*rivier (309)*). Folded: at most 6 per word, and one line per row (two while checking them before the search); "+N more" opens the whole list. Shown first before the search runs, to check them; × removes one, ↺ puts it back ([below](#removing-a-concept-chip)) | *kris, Java*: type *kris (8)*; place *kris (2)*: *Krisa*, *Krishnanagar*, *java (6)*; material *kris*: *kristal (loodglas)*, *java*: *kapok*; theme *java*: *lunisolaire kalender* |
| **query chips** | one per query of the search (your search, your words, each alternative), with how many of its objects are in the pool | `your search · 40 in pool` |
| **broader alternative** | a query on the surprise side that *climbs* from a requirement's concepts to their parent concepts (`modules/alternative_queries/`). Not the same as the umbrella: the umbrella only *folds* matches into another match; climbing goes *up* to concepts you did not type | |

## Steps

1. **Split the keywords into words** on spaces and `, ; : /`, and drop filler words (`modules/words.py`).
2. **Match each word against every label**, the Dutch preferred label and the alternative labels (some English). A label matches when it *contains* the word:
   - words of 5 or more letters anywhere: *masker* matches *dansmaskers*;
   - shorter words only at the start of a word: *rouw* matches *rouwritueel* but not *kleding vervaardigd voor vrouwen* or the place *Grouw*; *mali* matches *Mali* but not *Somalië*.
   - **Matches inside other words are kept, also when that is all a word has.** *angst* (fear) is only inside *visvangst*, *ontvangstruimten* and *Overgangstijd*: fishing vessels, reception rooms and two Egyptian periods. Remove those with the chips' ×. Dropping such words automatically was tried (8 December 2026) and undone: of the 863 most common title words with matches, 48 match only inside other words, and about half of those are right: *doosje* → *pillendoosjes*, *zetel* → *troonzetels*, *bakje* → *zeepbakjes*. Letters can't tell *pillen·doosjes* from *vis·v·angst*; the curator can.
   - **A word that matches nothing** (*afgunst*, *erfstuk*) is looked up in the records by the text query; without a place or material, in every record of the collection ([`modules/text_query/`](../text_query/README.md)).
3. **Keep every match, except one below an umbrella of the same word.** *masker* gives *maskers (kleding)* (its dance masks, face masks, … are below it), *maskers (beeldhouwwerk)*, *gasmaskers* and six more. A stray match stays, visible as a concept chip.
4. **Classify every concept by its top category**, walking up the thesaurus files (every parent of a concept is kept; only the top's label counts). A concept that is not in the files is looked up on the endpoint (`skos:broader*`). Same results as the endpoint for all 22,967 concepts:

| Top category | Concepts | Feature | Used by the find queries |
|---|---|---|---|
| Geografische Herkomst | 10,945 | place | yes |
| Objecttrefwoord | 6,065 | type | yes |
| Culturele Herkomst | 3,288 | place | yes |
| Functie en Context | 1,291 | theme (context) | **not q₀**: themes such as *begrafenis*, *rouwritueel*, *familie*. No object has them as its type; the theme query finds the objects that depict them (`crm:P138_represents`) |
| Materiaal en techniek | 1,378 | material | yes |

## How your keywords become a search

Three rules (`requirements()` in `modules/query_generation/concept_query.py`):

1. **One word's own concepts are alternatives.** *rivier* asks for a river place (where the object was made) **or** a river type (*riviergezichten*, *rivierschepen*, …). A stray only widens its own word.
2. **Words of the same kind are alternatives too.** *masker, hoofdtooi* asks for a mask **or** a headdress; *Japan, China* for Japan **or** China.
3. **Words of different kinds must all hold.** *masker, Ivoorkust* asks for a mask **and** a place in Ivoorkust.

One exception, for places only: **a place word that lies within another narrows it.** In *rivier, Suriname* some river places are below Suriname, so the search asks for both: objects from Surinamese rivers, or river pictures made in Suriname. *Java, Indonesië* asks for Java. Types have no such exception, because related type words overlap in the hierarchy and are meant as either: in *gereedschap, werktuig, landbouw* each word is under another one's concepts somewhere.

| Keywords | Requirements | Asks for | Found |
|---|---|---|---|
| masker, Ivoorkust | masker · ivoorkust | a mask AND from Ivoorkust | 69 |
| masker, hoofdtooi | masker, hoofdtooi | a mask OR a headdress | 1,000 |
| rivier | rivier | from a river place OR of a river type | 1,000 |
| rivier, Suriname | rivier · suriname | that AND from Suriname | 812 |
| Java, Indonesië | java · indonesië | from Java (and so from Indonesia) | 1,000 |
| gereedschap, werktuig, landbouw, Japan | gereedschap, werktuig, landbouw · japan | a tool OR an implement OR an agricultural type, AND from Japan | 1,000 |

(q₀ with its limit of 1,000, measured 8 December 2026.)

Also:
- **Themes are left out of q₀**: a word with only themes adds no requirement. Keywords that match only themes give q₀ nothing to search on, so it does not run; the theme query finds the objects that depict them. Only when nothing depicts them is there an error, asking for a place or material.
- **If q₀ fails** (the endpoint gives up after about 57 s), the search goes on with the other queries. Only when they find nothing either does the curator get the error (`app.py` `_retrieve`).

## Where else the matches are used

- **The text query** (`modules/text_query/`) matches each keyword word on its own. Words whose concepts are mostly places or materials are its constraints, combined by the same rules; all other words, themes included, are looked up in the records.
- **The theme query** (built by `concept_query`, DESIGN.md §4) asks for the objects that depict the matched themes. With a place in your keywords, only those made there or showing it (*slavernij, Suriname*: 107). When none is, and surprise is above 0, it looks anywhere, on the surprise side; those cards say so (`begrafenis · not from ghana`).
- **The broader alternatives** (`modules/alternative_queries/`) make one alternative per requirement: they climb from its concepts and keep the other requirements.
- **The page says when a query gave nothing** (`app.py` `_search_notes`, under the query chips):
  - q₀ failed: its chip reads "no answer", with the error on hover;
  - q₀ found nothing: no object meets all the requirements at once;
  - the text query did not run: no place or material to search within, or it failed.

## Removing a concept chip

The matcher keeps stray matches on purpose, so the curator can see them and take them out.

### Before the search: checking the concepts

*Search* first shows the matched concepts, without searching. Take out the ones you don't want with ×, themes included, a whole kind with **× all** next to its row's name, or one keyword's concepts of a kind with the **× all** after that keyword (*pop (57)* in the place row, without China's), then **Confirm and search**: the search doesn't ask for them at all. *kris, Java*: take out *kristal (loodglas)* and *Ontong Java*, and none of the crystal glass or the Solomon Islands objects is fetched. A word left without concepts is looked up in the records instead (`modules/text_query/README.md`); when that means every record of the collection, the page asks first, because it takes about a minute.

### After the search

A × on a concept chip removes that concept. Usually this happens **without searching again**: no query is run or changed, and the objects the concept brought in are hidden. The last concept left for a keyword is the exception: removing it runs the search again ([below](#the-last-concept-of-a-keyword-searching-again)).

**What disappears:** the objects catalogued under the removed concept (their type, place or material is that concept or below it), whichever query found them, **unless** they are also catalogued under another concept of the same keyword. They leave the feed (except the ones you kept), the next batches, the counts, the stats and the map. ↺ puts the concept back, and its objects return to the pool (cards already shown don't come back).

| Search | Removed | Hidden (8 December 2026, 0.03 s) |
|---|---|---|
| kris, Java | *kristal (loodglas)*, crystal glass | 12 crystal-glass objects: 9 from your search and the text query, 3 from *broader java* |
| masker, Ivoorkust | *maskers (beeldhouwwerk)*, sculpted masks | 10: also the 6 the text query found through "Houten masker" in their titles |

*java* has strays too: *Ontong Java* (an atoll in the Solomon Islands) and the material *kapok*.

**What can't be removed after the search:** themes, for now: take them out before the search instead. Since 10 December 2026 the pool records what each object depicts (for the reasons on the cards), so hiding the objects a theme brought in could be added.

**What stays** (`modules/concept_removal.py`):
- an object also catalogued under another concept of the same keyword: a kris hilt of crystal glass is still a kris hilt. Keywords of the same kind count together: in *masker, hoofdtooi*, a sculpted mask that is also a headdress stays;
- what a broader alternative found by *climbing* from the removed concept: those objects are catalogued under its siblings, not under the concept itself. Only concepts count, not queries. The alternative's label stays as it was too;
- what the search's limit of 1,000 objects cut off doesn't come back; searching again without the concept would find it.

### The last concept of a keyword: searching again

Hiding the objects of a keyword's last concept would empty the feed for that word. So its × runs your search again, without that concept. The word then has no concept left, and is treated like a word that matched nothing (`modules/text_query/README.md`): its letters are looked up in the objects' titles and descriptions instead. With a place or material in your keywords, only the records from there are searched. Without one, every record of the collection is searched, which takes about a minute; the page warns about the wait.

Example, *angst* (fear): it matches five concepts, all strays found inside other words: *ontvangstruimten* (reception rooms), two fishing and hunting types (*visvangst*) and two periods (through their other name, *Overgangstijd*). Remove four of them with their ×: the feed empties, since every object was catalogued under one of them. Remove the fifth: the search runs again, and finds the 341 objects whose title or description uses *angst*, *angstig* or *angstaanjagend* (8 December 2026).

When the search runs again, every concept you removed before is left out of it too. ↺ on any of them runs the search again with that concept put back.

## Surprises to know about

- **Partial matches are kept on purpose.**
  - They catch Dutch compounds and plurals: *masker* → *maskers*, *dansmaskers*.
  - They also pull in neighbours: *familie* → *familiewapens*, *familieportretten*; *rouw* → *rouwkleding*, *rouwlinten*. Those become types in your search (any of them).
  - Words are not lemmatised: *houten* (wooden) does not match the material *hout*.
- **English alternative labels.**
  - Some English words match through them: `africa` → *Afrikaans* (the cultural origin) and *Afrika naar regio*, not the geographic *Afrika*.
  - Occasionally they match something unexpected: `family` also gives the place *Chadisch-sprekende volken*.
- **Two English words of one phrase are two words.** *feather ornaments* means ornaments of feathers, but both words are types, so the search asks for anything with a feather type or an ornament type: 1,000 objects, where the vote gave 559.
- **Bracketed notes are matched too.** Labels carry notes that tell concepts apart: "Cuanza (rivier)", "Gharyan (populated place)", "Chihuahua (deelstaat)". Short words match the start of a note's words: *pop* matches 57 towns through "(populated place)", which makes *pop* a place word, so *pop, China* asked for anything from China or from those towns. See the measurement under Open.
- **A concept not in the files**, without an endpoint (no `SPARQL_ENDPOINT_URL`), counts as a type.
- **The files must match the collection's vocabulary.** They hold the same 22,967 concepts and 23,151 parent links as the endpoint (checked 7 December 2026; one wrong parent, *betelscharen*, was corrected). Export them again when the museum updates its thesaurus.

## History: the vote, and why it went (7–8 December 2026)

**What the vote did.** Until 7 December 2026, step 3 collapsed a word's matches into a few shared parents. Each round, every match voted for its parent concept. A parent with two or more votes replaced its voters; a match whose parent got only its own vote was dropped. For *rivier*, the 335 river places voted their way up to the three regions they share most: Indonesië, Zuid-Amerika and the Papua lowland. Your search then asked for *anything* from those regions.

**Why it existed.** It came with the first KeywordMatching (3 July 2026), when every match was a type in one list and the query walked the hierarchy itself (`skos:narrower*`); one shared ancestor kept that query short. Concepts are now expanded before querying, so that reason is gone.

**Why it went.** It judged by the shape of the hierarchy, not by what the word means:
- it climbed to concepts the word does not name: *rivier* became three regions, *kansas* the USA, *middel* "any type". In a sample of 400 label words, 151 of the 278 collapses landed on a concept the word does not match;
- it dropped good matches that had no matched neighbour: *maskers (beeldhouwwerk)* for *masker*, the material *koffie* for *koffie*, and the krisses themselves for *kris*, which became "stands by function";
- the 2 December fix that kept the concept the word names (*japan* had lost *Japan*) is no longer needed, since nothing is dropped.

**First replacement (7 December): every word must hold.** With all matches kept, the old rule (AND across features) would have turned a stray into a requirement: *zilver, Indonesië* would ask for silver photo prints. So each word became its own requirement. That made two words of the same kind narrow each other: *masker, hoofdtooi* found nothing (an object is rarely both), and manual labour 26 objects.

**Now (8 December): same kind = either, different kinds = both**, as above.

**Measured** on the endpoint (q₀, at most 1,000 objects):

| Search | With the vote | 7 Dec: every word | Now |
|---|---|---|---|
| rivier | anything from 3 regions | 1,000 from river places or of river types | same |
| rivier, Suriname | 1,000: anything from the 3 regions or Suriname | 812: Surinamese rivers or river pictures from Suriname | same |
| kris, Java | 41 kris stands | 1,000: krisses, their hilts, blades, sheaths and stands, and crystal glass (*kristal*), from Java | same |
| masker, Ivoorkust | 63 | 69: the same 63, and 6 through the mask concepts the vote dropped | same |
| masker, hoofdtooi | 1,000 masks or headdresses | 0 | 1,000 masks or headdresses |
| wayang puppets | 1,000 with a wayang or a puppet type | 1,000 that are both | 1,000 with either |
| inequality (*slavernij, slaven, plantage, status, Suriname*) | 4 | 0 | 4 |
| manual labour (*gereedschap, werktuig, landbouw, Japan*) | 1,000 | 26 | 1,000 |
| gezelligheid (*koffie, feest, samenkomst, Indonesië*) | 0, in 0.7 s | no answer: the endpoint gives up after 57 s | no answer |

The other twelve demo searches find as many objects as with the vote, most of them the limit of 1,000; *feather ornaments* is under [Surprises](#surprises-to-know-about).

**Costs, not fixed:**
- **Some searches are slower.** *zilver, Indonesië* took 2.9 s and now 22 s (cold); *kris, Java* 22 s and now up to 39 s; gezelligheid times out. A small type list with a large place list is slow on this endpoint whatever the rule: *feest, Indonesië* (2,291 places) times out with the vote too. Asking first for the word with the fewest concepts and checking the others per object (`FILTER EXISTS`) answered these in 0.7–2.7 s, but made manual labour time out. Not built.
- **Strays climb in the broader alternatives:** *broader kris* reaches West Sepik and West Bengal from the places *Krisa* and *Krishnanagar*; *broader masker, hoofdtooi* starts at *transparanten: fotografisch*, the parent of the stray *maskers (transparanten)*.
- **Many concepts per word.** *rivier* gives 312 concept chips. The river places share regions, but those don't contain *rivier*, so none is an umbrella: showing the regions instead would be the old vote again. The page folds the chips to two lines (at most 6 per word) with "+N more", which opens the whole list in its own scroll box. A stray can be removed with its chip's × ([Removing a concept chip](#removing-a-concept-chip)).

## Abstract themes: what the matcher does with them

The themes evaluation (kept locally in `documentation/evaluation/themes/`, not in the repository) searched five themes that no catalogue field encodes:
- jealousy: *afgunst, jaloezie, boze oog, Marokko*;
- father and son: *vader, zoon, erfstuk, Java*;
- inequality: *slavernij, slaven, plantage, status, Suriname*;
- manual labour: *gereedschap, werktuig, landbouw, Japan*;
- gezelligheid: *koffie, feest, samenkomst, Indonesië*.

The text query did most of the work: inequality 30 of 30 relevant, father and son 15 of 30 (the plain search 6), jealousy 10 of 26 (the plain search nothing). What follows is what the matcher contributed, good and bad.

### Fixed, then superseded: the vote dropped the place you typed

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

- **A word whose only concept is a stray still asks for it.** *jaloezie* asks for window blinds, *samenkomst* for rooms. Next to a large place, such a narrow type list makes q₀ too slow: gezelligheid times out (above), and until the fix in `app.py` that stopped the whole search, though the text query alone would have finished in 42 s.
- **Without a place, jealousy gave an empty feed and no message.** *jaloezie* matched a type, so the "add a place or type" error did not apply. q₀ found no window blinds, and with no place the text query did not run. The page now says both (`_search_notes`).
- **The stray concepts are visible** as concept chips, so a curator can see why q₀ looks odd.
- **The right themes are matched, and used.** *slavernij*, *feesten* and *kwade krachten* are exactly the thesaurus's own themes. q₀ leaves them out, because no object has a theme as its type; the theme query finds the objects that depict them (DESIGN.md §4).

### Word noise

The theme words go through the same word rule as the matcher (`modules/words.py`), in the text query:
- **Phrases are split.** "boze oog" becomes *boze* and *oog*.
- **Three-letter words match too much.** *oog* (eye) matches *oogst* (harvest) and eyelets: 16 of the 26 jealousy cards came through *oog*.
- **Five letters match anywhere:** *vader* also matches *Vaderland*.
- **No word forms:** *jaloezie* does not match *jaloerse* (jealous).

### Open (not built; discuss first)

- **Bracketed notes: match only whole words in them** (measured 10 December 2026, not changed). On the 1,500 most common words of the cached pools' titles and the demo searches, three rules were compared:

  | Rule | Words that change | Matches lost | Notes |
  |---|---|---|---|
  | ignore the notes | 99 | 737 | *rivier* 312 → 46: loses the river places, which are named only in "(rivier)"; *houtwerk* left with nothing |
  | in a note, only a whole word, or that word in plural | 68 | 410 (+2 unfolded) | *rivier*, *eiland*, *muziekinstrument* (→ "zwepen (muziekinstrumenten)"), *houtwerk* unchanged; no word left without a match |

  The 410 lost matches are strays: *deel* 136 → 2 ("(deelstaat)"), *nemen* 90 → 7 ("gouvernement"), *pop* 73 → 25 ("(populated place)"), *lak* ("(lake)"), *pen* ("(peninsula)"), *plat* ("(plateau)"), *wit* ("(with nails)"), *armen* ("(garment)"). Cutting the plural from your word as well was tried and dropped: *houten* would start matching wood species through "(hout)", although it does not match *hout* itself.

- **The text query's constraint rule** for a word that is several things: *koffie* is a word to look for (mostly types), but *rivier* (309 river places) is a constraint, so it is never looked up in the records. A constraint only when *more* than half its concepts are places or materials, or let the curator mark a word as a theme.
- **The matched themes as text-query words** too (their labels next to the typed words). Using them through what an object depicts is built: the theme query.
- **Keep quoted phrases together** ("boze oog", "feather ornaments"), and drop or warn about 3-letter words.
- **Word forms and synonyms** proposed by the chat assistant (*jaloers*, *nijd*; *erfstuk*, *pusaka*) for the curator to confirm (decision 14 in `DESIGN.md` §12).
- Elsewhere, from the same run:
  - the broader type climb reached *Objecttrefwoord*, the top of the type thesaurus, i.e. "any type" (`modules/alternative_queries/`);
  - the main side's slow runs, 44 and 52 s.

## For the chat: the thesaurus around a search

`neighbourhood.py` (`ThesaurusNeighbourhood`) gives the chat assistant the thesaurus terms near what the curator is doing, from the same CSV files:
- for each searched concept and each type, place and material of the kept objects: its broader term, a few narrower and a few related terms (siblings);
- the themes whose labels match words of the description.

Grouping nodes ("… naar …") and top categories are skipped, and each concept's feature comes from its top category in the CSV, so no endpoint is needed. See `modules/chat_model/README.md`.

Tests: `tests/test_words.py` (the matching rule), `tests/test_concept_removal.py` (removing a concept chip), `tests/test_thesaurus_matcher.py` (every match kept unless below an umbrella, the words of each concept), `tests/test_alternative_queries.py` (the requirements: same kind, different kinds, places within each other; and their broader alternatives), `tests/test_curation_assistant.py` (the neighbourhood).
