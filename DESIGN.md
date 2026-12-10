# Exhibition Curation Tool — Design

> How the tool works and why (Part I), the Wereld Museum dataset it runs on (Part II), and the modules, data formats and API (Part III). Installing and running it: [README.md](README.md). Details of single modules are in the README of their folder: [concept_matching](modules/concept_matching/README.md), [text_query](modules/text_query/README.md), [alternative_queries](modules/alternative_queries/README.md), [chat_model](modules/chat_model/README.md).
>
> Sections marked **Implemented** describe the code as built (December 2026). Everything else is a proposal. Open choices are marked **Decision** and collected in §12.

**Part I — How it works**
[1 Why](#1-why) · [2 Overview](#2-overview) · [3 Inputs](#3-inputs) · [4 Retrieve](#4-stage-1--retrieve-candidates-text-only) · [5 Sample](#5-stage-2--sample-n) · [6 Multimodal](#6-stage-3--multimodal-enrichment) · [7 Explore and select](#7-stage-4--explore-and-select) · [8 Feedback loops](#8-feedback-loops) · [9 State and API](#9-state-and-api) · [10 Cost](#10-cost-budget) · [11 Status](#11-status-and-next-steps) · [12 Open decisions](#12-open-decisions)

**Part II — Dataset**
[13 Source](#13-source) · [14 Data model](#14-data-model) · [15 Size and coverage](#15-size-and-coverage) · [16 Pool sizes](#16-how-big-a-search-gets) · [17 Quirks](#17-quirks-that-matter-for-the-tool) · [18 What the metadata leaves out](#18-what-the-metadata-encodes-and-leaves-out)

**Part III — Modules and reference**
[19 Architecture](#19-architecture) · [20 Module reference](#20-module-reference) · [21 Data formats](#21-data-formats) · [22 Files](#22-files)

---

# Part I — How it works

## 1. Why

Curators exploring a collection rarely start with a fixed question. The question sharpens as they see objects ("berrypicking", Bates 1989), and the most useful objects are often ones they would not have thought to ask for. A tool that only answers the first query keeps the curator inside their starting point.

The collection's metadata adds a second limit. The Wereld Museum's records were largely produced in a colonial context:
- objects are classified with the museum's own Dutch thesaurus;
- they are attributed to places and "cultures" rather than to people (a maker is recorded for about 8 % of records, §18);
- they are described unevenly;
- they were photographed selectively.

A keyword search through this thesaurus retrieves what the institution's categories make findable. Any score based on that text favours well-documented objects.

The design responds on three fronts:

- **Several ways in.** Keywords go through the thesaurus, which is the institution's view. The same keywords are also looked up as words in the objects' own records, which reaches objects catalogued under other types. A free-text description scores objects in the curator's own words, outside the thesaurus categories. Images add what objects look like, independent of how they were catalogued.
- **Controlled surprise.** One knob, *s*, decides how far the tool strays from the keywords and from the curator's own feedback. It mixes in objects found by alternative queries, flattens the sampling, and keeps a share of every chunk free of feedback.
- **The curator stays in the loop.** Every selection steers what is shown next. The chat assistant suggests new directions; the curator decides what to search.

## 2. Overview

![The funnel: each step narrows the pool through another modality](documentation/figures/funnel.drawio.png)

*Figure 1. The funnel. Each stage narrows the pool through another modality, steered by another input of the curator (left). Surprise s lets objects in from beside the funnel at three stages (right, dashed). Bottom left, the conversational search recommendation: the chat assistant suggests keywords and angles that the curator can type (§8.2). The dashed line to the collection is a possible next step, not built: the assistant running such queries itself.*

The stages run from cheap to expensive: keywords narrow by metadata (thesaurus concepts and words in the records), the description by text, and keeps and rejections by image and text.

| Stage | Works on | Modality | Cost per object (§10) |
|---|---|---|---|
| 1 Retrieve | 10³–10⁴ candidates | text metadata | ~4 ms to fetch |
| 2 Sample | the same candidates | text | ~3 ms (mpnet) |
| 3 Multimodal | N ≈ 300 | image + text | ~0.1–0.8 s, in the background |
| 4 Explore and select | the N objects | two views: feed and map | — |

There are two loops:
- Keeps and rejections re-rank what the feed shows next (§7.1).
- The chat assistant suggests new searches, thesaurus terms and perspectives; the curator decides what to type (§8.2).

### From search to card, step by step (Implemented)

1. **Queries.** The keywords become thesaurus concepts (§4).
   - **Your search** (q₀) asks for objects catalogued under all of them.
   - **The text query** looks the keywords up as words in the objects' titles and descriptions, within the places and materials you gave.
   - **The theme query** asks for the objects that depict the themes the keywords matched (*slavernij*, *begrafenis*), made in or showing the places you gave. When none is, and s > 0, it looks anywhere.
   - When s > 0, the **alternative queries** ask for objects one concept broader.
2. **Candidates.** All objects found go into one list. Each remembers the first query that found it (its *group*), in this order: your search, the text query, the theme query, the alternatives. Objects without an image are dropped.
3. **Text score.** Every candidate's metadata text is compared with the description (§5.1).
4. **Sampling, once per search** (§5.2). Each position in the order first draws a query, then takes that query's most relevant object not drawn yet:
   - your search, the text query and the theme query share 1 − s;
   - the alternatives share s.

   The first 300 objects of this order are the *working pool*.
5. **The feed** (§7.1) shows the working pool in chunks, in the sampled order, until you keep or reject something. From then on, a share 1 − s of every chunk is ranked by your feedback, and a share s keeps following the sampled order (*surprise cards*). Cards already shown never change. **The map** (§7.2) shows the same pool, placed by similarity.

### What the surprise knob *s* does

| Where | s = 0 | s = 0.5 | s = 1 |
|---|---|---|---|
| Alternative queries (§4) | not run | run | run |
| Sampling: the alternatives' share of the order (§5.2) | none | half | all (your search and the text query come after them) |
| Feed after feedback: share of surprise cards per chunk (§7.1) | none: fully steered by your keeps | half | all: your keeps have no effect |

The text query and the theme query do not depend on *s*: they run at every level, on the main side with your search. Only the theme query's second try, from anywhere when nothing in your places depicts the themes, needs s > 0: it is on the surprise side.

### Two kinds of vectors

They are easy to mix up:

| Vectors | Of what | Used for | When |
|---|---|---|---|
| **Text score** (`RELEVANCE_MODEL`, mpnet) | the description, and each candidate's metadata text | ordering each query's objects, best first, before any feedback (§5) | every candidate, during the search |
| **Object vectors** (`EMBEDDING`: `multimodal` = image + text, or `metadata_text`) | each working-pool object | comparing unseen objects with what you kept or rejected (§7.1); placing objects on the map (§7.2) | in the background, only for the working pool |

## 3. Inputs

| Input | Used in | Role |
|---|---|---|
| **Keywords** | stage 1: thesaurus concepts for your search; the same keywords as words in the records (text query) | *what* to fetch: the institution's categories, plus the records' own words (§4) |
| **Description** | stage 2 (text score) | *which* of the fetched objects to favour, in the curator's own words |
| **Surprise** *s* ∈ [0, 1] | stage 1 (alternative queries), stage 2 (sampling), stage 4 (feed) | *how far to stray* from the keywords and from your own feedback (table in §2) |

Without a description, the keywords also serve as the description text.

## 4. Stage 1 — Retrieve candidates (text only)

**Retrieval in steps** (Implemented). Every query to the endpoint is stopped after about 57 s (§17), so retrieval is split into several small queries instead of one big one. The first image is downloaded only after sampling, for the working pool:

| Step | What happens | Queries to the endpoint | Result | Measured |
|---|---|---|---|---|
| 1 Concepts | the keywords are matched against the thesaurus files (ConceptMatcher, [`modules/concept_matching/README.md`](modules/concept_matching/README.md)); each concept's feature (type, material, place, or context for themes) is its top category in the files | none (one per concept only for a concept not in the files) | concepts per feature | milliseconds |
| 2 Expand | each concept becomes itself plus everything below it, from the same files (`modules/concept_hierarchy.py`) | none (one per concept only for a concept not in the files) | concept URIs | milliseconds |
| 3 Find | q₀, the text query and, when s > 0, the alternative queries. An alternative that climbs adds a parents query, an expansion and a find query per level | one per query | **object URIs only**, at most `LIMIT` | 0.2–12 s; the text query 2.7–9.9 s |
| 4 Metadata | the ArtifactFetcher fetches title, type, material, place, description, … and the image links of those URIs. q₀'s fetch runs while the text query and the alternatives run | one per 100 URIs, 8 in parallel (`FETCH_WORKERS`); one UNION branch per field in `artifact_fields.json` | text metadata and image URLs | ~4 s per 1,000 objects |
| 5 Filter | objects without an image link, or whose images are all known placeholders, are dropped | none | the candidates | — |
| — | *text score and sampling (§5): no queries* | | the working pool (N ≈ 300) | |
| 6 Images | thumbnails of the working pool, downloaded on the server in feed order; multimodal vectors in the background (§6) | none: HTTP downloads from `collectie.wereldculturen.nl`, 0.5–3 MB per original | thumbnails on disk | 0.3–1 s each, 4 at a time |

**Why the image check is in step 5.** A find query that asks for objects *with an image link* makes the endpoint follow the image path for every match, and for a concept with thousands of matches that times out: "masker" (2,148 matches) took more than 57 s with the check and 1–12 s without. The check runs on the fetched metadata instead, which contains the image links anyway. As a result, `LIMIT` also counts objects without an image: of the first 1,000 masks, 962 have one.

A new search cancels the previous search's thumbnail downloads as soon as it starts, so they don't slow down its queries.

**Main query q₀** (**Implemented**). The `concept_query` find query with `LIMIT` = `POOL_LIMIT` (default 1,000). A single concept already matches thousands of objects (§16): *maskers (kleding)* 2,148, costume by function 6,422, the place *Ivoorkust* 722.

Each concept is expanded first with a separate, cached query (`modules/concept_hierarchy.py`), and the find query lists the concepts directly; long queries are sent as POST. Letting the endpoint walk the thesaurus with `skos:narrower*` inside the query gives the same results, far more slowly:

| Query form | "masker, Ivoorkust" | Its broader variants |
|---|---|---|
| `skos:narrower*` inside the query | 26 s | timeouts (57 s) |
| concepts expanded first | 0.2–1.3 s | 0.2–13 s |

`LIMIT` without `ORDER BY` returns rows in the store's internal order. That is not a random sample, and it may lean toward particular acquisitions. When q₀ has more matches than `POOL_LIMIT`, we should either order randomly (`ORDER BY RAND()`, cost to be measured) or page through every match. **Decision:** the value of `POOL_LIMIT`, and random order or paging.

**When a query gives nothing** (**Implemented**).
- If q₀ fails (the endpoint gives up after about 57 s, e.g. when theme words add many types), the search goes on with the other queries. Only when they find nothing either does the curator get the error.
- If the keywords match only themes, q₀ has nothing to search on and does not run; the theme query still finds the objects that depict them (`ongelijkheid`: 261). Only when nothing depicts them does the curator get an error, asking for a place or material.
- A line under the query chips says when q₀ failed, did not run or found nothing, or when the text query did not run (no place or material to search within, or it failed). q₀'s chip then reads "no answer" or "not run", with the reason on hover.

**Text query: your keywords as words in the records** (**Implemented**, `TEXT_QUERY=words`; details in [`modules/text_query/README.md`](modules/text_query/README.md)). q₀ finds what the museum *catalogued* under your concepts. A theme often cuts across those catalogue types:
- Winti objects that protect against evil spirits are catalogued as *magische objecten* or *bezweringsattributen*, not as *amuletten*;
- Akan mourning cloths are shoulder cloths;
- sacred flutes are flutes.

Their records do say what they are for ("Magische bezem, waarmee de wintipriester … boze geesten verjaagt"). So the text query looks your keywords up as words in the objects' titles and descriptions:

| Keywords | Kept as constraint | Looked for as words |
|---|---|---|
| `amuletten, Suriname` | Suriname | amulet |
| `grafbeelden, Ghana, begrafenis, rouw` | Ghana | grafbeeld, begrafenis, rouw |
| `Oceanië, rouw, familie` | Oceanië | rouw, familie |

**Everything except the type.** Places and materials stay constraints; every other keyword, including the object type, becomes a word to look for.
1. **The type is how the museum classified an object, and a theme cuts across classifications.** Keeping it as a constraint would only return objects q₀ already has (same type, same place).
2. **As a word, the type is not lost.** `amuletten` becomes *amulet*, so a record that *mentions* amulets is found whatever its type, e.g. white clay "gebruikt voor het insmeren van amuletten", catalogued as a magical object.
3. **Place and material are meant literally:** they are facts of the object, not catalogue choices.
4. **They also keep the query small enough to finish.** Without one, it would read the whole collection: 5,000–21,000 matches for one theme, about 40 s, close to the 57 s limit. Keywords without a place or material therefore get no text query, except words that match no concept at all (*afgunst*): those are looked up in every record, at a word start, and the page warns that this takes about a minute (`modules/text_query/README.md`).

**Which keywords are words.** Each keyword word is matched on its own against the thesaurus:
- **a constraint** if at least half of its concepts are places or materials; constraint words combine as in q₀ (same kind: either; different kinds: both);
- **a word** otherwise: types (*rouw* → *rouwkleding*), themes (*begrafenis*), or nothing at all (*grief*).

Themes are the thesaurus's *Functie en Context* concepts. No object has them as its type, so q₀ ignores them; the text query looks them up as words, and the theme query finds the objects that depict them.

**How words match** (`modules/words.py`, the same rule as the thesaurus matcher):
- Plural endings are cut off (*amuletten* → *amulet*).
- Words of 5+ letters match anywhere, so also inside compounds (*dansmasker*). This also brings noise: English *anger* matches *hangers* and *Tangerang* (`modules/concept_matching/README.md`).
- Shorter words match only at the start of a word: *rouw* finds *rouwkleed*, not *vrouw*.

**Type the words in Dutch.** The records are Dutch. Within the place, English words found 20 (Ghana) and 17 (Suriname) objects; Dutch words found 90 and 160.

**In the feed** the text query is on the *main side* with q₀. They share 1 − s (with the theme query, when the keywords match themes), and when q₀ runs out (Ghana: 3 objects) the others take over its share (§5.2). It runs at every *s*, so s = 0 means "your search and your words".

**Theme query: objects that depict the themes** (**Implemented**; built by `concept_query` next to q₀, `ConceptQuery.theme_query`, and run in parallel by `app.py`). Themes are never an object's type, but the museum records them as what an object *shows*: an object shows a visual item that represents a concept (§14). That is the case for 22,692 objects, 8,668 of them with a theme (335 of the 1,291 themes are used); mostly pictures (gouaches 1,823, lithographs 426, dolls 361, paintings 292, prints and watercolours about 200 each).
- The query asks for the objects that depict one of the matched themes or a theme below it, at most `POOL_LIMIT`. It takes 0.1–2 s.
- **With a place in your keywords, it keeps to it** (since 10 December 2026): an object made there, or whose picture shows the place, since a picture's production place is where it was made (a print of a Surinamese plantation printed in Amsterdam), not what it shows. The places are those of your place words (`place_requirements`), not a place a word of another kind matched (*kris* → *Krisa*). Its label says so: "depicts: … · made in or showing Suriname". Without a place, the whole collection. Measured (0.1–0.9 s either way):

  | Search | Anywhere | Kept to the places |
  |---|---|---|
  | slavernij, Suriname | 562 | 107 |
  | slavernij, slaven, plantage, status, Suriname | 1,000 | 128 |
  | feest, Indonesië | 149 | 79 |
  | begrafenis, Ghana | 13 | 0 |
  | pop, China | 22 (puppetry prints from Java, …) | 0 |
  | ongelijkheid (no place) | 261 | 261 |
- **When nothing in your places depicts the themes, it looks anywhere** (since 10 December 2026), only when s > 0. *begrafenis, Ghana* finds no funeral picture made in or showing Ghana, so the theme query runs again without the place and finds 13 (a Japanese funeral procession, a funeral ceremony in a temple, …). These objects are not from your places, so they go on the **surprise side**, as a query of their own: "depicts: begrafenis · none made in or showing Ghana, so from anywhere". Their tag says so: `begrafenis · not from ghana`. It runs only when the first try finds nothing: a few objects from your place are a better answer than many from elsewhere. Of the searches above, *begrafenis, Ghana* (13) and *pop, China* (22) take this second try; the others find something in their places. At s = 0 there is no second try: the feed keeps to your search and your words.
- It makes theme-only keywords work: `ongelijkheid` finds 261 objects depicting *sociale ongelijkheid* or a theme below it, where q₀ has nothing to search on. Next to a place, it adds depictions from or of that place to the search.
- It runs at every *s* on the main side, like the text query (its second try, from anywhere, at s > 0 on the surprise side); it never stops a search. Its cards carry a teal tag.
- **Limits.** It reaches only the 2 % of objects with a depicted theme, mostly pictures. The matcher's loose matches bring in broad themes (*status* → *uiting van groepsgebondenheid of persoonlijke status*); take them out in the concept check.

**Alternative queries q₁ … q_k** run only when s > 0, in parallel with fetching q₀'s metadata (details in [`modules/alternative_queries/README.md`](modules/alternative_queries/README.md)). Each query, q₀ and the text query included, is a *source*:
- **Every object remembers the sources that found it.** Its tag shows the first: your search, then the text query, then the theme query, then the alternatives.
- **Every source is on a side.** q₀, the text query and the theme query are the *main side*; the alternatives, and the theme query from anywhere, are the *surprise side*. The sampling in §5 gives the sides 1 − s and s, whatever the sources find.

**Implemented: one concept broader** (`ALTERNATIVE_QUERIES=broader`, `modules/alternative_queries/broader.py`). There is one alternative per requirement of q₀ (a keyword word, or words of the same kind together). Its concepts are replaced by their broader concepts, and the other requirements stay as searched. The alternative asks for the broader concepts *minus* the original (the siblings and everything below them), so its `LIMIT` is spent on objects q₀ did not find.

One level up can add almost nothing, so the alternative climbs one level at a time:
- until it adds at least `ALTERNATIVE_MIN_NEW` (10; 50 until 10 December 2026, which climbed past neighbours that added 17–47 objects) new objects;
- for at most 3 levels;
- never up to a top concept of the thesaurus, which would mean "any type": the five categories (*Objecttrefwoord*, *Geografische Herkomst*, …) count as tops.

Measured for "masker, Ivoorkust" (q₀: 63 objects):

| Alternative | Levels up | New objects |
|---|---|---|
| masker: *kleding naar functie* ∧ Ivoorkust | 1 | 1 → keep climbing |
| masker: *kleding* ∧ Ivoorkust | 2 | 53 ✓ |
| ivoorkust: masks ∧ *Guinee-kust* | 1 | 91 ✓ |

Unlike dropping a constraint, this also works for a single keyword: "Suriname" broadens to *Zuid-Amerika*.

Other kinds for later, all cheap to build from the graph:

| Kind | Example for "masker, Ivoorkust" | Graph route |
|---|---|---|
| Relaxation: drop one constraint | all masks; all objects from Ivoorkust | leave out one feature block of q₀ |
| Siblings in the thesaurus | objects under the same parent concept as *maskers* | `skos:broader`, then `skos:narrower*` |
| Cross-feature | the same place, other object types | keep the place, vary the type |
| Provenance | objects from the same collector, expedition or acquisition | `P24i_changed_ownership_through` → `P23_transferred_title_from` or `P9i_forms_part_of` |
| Curated sets | objects the museum grouped into the same story (196 sets, 51,124 objects) | `la:member_of` |
| Description-driven | concepts whose labels are close to the description | embed the thesaurus labels, take nearest neighbours |
| Assistant-proposed | keywords the curator accepted in the chat (§8.2) | through the ConceptMatcher |

They plug into the same module type (`modules/alternative_queries/`; copy `_stub.py`):

```python
class AlternativeQueries(ABC):
    def generate(self, concepts, main_ids) -> list[Source]: ...
# Source: id, label shown to the curator (e.g. "broader ivoorkust: Guinee-kust"),
#         the find query (SPARQL), and the artifact URIs it found
```

The label matters: the page lists the queries above the feed, and each card from another query than your search carries its label, so the curator can see *why* an object is in the pool. In the row of queries, "broader suriname: Midden- en Zuid-Amerika (2 levels up) · 119 in pool" means that this alternative has 119 objects in the working pool (hover for found and candidates).

**Known problem: grouping nodes.**
- The thesaurus has about 409 guide terms labelled "… naar …" ("Culturele herkomst naar regio"). They only sort the list below them, and no object is catalogued with them.
- An alternative that climbs into one can mean "anything". For `Africa`, the broader place became every other region: 416 objects against q₀'s 18.
- It can also be right: the Winti objects come from *objectgenres naar functie* ∧ Suriname.
- **Decision** (§12): don't climb into a guide term for a single keyword.

**Fetch** (step 4 above). q₀, the text query, the theme query and the alternatives return URIs only. The ArtifactFetcher then fetches the objects' text metadata and image links in parallel batches of 100 (`FETCH_WORKERS`). Measured: 1,000 objects in 2.5–4.9 s with 8 batches in parallel.

## 5. Stage 2 — Sample N

This stage gives every candidate a score and then *samples* from them. At s = 0 the sample is a ranking by score. The higher *s*, the less the score fixes an object's place, and at s = 1 it plays no part. The curator's feedback re-ranks later (§7.1).

### 5.1 Text score (Implemented: `modules/relevance.py`)

Each candidate becomes one line of text, using `metadata_linearization` (e.g. `title · type · material · place · intended use · description`). That line is embedded once and cached per object. The description is embedded as a query, and the relevance of object *i* is

$$r_i = \cos\big(e(\text{description}),\ e(\text{text}_i)\big)$$

This relevance is then standardised over the candidate pool ($z_i$ = r_i minus the pool mean, divided by the pool standard deviation), so the temperature below works on a fixed scale.

If the curator changes the description later, only that one sentence is embedded again. The object vectors stay the same, so re-scoring 5,000 objects is a single matrix product and takes no noticeable time.

**Decision: which text model.**
- *mpnet* (used now): ~3 ms per object, but its vectors live in a different space from the image vectors.
- *EmbeddingGemma 2, text only*: ~15 ms per object, in the same space as the stage-3 image vectors.

Recommendation: mpnet for stage 2, and EmbeddingGemma 2 from stage 3 on, where relevance is computed again anyway.

**Thinly documented objects.** An object described only as "kokosnoot · Liberia" gets a less reliable score than one with a page of description. Sampling by raw relevance would push such objects down, which reproduces the documentation gap this design is meant to counter. The fix (Implemented): shrink short texts' scores toward the pool mean,

$$z_i \leftarrow \lambda_i\, z_i, \qquad \lambda_i = \frac{\ell_i}{\ell_i + \ell_0}$$

where $\ell_i$ is the length of the text in tokens and $\ell_0 \approx 20$–$30$. At this stage such objects are then neither buried nor boosted.

**Limitation.** Not buried is not the same as not penalised. The shrinkage keeps a short record at the pool mean, but the sampling still favours high scores. With `by_query` (§5.2) each query shows its objects strictly by score, so a short record at the mean comes after every better-scoring record of its query. With `pooled` at s = 0.25 (τ = 1/3), a well-matching long record (z ≈ 2) is about 400× more likely per draw than a short record at the mean; at s = 0.5 (τ = 1), about 7×. So at low surprise, short records enter the working pool, and the feed, after the well-documented matches; for masks that is the 43 % of records without a description (§15). Images cannot correct this here, because this stage runs over thousands of candidates. They count only later, once the curator gives feedback on the working pool's image + text vectors (§7.1). With `pooled`, a higher *s* flattens the temperature and gives short records more room; with `by_query`, it only moves cards between queries. Considered and not built: scoring each record only against records of similar length, treating short records' scores as uncertain, and adding broader thesaurus labels to short texts.

### 5.2 Surprise-aware sampling (Implemented: `modules/sampling.py`)

Each object belongs to one *group*, the first query that found it:
- q₀: every object that q₀ found, even if another query found it too;
- the text query: the objects it found and q₀ did not;
- the theme query: the objects it found and neither of those did;
- the theme query from anywhere (when the first found nothing in your places): the objects it found and none of those did;
- one group per alternative query, for the rest.

q₀, the text query and the theme query are the *main side*; the alternatives and the theme query from anywhere are the *surprise side*.

The group gives the tag on the card (§7.1). Whether it also steers the sampling depends on the method. There are two methods, switched with `SAMPLING` in `.env`, and both put *all* candidates in one order.

**`by_query` (default): a share per query.** Every position first draws a query, then takes *that query's most relevant object not drawn yet*. The main side gets $1 - s$ and the surprise side $s$, each split equally over its queries:

| s | q₀ | Text query | Each of 2 alternatives |
|---|---|---|---|
| 0 | 50 % | 50 % | — (they don't run) |
| 0.25 | 37.5 % | 37.5 % | 12.5 % |
| 0.5 | 25 % | 25 % | 25 % |
| 1 | 0 % (after the alternatives) | 0 % | 50 % |

When the keywords also match themes, the theme query takes a third of the main side: at s = 0, a third each for q₀, the text query and the theme query. Without a text query, q₀ has the main side to itself: at s = 0.5, 50 % against 25 % for each alternative.

- **A query that runs out hands its share to the others on its side.** In the Ghana search q₀ has 3 objects; after them, the text query has the main side to itself. A side that runs out hands everything to the other side.
- **The shares hold at every position, whatever the queries' sizes.** 5,000 main-query objects don't drown 200 alternative ones, and a third alternative query doesn't raise the alternatives' total share. At N = 300 and s = 0.3 there are 90 ± 8 alternative objects (checked in `tests/test_sampling.py`, also for positions 270–300).
- **No temperature is involved:** within a query, the order is by relevance. Sampling *within* each query, at a temperature rising with *s*, was tried and buried the alternatives' best objects: in the Winti search ("amuletten, Suriname"), 10 Winti objects among the broader type query's 12 most relevant were spread as deep as position 205.

**`pooled`: one pool, by relevance.** All candidates are sampled together, whichever query found them. The sample is drawn without replacement from $\text{softmax}(z/\tau)$, using the Gumbel-top-k trick (Kool et al. 2019): $\text{key}_i = z_i/\tau + G_i$ with $G_i \sim \text{Gumbel}(0,1)$, then sort by key. Surprise flattens the distribution:

$$\tau(s) = \tau_{½}\,\frac{s}{1-s}$$

| s | τ (τ½ = 1) | A strong match (z = 2) against an average object (z = 0), per draw | Order |
|---|---|---|---|
| 0 | 0 | — | sorted by relevance |
| 0.25 | 0.33 | 400× more likely | almost by relevance |
| 0.5 | 1 | 7× | relevance still counts |
| 0.75 | 3 | 2× | nearly flat |
| 1 | ∞ | 1× | uniform random: relevance is ignored |

The alternatives get no fixed share. They come in as far as their relevance and their number allow.

**What the choice changes.** The table below is a replay on the saved candidates of two searches (40 seeds; the first 30 cards). "Winti" counts the alternative objects whose record mentions Winti.

| s | `by_query`: alternatives / Winti | `pooled`: alternatives / Winti |
|---|---|---|
| "amuletten, Suriname" (q₀ 40, alternatives 370) | | |
| 0.25 | 26 % / 3.0 | 69 % / 2.7 |
| 0.5 | 51 % / 5.0 | 84 % / 1.4 |
| 1 | 100 % / 6.0 | 90 % / 0.5 |
| "Africa" (q₀ 18, alternatives 416) | | |
| 0.25 | 40 % (q₀ runs out after 18) | 89 % |
| 1 | 100 % | 95 % |

- With `by_query`, *s* sets the alternatives' share directly, and each query shows its best objects first, so the relevant alternatives come at s ≈ 0.5.
- With `pooled`, *s* acts only through the temperature. The alternatives' share follows their size: a large alternative fills most of the feed at any s > 0. Relevant alternative objects come early at low *s* and are diluted as *s* rises.

Our evaluation (three searches with abstract themes, first 30 cards, judged against a rubric written beforehand) points the same way. At s = 0.5, `by_query` showed 22, 7 and 12 on-theme cards from the searched place; `pooled` showed 8, 6 and 7. `by_query` keeps the main query in view (about half the cards) and puts each alternative's best objects first. It costs a little diversity: a Shannon index of 1.87 against 2.18 in the Winti search. Hence the default.

At s = 0 the two agree: no alternative queries run, and q₀ is sorted by relevance.

**Order.** The working pool keeps this order. The order of *all* candidates is stored: when the feed runs out, the working pool grows with the next N in the same order.

Starting values to tune: `SAMPLING=by_query`, N = 300 (`WORKING_POOL_SIZE`); for `pooled`, $\tau_{½} = 1$ (in standard deviations of *z*; `SURPRISE_TAU`).

The feed (§7.1) shows this order until the curator gives feedback. After that, a share *s* of every chunk keeps following it.

## 6. Stage 3 — Multimodal enrichment

Only the N objects in the working pool get images:
- thumbnails from the ImageCache, including the placeholder check (§20.7);
- vectors from the EmbeddingService, which encodes in the background, caches per object and serves by priority (§20.4). With `EMBEDDING=multimodal` these are EmbeddingGemma 2 *fused* vectors (image + text in one input).

The vectors are used for:

| Use | Status |
|---|---|
| **Feedback.** Rerank compares unseen objects with the kept and rejected ones (§7.1). With fused vectors, an object can be pulled up because it *looks* like a kept one, whatever its record says | built |
| **The map** (§7.2) | built (a first version) |
| **Description vs. image**, before any feedback (below) | not built (§12, decision 12) |

**Description vs. image.** Until the curator keeps something, the feed's order comes from the text score alone (§5). A record like "kokosnoot · Liberia" gets a score near the average: it is not buried, but nothing lifts it either. EmbeddingGemma 2 puts text and images in one space, so the description could also be compared with each object's fused vector:

$$r^{\text{mm}}_i = \cos\big(e_{\text{gemma}}(\text{description}),\ v^{\text{fused}}_i\big)$$

As vectors arrive, the unseen part of the working pool would be sampled again with $r^{\text{mm}}$, so the image can speak for objects whose text is thin from the first chunks on.

**Doubts.** The vectors take minutes, so this would only act some way into the feed. It also cannot help a thin record get *into* the working pool: that is decided over thousands of candidates, where images are far too slow. Not penalising short records therefore has to happen in the text stage (§5.1, §12).

**Cost.** A fused vector takes 0.3–0.8 s per object at 280 image tokens on Apple MPS. For N = 300 that is 1.5–4 minutes; at 70 image tokens it is about 4× faster (≈ 25–60 s). The interface doesn't wait:
- The feed starts in the sampled order; objects without a vector yet keep their place in it, and rerank already handles them (§7.1).
- The map waits until half the working pool has vectors, then fills in the rest as they arrive (§7.2).

**Decision:** N, and `EMBEDDING_IMAGE_TOKENS` (proposal: 70 or 140).

## 7. Stage 4 — Explore and select

Two tabs show the same working pool and share one selection. Keeping or rejecting an object in one tab shows in the other.

### 7.1 Feed (Implemented: `SELECTION=rerank`)

The feed is a grid of cards in its own scroll area, so the selection and the chat below stay within reach. It loads *chunks* of k objects (`N_PER_BATCH`, default 9) as the curator nears the end, via `/feed/next`, triggered by scrolling (an IntersectionObserver on a marker below the last card).

**Scrolling vs. re-ranking: only the future changes.** Cards already on screen stay where they are. Each new chunk is chosen from the unseen objects using the scores at that moment, so a keep influences the next chunk and never the cards the curator has already seen.

**Feedback against surprise, in every chunk.** Before the first keep or ×, a chunk is simply the next k unseen objects in the sampled order (§5.2). At a high *s* the first chunks are therefore already varied. After feedback, each chunk is split (`modules/selection/rerank_strategy.py`):
- a share 1 − s is **ranked**: rerank's best unseen objects by the score below;
- a share *s* are **surprise cards**: the next unseen objects in the sampled order, whatever the feedback. The share is rounded at random: s = 0.25 of 30 cards gives 7 or 8.

```
chunk of 10 after a keep, s = 0.3
ranked:    7 cards   ← most like what was kept (blended with the sampled order)
surprise:  3 cards   ← the next ones in the sampled order, feedback ignored
shown shuffled together
```

**Why.** Without the surprise cards, feedback would eat the surprise: after a few keeps, every chunk would be the objects most like them. With them, every chunk holds a tension between what the curator asked for and some randomness, and *s* sets the balance:

| s | Before feedback | After feedback |
|---|---|---|
| 0 | by relevance | ranked by the feedback score; no surprise cards |
| 0.5 | half from q₀, half from the alternatives, each by relevance | half ranked, half surprise cards |
| 1 | only the alternatives (`pooled`: uniform random) | only surprise cards: feedback has no effect (`pooled`: every chunk is random) |

With `SAMPLING=by_query` (the default) the surprise cards also bring the alternatives at a share *s* after feedback.

**Rerank's score:**

$$\text{score}_i = (1-\alpha)\, z(\text{prior}_i) + \alpha\, z(f_i), \qquad \alpha = \frac{|F|}{|F| + m}$$

- $\text{prior}_i$ is the object's place in the sampled order (§5.2), earlier = higher. Without feedback (α = 0) the feed simply follows the sampled order.
- $f_i$ is the feedback score: Rocchio or kNN on the `EMBEDDING` vectors (with `multimodal`, fused image + text), where kept objects pull and rejected ones push. Objects not encoded yet get 0 and keep their place in the order.
- *F* is the set of encoded feedback objects (kept and not relevant). With m = 3 (`RERANK_PRIOR_WEIGHT`), one keep gives α = 0.25, three 0.5, nine 0.75.
- **Near-duplicates** (cosine above 0.97, or identical title, type, material, place, date and maker) are never shown in the same chunk, whether ranked or surprise cards. A refused object is skipped for the next one.
- The chunk is shuffled, so ranked and surprise cards can't be told apart by position.

Without an embedding, rerank keeps the sampled order. The other strategies (`clustering`, `random`) serve as baselines and ignore *s* in the feed; clustering has its own exploration (§20.3).

**Making changes visible** (Implemented):
- a thin divider before the first chunk after feedback changed the order ("Re-ranked from your 2 kept");
- **why a card is here:** a small tag on each card names the keywords that brought it in (`modules/found_by.py`), coloured by the query that found it: your search (gold), the text query (green), the theme query (blue). A word found in the card's title or description is in quotes. A card from *kris, Java* reads `kris · java` when it is catalogued under a kris concept and a Java place, and `"kris" · java` when the text query found "kris" in its description. Cards only an alternative found keep its kind, **broader** (purple). Cards the theme query found anywhere, because nothing in your places depicts the themes, say where they are not from: `begrafenis · not from ghana`. The tag's tooltip, and the detail view's "Found by", give the query and every reason:
  - the matched concept behind each keyword, with the object's own value when it sits below the concept: *java → Jawa (place; its place: Midden-Java)*; *hope → merawanhout (material)*, through that wood's other name *Hopea*; *slavernij → kolonialisme en slavernij (theme; its picture shows: leven en werken als tot slaafgemaakte)*;
  - the found word in its text, marked: *"angst" in its description: …had grote bel[angst]elling voor…*, which shows that *angst* was found inside *belangstelling*.

  Reasons are worked out for every candidate when the pool is built (about 0.01 s), whichever query found it, and a removed concept chip drops out of them;
- **the detail view:** hovering a card for a moment shows it beside the card with a bigger picture (the whole object, not cropped) and every metadata field the fetcher returned: the query that found it, inventory number, type, material, place, date, maker, dimensions, intended use, acquisition, previous owners and the whole description. The pointer can move onto it to scroll a long description or copy text; it closes a moment after the pointer leaves both the card and the view. The card's own ✓ and × stay where they are;
- a row of the search's queries above the feed, each with the number of its objects in the working pool ("· 119 in pool"; hover for found and candidates).

A card counts as *seen* once it is rendered. Negatives are explicit: the × on a card.

**When feedback takes effect.** The next chunk is requested when the end of the feed comes within 400 px of view, so it is usually loaded while the curator still looks at the last cards. A keep therefore shapes the chunk after the one already loaded below them, and every chunk after that.

### 7.2 Map (Implemented: a first version)

**Layout.** A tab switch at the top of the pool panel, "Feed | Map". Everything around it stays in view and unchanged: the query bar, the matched concepts, the row of queries, the pool statistics, the selection and the chat. Both tabs show the same working pool and write to the same history.

A 2D projection of the working pool's vectors, as a different way to explore the same objects. Which image-based vectors are used matters little (fused, image only, or another vision-language model); the map uses whatever the Embedding module has. Without `EMBEDDING` there is no map.

**What is built** (`modules/map_layout.py`, `GET /map/<search_id>`, the map part of `templates/index.html`):
- **points:** a small thumbnail per object (128 px, `/thumb?size=128`, made from the cached 480 px one; ~2 KB each);
- **projection:** t-SNE from scikit-learn on the `EMBEDDING` vectors (cosine), under 1 s for 300 objects; PCA below 10 objects;
- **zoom and pan:** the mouse wheel, two-finger scroll or a trackpad pinch zooms around the pointer; dragging moves the map; the buttons + − and *fit* do the same. Thumbnails grow more slowly than the map, so zooming in spreads them apart;
- **hover:** the thumbnail grows and the detail view appears beside it (§7.1: the bigger picture and every metadata field), with the same ✓ and × as a feed card. A long description scrolls inside it. An object kept or rejected on the map counts as seen, so the feed won't show it later. Hovering alone doesn't count;
- **background:** light depot shelving (uprights and boards), one bay repeated without end. It moves at half the map's speed and grows slower than the thumbnails, so it reads as the back wall of a depot rather than as a grid the objects sit on;
- **marks:** a green ring when kept, faded when not relevant. The border is green for the text query and purple for an alternative query, as on the feed cards.

**Stability.** Positions are computed once per working pool and never move. A map that rearranges itself destroys orientation.
- The first layout waits until half the working pool has a vector (a pool of 20 or fewer waits for all of it). Until then the map shows how many are ready.
- Objects whose vector arrives later, and objects that join when the pool grows, are placed at the similarity-weighted mean position of their 5 most similar placed objects, with a small random jitter so they don't pile up on one spot. That works with any projection and needs no re-layout.
- The positions are saved in the search session, so a reload or a server restart shows the same map.
- The page asks for new points every 3 s (`?from=k`: only the points after the first k) until every object is placed. It stops after a minute without progress.

Measured on "masker, Ivoorkust", s = 0.5, with `multimodal` (cold): the first 152 objects appeared after 62 s, all 300 after about 2 minutes.

**Not built yet:**
- dots instead of thumbnails when zoomed out;
- **colour** by source beyond the border, with a legend. This would show where the surprising objects land relative to the main ones;
- **opacity:** the current score, which shows where feedback is pulling;
- **captions:** cluster labels from the existing `ClusteringStrategy` (the most common title in each cluster).

**Decision: which projection.**
- t-SNE: already available in scikit-learn; under 1 s for 300 points. Used now.
- UMAP: often keeps clusters better separated, but adds `umap-learn` as a dependency.
- PCA: instant, but crowded. Used for fewer than 10 objects.

Rendering: no canvas. Each point is an `<img>` placed by CSS from the zoom and the map's centre, so zooming and panning only change those three values.

### 7.3 The page (Implemented: `templates/index.html`)

A single page. The pool lives in the server's search session (§9); everything the curator does (cards shown, keeps, rejections, selection, chat messages, inputs) lives in the browser. On leaving the page (`pagehide`: going to the exhibition page, reloading) it is saved to `sessionStorage` under `curation-state-v2` and restored on the next load in the same tab, without asking the server. Closing the tab clears it.

- **Check the concepts, then search.** *Search* (or Enter) first shows the concepts the keywords match, without running the search (`POST /concepts`, milliseconds). They are in one row per kind, so it is clear what each one does: **type**, **place** and **material** are what your search asks for, **theme** what the theme query asks for (teal, like its cards; the row's name explains it on hover). In *kris, Java* the place row shows that *kris* also matched two places (*Krisa*, *Krishnanagar*) and the material row that *java* matched *kapok*. Each chip has a ×, themes included, to take it out (↺ puts it back); **× all** next to a row's name takes out every concept of that kind at once (↺ all puts them back), e.g. every material when the materials are all wrong, and **× all** after a keyword in a row only that keyword's: in *pop, China*, *pop (57) × all* in the place row takes out the 57 towns *pop* matched through "(populated place)", and China's places stay. **Confirm and search** runs the search without the concepts taken out (`/search` `removed`); *Search* or Enter again with the same keywords confirms too, and *cancel* goes back to the current search's concepts. A word without a concept (*afgunst*, or one whose concepts were all taken out) is looked up in the text of every record when no place or material is given: the page asks first ("Look it up in the title and description of every object in the collection instead? This takes about a minute."), and the button says *Search the records (about a minute)*. After the search, the chips work as in `modules/concept_matching/README.md` ("Removing a concept chip").
- **A new search** keeps the previous results in view, dimmed, until its own arrive. If it fails, the previous results stay as they were, and the reason appears at the top, in the row where the concepts would be.
- **New session** (top right) starts over with an empty page: no feed, selection, negatives or chat. It asks first when the selection, negatives or chat would be lost, and it also clears the exhibition wall made from the old selection.

```
┌ Keywords ─ text box · Description ─ free text · Surprise ─ slider · Search ┐
├ Concepts: a row per kind (type · place · material · theme), in each the    ┤
│   keyword words and their chips (link; × remove; +more)                    │
│   before the search: Confirm and search · cancel                           │
├ Pool section ──────────────────────────────────────────────────────────────┤
│  EXPLORING  40 shown · 300 in the pool, sampled from 1,414 candidates      │
│  QUERIES  your search · 218   broader masker: kleding naar functie · 82    │
│  (a line here when a query failed, found nothing or did not run)           │
│ ┌ In this pool ┐ ┌ FEED | MAP ───────────────────────────────────────────┐ │
│ │ TYPE         │ │ Feed: cards in their own scroll area                  │ │
│ │  [searched]  │ │ thumbnail · query tag · title · Keep / ×              │ │
│ │ MATERIAL  ▾  │ │ ── Re-ranked from your 3 kept ──                      │ │
│ │ PLACE     ▾  │ │ … the next chunk loads as the end comes into view     │ │
│ └──────────────┘ └───────────────────────────────────────────────────────┘ │
├ Selection | Negatives: kept items → Export / Build Exhibition              ┤
├ Curation assistant: chat (§8.2)                                            ┤
└────────────────────────────────────────────────────────────────────────────┘
```

**"In this pool"**, one block per main feature (`type`, `material`, `place`):
- a feature the search used shows its matched concepts as chips marked *searched*;
- below that, every feature lists its values in the working pool, most common first, with counts and bars, plus *not recorded*. Counts are computed by the server over the whole working pool (not the cards shown); an object counts once per distinct value. With s > 0 the alternatives broaden the pool, so a place the curator did not search (e.g. the broader *Jawa* for a search on *Banten*) can be the most common value.

**Images: thumbnails, placeholders, prefetch.** The museum's image server only serves full-size originals (often 0.5–3 MB, no resize parameters). Cards therefore load `/thumb?url=<original>` (§20.7), ~20–40 KB each, lazily. After a search, the server prefetches the first real thumbnail of every working-pool object in feed order, 4 at a time (a newer search supersedes the queue), so `/thumb` answers from disk. If an image is the collection's "image not available" placeholder, `/thumb` answers 404 and the card falls through to the object's next image; only when every image is a placeholder does it show a neutral *no image* box.

## 8. Feedback loops

### 8.1 Selection → re-ranking

Covered in §7: kept and rejected objects decide the next feed chunk and the map's marks. Both views write to the same history.

### 8.2 Chat assistant → suggestions

**Today** (Implemented): the assistant **suggests where to look next**, in the chat only (`modules/curation_assistant.py`; any language model, [`modules/chat_model/README.md`](modules/chat_model/README.md)).
- **What it suggests**, at most four ideas per answer, one per line:
  - *Search:* keywords to type, e.g. "rouwkleding, Ghana";
  - *Term:* a thesaurus term that widens, narrows or shifts the search;
  - *Perspective:* another angle on the theme, with the kind of object that would carry it.

  Other questions (what connects the kept objects, what does not fit) get a direct answer.
- **What it sees** with each question:
  - the description, the current search (keywords and matched concepts), the kept objects (one line each, at most 40) and the last 10 objects marked not relevant;
  - the last 6 chat messages, as strict user/assistant turns (a question that failed is left out);
  - **thesaurus terms near all of these** (`modules/concept_matching/neighbourhood.py`): for each searched concept and each type, place and material of the kept objects, its broader term and a few narrower and related terms, plus the themes whose labels match words of the description. Every term is a real preferred label, so a suggested search matches. The whole thesaurus (23,000 concepts) would not fit.
- **The system prompt** (`SYSTEM_PROMPT`) tells the model how a search works (Dutch thesaurus concepts; type AND place AND material; theme words as words only next to a place, and the objects that depict a theme), to use the listed terms, to tie each idea to the description or the kept objects, not to invent objects or facts, and to answer briefly in plain text.
- **It only suggests.** It runs no queries and calls no tools; the curator types a suggestion or not. The server keeps no chat state.
- **Errors** (no key, model unavailable, too slow, empty answer) appear in the chat as one readable sentence with *Try again*.

**Next phase:** it can also return *proposed actions*:

```json
{
  "reply": "…",
  "actions": [
    {"type": "add_query", "keywords": "raffia, dans", "why": "…"},
    {"type": "refine_description", "text": "…", "why": "…"}
  ]
}
```

Actions would appear as chips under the reply, and nothing happens until the curator clicks one. This is a JSON contract rather than native tool calling, so it works with any chat model.

- **`add_query`:** keywords → ConceptMatcher → a new source (stage 1). Its objects are scored (stage 2), and Δ of them are sampled into the working pool (e.g. Δ = 0.2 N). They show up in future feed chunks and on the map, placed like late arrivals (§7.2). If no concept matches, the chip says so. Endpoint: `POST /query/add {search_id, keywords}`.
- **`refine_description`:** a new description vector gives new relevance scores for the whole candidate pool, instantly (§5.1). Future feed chunks use them; the map stays as it is. Endpoint: `POST /description {search_id, description}`.

**Why the curator confirms.** The language model brings its own biases. If it steered the search silently, the museum's view would simply be replaced by the model's. Every proposal and the curator's response (accepted or ignored) would be logged, which is useful research data in itself.

### 8.3 Later: adaptive source weights

With `SAMPLING=by_query`, the group weights π could learn from what the curator keeps, e.g. a Beta–Bernoulli estimate per source with Thompson sampling. The risk is that adaptivity works against surprise: a curator who keeps only main-query objects would make the alternatives disappear. If we add it, π_alt should have a floor (e.g. π_alt ≥ s/2). Not built.

## 9. State and API

With thousands of candidates per search, the browser cannot send the pool with every request, so **each search's pool lives on the server, and the curator's state lives in the browser**.

**Implemented: a server-side search session** (`modules/search_session.py`).

| Server: the session | Browser |
|---|---|
| inputs, seed, matched concepts, sources | `search_id`, the inputs, the seed |
| every candidate, with its sources, group and relevance | the cards shown so far |
| the sampled order of all candidates | history: seen / kept / not relevant |
| how many of them form the working pool; the map's positions | the selection (full kept objects), the chat |

- **Storage.** The 20 most recent sessions are kept in memory (`SESSION_MEMORY`), and every session is also written to disk (`.cache/sessions/<search_id>.json`, written atomically: a temp file, then a rename). A server restart therefore loses nothing. Files older than 7 days are deleted at startup.
- **Curator decisions** never live on the server: what was kept, rejected or seen comes with every request.
- **Concurrency.** Different searches never share a session, so several tabs or curators can work side by side. Within one, each request holds the session's lock while it reads or changes it, which takes milliseconds. Slow work (SPARQL, encoding) happens before taking the lock.
- **Refresh.** The page redraws the feed from `sessionStorage` without asking the server (§7.3). If the server has lost the session anyway, `/feed/next` answers `410`. The page then reruns the search with the same inputs and seed, which gives the same pool, and continues; cards already shown never return.
- **Repeatable.** The seed fixes the pool and also the feed: each chunk's random choices (how many surprise cards, rerank's shuffle) come from the search seed and the number of cards seen. The same inputs, seed, keeps and rejections give the same cards, which makes demos and evaluation runs repeatable.
- **Ids** are random 32-character hex strings and are checked before use, so a crafted id can never become a file path.
- Besides the sessions, the server only has caches that are the same for every user: thumbnails, text-score vectors and object vectors.

| Method | Path | Request | Response |
|---|---|---|---|
| `GET` | `/` | — | the curation page |
| `POST` | `/search` | `{keywords, description?, surprise?, n?, seed?, removed?}` (`removed`: concept URIs the curator removed, left out of every query: the page searches again with them when a keyword's last concept is removed or a removed concept is put back, and when a search expired) | `{search_id, seed, sparql, concepts: [{label, uri, feature, words, removed, excluded, removable, last}], sources (each with its side and counts; q₀ with `error` when it failed), notes (why a query failed, found nothing or did not run), displayed (first chunk), pool_size, candidates, stats, timings}` |
| `POST` | `/feed/next` | `{search_id, n?, history: {seen, accepted, rejected}, feedback_items}` (`feedback_items`: the full kept and negative items) | `{displayed, pool_size, remaining, stats (when the pool grew), debug}`; `410 {expired}` without the session |
| `POST` | `/concepts/remove` | `{search_id, uri, restore?}` | `{concepts, hidden (object ids), sources, pool_size, candidates, stats}`: the objects catalogued under a removed concept (and under no other concept of its keyword) are hidden, whichever query found them, without searching again (`modules/concept_matching/README.md`); `400` for a theme, and for a keyword's last concept or one left out of the search (the page searches again instead); `410` without the session |
| `POST` | `/concepts` | `{keywords, removed?}` | `{concepts, whole_collection: [words]}`: the matched concepts before the search runs (as `/search` gives them), and the words that will be looked up in every record; the page's concept check, which asks before such a slow search |
| `GET` | `/map/<search_id>?from=k` | — | `{points: [{x, y, item}], placed, ready, total}`: positions after the first k (x, y in [−1, 1]; ready: objects with a vector); `410` without the session, `503` without `EMBEDDING` |
| `POST` | `/api/chat` | `{message, items (kept), exhibition_theme, keywords, concepts, negatives, history: [{role, text}]}` | `{reply}`, plain text; `503 {error}` (one sentence for the chat) when no model is configured or it cannot answer |
| `POST` | `/export` | `{items, meta}` | JSON file download (§21) |
| `POST` | `/exhibition` | form field `export` = JSON `{items, meta}` | HTML page from the ExhibitionBuilder (§20.6) |
| `POST` | `/exhibition/render` | multipart: `scene` (PNG), `description`, `variation` | rendered PNG; `501` if the builder doesn't render, `500 {error}` on failure |
| `GET` | `/thumb?url=…[&size=128]` | — | cached JPEG thumbnail (480 px, or the map's 128 px); `404` if the image is a placeholder, `403` if the host is not allowed, `502` if it can't be fetched |
| `GET` | `/embedding/status` | — | for debugging: `{enabled, views, cached, queued}` (+ `preload` with `PRELOAD_QUERIES`) |


## 10. Cost budget

Measured on 25 November 2026 on a MacBook (Apple MPS) against the live endpoint:

| Step | Time |
|---|---|
| Find query q₀ (masks, 2,055 ids) | 1.5 s |
| Fetch text metadata for 100 objects | 1.5 s |
| Fetch text metadata for 1,000 objects, 8 batches in parallel | 3.9 s |
| Text embeddings for 1,000 objects, mpnet | 2.8 s (+ 3 s to load the model once) |
| Text embeddings for 1,000 objects, EmbeddingGemma 2 text only | 14–16 s (+ 41 s to load once) |
| Fused vector (image + text), per object, 280 image tokens | 0.3–0.8 s (§20.4) |

**Measured searches** (`POOL_LIMIT` = 1,000; alternatives up to 500 each; cold / repeated):

| Search | Candidates | Time |
|---|---|---|
| "masker, Ivoorkust", s = 0.3 (q₀ 63 + 2 alternatives) | 207 | 8.6–12.8 s / 1.6 s |
| "Suriname", s = 0.4 (q₀ 1,000 + 1 alternative) | 1,494 | 12.8 s / — |
| "amuletten, Suriname", s = 0.5 | | 24 s / 2.9 s |
| "grafbeelden, Ghana, begrafenis, rouw", s = 0 | | 7 s / 3.2 s |
| "grafbeelden, Ghana, begrafenis, rouw", s = 0.5 | | 36 s: the broader type climbs from every mourning type the words matched (*rouwkleding*, *rouwlinten*, …) |
| "Oceanië, rouw, familie", s = 0.5 | | 80 s: q₀ over all of Oceania takes 15 s, and the broader place climb from a continent times out |

The text query itself takes 2.7–9.9 s cold, in parallel with the other queries.

- **Where the cold time goes:** mostly the alternative queries' SPARQL (climbing) and fetching their metadata.
- **Model loading:** the relevance model loads in the background at startup, not during the first search.
- **The thesaurus is read locally.** Classifying the matched concepts and finding everything below them used to take one endpoint query each, 0.45–3.2 s and 0.3–1.3 s on a search with new keywords. From the thesaurus files it takes milliseconds, with the same results (checked for all 22,967 concepts), and a search sends the endpoint fewer queries at once.
- **Caching:** objects already embedded by earlier searches are free; the endpoint itself caches repeated queries.
- **Preloading:** demo queries can be warmed up at startup (`PRELOAD_QUERIES`).
- **Thumbnails:** the working pool's thumbnails are prefetched on the server in feed order. Without that, each new card makes the server download a 0.5–3 MB original, and the browser queues the next feed request behind those images (2.7 s per chunk instead of ~50 ms).
- **Not built: a progressive start.** Show the first chunk from q₀ while the alternative queries still run; cold searches take 10–60 s, mostly the alternatives.

## 11. Status and next steps

**Built** (November–December 2026):
- the inputs: keywords, description and the surprise slider;
- retrieval: q₀ with concepts expanded first, the text query, the theme query (objects that depict the matched themes), and adaptive broader alternatives; a failing q₀ does not stop the search, and the page says when a query gave nothing (§4);
- the text score, shrunk for short records, and surprise-aware sampling, `by_query` or `pooled` (§5);
- the server-side search session (§9);
- the feed: rerank with a share *s* of surprise cards, source tags, the detail view on hover (§7.1);
- the map: thumbnails placed by t-SNE on a depot-shelf background, zoom and pan, the detail view on hover (§7.2);
- the chat assistant: suggestions grounded in the thesaurus, with any language model (§8.2);
- export, the exhibition wall, thumbnail prefetch and demo preloading.

Tests: `tests/`, no model or endpoint needed (README).

**Next** (designed or discussed, not built):
- a progressive first chunk (§10);
- chat actions: a suggested search or description as a button (§8.2);
- the map, further: dots when zoomed out, colour by source, opacity by score, cluster captions (§7.2);
- description vs. image before the first keep (§6);
- `POOL_LIMIT`: random order or paging when q₀ has more matches (§4);
- more kinds of alternative queries (§4) and adaptive source weights (§8.3);
- better theme words: phrases, short words, word forms (decision 16).

**Evaluation.** Two evaluations were run, each with an AI judge and rubrics written before any run: three searches on abstract themes (Winti amulets in Suriname, Akan funerals in Ghana, initiation in the Sepik), comparing the plain search and an expert regex with the text query at several *s*, with simulated feedback; and five abstract human themes (jealousy, father and son, inequality, manual labour, gezelligheid). Their files are kept outside the repository. What they changed:
- `by_query` became the default sampling (§5.2);
- the matcher keeps the concept a word names (*Japan*, *Marokko*), a failing q₀ no longer stops the search, and the page explains an empty feed (`modules/concept_matching/README.md`, "Abstract themes").

Still to do: a human check of the AI judge. Worth measuring: the working pool's measured surprise against *s* (the RetrievalEvaluator, §20.8), the share of kept objects per source, and how well documented the kept objects are.

**Out of scope for now:** an embedding- or LLM-based ConceptMatcher (the interface is ready), user accounts, object validation, Docker.

## 12. Open decisions

1. ~~What the alternative queries retrieve~~ → *decided:* one concept broader per searched feature, adaptive (§4). Later: more kinds (provenance, curated sets, description-driven).
2. `POOL_LIMIT` (now 1,000); random order or paging when q₀ has more matches.
3. N (now 300) and the number of image tokens (the compute budget).
4. The stage-2 text model: mpnet (used now) or EmbeddingGemma 2.
5. The sampling method (now `by_query`; `pooled` is one setting away, with τ½ = 1). With `by_query`: an equal (now) or relevance-weighted split of π among the alternatives.
6. The map projection: t-SNE (now), UMAP or PCA.
7. ~~A server-side search session~~ → *decided and built* (§9).
8. The chunk size k (now 9).
9. Δ, the number of objects a chat-added query brings into the working pool.
10. `ALTERNATIVE_MIN_NEW` (now 10, was 50: climb only when a level adds almost nothing) and `ALTERNATIVE_LIMIT` (now 500).
11. ~~How to keep short records from being penalised in the text stage~~ → *decided:* no separate scoring; accepted and documented as a limitation (§5.1).
12. Description vs. image before the first keep (§6).
13. The main side's split between q₀, the text query and the theme query (now equal).
14. The text query's words: as typed (now; Dutch works best), or proposed by the chat assistant from the description, with Dutch translations, for the curator to confirm.
15. Broader alternatives and grouping nodes ("… naar …", §4): don't climb into one for a single keyword?
16. Theme words (`modules/concept_matching/README.md`): a word that is both a material and something else (*koffie*) as a word rather than a constraint; quoted phrases kept together; 3-letter words dropped. (The matched themes through `crm:P138_represents`: built, the theme query.) ~~Should the theme query be limited to the searched place?~~ → *decided:* yes, made there or depicting it (§4).

---

# Part II — Dataset

## 13. Source

- **What it is.** The collection of the Nationaal Museum van Wereldculturen (NMVW), since 2023 the Wereldmuseum. It has locations in Amsterdam (formerly the Tropenmuseum), Leiden (Museum Volkenkunde), Berg en Dal (Afrika Museum) and Rotterdam. It is published as linked data on the Colonial Collections datahub.
- **Endpoint.** `https://api.colonialcollections.nl/datasets/nmvw/collection-archives/sparql` (public, no key). Queries stop after about 57 s with HTTP 504, so aggregations over the whole collection often time out. The counts below are the ones that finished.
- **Inventory numbers.** These carry the prefix of the originating museum, e.g. `TM-3305-18` (Tropenmuseum). Others use `RV-`, `AM-` and `WM-`.
- **Local copy of the vocabulary.** The thesaurus CSVs in `collections/wereld_museum/` are exports of the same vocabulary (22,967 concepts, 23,151 parent links; one row per parent), used by the ThesaurusMatcher, the ConceptHierarchy and the chat assistant. Checked against the endpoint on 7 December 2026: identical but for one parent link, corrected in the files.

## 14. Data model

The data uses CIDOC-CRM with Linked Art terms. An object is a `crm:E22_Human-Made_Object`. Most of its information hangs off intermediate nodes (events, texts, identifiers), which are often blank nodes (`…/.well-known/genid/…`). Example: the mask <https://hdl.handle.net/20.500.11840/102545>.

```
<object>  a crm:E22_Human-Made_Object
├─ dct:title  "Houten masker voor de Goli dans"
├─ crm:P1_is_identified_by → [label "Identification number"; P190 "TM-3305-18"]
│                          → [label "Alias of the identification number"; P190 "102545"]
├─ crm:P2_has_type         → maskers (kleding)            skos:Concept, scheme Objecttrefwoord
├─ crm:P45_consists_of     → hout, kleurstof               skos:Concept + crm:E57_Material
├─ crm:P103_was_intended_for → [label "Intended use"; P190 "Masker"]
├─ crm:P43_has_dimension   → [label "58,5 × 44 × 5,5cm (…in.)"]
├─ crm:P108i_was_produced_by → [E12_Production; label "voor 1963"
│                                P7_took_place_at → place concept (scheme Geografie), comment "primary location"
│                                P4_has_time-span → …
│                                P14_carried_out_by → maker (rare)]
├─ crm:P24i_changed_ownership_through → [E8_Acquisition; label "Verwerving: aankoop"
│                                P23_transferred_title_from → previous owner
│                                P22_transferred_title_to → the museum
│                                P9i_forms_part_of → provenance activity]
├─ crm:P67i_is_referred_to_by → [E33_Linguistic_Object; label "Description"; P190 "<long Dutch text>"]
├─ crm:P65_shows_visual_item → [E36_Visual_Item; la:digitally_shown_by → [la:access_point <image URL>]]   the photo
└─ crm:P65_shows_visual_item → [E36_Visual_Item; crm:P138_represents → concept]                     what it depicts (one per subject)
```

**Two kinds of visual item.** Almost every photographed object has one that links to its image file (459,669 such items). Objects that represent something other than what they materially are (pictures, figures) also get one visual item per depicted subject, which `crm:P138_represents` a concept: 48,467 links on 22,692 objects. They point to places (15,372), themes (9,834), object types (7,806, e.g. the hats and walking sticks a portrait shows), materials (253) and concepts without a published label (15,202). The theme query (§4) uses the themes.

**Concepts** are `skos:Concept`s with:
- `skos:prefLabel` (Dutch) and `skos:altLabel` (English and Dutch synonyms);
- `skos:broader` / `skos:narrower`, and `skos:inScheme`;
- `skos:notation` (e.g. `OVM.AAG.AAM.AAE.AAM`);
- `skos:note` (scope notes and edit history);
- often a `skos:exactMatch` to the Getty AAT.

The app's field mapping ([`collections/wereld_museum/artifact_fields.json`](collections/wereld_museum/artifact_fields.json)) follows these paths (§20.2, §21).

## 15. Size and coverage

| | Count |
|---|---|
| `crm:E22_Human-Made_Object` nodes | 1,283,010 |
| … with a title | 428,795 |
| … with an acquisition event | 463,629 |
| … with an intended use | 416,474 |
| … with a production place | 408,583 |
| … with an image link (`P65` visual item) | 392,423 |
| … with a material | 388,087 |
| … with an object type from the Objecttrefwoord scheme | 293,152 |
| … with a maker | 32,874 |
| … with a depicted subject (`P65` → `P138_represents`) | 22,692 |
| … depicting a theme (*Functie en Context*) | 8,668 |
| Texts labelled "Description" | 239,175 |

The untitled E22 nodes we sampled carry only custody and ownership links. They are provenance stubs rather than catalogue records, so the catalogue itself is closer to **430,000 objects**.

Within one search result (1,000 masks that have an image link), the share of objects with each field:

| place | material | intended use | description | date | maker |
|---|---|---|---|---|---|
| 98 % | 98 % | 100 % | 57 % | 53 % | 3 % |

**Vocabulary:** 22,967 concepts in five schemes.

| Scheme | Concepts | In the app |
|---|---|---|
| Geografie (`conceptscheme1`) | 10,945 | production place → `place` |
| Objecttrefwoord (`conceptscheme2`) | 6,065 | object type → `type` |
| Cultuur (`conceptscheme3`) | 3,288 | cultural attribution; the ThesaurusMatcher also maps it to `place` |
| Materiaal en techniek (`conceptscheme5`) | 1,378 | `material` |
| Functie en Context (`conceptscheme4`) | 1,291 | themes such as *begrafenis* → `context`: not an object's type, so q₀ leaves them out; the text query looks them up as words, the theme query finds the objects that depict them (§14) |

**Curated sets.** There are 277 `la:Set` nodes; 196 of them have members, 51,124 objects in total (via `la:member_of`). They are thematic groupings with titles such as "Asmat houtsnijwerk", "Marrons en religie" and "Kralenkleed Moçambique".

**Acquisition labels**, counted in a sample of 50,000 acquisition events:

| Label | Count |
|---|---|
| Schenking | 13,748 |
| Verwerving | 10,104 |
| Aankoop | 6,272 |
| Verwerving: schenking | 5,522 |
| verzameld door | 5,099 |
| Verzamelreis | 3,285 |
| Verwerving: aankoop | 3,048 |
| Pedigree: vroegere eigenaar | 662 |
| Tussenkomst | 456 |
| Sponsor | 355 |
| Bruikleen | 239 |
| Legaat | 234 |

The same kind of event can carry different labels (*Aankoop* / *Verwerving: aankoop*).

**Validation data in the same graph.** SHACL validation reports are stored alongside the collection: 441,291 `sh:ValidationReport` and 500,991 `sh:ValidationResult` nodes. They don't affect the app's queries but inflate class counts.

## 16. How big a search gets

Each search includes the concept and everything below it in the thesaurus:

| Search | Objects | with an image link |
|---|---|---|
| type *maskers (kleding)* | 2,148 | 2,058 |
| type "costume by function" (`termmaster10069572`) | 6,422 | 6,089 |
| place *Ivoorkust* | 722 | 710 |

## 17. Quirks that matter for the tool

- **Language.** None of the 428,795 titles has a language tag. Preferred labels and descriptions are Dutch; alternative labels mix English and Dutch. Text models must be multilingual, since a curator's English description is compared with Dutch metadata.
- **Dates** are free-text production labels ("voor 1963", "ca. 1900"). The role label "Maker" also appears as a production label, and the app filters it out.
- **Images.** An object can have several. Some links point to the museum's "image not available" placeholder (detected by perceptual hash, §20.7). Images are served only by `collectie.wereldculturen.nl`, and the originals are 0.5–3 MB.
- **Result order.** `LIMIT` without `ORDER BY` returns rows in the store's internal order, not a sample.
- **Timeouts.** Every query is stopped at about 57 s.
- **Blank nodes.** Events, texts and identifiers cannot be looked up on their own; they are reached through their object.

## 18. What the metadata encodes and leaves out

The numbers above describe how the collection was documented, and that shapes what any search can find:

- **Makers.** 32,874 of about 430,000 records name a maker (≈ 8 %). Objects are attributed to places and to "cultures" (the Cultuur scheme, 3,288 concepts) rather than to people.
- **Classification.** The type, culture and place vocabularies are the museum's own Dutch thesaurus, including historical terms. A keyword search can only be as fine-grained, or as fair, as these categories.
- **Description.** About half of the records have one, written from the museum's perspective.
- **Provenance.** It is recorded as events: gift, purchase, *verzameld door* ("collected by"), *Verzamelreis* (collecting expedition), *Tussenkomst* (intermediary). This is also a route for provenance-aware alternative queries (§4).
- **Digitisation.** About 392,000 records have an image link. The tool drops objects without one after fetching (§4, step 5), so objects that were never photographed are invisible to it.

These are the reasons behind several choices in Part I:
- scoring by the curator's own description, outside the thesaurus categories (§5.1);
- images as a source that does not depend on catalogue text (§6);
- shrinking the scores of thin records instead of burying them (§5.1);
- provenance and curated sets as alternative routes into the collection (§4).

---

# Part III — Modules and reference

## 19. Architecture

Every processing step is a **pluggable module** behind a stable interface, chosen in `.env`; an implementation can be swapped without touching anything else. The code is graph-agnostic: what is specific to the Wereld Museum lives in `collections/wereld_museum/` and in `.env`.

### 19.1 The flow through the modules

```
keywords, description, surprise s
        │
        ▼
  [QueryGeneration] concept_query: [ConceptMatcher] keywords → concepts {uri, label, feature},
        │           each expanded below itself ([ConceptHierarchy], cached) → q0
        ├─ always: [TextQuery] the keywords as words in titles and descriptions, within the
        │          searched places and materials
        ├─ always: the theme query (concept_query): the objects that depict the matched themes
        ├─ s > 0:  [AlternativeQueries] q1 … qk, one concept broader per searched feature
        ▼
  [KnowledgeBase] artifact URIs per query ──▶ [ArtifactFetcher] (parallel batches)
        ──▶ candidates: Artifact objects, each tagged with the queries that found it
        │
        ▼
  text score (relevance.py) ──▶ sampling (SAMPLING) ──▶ working pool in a [SearchSession]
        │                                               ├─▶ [Embedding] object vectors (background)
        ▼                                               └─▶ map positions (map_layout.py)
  [SelectionStrategy] rerank: the next chunk, re-ranked by keeps and rejections, a share s
        │                     still in the sampled order
        ▼
  feed / map ── keeps ──┬─▶ [Exporter] JSON download
                        ├─▶ [ExhibitionBuilder] exhibition wall (← back to selection)
                        └─▶ [CurationAssistant → ChatModel] suggestions in the chat
  [RunLogger] records searches, chunks, exports and chats
```

### 19.2 Modules

| Module | Env var | Interface |
|---|---|---|
| QueryGeneration | `QUERY_GENERATION` | `convert(nl_query, context) -> str` (a find query); `concept_query` also builds the theme query |
| ConceptMatcher | `CONCEPT_MATCHER` | `match(nl_query) -> list[dict]` (used inside `concept_query`) |
| KnowledgeBase | `KNOWLEDGE_BASE` | `execute(sparql) -> list[dict]` |
| TextQuery | `TEXT_QUERY` | `generate(keywords) -> Source \| None`, `explain_skip(keywords) -> str \| None` |
| AlternativeQueries | `ALTERNATIVE_QUERIES` | `generate(concepts, main_ids) -> list[Source]` (only when s > 0) |
| SelectionStrategy | `SELECTION` | `select(pool, n, history, seed, surprise) -> list[dict]` |
| Embedding | `EMBEDDING` | `ObjectEncoder.encode(objects) -> [{view: vector}]` behind an `EmbeddingService` (optional) |
| ChatModel | `CHAT_MODEL` | `chat(messages) -> str` (optional; blank hides the chat) |
| Exporter | `EXPORTER` | `export(items, meta) -> bytes` |
| ExhibitionBuilder | `EXHIBITION_BUILDER` | `build(export_data) -> str` (an HTML page), optional `render(...)` |
| ArtifactFetcher | `ARTIFACT_FIELDS_FILE` | `fetch(ids) -> list[Artifact]` (infrastructure, configured per graph) |
| CurationAssistant | `CHAT_CONTEXT_FIELDS` | `reply(message, items, exhibition_theme, *, keywords, concepts, negatives, history) -> str` (infrastructure around the ChatModel) |
| RunLogger | `LOG_FILE`, `LOG_CONSOLE` | infrastructure, not pluggable |
| RetrievalEvaluator | — | `score(pool, query_features) -> dict` (offline only; the app does not call it) |

The ABCs live in `modules/base.py` (and in `base.py` in the folders of the text query, the alternative queries, the embedding and the RetrievalEvaluator).

### 19.3 Configuration and wiring

- **`.env`** chooses each implementation and holds its settings; `.env.example` documents every variable.
- **`config.py`** maps each key to a class (`REGISTRY`) and builds it with its settings (one `_build_<type>()` per module type). It also wires the modules together:
  - ConceptQuery gets the ConceptMatcher and the ConceptHierarchy; the text query, the theme query and the alternatives share them. The ConceptHierarchy reads the matcher's thesaurus files and asks the endpoint only for concepts not in them;
  - the ArtifactFetcher is built around the KnowledgeBase;
  - the EmbeddingService wraps the encoder and the shared ImageCache, and is injected into `rerank` and `clustering`;
  - the CurationAssistant gets the ChatModel and a ThesaurusNeighbourhood made from the thesaurus files.
- **`app.py`** is a thin Flask layer: it calls the modules in order and never knows which implementation it has.

**Adding an implementation:** copy `modules/<type>/_stub.py`, implement the abstract method, add an entry to `REGISTRY[<type>]` in `config.py` (and a branch in `_build_<type>()` if it needs settings), and set the env var.

**Another graph:** create `collections/<graph>/` with its thesaurus CSVs (`concept, prefLabel, broad, altLabels`), its `artifact_fields.json` (§20.2) and its placeholder image, and point the settings in section 2 of `.env` there (`SPARQL_ENDPOINT_URL` or `RDF_FILE_PATH`, `KEYWORD_MATCHING_THESAURUS_FILES`, `ARTIFACT_FIELDS_FILE`, `PLACEHOLDER_IMAGE_FILE`, `IMAGE_HOSTS`). `config.py` only passes the paths on; the modules read the files. Two things depend on the data model and live in code:
- which top categories of the thesaurus mean type, place, material or theme: `_CATEGORY_FEATURE_MAP` in `modules/concept_matching/thesaurus_matcher.py` (by label, e.g. *Objecttrefwoord* → type);
- how an object links to its type, material and place, and to what it depicts, in the find queries: CIDOC-CRM / Linked Art patterns, `_EXPANDED_PATTERNS` and `_DEPICTS_TEMPLATE` in `modules/query_generation/concept_query.py` (§20.1).

## 20. Module reference

### 20.1 QueryGeneration and ConceptMatcher

QueryGeneration turns the keywords into a SPARQL **find** query (`SELECT DISTINCT ?artifact … LIMIT`). It only decides *which* artifacts match; their metadata is fetched afterwards by the ArtifactFetcher.

```python
class QueryGeneration(ABC):
    def convert(self, nl_query: str, context: dict) -> str: ...      # the find query; ValueError when nothing matches
    def match_concepts(self, nl_query: str) -> list[dict]: ...       # the concept chips: [{label, uri, feature}]
    def get_query_features(self, nl_query: str) -> dict: ...         # {feature: [concept URIs]}, for the log and evaluator

class ConceptMatcher(ABC):
    def match(self, nl_query: str) -> list[dict]: ...                # [{uri, label | None, feature, words}]
```

- **`ConceptQuery`** (`concept_query`) gets the concepts from the configured ConceptMatcher, groups them by the keyword word that matched them, and makes the **requirements** (`requirements()`): words of the same kind (the feature most of a word's concepts have) share one, words of different kinds each have their own, and a place word within another place word narrows it. It expands each concept with everything below it (ConceptHierarchy) and writes one required block per requirement: every requirement must hold, each through any of its concepts (one `VALUES` list per feature, joined by `UNION` when it has several), with its own variables. `masker, Ivoorkust`: a mask AND from Ivoorkust; `masker, hoofdtooi`: a mask OR a headdress; `rivier, Suriname`: from a Surinamese river, or a river picture from Suriname. Context concepts (themes) are left out. It does not check for an image (§4). The matcher runs once per query string, and the result is reused by `match_concepts`, `get_query_features` and `convert`.
- **The theme query** is built by the same ConceptQuery: `themes(concepts)` picks the matched themes, `theme_query(themes)` writes the find query for the objects that depict one of them or a theme below it (`_DEPICTS_TEMPLATE`). `app.py` runs it like q₀, in parallel (§4).
- **`ThesaurusMatcher`** (`thesaurus`) matches each keyword word against the thesaurus labels, keeps every match except one below another match of the same word (no vote since 7 December 2026), records which words matched each concept, and classifies every concept by its top category in the files (the endpoint only for a concept not in them). Steps, examples and known noise: [`modules/concept_matching/README.md`](modules/concept_matching/README.md).

**Shared feature schema.** Feature names are Artifact field names, so the searched concepts compare directly with every object's fields:

| Feature | Find-query anchor | Artifact fields (labels / concept URIs) |
|---|---|---|
| `type` | `?artifact crm:P2_has_type` | `type`, `type_uris` |
| `material` | `?artifact crm:P45_consists_of` | `material`, `material_uris` |
| `place` | `?artifact crm:P108i_was_produced_by/crm:P7_took_place_at` | `place`, `place_uris` |
| `context` | none: themes are never an object's type; the text query looks them up as words, the theme query asks for the objects that depict them | `depicts_uris` (what its pictures show, for the cards' reasons) |

### 20.2 KnowledgeBase and ArtifactFetcher

```python
class KnowledgeBase(ABC):
    def execute(self, sparql: str) -> list[dict]: ...    # one dict per row: {variable: value}
```

| Name | Key | How it works |
|---|---|---|
| `SPARQLEndpoint` | `sparql_endpoint` | a remote endpoint via SPARQLWrapper (`SPARQL_ENDPOINT_URL`); long queries go as POST; `SPARQL_TIMEOUT` (default 60 s) turns a hanging query into a readable error; a busy endpoint's 503 is retried once after 1.5 s |
| `RDFFile` | `rdf_file` | a local `.ttl` / `.n3` / `.rdf` file with rdflib (`RDF_FILE_PATH`) |

**The ArtifactFetcher** turns artifact URIs into `Artifact` objects (§21). What is graph-specific, how each field is reached, is configuration in `ARTIFACT_FIELDS_FILE`:

```json
{
  "prefixes": { "crm": "http://www.cidoc-crm.org/cidoc-crm/", "...": "..." },
  "fields": {
    "title":    "?artifact dct:title ?value .",
    "material": "?artifact crm:P45_consists_of/skos:prefLabel ?value .",
    "place":    "?artifact crm:P108i_was_produced_by/crm:P7_took_place_at/skos:prefLabel ?value ."
  }
}
```

Each pattern binds `?value` for `?artifact`. The fetcher builds one query per batch of 100 URIs with one `UNION` branch per field, so every row is a single `(artifact, field, value)` triple and multi-valued fields never multiply each other:

```sparql
SELECT ?artifact ?field ?value WHERE {
  VALUES ?artifact { <uri1> <uri2> … }
  { ?artifact dct:title ?value . BIND("title" AS ?field) }
  UNION { ?artifact crm:P45_consists_of/skos:prefLabel ?value . BIND("material" AS ?field) }
  UNION …
}
```

Field names must be Artifact fields (checked at startup); fields missing from the file stay empty. Labels use `skos:prefLabel` (one Dutch label per concept). The same file gives the text query its title and description patterns.

### 20.3 SelectionStrategy

```python
class SelectionStrategy(ABC):
    def prepare(self, pool: list[dict]) -> None: ...      # optional: once per search, and when the pool grows
    def select(self, pool: list[dict], n: int, history: SelectionHistory,
               seed: int | None = None, surprise: float = 0.0) -> list[dict]: ...
```

- **Input:** the working pool in sampled order; `history` = `accepted` (every kept id, also from earlier searches), `rejected` (ids marked not relevant), `seen` (every id shown in this search); a `seed` per chunk (from the search seed and the number of cards seen); the search's *s*.
- **Output:** up to n items, none of them seen or rejected.
- **State lives on the items.** A strategy may write `item["score"]` and small, JSON-serialisable results in `item["selection"]`; they are saved with the search session. Vectors are never stored there (they live in the EmbeddingService). `item["sampling"] = {group, z, r}` is written by `/search` and must not be overwritten.

| Name | Key | How it works |
|---|---|---|
| `RerankStrategy` | `rerank` (default) | the sampled order until there is feedback, then blends toward the kept items and away from the negatives, with a share *s* of surprise cards (§7.1) |
| `ClusteringStrategy` | `clustering` | baseline: k-means on the vectors (`CLUSTERING_N_CLUSTERS`, default 2 × the chunk size); shows one item per cluster first, then steers toward the clusters the curator keeps from (`CLUSTERING_STEERING_WEIGHT`, 0.6), with more randomness after every chunk without a keep (`CLUSTERING_SHUFFLE_STEP`, 0.25). Ignores *s* |
| `RandomStrategy` | `random` | baseline: a random sample of unseen items |

**Rerank's settings:** `RERANK_SCORING` = `rocchio` (default: `c · (β·centroid(P) − γ·centroid(N))`) or `knn` (mean top-k similarity, better when the selection has several themes; `RERANK_K`); `RERANK_BETA` (1.0) and `RERANK_GAMMA` (0.5) weigh keeps and negatives; `RERANK_PRIOR_WEIGHT` (3) sets α; `RERANK_DUPLICATE_THRESHOLD` (0.97); `RERANK_CROSS_QUERY` (keeps from earlier searches count, default on); `RERANK_WAIT` (seconds to wait for the feedback items' own vectors). `/feed/next` also receives the full kept and negative items, so their vectors are encoded first even when they come from an earlier search.

Without `EMBEDDING`, `rerank` keeps the sampled order and `clustering` selects at random; both log a warning. What the strategy did in each chunk goes into the `selection_debug` field of the log. Compare strategies offline with a simulated curator: `python -m modules.selection.rerank_strategy <pool.json | export.json | runs.log> --target <concept URI> [--neg-rate 0.3]`.

Building blocks for new strategies: `unseen()`, `largest_remainder()` and `metadata_linearization()` in `modules/selection/utils.py`; `KMeansClusterer` in `modules/selection/clustering.py`.

### 20.4 Embedding

Object vectors for `rerank`, `clustering` and the map. Enabled by setting `EMBEDDING`; when unset, no model is loaded.

```python
class ObjectEncoder(ABC):
    views: tuple                      # subset of ("fused", "image", "text")
    def encode(self, objects: list[dict]) -> list[dict]: ...   # [{id, text, image_path}] → [{view: vector}]
```

| Name | Key | Vectors from |
|---|---|---|
| `MultimodalEncoder` | `multimodal` | image + metadata with [EmbeddingGemma 2](https://huggingface.co/google/embeddinggemma-2) (`EMBEDDING_MULTIMODAL_MODEL`), one 768-d space for text and images. View `EMBEDDING_VIEW`: `fused` (default: text and image as one input), `image` or `text`. Needs `transformers` 5.19+ |
| `MetadataTextEncoder` | `metadata_text` | the Artifact fields in `EMBEDDING_TEXT_FIELDS` as one line of text, with the multilingual sentence-transformer `EMBEDDING_MODEL`. Fast, no 1.5 GB model. `title,type,material,place` works better than `title` alone, since many titles are missing or generic |

Vectors are L2-normalised, so cosine similarity is a dot product. `EMBEDDING_DIM` truncates them (512 / 256 / 128).

**Cost (multimodal).** Images dominate: at the default 280 image tokens a fused vector takes ~0.3–0.8 s per object on Apple MPS (~3× slower on CPU); text-only is ~100× cheaper. `EMBEDDING_IMAGE_TOKENS=140` (or `70`) is ~2× (~4×) faster, with vectors at cosine ~0.98 (~0.97) to the default ones.

**EmbeddingService** (`modules/embedding/service.py`) encodes on one background thread in batches (`EMBEDDING_BATCH_SIZE`), so `/search` is as fast as without it, and caches vectors per object id (LRU, `EMBEDDING_CACHE_SIZE`). Requests are served by priority (the feedback items, then the chunk on screen, then the rest of the working pool, then demo preloading), newest first within a priority. It holds no per-curator state: every request says which objects it needs. A batch that fails is not cached, so it is queued again. CLI check: `python -m modules.embedding.service export.json [--k 3]` prints each object's nearest neighbours.

### 20.5 ChatModel and CurationAssistant

The CurationAssistant builds the prompt (§8.2: the system prompt, the history, the context and the question); the ChatModel only sends messages to a language model.

```python
class ChatModel(ABC):
    def chat(self, messages: list[dict]) -> str: ...   # [{"role", "content"}, …] → reply; raises ChatModelError
    def describe(self) -> str: ...                     # the model's name for the chat header (optional)
```

| Name | Key | How it works |
|---|---|---|
| `OpenAICompatibleChatModel` | `openai_compatible` | any service with an OpenAI-style API (OpenAI, Ollama, LM Studio, vLLM, OpenRouter, …): `CHAT_BASE_URL` (empty: OpenAI), `CHAT_API_KEY` (empty for local servers), `CHAT_MODEL_NAME`, `CHAT_TIMEOUT` (90 s), `CHAT_MAX_TOKENS` (1024). No retries; `<think>…</think>` is stripped; an empty answer is an error |
| `NebulaChatModel` | `nebula` | the VU Nebula service, a preset of the above: `NEBULA_API_KEY`, `NEBULA_MODEL`. `python -m modules.chat_model.nebula` lists the models a key can use |
| `LocalHFChatModel` | `local_hf` | a Hugging Face `transformers` pipeline on this machine (`CHAT_LOCAL_MODEL`, `CHAT_DEVICE`), loaded on the first chat. Gated models need a Hugging Face login; the chat says what to do |

Every failure becomes a `ChatModelError` with one readable sentence, which `/api/chat` returns with 503 and the page shows with *Try again*. Plugging in a model and the full list of errors: [`modules/chat_model/README.md`](modules/chat_model/README.md).

### 20.6 ExhibitionBuilder, Exporter and RunLogger

**ExhibitionBuilder.** *Build Exhibition* posts the selection as a form to `POST /exhibition`, which replaces the curation page in the same tab. The curation page saved its state when it was left (§7.3), so *← Back to selection* returns to the same search and selection.

```python
class ExhibitionBuilder(ABC):
    def build(self, export_data: dict) -> str: ...      # {meta, items} → HTML page
    def render(self, scene_png: bytes, description: str, variation: int) -> bytes: ...  # optional
```

`DigitalWall` (`digital_wall`): `templates/digital_wall.html` and `static/digital_wall/` (Fabric.js). The selection appears as thumbnails to drag onto a gallery wall, with pen, eraser, text, undo and props (pillar, frame); the wall is saved in `sessionStorage`. *Generate* sends the flattened scene, a description and a number of variations (1–5) to `/exhibition/render`: variation 0 renders the arrangement faithfully, 1–4 reimagine it in fixed gallery styles. It uses the OpenAI image-edit API (`OPENAI_API_KEY`, `DIGITAL_WALL_IMAGE_MODEL`, `DIGITAL_WALL_IMAGE_SIZE`); without a key the editor works and *Generate* shows the error.

**Exporter.** `export(items, meta) -> bytes`; `json` writes the export file (§21).

**RunLogger.** Records every event as one JSON object per line (JSON Lines) in `LOG_FILE` (default `runs.log`, gitignored), and to stdout with `LOG_CONSOLE=true`. Each record gets a UTC `timestamp`.

| Event | Contents |
|---|---|
| `search` | keywords, description, query features, the find query, the working pool, the first chunk, the sources, the notes, timings, `selection_debug` |
| `next` | the history (seen, kept, not relevant), the chunk shown, `selection_debug` |
| `export` | the exported items and metadata |
| `chat` | the message, description, keywords, kept item ids and the reply |

### 20.7 ImageCache

`modules/image_cache.py`, behind `/thumb`. On the first request for an image URL it downloads the original once, shrinks it to a JPEG (`THUMBNAIL_SIZE`, default 480 px longest side) and stores it in `THUMBNAIL_CACHE_DIR` (default `.cache/thumbnails/`); later requests are served from disk in ~2 ms, across restarts. `size=128` serves a smaller copy for the map, made once from that thumbnail. Each download is compared with `PLACEHOLDER_IMAGE_FILE` by perceptual hash (Hamming distance ≤ 5); a match is remembered and never shown. A per-URL lock makes concurrent requests download an image once. Only `http(s)` URLs on `IMAGE_HOSTS` (default `collectie.wereldculturen.nl`) are fetched, so `/thumb` is not an open proxy.

### 20.8 RetrievalEvaluator (offline)

**Outdated and not used by the app; kept for reference.** It predates the funnel and the feed, and nothing in the app calls it. It scores a whole pool on two axes; run it by hand on an export or pool file:

```
python -m modules.retrieval_evaluator.diversity_evaluator export.json [--pinned type=<concept URI> ...]
```

- **Diversity** ("how varied is the pool where the curator left it open?"): over the *free* features (those the search did not pin), the mean pairwise cosine distance of the values' multilingual sentence embeddings (`EMBEDDING_MODEL`), averaged over features. Values cluster in a narrow band (~0.2–0.5), so compare pools rather than reading the number absolutely.
- **Surprise** ("how much of the pool falls outside what was searched?"): per object, the share of *pinned* features on which none of its concepts is a searched concept or below one, averaged over the pool. Concepts are compared by URI. An object with no value for a feature does not count as deviating. It is 0 for q₀ by construction; with alternative queries it becomes informative (0.348 for "masker, Ivoorkust" at s = 0.3).

The method and its rationale: `modules/retrieval_evaluator/diversity_recommender_design.md`.

## 21. Data formats

**The Artifact** (`modules/artifact.py`) is the one shape every search result is turned into, whatever the graph. Every artifact always has every key; missing data is `None` or `[]`.

| Field | Type | Wereld Museum source (`artifact_fields.json`) |
|---|---|---|
| `id` | `str` | artifact URI |
| `title` | `str \| None` | `dct:title` |
| `inventory_number` | `str \| None` | identifier labelled "Identification number" |
| `intended_use` | `str \| None` | `P103_was_intended_for` |
| `dimensions` | `str \| None` | `P43_has_dimension` label |
| `type` | `list[str]` | `P2_has_type` prefLabel |
| `material` | `list[str]` | `P45_consists_of` prefLabel |
| `place` | `list[str]` | production `P7_took_place_at` prefLabel |
| `date` | `list[str]` | production label (free text, e.g. "ca. 1900"; the role label "Maker" is filtered out) |
| `maker` | `list[str]` | production `P14_carried_out_by` label |
| `description` | `list[str]` | text labelled "Description" |
| `acquisition` | `list[str]` | acquisition event label (e.g. "Schenking") |
| `acquired_from` | `list[str]` | acquisition `P23_transferred_title_from` label |
| `images` | `list[str]` | `P65 / digitally_shown_by / access_point` |
| `type_uris`, `material_uris`, `place_uris` | `list[str]` | the concept URIs of type, material and place |
| `depicts_uris` | `list[str]` | `P65_shows_visual_item / P138_represents`: the concepts its pictures show (themes, also places and types); no slower to fetch (0.4–0.5 s per 200 objects either way) |

**A pool item** wraps an artifact for the page and the selection:

```json
{
  "id": "https://hdl.handle.net/20.500.11840/102545",
  "title": "HOUTEN MASKER VOOR DE GOLI DANS",
  "score": 1.0,
  "properties": {
    "id": "https://hdl.handle.net/20.500.11840/102545",
    "title": "HOUTEN MASKER VOOR DE GOLI DANS",
    "inventory_number": "TM-3305-18",
    "intended_use": "Masker",
    "dimensions": "58,5 × 44 × 5,5cm",
    "type": ["maskers (kleding)"],
    "material": ["kleurstof", "hout"],
    "place": ["Ivoorkust"],
    "date": ["voor 1963"],
    "maker": [],
    "description": ["Het masker danst tijdens de Goli, …"],
    "acquisition": ["Verwerving: aankoop", "Aankoop"],
    "acquired_from": ["A.P. (André) Schaller"],
    "images": ["https://…/TM-3305-18.jpg", "https://…"],
    "type_uris": ["https://hdl.handle.net/20.500.11840/termmaster10069604"],
    "material_uris": ["…/termmaster10065614", "…/termmaster10065560"],
    "place_uris": ["…/termmaster10054917"],
    "depicts_uris": []
  },
  "sources": ["q0"],
  "sampling": {"group": "q0", "z": 1.23, "r": 0.41},
  "found_by": {
    "concepts": [{"uri": "…", "label": "maskers (kleding)", "feature": "type", "words": ["masker"], "own": []},
                 {"uri": "…/termmaster10054917", "label": "Ivoorkust", "feature": "place", "words": ["ivoorkust"], "own": []}],
    "words": [{"word": "masker", "field": "title", "before": "HOUTEN ", "match": "MASKER", "after": " VOOR DE GOLI DANS"}]
  }
}
```

`found_by` says why the item is in the pool (`modules/found_by.py`): the matched concepts it is catalogued under or whose theme its picture shows (`own`: its own value, when it sits below the concept), and the words the text query looked up that its title or description uses.

`properties` is `Artifact.to_dict()`. `title` is repeated at the top level (`"Untitled"` when missing). Images already known to be placeholders are removed, and artifacts left without images are dropped. `score` is internal and stripped on export.

**The export file:**

```json
{
  "meta": {
    "query": "grafbeelden, Ghana",
    "sparql": "SELECT …",
    "exhibition_theme": "Akan funerals and mourning",
    "timestamp": "2026-12-03T12:00:00Z"
  },
  "items": [
    { "id": "…", "title": "…", "properties": { "id": "…", "title": "…", "type": ["…"], "images": ["…"], "…": "…" } }
  ]
}
```

## 22. Files

```
app.py                              Flask: thin orchestration only
config.py                           module registry and wiring; reads .env
.env.example                        every environment variable, documented (copy to .env)
requirements.txt
modules/
├── base.py                         ABCs + SelectionHistory
├── artifact.py                     the Artifact dataclass (§21)
├── artifact_fetcher.py             artifact URIs → Artifact objects
├── concept_hierarchy.py            a concept → itself + everything below it; parents (cached)
├── words.py                        keyword words, plural stems, the word-matching rule
├── relevance.py                    text score: description vs. each candidate's metadata
├── sampling.py                     the sampled order: by_query | pooled
├── search_session.py               a search's candidates, order, working pool and map (memory + disk)
├── map_layout.py                   the map: t-SNE positions, late arrivals placed near similar ones
├── image_cache.py                  /thumb: cached thumbnails + placeholder detection
├── preload.py                      demo queries warmed at startup (PRELOAD_QUERIES)
├── curation_assistant.py           the chat: system prompt + context for a ChatModel
├── run_logger.py                   JSON Lines event log
├── query_generation/               concept_query.py: concepts → the find query, and the theme query
├── concept_matching/               README.md · thesaurus_matcher.py · neighbourhood.py (terms for the chat)
├── text_query/                     README.md · words_in_records.py (main side, next to q0)
├── alternative_queries/            README.md · base.py (Source) · broader.py (surprise side)
├── knowledge_base/                 sparql_endpoint.py · rdf_file.py
├── selection/                      rerank_strategy.py · clustering_strategy.py · random_strategy.py · utils.py
├── embedding/                      multimodal.py · metadata_text.py · service.py (EmbeddingService)
├── chat_model/                     README.md · openai_compatible.py · nebula.py · local_hf.py
├── exporter/                       json_exporter.py
├── exhibition_builder/             digital_wall.py (wall editor + render)
└── retrieval_evaluator/            offline diversity and surprise: outdated, not used, kept for reference
collections/wereld_museum/          thesaurus1-3.csv · artifact_fields.json · notavailable.jpg (placeholder)
templates/                          index.html (curation page) · digital_wall.html (wall editor)
static/digital_wall/                wall editor script, styles and props
tests/                              unit tests, no model or endpoint needed: python -m pytest tests/
documentation/figures/              funnel.drawio.png (Figure 1); other figures and the evaluations stay local
```

Every module folder has a `_stub.py` to copy for a new implementation.

---

### References

- Bates, M. J. (1989). The design of browsing and berrypicking techniques for the online search interface. *Online Review*, 13(5), 407–424.
- Kool, W., van Hoof, H., & Welling, M. (2019). Stochastic beams and where to find them: The Gumbel-top-k trick for sampling sequences without replacement. *ICML 2019*.
- Rocchio, J. J. (1971). Relevance feedback in information retrieval. In *The SMART Retrieval System*, 313–323.
