# Text query: your keywords as words in the records

The main query ("your search", q₀) finds the objects that the museum *catalogued* under the concepts you typed. The text query runs next to it and looks your keywords up as plain words in the objects' **titles and descriptions**, within the places and materials you gave. It runs at every surprise level, also at s = 0. Its cards carry a green tag, *words*; the full label, *your words in the records: …*, is in the tooltip, the detail view (hover) and the query chips above the feed.

| Keywords | Constraint (kept) | Words looked for | What it adds |
|---|---|---|---|
| `amuletten, Suriname` | place: Suriname | amulet | objects from Suriname whose record mentions an amulet, whatever their type, e.g. white clay "gebruikt voor het insmeren van amuletten", catalogued as a magical object |
| `grafbeelden, Ghana, begrafenis, rouw` | place: Ghana | grafbeeld, begrafenis, rouw | mourning cloths, funerary pots, a fish-shaped coffin: textiles, vessels and furniture, not grave figures |
| `Oceanië, rouw, familie` | place: Oceanië | rouw, familie | objects from Oceania whose record mentions mourning or family |
| `Suriname` | place: Suriname | — | no text query: nothing to look for |
| `amuletten, rouw` | — | amulet, rouw | no text query: nowhere to look (see "Why a place or material is required"); the page says so above the feed |
| `afgunst` | — (the whole collection) | afgunst, at a word start | 54 objects whose title or description uses *afgunst* (envy), mostly amulets against the evil eye: "…gevoelens van afgunst, het zg. boze oog, te neutraliseren". *afgunst* matches no concept (see the exception below) |

## Why it exists

A curator's theme often cuts across the museum's catalogue types:
- Winti objects that protect against evil spirits are catalogued as *magische objecten*, *bezweringsattributen* or *krachtobjecten*, not as *amuletten*;
- Akan mourning cloths are catalogued as shoulder cloths;
- the sacred flutes of a Sepik initiation are catalogued as flutes.

A thesaurus query can't reach them, because the theme is not their type. Their records do say what they are for: *"Magische bezem, waarmee de wintipriester tijdens rituelen boze geesten verjaagt"* (a magic broom with which the Winti priest drives off evil spirits during rituals).

The evaluation of 30 November found that a search on the description's words was the strongest single source of on-theme objects. In two of the three searches, 28 of its first 30 cards were on-theme; 13 and 28 of those were objects the main query cannot reach (`DESIGN.md` §4).

## What it searches: everything except the type

The text query keeps your **places and materials** as constraints. Your **other keywords**, including the object type, become **words to look for** in the records.

**Why the type turns into a word:**

1. **The type is how the museum classified an object; a theme cuts across classifications.** A mourning cloth is a textile, a funerary pot a vessel, a Winti broom a "magical object".
2. **Keeping the type as a constraint would add nothing.** Objects of the type you typed, from the place you typed, are exactly what the main query already found.
3. **As a word, the type is not lost.** `amuletten` becomes the word *amulet*, so any record that *mentions* amulets is found, whatever its type.

**Why place and material stay constraints:**

1. **They are meant literally.** Where an object comes from and what it is made of are facts of the object, not catalogue choices. A curator asking for Suriname wants Suriname.
2. **They keep the query small enough to finish** (next section).

### Why a place or material is required

Without one, the query would read the text of the whole collection. For one theme, the regex words of the evaluation matched 5,221–21,124 objects, and counting them took about 40 s. That is close to the endpoint's 57 s limit, and with a `LIMIT` the endpoint returns an arbitrary 1,000 objects in its own storage order, not the most relevant. So keywords without a place or material get no text query; your search runs as before.

**One exception: words without a concept.** A word that matches no concept at all (*afgunst*, *jaloers*, *erfstuk*), or whose concepts you all removed with the chips' × (*angst*, below), gives your search nothing to ask for, so without a place or material it would not be searched anywhere. Such words are looked up in every record of the collection:
- **only at the start of a word.** Reading the whole collection, a word hidden inside others brings thousands of stray records: *angst* anywhere finds 2,977 objects, mostly *vangst* and *ontvangst*, at a word start 341 (*angst*, *angstig*, *angstaanjagend*). It is not faster: the endpoint reads every title and description either way;
- **it takes about 40 s** the first time (*afgunst*: 54 objects in 37 s; 52 s right after a server start), instant when repeated (the endpoint caches it). The endpoint has no text index that could make it faster (checked 8 December 2026). So before the search runs, the page asks whether to look them up in every record, saying it takes about a minute (the concept check, `POST /concepts`); the button reads *Search the records (about a minute)*;
- **above the feed** a note says what the feed shows: objects whose title or description uses the word, from the whole collection;
- your other keywords stay with your search: in *afgunst, amulet*, your search asks for amulets, and only *afgunst* is looked up in every record.
- *angst* matches five concepts, all inside other words (*visvangst*, …). Your search asks for them unless you take them out with the chips' × before searching. After the search, removing the last one runs the search again, and *angst* is then looked up in every record: 341 objects (`modules/concept_matching/README.md`, "Removing a concept chip").

## Which keywords are words

Each keyword word is matched on its own against the thesaurus, with the same matcher as your search (`modules/concept_matching/`):

- **A constraint** if at least half of the concepts it matches are places or materials. Example: `Oceanië`. Constraint words combine as in your search (`modules/concept_matching/README.md`): words of different kinds must all hold, words of the same kind are alternatives, and a place within another narrows it. `Suriname, hout` means wood AND Suriname; `Japan, China` Japan OR China; `Java, Indonesië` Java.
  - Because the rule counts concepts, `rivier` (309 river places, 3 types) is a constraint, not a word to look for: an object must come from a river place, and *rivier* is not looked up in the records. Open: `modules/concept_matching/README.md`.
