# Theme query: objects that depict your themes

Your search (q₀) asks for objects by type, place and material. Themes, the thesaurus's *Functie en Context* concepts such as *slavernij*, *begrafenis* or *sociale ongelijkheid*, are never an object's type, so q₀ cannot search on them. The museum does record them as what an object **shows**. The theme query asks for those objects. It runs next to your search and the text query, at every surprise level, and its cards carry a teal tag, *theme*.

| Keywords | Themes matched | What the theme query adds |
|---|---|---|
| `ongelijkheid` | *sociale ongelijkheid* | 261 objects, where q₀ has nothing to search on: a print of the weekly wage payment to enslaved women, *Koopvrouwen en een groep Creoolse mannen*, an *arpillera* |
| `slavernij` | *slavernij*, *afschaffing van slavernij*, *kolonialisme en slavernij*, … | 562 objects: paintings, lithographs, posters |
| `grafbeelden, Ghana, begrafenis, rouw` | *begrafenis*, *uiting van rouw*, *rouwritueel*, … | 15 objects, among them a Japanese funeral procession (not limited to Ghana, see below) |
| `masker, Ivoorkust` | none | no theme query |

## Where the themes are in the data

An object can show several *visual items*:
- one holds its **photo** (`la:digitally_shown_by`); almost every photographed object has one;
- one per **depicted subject**, which `crm:P138_represents` a concept. Only objects that represent something other than what they materially are have these.

```
?object crm:P65_shows_visual_item ?visual .   ?visual crm:P138_represents ?theme .
```

The painting *Een man van gemengde afkomst*, for example, depicts *slavernij* (a theme), *hoeden*, *wandelstokken* and *mannenkleding* (types), and *Frans-Guyanees* (a culture).

In the Wereld Museum data:
- 22,692 objects depict something (48,467 links);
- 8,668 of them depict a theme, using 335 of the 1,291 themes;
- they are mostly pictures: gouaches (1,823), lithographs (426), dolls (361), architectural drawings (350), paintings (292), labels, advertising and matchboxes (about 270 each), prints and watercolours (about 200 each);
- the most used themes are plant medicines (1,201), extraction of raw materials (1,052), circulation of goods (759), religious buildings (696) and colonialism and imperialism (336).

## How it works

1. **The themes:** the matched concepts with the feature `context` (`modules/concept_matching/`), each with every theme below it (the ConceptHierarchy, as q₀ does).
2. **The query:** the objects that show a visual item representing one of them, at most `THEME_QUERY_LIMIT` (default `POOL_LIMIT`, 1,000). It takes 0.1–2 s.
3. **Not limited to your places.** A picture's production place is where it was made: a print of a Surinamese plantation printed in Amsterdam has the place *Amsterdam*. A place filter would drop exactly these depictions, so the query asks for every object that depicts the theme. One theme has at most about 1,200 objects, and your description decides which come first.
4. **On the main side,** with q₀ and the text query: the three share 1 − s (DESIGN.md §5.2). An object q₀ or the text query also found belongs to them.

**Only themes.** When the keywords match only themes, q₀ does not run and the theme query fills the feed; a line above the feed says so. Only when nothing depicts the themes does the search end with an error, asking for a place or material.

**It never stops a search.** If the query fails, it is retried once after 1.5 s (a busy endpoint sometimes answers 503), then skipped and logged.

## Limits

- **2 % of the collection.** Only objects with a depicted theme can be found this way, mostly pictures. For three-dimensional objects the text query (the words in their records) matters more.
- **Loose themes.** The matcher's partial matching can bring in broad themes: *status* also matches *uiting van groepsgebondenheid of persoonlijke status*, *plantage* matches *rubberproductie*. The matched themes are in the query chip's label.
- **Other places.** Without a place filter, a funeral search in Ghana also shows funerals elsewhere. Limiting to objects made in *or* depicting the place is open decision 16 (DESIGN.md §12).

## Configure

```
THEME_QUERY=depicts                   # empty: no theme query
THEME_QUERY_LIMIT=1000                # default POOL_LIMIT
```

Tests: `tests/test_theme_query.py`.
