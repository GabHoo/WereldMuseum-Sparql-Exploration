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

There is one alternative per keyword word your search asked for (`modules/concept_matching/README.md`: each word is one requirement). That word's concepts are replaced by their broader concepts, and the other words stay as you typed them. For `masker, Ivoorkust`:

| Alternative | Asks for |
|---|---|
| broader masker | objects from Ivoorkust of a type next to masks |
| broader ivoorkust | masks from a place next to Ivoorkust |

A word with concepts of several features (`rivier`: river places and river types) climbs in each, and its alternative asks for any of the broader concepts, as your search asks for any of the word's concepts.

The query asks for the broader concept **minus** the original (the siblings and everything below them), so its `LIMIT` is spent on objects your search did not find. One level up can add almost nothing, so it climbs one level at a time:

- until it adds at least `ALTERNATIVE_MIN_NEW` (50) new objects;
- for at most `ALTERNATIVE_MAX_LEVELS` (3) levels;
- never up to a top concept of the thesaurus, which would mean "any type" or "anywhere".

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
- **Words of the same kind.** Each word's alternative keeps the other words, and few objects are both a sibling of one and the other: `masker, hoofdtooi` took 2.3 s with one alternative before 7 December 2026, and now about 100 s with two, one timing out.
- **Strays climb too.** Every concept of a word climbs, so a stray one does as well: *broader kris* reaches West Sepik and West Bengal from the places *Krisa* and *Krishnanagar*.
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
ALTERNATIVE_MIN_NEW=50          # climb until an alternative adds this many
ALTERNATIVE_MAX_LEVELS=3
```

Tests: `tests/test_alternative_queries.py`.