- **A word to look for** in every other case:
  - it matched types: `amuletten`; `rouw` → *rouwkleding*, *rouwlinten*;
  - it matched themes: `begrafenis` → the funeral ritual;
  - it matched nothing at all: `grief`;
  - it matched mostly types and one stray place: `family` → *familiewapens*, … and the place *Chadisch-sprekende volken* through an English label.

Note the difference with your search:
- **Type keywords are used twice.** Your search asks for them (`rouw`: one of *rouwkleding* and the other mourning types); the text query also looks them up as words.
- **Themes are never constraints.** These are concepts under *Functie en Context*, such as *begrafenis*, *rouwritueel* and *familie*. No object has them as its type, so only the text query uses them.

## How a word matches

One rule, shared with the thesaurus matcher (`modules/words.py`):

- **Plural endings are cut off:** `amuletten` → *amulet*, `maskers` → *masker*, `geesten` → *geest*; `begrafenis` stays as it is. It's a rough cut, not a full stemmer: `graven` → *grav* also finds *gravure*.
- **Words of 5 or more letters match anywhere**, so they also find Dutch compounds that end in them: *masker* in *dansmasker*, *amulet* in *beschermingsamulet*.
- **Shorter words match only at the start of a word**, because short words hide inside longer ones: *rouw* finds *rouwkleed* but not *vrouw*, and *graf* finds *grafbeeld* but not *fotografie*. In the Ghana records, "rouw" anywhere matches 194 objects, 168 of which contain "vrouw"; at the start of a word it matches 32.
- **Case is ignored. The fields searched** are title and description (`TEXT_QUERY_FIELDS`, read from `artifact_fields.json`).

## Type the words in Dutch

The records are Dutch. English words find a fifth as many objects or fewer (titles and descriptions, within the place):

| Place | English words | Dutch words |
|---|---|---|
| Ghana | funeral, grief, mourning, burial: 20 objects | begrafenis, rouw, uitvaart, graf: 90 |
| Suriname | protect, evil, spirit, witchcraft: 17 objects | bescherm, kwaad, geest, hekserij: 160 |

The query's chip above the feed shows how many of its objects are in the pool, so a word that finds almost nothing is visible. A later step could have the chat assistant propose Dutch words for the curator to confirm.

## How its objects enter the feed

The text query is on the **main side**, with your search. The sampling (`modules/sampling.py`, `SAMPLING=by_query`) gives the main side 1 − s and splits it equally between your search and the text query. The alternative queries (surprise side) share s.

| s | Your search | Your words | Each of 2 alternatives |
|---|---|---|---|
| 0 | 50 % | 50 % | — (they don't run) |
| 0.25 | 37.5 % | 37.5 % | 12.5 % |
| 0.5 | 25 % | 25 % | 25 % |
| 1 | 0 % | 0 % | 50 % |

- **When one query runs out, the other on its side takes over its share.** In the Ghana search, "your search" has 3 objects; after them, the text query has the main side to itself.
- **Each query shows its most relevant objects first**, by the text score against the description.
- **An object found by both queries counts as "your search".**

## Cost and limits

- **Time:**
  - One query, run in parallel with fetching your search's metadata and with the alternative queries.
  - Measured cold: 2.7–9.9 s; repeated: 0.1 s, because the endpoint caches results.
  - Then the metadata of the new objects (1–1.6 s for 200–600 objects) and their text scores (1–2 s).
- **`TEXT_QUERY_LIMIT`** (default `POOL_LIMIT`, 1,000). A very common word reaches it, e.g. *familie* in Oceania; the endpoint then returns an arbitrary 1,000 of the matches.
- **It never stops a search.** If the query fails or times out, it is skipped (and logged), and the search goes on without it.
- **The page says when it did not run** (`explain_skip`, shown by `app.py` `_search_notes` above the feed): your words had no place or material to search within, or the query failed.

## The query

For `amuletten, Suriname` (shortened):

```sparql
SELECT DISTINCT ?artifact WHERE {
  VALUES ?place { <Suriname> <Paramaribo> … }          # every place below Suriname
  ?production crm:P7_took_place_at ?place .
  ?artifact crm:P108i_was_produced_by ?production .
  { ?artifact dct:title ?value . }
  UNION
  { ?artifact crm:P67i_is_referred_to_by ?text . ?text rdfs:label "Description" ;
              crm:P190_has_symbolic_content ?value . }
  FILTER(REGEX(STR(?value), "amulet", "i"))           # short words: "(^|\\W)rouw"
}
LIMIT 1000
```

Only letters, digits and hyphens of a keyword reach the regular expression, so a keyword can never change the query.

## Configuration

```ini
TEXT_QUERY=words                      # empty: no text query
TEXT_QUERY_FIELDS=title,description   # Artifact fields to search (artifact_fields.json)
TEXT_QUERY_LIMIT=1000                 # default POOL_LIMIT
```

## Code

| File | What |
|---|---|
| `base.py` | `TextQuery` interface: `generate(keywords) -> Source \| None`; `TEXT`, the source id |
| `words_in_records.py` | `WordsInRecords` (`TEXT_QUERY=words`): split, build, run |
| `_stub.py` | template for another text query (e.g. words proposed by the chat assistant) |
| `../words.py` | splitting, stems and the matching rule, shared with the thesaurus matcher |

Tests: `tests/test_text_query.py`, `tests/test_words.py`.
