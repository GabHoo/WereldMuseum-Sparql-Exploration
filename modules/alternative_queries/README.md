# Alternative queries: the surprise side

When the surprise slider is above 0, a search runs **alternative queries** next to your own. Each finds objects *near* what you asked for, which your search could not return. Their cards carry a purple tag with the kind of query, *broader*; the full label, e.g. *broader ivoorkust: Guinee-kust*, is in the tag's tooltip, in the card's detail view (hover) and on the query chips above the feed.

## Sources and sides

Every query of a search is a **source** (`Source` in `base.py`): an id, a label for the page, the find query and the object URIs it found. Each source is on one of two **sides**:

| Side | Sources | Runs | Share of the feed |
|---|---|---|---|
| main | your search (q₀) and the text query (`modules/text_query/`) | always | 1 − s |
| surprise | the alternative queries made here | only when s > 0 | s |

- **Each side's share is split equally over its sources** by the sampling (`modules/sampling.py`), however many objects they found. A source that runs out hands its share to the others on its side.
- **An object found by several sources belongs to the first:** your search, then the text query, then the alternatives in order. That is the tag it gets.
- **The share holds per chunk too.** Before any feedback the feed follows the sampled order. After feedback, a share s of every chunk still follows it ("surprise cards", `DESIGN.md` §7.1), so the alternatives don't disappear when your keeps all come from your search.

## Broader (`ALTERNATIVE_QUERIES=broader`)

There is one alternative per **requirement** of your search: one keyword word, or several words of the same kind together (`modules/concept_matching/README.md`, "How your keywords become a search"). Its concepts are replaced by their broader concepts, and the other requirements stay as you typed them.

| Keywords | Requirements | Alternatives |
|---|---|---|
| `masker, Ivoorkust` | masker · ivoorkust | *broader masker*: objects from Ivoorkust of a type next to masks; *broader ivoorkust*: masks from a place next to Ivoorkust |
| `masker, hoofdtooi` | masker, hoofdtooi | *broader masker, hoofdtooi*: a type next to masks or next to headdresses |
| `rivier` | rivier | *broader rivier*: river places and river types climb each in their own feature; the alternative asks for any of the broader concepts |

**Climbing is not the matcher's umbrella.** The matcher only *folds* a match into another match of the same word (*dansmaskers* into *maskers (kleding)*), so nothing new is searched. An alternative *climbs* to parent concepts you did not type, on purpose, to show what is near your search. Every concept of a requirement climbs, strays included (see Known problems).

The query asks for the broader concept **minus** the original (the siblings and everything below them), so its `LIMIT` is spent on objects your search did not find. One level up can add almost nothing, so it climbs one level at a time:

- until it adds at least `ALTERNATIVE_MIN_NEW` (10) new objects;
- for at most `ALTERNATIVE_MAX_LEVELS` (3) levels;
- never up to a top concept of the thesaurus, which would mean "any type" or "anywhere".

Each level widens a lot: from *Ivoorkust*, level 1 (*Guinee-kust*) has 241 concepts beside yours, level 2 (*West-Afrika*) 407, level 3 (*Afrika*) 1,547. So an alternative climbs only when the level below adds almost nothing. Until 10 December 2026 the threshold was 50, which made it climb past neighbours that did add something (measured that day, your search kept as it is):

| Alternative | With 50 | With 10 |
|---|---|---|
| kris, Suriname: broader kris | 2 levels up: Sepik, India, glass, … (500 new) | 1 level: 37 new |
| amuletten, Suriname: broader suriname | 2 levels up: *Midden- en Zuid-Amerika* (135 new) | *Zuid-Amerika*, *Guyanas* (47 new) |
| rouw, Ghana: broader rouw | 2 levels up: *objectgenres naar vorm*, *kleding*, … (500 new) | ribbons, mourning jewellery, veils, … (17 new) |
| rouwkleding, Indonesië: broader indonesië | 2 levels up: *Azië* (125 new) | the same: one level adds 2 |

