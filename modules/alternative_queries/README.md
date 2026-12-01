# Alternative queries: the surprise side

When the surprise slider is above 0, a search runs **alternative queries** next to your own. Each finds objects *near* what you asked for, which your search could not return. Their cards carry a purple tag with the kind of query, *broader*; the full label, e.g. *broader place: Guinee-kust*, is in the tag's tooltip, in the card's detail view (hover) and on the query chips above the feed.

## Sources and sides

Every query of a search is a **source** (`Source` in `base.py`): an id, a label for the page, the find query and the object URIs it found. Each source is on one of two **sides**:

| Side | Sources | Runs | Share of the feed |
|---|---|---|---|
| main | your search (q₀) and the text query (`modules/text_query/`) | always | 1 − s |
| surprise | the alternative queries made here | only when s > 0 | s |

- **Each side's share is split equally over its sources** by the sampling (`modules/sampling.py`), however many objects they found. A source that runs out hands its share to the others on its side.
- **An object found by several sources belongs to the first:** your search, then the text query, then the alternatives in order. That is the tag it gets.
- **The share holds per chunk too.** Before any feedback the feed follows the sampled order. After feedback, a share s of every chunk still follows it ("surprise cards", `documentation/README.md` §7.1), so the alternatives don't disappear when your keeps all come from your search.

## Broader (`ALTERNATIVE_QUERIES=broader`)

There is one alternative per feature you searched on (type, material, place). That feature's concept is replaced by its broader concept, and the other features stay as you typed them. For `masker, Ivoorkust`:

| Alternative | Asks for |
|---|---|
| broader type | objects from Ivoorkust of a type next to masks |
| broader place | masks from a place next to Ivoorkust |

The query asks for the broader concept **minus** the original (the siblings and everything below them), so its `LIMIT` is spent on objects your search did not find. One level up can add almost nothing, so it climbs one level at a time:

- until it adds at least `ALTERNATIVE_MIN_NEW` (50) new objects;
- for at most `ALTERNATIVE_MAX_LEVELS` (3) levels;
- never up to a top concept of the thesaurus, which would mean "any type" or "anywhere".

| Alternative for `masker, Ivoorkust` (your search: 63 objects) | Levels up | New objects |
|---|---|---|
| type: *kleding naar functie* ∧ Ivoorkust | 1 | 1 → climb on |
| type: *kleding* ∧ Ivoorkust | 2 | 53 ✓ |
| place: masks ∧ *Guinee-kust* | 1 | 91 ✓ |

A search with a single keyword still gets an alternative: "Suriname" broadens to *Zuid-Amerika*.

## Reading the chips above the feed

```
your search · 40 in pool   your words in the records: amulet · 28 in pool   broader place: Midden- en Zuid-Amerika (2 levels up) · 119 in pool
```

- **The label** says which feature was broadened, to which concept, and how many levels up. "+4" means four more concepts were broadened to at once.
- **The number** is how many of the query's objects are in the working pool, the 300 sampled objects the feed draws from. It is neither what the query found nor what you have seen. Hovering shows all three: found, candidates (found, with an image, and not already counted under an earlier query), and in the pool.

## Known problems

- **Grouping nodes.**
  - The thesaurus has about 409 *guide terms* with labels like "… naar …" ("Culturele herkomst naar regio", "objectgenres naar functie"). They only sort the list below them: no object is catalogued with them, and they have no Getty (AAT) match.
  - Climbing into one can mean "anything": for `Africa` (the cultural *Afrikaans*), the broader place became "Culturele herkomst naar regio", i.e. every other region (Papua, Kyoto, …): 416 objects against your search's 18.
  - But it can also be exactly right: the Winti objects were found under *objectgenres naar functie* ∧ Suriname.
  - Proposed, not built: with a single keyword, don't climb into a guide term.
- **Slow climbs.** Climbing from a large concept such as a continent can take tens of seconds or time out (`Oceanië`). A failing alternative is skipped; the search goes on without it.
- **Themes are not broadened.** Concepts under *Functie en Context* (funerals, family, …) are not catalogue types, so no find query uses them; the text query looks them up as words instead.

## Adding another kind

Copy `_stub.py`, implement `generate(concepts, main_ids) -> list[Source]`, add it to `REGISTRY["alternative_queries"]` in `config.py`, and set `ALTERNATIVE_QUERIES`. Ideas (`documentation/README.md` §4):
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