| Alternative for `masker, Ivoorkust` (your search: 63 objects) | Levels up | New objects |
|---|---|---|
| masker: *kleding naar functie* ∧ Ivoorkust | 1 | 1 → climb on |
| masker: *kleding* ∧ Ivoorkust | 2 | 53 ✓ |
| ivoorkust: masks ∧ *Guinee-kust* | 1 | 91 ✓ |

(Measured with the matcher before 7 December 2026, which gave *masker* one concept; it now also climbs from the sculpture masks and gas masks, and reaches *beeldhouwwerken* next to *kleding*.)

A search with a single keyword still gets an alternative: "Suriname" broadens to *Zuid-Amerika*.

## Reading the chips above the feed

```
your search · 40 in pool   your words in the records: amulet · 28 in pool   broader suriname: Midden- en Zuid-Amerika (2 levels up) · 119 in pool
```

- **The label** says which keyword was broadened, to which concepts, and how many levels up. "+4" means four more concepts were broadened to at once.
- **The number** is how many of the query's objects are in the working pool, the 300 sampled objects the feed draws from. It is neither what the query found nor what you have seen. Hovering shows all three: found, candidates (found, with an image, and not already counted under an earlier query), and in the pool.

## Known problems

- **Grouping nodes.**
  - The thesaurus has about 409 *guide terms* with labels like "… naar …" ("Culturele herkomst naar regio", "objectgenres naar functie"). They only sort the list below them: no object is catalogued with them, and they have no Getty (AAT) match.
  - Climbing into one can mean "anything": for `Africa` (the cultural *Afrikaans*), the broader place became "Culturele herkomst naar regio", i.e. every other region (Papua, Kyoto, …): 416 objects against your search's 18.
  - But it can also be exactly right: the Winti objects were found under *objectgenres naar functie* ∧ Suriname.
  - Proposed, not built: with a single keyword, don't climb into a guide term.
- **Slow climbs.** Climbing from a large concept such as a continent can take tens of seconds or time out (`Oceanië`). A failing alternative is skipped; the search goes on without it.
- **Strays climb too.** Every concept of a requirement climbs, so a stray one does as well: *broader kris* reaches West Sepik and West Bengal from the places *Krisa* and *Krishnanagar*. The label names the first broader concept, which can be a stray's: *broader masker, hoofdtooi* reads "transparanten: fotografisch", the parent of *maskers (transparanten)*. Removing the stray's concept chip hides only the objects catalogued under the stray itself, not what the alternative climbed to (`modules/concept_matching/README.md`, "Removing a concept chip").
- **Words of the same kind** share one alternative (since 8 December 2026). From 7 to 8 December each word had its own, keeping the other word, and few objects are both: `masker, hoofdtooi` took about 100 s, one alternative timing out; now 0.1 s.
- **Themes are not broadened.** Concepts under *Functie en Context* (funerals, family, …) are not catalogue types, so no find query uses them; the text query looks them up as words instead.

## Adding another kind

Copy `_stub.py`, implement `generate(concepts, main_ids) -> list[Source]`, add it to `REGISTRY["alternative_queries"]` in `config.py`, and set `ALTERNATIVE_QUERIES`. Ideas (`DESIGN.md` §4):
- provenance (same collector or acquisition);
- curated sets (`la:member_of`);
- concepts whose labels are close to the description;
- queries the chat assistant proposes.

New sources are on the surprise side by default (`Source.side`).

## Configuration

```ini
ALTERNATIVE_QUERIES=broader     # empty: no alternative queries
ALTERNATIVE_LIMIT=500           # objects per alternative query
ALTERNATIVE_MIN_NEW=10          # climb until an alternative adds this many
ALTERNATIVE_MAX_LEVELS=3
```

Tests: `tests/test_alternative_queries.py`.
