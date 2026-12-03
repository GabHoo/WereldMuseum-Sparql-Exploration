# Exhibition Curation Tool — Documentation

> **Status: phase 1 implemented, 26 November 2026; the text query and a first map added on 30 November** (branch `hitl-exploration`).
> Part I proposes the next version of the tool: human-in-the-loop, multimodal exploration with a surprise control. Part II describes the Wereld Museum dataset it runs on.
> **Phase 1 is built:**
> - keywords, description and a surprise slider;
> - the main query, the text query (the keywords as words in the records) and adaptive broader alternative queries;
> - text relevance and surprise-aware sampling into a working pool;
> - a server-side search session;
> - an infinite-scroll feed re-ranked by feedback;
> - a map tab: the same pool as thumbnails, placed by similarity.
>
> Sections marked **Implemented** describe the code. The rest is still a proposal.
> `DESIGN.md` describes the parts of the tool that phase 1 did not change; the two will be merged once this design settles.
> Choices still open are marked **Decision** and collected in §12.

**Part I — Design**
[1 Why](#1-why) · [2 Overview](#2-overview) · [3 Inputs](#3-inputs) · [4 Retrieve](#4-stage-1--retrieve-candidates-text-only) · [5 Sample](#5-stage-2--sample-n) · [6 Multimodal](#6-stage-3--multimodal-enrichment) · [7 Explore and select](#7-stage-4--explore-and-select) · [8 Feedback loops](#8-feedback-loops) · [9 State and API](#9-state-and-api) · [10 Cost](#10-cost-budget) · [11 Phases](#11-implementation-phases) · [12 Open decisions](#12-open-decisions)

**Part II — Dataset**
[13 Source](#13-source) · [14 Data model](#14-data-model) · [15 Size and coverage](#15-size-and-coverage) · [16 Pool sizes](#16-how-big-a-search-gets) · [17 Quirks](#17-quirks-that-matter-for-the-tool) · [18 What the metadata leaves out](#18-what-the-metadata-encodes-and-leaves-out)

---

# Part I — Design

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
- **The curator stays in the loop.** Every selection steers what is shown next. The chat assistant can propose new directions; the curator accepts or ignores them.

## 2. Overview

![Pipeline: four stages from user input to selection, with two feedback loops](figures/pipeline.svg)

*Figure 1. The pipeline. Dashed: runs only when s > 0, or proposed by the assistant and applied only after the curator confirms. To edit the figure, open [`figures/pipeline.drawio`](figures/pipeline.drawio) in draw.io: the desktop app, [app.diagrams.net](https://app.diagrams.net) (Open from → Device), or the VS Code extension "Draw.io Integration". Then export it as SVG over `pipeline.svg`. For PowerPoint, insert the SVG and use Convert to Shape to get editable boxes.*

The stages form a funnel from cheap to expensive. Each step narrows the pool through another modality, steered by another input of the curator: keywords narrow by metadata (thesaurus concepts and words in the records), the description by text, and keeps and rejections by image and text. Surprise *s* lets some objects in from beside the funnel at each step (Figure 2).

![The funnel: each step narrows the pool through another modality](figures/funnel.svg)

*Figure 2. The funnel. To edit it, open [`figures/funnel.drawio`](figures/funnel.drawio) in draw.io and export it as SVG over `funnel.svg`, as for Figure 1.*


| Stage | Works on | Modality | Cost per object (§10) |
|---|---|---|---|
| 1 Retrieve | 10³–10⁴ candidates | text metadata | ~4 ms to fetch |
| 2 Sample | the same candidates | text | ~3 ms (mpnet) to ~15 ms (EmbeddingGemma 2, text only) |
| 3 Multimodal | N ≈ a few hundred | image + text | ~0.1–0.8 s |
| 4 Explore and select | the N objects | two views: feed and map | — |

There are two loops:
- Selections re-rank what the feed shows next and what the map highlights.
- The chat assistant proposes new keywords (a new query in stage 1) or a sharper description (new relevance scores in stage 2). Either is applied only when the curator confirms.

### From search to card, step by step (Implemented)

1. **Queries.** The keywords become thesaurus concepts (§4).
   - **Your search** (q₀) asks for objects catalogued under all of them.
   - **The text query** looks the keywords up as words in the objects' titles and descriptions, within the places and materials you gave.
   - When s > 0, the **alternative queries** ask for objects one concept broader.
2. **Candidates.** All objects found go into one list. Each remembers the first query that found it (its *group*), in this order: your search, the text query, the alternatives. Objects without an image are dropped.
3. **Text score.** Every candidate's metadata text is compared with the description (§5.1).
4. **Sampling, once per search** (§5.2). Each position in the order first draws a query, then takes that query's most relevant object not drawn yet:
   - your search and the text query share 1 − s;
   - the alternatives share s.

   The first 300 objects of this order are the *working pool*.
5. **The feed** (§7.1) shows the working pool in chunks, in the sampled order, until you keep or reject something. From then on, a share 1 − s of every chunk is ranked by your feedback, and a share s keeps following the sampled order (*surprise cards*). Cards already shown never change.

### What the surprise knob *s* does

| Where | s = 0 | s = 0.5 | s = 1 |
|---|---|---|---|
| Alternative queries (§4) | not run | run | run |
| Sampling: the alternatives' share of the order (§5.2) | none | half | all (your search and the text query come after them) |
| Feed after feedback: share of surprise cards per chunk (§7.1) | none: fully steered by your keeps | half | all: your keeps have no effect |

The text query does not depend on *s*: it runs at every level, on the main side with your search.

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
| **Description** | stage 2 (text score), stage 3 (multimodal score) | *which* of the fetched objects to favour, in the curator's own words |
| **Surprise** *s* ∈ [0, 1] | stage 1 (alternative queries), stage 2 (sampling), stage 4 (feed) | *how far to stray* from the keywords and from your own feedback (table in §2) |

Without a description, the keywords also serve as the description text.

## 4. Stage 1 — Retrieve candidates (text only)

**Retrieval in steps** (Implemented). Every query to the endpoint is stopped after about 57 s (§17), so retrieval is split into several small queries instead of one big one. The first image is downloaded only after sampling, for the working pool:

| Step | What happens | Queries to the endpoint | Result | Measured |
|---|---|---|---|---|
| 1 Concepts | the keywords are matched against the thesaurus files (ConceptMatcher, `modules/concept_matching/README.md`) | one small query per concept, to find its feature (type, material, place, or context for themes); cached | concepts per feature | < 1 s |
| 2 Expand | each concept becomes itself plus everything below it (`modules/concept_hierarchy.py`) | one per concept; cached while the server runs | concept URIs | 0.1–1 s, then free |
| 3 Find | q₀, the text query and, when s > 0, the alternative queries. An alternative that climbs adds a parents query, an expansion and a find query per level | one per query | **object URIs only**, at most `LIMIT` | 0.2–12 s; the text query 2.7–9.9 s |
| 4 Metadata | the ArtifactFetcher fetches title, type, material, place, description, … and the image links of those URIs. q₀'s fetch runs while the text query and the alternatives run | one per 100 URIs, 8 in parallel (`FETCH_WORKERS`); one UNION branch per field in `artifact_fields.json` | text metadata and image URLs | ~4 s per 1,000 objects |
| 5 Filter | objects without an image link, or whose images are all known placeholders, are dropped | none | the candidates | — |
| — | *text score and sampling (§5): no queries* | | the working pool (N ≈ 300) | |
| 6 Images | thumbnails of the working pool, downloaded on the server in feed order; multimodal vectors in the background (§6) | none: HTTP downloads from `collectie.wereldculturen.nl`, 0.5–3 MB per original | thumbnails on disk | 0.3–1 s each, 4 at a time |

**Why the image check is in step 5.** The find query used to ask for objects *with an image link*. For a concept with thousands of matches, the endpoint has to follow the image path for every one of them, and that times out: "masker" (2,148 matches) took more than 57 s with the check and 1–12 s without. The check now runs on the fetched metadata, which contains the image links anyway. As a result, `LIMIT` also counts objects without an image: of the first 1,000 masks, 962 have one.

A new search cancels the previous search's thumbnail downloads as soon as it starts, so they don't slow down its queries.

**Main query q₀** (**Implemented**). This is the `concept_query` find query with a much higher `LIMIT` (`POOL_LIMIT`, default 1,000 instead of 100). A single concept already matches thousands of objects (§16): *maskers (kleding)* 2,148, costume by function 6,422, the place *Ivoorkust* 722.

The query no longer asks the endpoint to walk the thesaurus with `skos:narrower*`. Instead, each concept is expanded first with a separate, cached query (`modules/concept_hierarchy.py`), and the find query lists the concepts directly; long queries are sent as POST. The results are the same, but the speed is not:

| Query form | "masker, Ivoorkust" | Its broader variants |
|---|---|---|
| `skos:narrower*` inside the query (before) | 26 s | timeouts (57 s) |
| concepts expanded first | 0.2–1.3 s | 0.2–13 s |

Searches with commas ("masker, Ivoorkust") used to lose the keyword before each comma in the thesaurus matcher; that is fixed too.

`LIMIT` without `ORDER BY` returns rows in the store's internal order. That is not a random sample, and it may lean toward particular acquisitions. When q₀ has more matches than `POOL_LIMIT`, we should either order randomly (`ORDER BY RAND()`, cost to be measured) or page through every match. **Decision:** the value of `POOL_LIMIT`, and random order or paging.

**Text query: your keywords as words in the records** (**Implemented**, `TEXT_QUERY=words`; details in [`modules/text_query/README.md`](../modules/text_query/README.md)). q₀ finds what the museum *catalogued* under your concepts. A theme often cuts across those catalogue types:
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
4. **They also keep the query small enough to finish.** Without one, it would read the whole collection: 5,000–21,000 matches for one theme, about 40 s, close to the 57 s limit. Keywords without a place or material therefore get no text query.

**Which keywords are words.** Each keyword word is matched on its own against the thesaurus:
- **a constraint** if at least half of its concepts are places or materials;
- **a word** otherwise: types (*rouw* → *rouwkleding*), themes (*begrafenis*), or nothing at all (*grief*).

Themes are the thesaurus's *Functie en Context* concepts. No object has them as its type, so q₀ ignores them and only the text query uses them.

**How words match** (`modules/words.py`, the same rule as the thesaurus matcher):
- Plural endings are cut off (*amuletten* → *amulet*).
- Words of 5+ letters match anywhere, so also inside compounds (*dansmasker*).
- Shorter words match only at the start of a word: *rouw* finds *rouwkleed*, not *vrouw*.

**Type the words in Dutch.** The records are Dutch. Within the place, English words found 20 (Ghana) and 17 (Suriname) objects; Dutch words found 90 and 160.

**In the feed** the text query is on the *main side* with q₀. The two share 1 − s, and when q₀ runs out (Ghana: 3 objects) the text query takes over its share (§5.2). It runs at every *s*, so s = 0 means "your search and your words".

**Alternative queries q₁ … q_k** run only when s > 0, in parallel with fetching q₀'s metadata (details in [`modules/alternative_queries/README.md`](../modules/alternative_queries/README.md)). Each query, q₀ and the text query included, is a *source*:
- **Every object remembers the sources that found it.** Its tag shows the first: your search, then the text query, then the alternatives.
- **Every source is on a side.** q₀ and the text query are the *main side*; the alternatives are the *surprise side*. The sampling in §5 gives the sides 1 − s and s, whatever the sources find.

**Implemented: one concept broader** (`ALTERNATIVE_QUERIES=broader`, `modules/alternative_queries/broader.py`). There is one alternative per feature the keywords searched on. That feature's concept is replaced by its broader concept, and the other features stay as searched. The alternative asks for the broader concept *minus* the original (the siblings and everything below them), so its `LIMIT` is spent on objects q₀ did not find.

One level up can add almost nothing, so the alternative climbs one level at a time:
- until it adds at least `ALTERNATIVE_MIN_NEW` (50) new objects;
- for at most 3 levels;
- never up to a top concept of the thesaurus, which would mean "any type".

Measured for "masker, Ivoorkust" (q₀: 63 objects):

| Alternative | Levels up | New objects |
|---|---|---|
| type: *kleding naar functie* ∧ Ivoorkust | 1 | 1 → keep climbing |
| type: *kleding* ∧ Ivoorkust | 2 | 53 ✓ |
| place: masks ∧ *Guinee-kust* | 1 | 91 ✓ |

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
# Source: id, label shown to the curator (e.g. "broader place: Guinee-kust"),
#         the find query (SPARQL), and the artifact URIs it found
```

The label matters: the page lists the queries above the feed, and each card from another query than your search carries its label, so the curator can see *why* an object is in the pool. In the row of queries, "broader place: Midden- en Zuid-Amerika (2 levels up) · 119 in pool" means that this alternative has 119 objects in the working pool (hover for found and candidates).

**Known problem: grouping nodes.**
- The thesaurus has about 409 guide terms labelled "… naar …" ("Culturele herkomst naar regio"). They only sort the list below them, and no object is catalogued with them.
- An alternative that climbs into one can mean "anything". For `Africa`, the broader place became every other region: 416 objects against q₀'s 18.
- It can also be right: the Winti objects come from *objectgenres naar functie* ∧ Suriname.
- **Decision** (§12): don't climb into a guide term for a single keyword.

**Fetch** (step 4 above). q₀, the text query and the alternatives return URIs only. The ArtifactFetcher then fetches the objects' text metadata and image links in parallel batches of 100 (`FETCH_WORKERS`). Measured: 1,000 objects in 2.5–4.9 s with 8 batches in parallel.

## 5. Stage 2 — Sample N

This stage gives every candidate a score and then *samples* from them. At s = 0 the sample is a ranking by score. The higher *s*, the less the score fixes an object's place, and at s = 1 it plays no part. The curator's feedback re-ranks later (§7.1).

### 5.1 Text score (Implemented: `modules/relevance.py`)

Each candidate becomes one line of text, using the existing `metadata_linearization` (e.g. `title · type · material · place · intended use · description`). That line is embedded once and cached per object. The description is embedded as a query, and the relevance of object *i* is

$$r_i = \cos\big(e(\text{description}),\ e(\text{text}_i)\big)$$

This relevance is then standardised over the candidate pool ($z_i$ = r_i minus the pool mean, divided by the pool standard deviation), so the temperature below works on a fixed scale.

If the curator changes the description later, only that one sentence is embedded again. The object vectors stay the same, so re-scoring 5,000 objects is a single matrix product and takes no noticeable time.

**Decision: which text model.**
- *mpnet* (the current `metadata_text` model): ~3 ms per object, but its vectors live in a different space from the image vectors.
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
- one group per alternative query, for the rest.

q₀ and the text query are the *main side*; the alternatives are the *surprise side*.

The group gives the tag on the card (§7.1). Whether it also steers the sampling depends on the method. There are two methods, switched with `SAMPLING` in `.env`, and both put *all* candidates in one order.

**`by_query` (default): a share per query.** Every position first draws a query, then takes *that query's most relevant object not drawn yet*. The main side gets $1 - s$ and the surprise side $s$, each split equally over its queries:

| s | q₀ | Text query | Each of 2 alternatives |
|---|---|---|---|
| 0 | 50 % | 50 % | — (they don't run) |
| 0.25 | 37.5 % | 37.5 % | 12.5 % |
| 0.5 | 25 % | 25 % | 25 % |
| 1 | 0 % (after the alternatives) | 0 % | 50 % |

Without a text query, q₀ has the main side to itself: at s = 0.5, 50 % against 25 % for each alternative.

- **A query that runs out hands its share to the others on its side.** In the Ghana search q₀ has 3 objects; after them, the text query has the main side to itself. A side that runs out hands everything to the other side.
- **The shares hold at every position, whatever the queries' sizes.** 5,000 main-query objects don't drown 200 alternative ones, and a third alternative query doesn't raise the alternatives' total share. At N = 300 and s = 0.3 there are 90 ± 8 alternative objects (checked in `tests/test_sampling.py`, also for positions 270–300).
- **No temperature is involved:** within a query, the order is by relevance.

The first version of `by_query` also sampled *within* each query, at a temperature rising from 0.25 to 2 with *s*. That randomness buried the alternatives' best objects. In the Winti search ("amuletten, Suriname", below), the broader type query held 10 Winti objects among its 12 most relevant, and the sampling spread them as deep as position 205. A single Gumbel-top-k over $\pi_g \cdot \text{softmax}_g(z/\tau)$ does not work either: it holds the share *s* only for the first draws, then drifts toward the larger group.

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

The evaluation of 30 November (three searches with abstract themes, first 30 cards, judged against a rubric written beforehand) points the same way. At s = 0.5, `by_query` showed 22, 7 and 12 on-theme cards from the searched place; `pooled` showed 8, 6 and 7. `by_query` keeps the main query in view (about half the cards) and puts each alternative's best objects first. It costs a little diversity: a Shannon index of 1.87 against 2.18 in the Winti search. Hence the default.

A second evaluation, with the text query and simulated feedback, was run too; its files are kept locally in `documentation/evaluation/`, not in the repository.

At s = 0 the two agree: no alternative queries run, and q₀ is sorted by relevance.

**Order.** The working pool keeps this order. The order of *all* candidates is stored: when the feed runs out, the working pool grows with the next N in the same order.

Starting values to tune: `SAMPLING=by_query`, N = 300 (`WORKING_POOL_SIZE`); for `pooled`, $\tau_{½} = 1$ (in standard deviations of *z*; `SURPRISE_TAU`).

The feed (§7.1) shows this order until the curator gives feedback. After that, a share *s* of every chunk keeps following it.

## 6. Stage 3 — Multimodal enrichment

Only the N objects in the working pool get images:
- thumbnails from the ImageCache, including the placeholder check;
- vectors from the existing EmbeddingService, which encodes in the background, caches per object and serves by priority. With `EMBEDDING=multimodal` these are EmbeddingGemma 2 *fused* vectors (image + text in one input).

The vectors are used three times:

| Use | Built |
|---|---|
| **Feedback.** Rerank compares unseen objects with the kept and rejected ones (§7.1). With fused vectors, an object can be pulled up because it *looks* like a kept one, whatever its record says | phase 1 |
| **The map** (§7.2) | first version, 30 November |
| **Description vs. image**, before any feedback (below) | maybe, next phase (§12) |

**Description vs. image.** Until the curator keeps something, the feed's order comes from the text score alone (§5). A record like "kokosnoot · Liberia" gets a score near the average: it is not buried, but nothing lifts it either. EmbeddingGemma 2 puts text and images in one space, so the description can also be compared with each object's fused vector:

$$r^{\text{mm}}_i = \cos\big(e_{\text{gemma}}(\text{description}),\ v^{\text{fused}}_i\big)$$

As vectors arrive, the unseen part of the working pool is sampled again with $r^{\text{mm}}$ (with the same `SAMPLING` method), so the image can speak for objects whose text is thin from the first chunks on. Once there is feedback, rerank blends toward it as usual.

**Doubts.** The vectors take minutes, so this would only act some way into the feed. It also cannot help a thin record get *into* the working pool: that is decided over thousands of candidates, where images are far too slow. Not penalising short records therefore has to happen in the text stage (§5.1, §12).

**Cost.** A fused vector takes 0.3–0.8 s per object at 280 image tokens on Apple MPS. For N = 300 that is 1.5–4 minutes; at 70 image tokens it is about 4× faster (≈ 25–60 s). The interface doesn't wait:
- The feed starts in the sampled order; objects without a vector yet keep their place in it, and rerank already handles them (§7.1).
- The map waits until half the working pool has vectors, then fills in the rest as they arrive (§7.2).

**Decision:** N, and `EMBEDDING_IMAGE_TOKENS` for this mode (proposal: 70 or 140).

## 7. Stage 4 — Explore and select

Two tabs show the same working pool and share one selection. Keeping or rejecting an object in one tab shows in the other.

### 7.1 Feed (Implemented: `SELECTION=rerank`)

The feed is a grid of cards in its own scroll area, so the selection and the chat below stay within reach. It loads *chunks* of k objects (`N_PER_BATCH`, default 9) as the curator nears the end, via `/feed/next`, triggered by scrolling (an IntersectionObserver on a marker below the last card) instead of a button.

**Scrolling vs. re-ranking: only the future changes.** Cards already on screen stay where they are. Each new chunk is chosen from the unseen objects using the scores at that moment, so a keep influences the next chunk and never the cards the curator has already seen. This is also how batches worked before, so `SelectionStrategy.select(pool, k, history)` keeps its interface (plus the seed and *s*).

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

An earlier version gave each slot of a chunk to a query (q₀ with 1 − s, the alternatives with *s*; `SurpriseMix`), so that the alternatives kept their share after feedback. The surprise cards replace it. With `SAMPLING=by_query` (the default) they still bring the alternatives at a share *s*.

**Rerank's score:**

$$\text{score}_i = (1-\alpha)\, z(\text{prior}_i) + \alpha\, z(f_i), \qquad \alpha = \frac{|F|}{|F| + m}$$

- $\text{prior}_i$ is the object's place in the sampled order (§5.2), earlier = higher. Without feedback (α = 0) the feed simply follows the sampled order.
- $f_i$ is the feedback score: Rocchio or kNN on the `EMBEDDING` vectors (with `multimodal`, fused image + text), where kept objects pull and rejected ones push. Objects not encoded yet get 0 and keep their place in the order.
- *F* is the set of encoded feedback objects (kept and not relevant). With m = 3 (`RERANK_PRIOR_WEIGHT`), one keep gives α = 0.25, three 0.5, nine 0.75.
- **Near-duplicates** (cosine above 0.97, or identical title, type, material, place, date and maker) are never shown in the same chunk, whether ranked or surprise cards. A refused object is skipped for the next one. This replaces the MMR step rerank had before.
- The chunk is shuffled, so ranked and surprise cards can't be told apart by position.

Without an embedding, rerank keeps the sampled order. The other strategies (`clustering`, `random`) serve as baselines and ignore *s* in the feed; clustering has its own exploration.

**Making changes visible** (Implemented):
- a thin divider before the first chunk after feedback changed the order ("Re-ranked from your 2 kept");
- a small tag on each card naming the query that found it in one word: **main** (your search), **words** (the text query, green) or the alternative's kind, **broader** (purple). The query's full label ("broader place: Guinee-kust") is in the tag's tooltip and in the detail view;
- **the detail view:** hovering a card for a moment shows it beside the card with a bigger picture (the whole object, not cropped) and every metadata field the fetcher returned: the query that found it, inventory number, type, material, place, date, maker, dimensions, intended use, acquisition, previous owners and the description. It is for looking only; the card's own ✓ and × stay where they are;
- a row of the search's queries above the feed, each with the number of its objects in the working pool ("· 119 in pool"; hover for found and candidates).

A card counts as *seen* once it is rendered. Negatives stay explicit: the × on a card, as today.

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
- **captions:** cluster labels from the existing `ClusteringStrategy` (the most common title in each cluster);
- objects added by chat queries (§8.2): they would be placed like the late arrivals above.

**Decision: which projection.**
- t-SNE: already available in scikit-learn; under 1 s for 300 points. Used now.
- UMAP: often keeps clusters better separated, but adds `umap-learn` as a dependency.
- PCA: instant, but crowded. Used for fewer than 10 objects.

Rendering: no canvas. Each point is an `<img>` placed by CSS from the zoom and the map's centre, so zooming and panning only change those three values.

## 8. Feedback loops

### 8.1 Selection → re-ranking

Covered in §7: kept and rejected objects decide the next feed chunk and the map's highlighting. Both views write to the same history.

### 8.2 Chat assistant → queries

**Today** (Implemented, 2 December 2026): the assistant **suggests where to look next**, in the chat only (`modules/curation_assistant.py`; any language model, `modules/chat_model/README.md`).
- **What it suggests**, at most four ideas per answer, one per line:
  - *Search:* keywords to type, e.g. "rouwkleding, Ghana";
  - *Term:* a thesaurus term that widens, narrows or shifts the search;
  - *Perspective:* another angle on the theme, with the kind of object that would carry it.
  Other questions (what connects the kept objects, what does not fit) get a direct answer.
- **What it sees** with each question:
  - the description, the current search (keywords and matched concepts), the kept objects (one line each) and the last objects marked not relevant;
  - the last few chat messages;
  - **thesaurus terms near all of these** (`modules/concept_matching/neighbourhood.py`): for each searched concept and each type, place and material of the kept objects, its broader term and a few narrower and related terms, plus the themes whose labels match words of the description. Every term is a real preferred label, so a suggested search matches. The whole thesaurus (23,000 concepts) would not fit.
- **The system prompt** tells the model how a search works (Dutch thesaurus concepts; type AND place AND material; theme words only next to a place), to use the listed terms, to tie each idea to the description or the kept objects, not to invent objects or facts, and to answer briefly in plain text.
- **It only suggests.** It runs no queries and calls no tools; the curator types a suggestion or not.
- **Errors** (no key, model unavailable, too slow) appear in the chat as one readable sentence with *Try again*.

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

Actions appear as chips under the reply, and nothing happens until the curator clicks one. This is a JSON contract rather than native tool calling: we don't know whether Nebula supports tool calling, and the contract works with any chat model. The assistant receives the keywords, description, *s* and the current selection.

- **`add_query`:** keywords → ConceptMatcher → a new source (stage 1). Its objects are scored (stage 2), and Δ of them are sampled into the working pool (e.g. Δ = 0.2 N). They show up in future feed chunks and on the map. If no concept matches, the chip says so.
- **`refine_description`:** a new description vector gives new relevance scores for the whole candidate pool, instantly (§5.1). Future feed chunks use them; the map stays as it is.

**Why the curator confirms.** The language model brings its own biases. If it steered the search silently, the museum's view would simply be replaced by the model's. Every proposal and the curator's response (accepted or ignored) is logged, which is useful research data in itself.

### 8.3 Later: adaptive source weights

With `SAMPLING=by_query`, the group weights π could learn from what the curator keeps, e.g. a Beta–Bernoulli estimate per source with Thompson sampling. The risk is that adaptivity works against surprise: a curator who keeps only main-query objects would make the alternatives disappear. If we add it, π_alt should have a floor (e.g. π_alt ≥ s/2). Not in the first version.

## 9. State and API

Before phase 1 the server was stateless: the browser sent the whole pool, 100 objects, with every `/next`. With thousands of candidates that is no longer practical (several MB per request). Chat-added queries also need the candidate pool on the server.

**Implemented: a server-side search session** (`modules/search_session.py`).

| Server: the session | Browser |
|---|---|
| inputs, seed, matched concepts, sources | `search_id`, the inputs, the seed |
| every candidate, with its sources, group and relevance | the cards shown so far |
| the sampled order of all candidates | history: seen / kept / not relevant |
| how many of them form the working pool | the selection (full kept objects) |

- **Storage.** The 20 most recent sessions are kept in memory (`SESSION_MEMORY`), and every session is also written to disk (`.cache/sessions/<search_id>.json`, written atomically: a temp file, then a rename). A server restart therefore loses nothing. Files older than 7 days are deleted at startup.
- **Curator decisions** never live on the server: what was kept, rejected or seen comes with every request, as before.
- **Concurrency.** Different searches never share a session. Within one, each request holds the session's lock while it reads or changes it, which takes milliseconds. Scrolling only reads (the strategy writes a score on each item). The pool changes only when it grows. Slow work (SPARQL, encoding) happens before taking the lock. Loading a session from disk holds the store's lock, so two requests always get the same session object.
- **Refresh.** The page saves `search_id`, the inputs, the cards, the history and the selection in `sessionStorage`, and redraws the feed from there without asking the server. If the server has lost the session anyway, `/feed/next` answers `410`. The page then reruns the search with the same inputs and seed, which gives the same pool, and continues; cards already shown never return.
- **Repeatable.** The seed fixes the pool and also the feed: each chunk's random choices (how many surprise cards, rerank's shuffle) come from the search seed and the number of cards seen. The same inputs, seed, keeps and rejections give the same cards, which makes demos and evaluation runs repeatable.
- **Ids** are random 32-character hex strings and are checked before use, so a crafted id can never become a file path.

| Method | Path | Request | Response |
|---|---|---|---|
| `POST` | `/search` | `{keywords, description?, surprise?, n?, seed?}` | `{search_id, seed, sparql, concepts, sources (each with its side; q₀ with `error` when it failed), notes (why a query failed, found nothing or did not run), displayed (first chunk), pool_size, candidates, stats, timings}` |
| `POST` | `/feed/next` | `{search_id, n?, history, feedback_items}` | `{displayed, pool_size, remaining, stats (when the pool grew), debug}`; `410 {expired}` without the session |
| `GET` | `/map/<search_id>` | `?from=k`: only the points after the first k | `{points: [{x, y, item}], placed, ready, total}` (x, y in [−1, 1]; ready: objects with a vector), polled until placed = total; `410 {expired}` without the session, `503` without `EMBEDDING` |
| `POST` | `/query/add` | `{search_id, keywords}` | *next phase:* `{source, added}` |
| `POST` | `/description` | `{search_id, description}` | *next phase:* `{ok}` |
| `POST` | `/api/chat` | `{message, items (kept), exhibition_theme, keywords, concepts, negatives, history}` | `{reply}`, plain text; `{error}` (one sentence for the chat) with 503 when the model cannot answer; *next phase:* `{reply, actions}` |

`/next` (the batch endpoint that received the whole pool) is gone. `/search` still accepts the old field names `query` and `exhibition_theme`.

## 10. Cost budget

Measured on 25 November 2026 on this MacBook (Apple MPS) against the live endpoint:

| Step | Time |
|---|---|
| Find query q₀ (masks, 2,055 ids) | 1.5 s |
| Fetch text metadata for 100 objects | 1.5 s |
| Fetch text metadata for 1,000 objects, 8 batches in parallel | 3.9 s |
| Text embeddings for 1,000 objects, mpnet | 2.8 s (+ 3 s to load the model once) |
| Text embeddings for 1,000 objects, EmbeddingGemma 2 text only | 14–16 s (+ 41 s to load once) |
| Fused vector (image + text), per object, 280 image tokens | 0.3–0.8 s (from `DESIGN.md`) |

A cold search with 5,000 candidates and N = 300 adds up as follows:
- fetching text metadata: ~20 s;
- mpnet embeddings: ~14 s (less for objects already cached);
- sampling: under 0.1 s.

So the first feed chunk would arrive after **~35 s**, and the fused vectors take another ~25–60 s in the background. That is too slow for a first impression. Mitigations:
- **Progressive start** (not built yet): score and show the first chunk from q₀'s first ~500 objects while the rest is fetched.
- **Caching:** objects already embedded by earlier searches are free.
- **Preloading:** demo queries are already warmed up at startup (`PRELOAD_QUERIES`).

**Measured with phase 1** (`POOL_LIMIT` = 1,000; alternatives up to 500 each):

| Search | Candidates | Cold | Repeated |
|---|---|---|---|
| "masker, Ivoorkust", s = 0.3 (q₀ 63 + 2 alternatives) | 207 | 8.6–12.8 s | 1.6 s |
| "Suriname", s = 0.4 (q₀ 1,000 + 1 alternative) | 1,494 | 12.8 s | — |

**With the text query** (30 November, cold / repeated):

| Search | Time |
|---|---|
| "amuletten, Suriname", s = 0.5 | 24 s / 2.9 s |
| "grafbeelden, Ghana, begrafenis, rouw", s = 0 | 7 s / 3.2 s |
| "grafbeelden, Ghana, begrafenis, rouw", s = 0.5 | 36 s: the broader type climbs from every mourning type the words matched (*rouwkleding*, *rouwlinten*, …) |
| "Oceanië, rouw, familie", s = 0.5 | 80 s: q₀ over all of Oceania takes 15 s, and the broader place climb from a continent times out |

The text query itself takes 2.7–9.9 s cold, in parallel with the other queries.

- **Where the cold time goes:** mostly the alternative queries' SPARQL (climbing) and fetching their metadata.
- **Model loading:** the relevance model loads in the background at startup, not during the first search.
- **Thumbnails:** the working pool's thumbnails are prefetched on the server in feed order. Without that, each new card makes the server download a 0.5–3 MB original, and the browser queues the next feed request behind those images (2.7 s per chunk instead of ~50 ms).

## 11. Implementation phases

1. **Inputs, stages 1–2 and the feed** — *done, 26 November 2026:*
   - the description and surprise inputs (the former "Theme" field is now the description);
   - q₀ with `POOL_LIMIT`, concepts expanded before querying;
   - adaptive broader alternative queries;
   - *30 November:* the text query (the keywords as words in the records, on the main side), one word-matching rule for the matcher and the text query (`modules/words.py`), and themes (*Functie en Context*) no longer used as object types;
   - the text score with mpnet, shrunk for short records;
   - surprise sampling (`by_query`, or `pooled`);
   - the search session;
   - the infinite-scroll feed: rerank with a share *s* of surprise cards per chunk, source tags and the re-ranked divider;
   - thumbnail prefetch;
   - *30 November:* a first map tab (§7.2): t-SNE of the object vectors, thumbnails, zoom and pan, the feed's card on hover, positions fixed per pool.

   Tests: `tests/test_sampling.py`, `test_alternative_queries.py`, `test_text_query.py`, `test_words.py`, `test_search_session.py`, `test_rerank_strategy.py`, `test_map_layout.py`, `test_thesaurus_matcher.py`, `test_curation_assistant.py`.
   Not done yet: the progressive first chunk.
2. **Next phase** — everything below is designed (or discussed) but not built yet:
   - **The map, further** (§7.2): dots when zoomed out, colour by query with a legend, opacity by score, cluster captions, chat-added objects. Decision: the projection (§12).
   - **Progressive first chunk** (§10): show the main query's first chunk while the alternative queries still run; cold searches take 10–60 s, mostly the alternatives.
   - **Chat actions** (§8.2): the assistant proposes a new search or a sharper description as buttons; nothing happens until the curator clicks. Its suggestions must be mapped to thesaurus terms (today it suggests free words the keyword box may not match). `/query/add`, `/description`. A chat-added query becomes one more source (one more group for `by_query` sampling).
   - **Description vs. image** before the first keep (§6, decision 12): maybe.
   - **`POOL_LIMIT`**: random order or paging when the main query has more matches (§4).
3. **Extensions:** more kinds of alternative queries (relaxation, provenance, curated sets, description-driven; §4) and adaptive source weights (§8.3).
4. **Evaluation:** competency questions (example searches where surprise finds what the main query cannot) and the measures below.
   - *30 November, done:* three abstract themes (Winti amulets in Suriname, Akan funerals in Ghana, initiation in the Sepik), the plain search and an expert regex against the text query at s = 0, 0.25, 0.5 and 1, with three chunks of simulated feedback. Reports, protocol, verdicts and scripts are kept locally in `documentation/evaluation/`, not in the repository.
   - Still to do: the human check of the AI judge (`documentation/evaluation/human_check.csv`, local).
   - *1 December, done:* five abstract themes (jealousy, father and son, inequality, manual labour, gezelligheid), the plain search against the text query at s = 0 and 0.5, first chunk only (`documentation/evaluation/themes/`, local). The text query did most of the work; two themes failed for technical reasons.
   - *2 December:* the chat assistant suggests searches, thesaurus terms and perspectives from the description, the search, the kept objects and the thesaurus around them (§8.2); any language model with an OpenAI-style API through `.env`; errors shown in the chat.
   - *2 December, fixed after it:* the matcher keeps the concept the word names (*Japan*, *Marokko*); a failing q₀ no longer stops the search; the page says when a query failed, found nothing or did not run. Details and what is still open: `modules/concept_matching/README.md`, "Abstract themes".

Evaluation measures:
- the measured surprise of the working pool against *s*;
- the share of kept objects per source;
- how well documented the kept objects are.

The RetrievalEvaluator computes surprise: 0 for the main query by construction, meaningful once alternative sources add objects (`DESIGN.md` §5). The app no longer calls it; it runs offline on an export, and comparing it with *s* is a natural first experiment.

Reused as they are: ConceptMatcher, ConceptQuery (as q₀), ArtifactFetcher, ImageCache, EmbeddingService, RerankStrategy (extended with the sampled-order prior), the cluster labels from ClusteringStrategy, CurationAssistant and RunLogger.

## 12. Open decisions

1. ~~What the alternative queries retrieve~~ → *decided:* one concept broader per searched feature, adaptive (§4). Later: more kinds (provenance, curated sets, description-driven).
2. `POOL_LIMIT` (now 1,000); random order or paging when q₀ has more matches.
3. N (now 300) and the number of image tokens (the compute budget).
4. The stage-2 text model: mpnet (used now) or EmbeddingGemma 2.
5. The sampling method (now `by_query`; `pooled` is one setting away, with τ½ = 1). With `by_query`: an equal (now) or relevance-weighted split of π among the alternatives.
6. The map projection: t-SNE (now), UMAP or PCA.
7. ~~A server-side search session~~ → *decided and built* (§9).
8. The chunk size k (now 9). Cards now show their source.
9. Δ, the number of objects a chat-added query brings into the working pool.
10. `ALTERNATIVE_MIN_NEW` (now 50) and `ALTERNATIVE_LIMIT` (now 500).
11. ~~How to keep short records from being penalised in the text stage~~ → *decided:* no separate scoring; accepted and documented as a limitation (§5.1).
12. Description vs. image before the first keep (§6): maybe in the next phase, maybe not.
13. The main side's split between q₀ and the text query (now equal).
14. The text query's words: as typed (now; Dutch works best), or proposed by the chat assistant from the description, with Dutch translations, for the curator to confirm.
15. Broader alternatives and grouping nodes ("… naar …", §4): don't climb into one for a single keyword? Not built.
16. Theme words (from the themes evaluation, `modules/concept_matching/README.md`): a word that is both a material and something else (*koffie*) as a word rather than a constraint; the matched themes through `crm:P138_represents`; quoted phrases kept together; 3-letter words dropped. Not built.

---

# Part II — Dataset

## 13. Source

- **What it is.** The collection of the Nationaal Museum van Wereldculturen (NMVW), since 2023 the Wereldmuseum. It has locations in Amsterdam (formerly the Tropenmuseum), Leiden (Museum Volkenkunde), Berg en Dal (Afrika Museum) and Rotterdam. It is published as linked data on the Colonial Collections datahub.
- **Endpoint.** `https://api.colonialcollections.nl/datasets/nmvw/collection-archives/sparql` (public, no key). Queries stop after about 57 s with HTTP 504, so aggregations over the whole collection often time out. The counts below are the ones that finished.
- **Inventory numbers.** These carry the prefix of the originating museum, e.g. `TM-3305-18` (Tropenmuseum). Others use `RV-`, `AM-` and `WM-`.
- **Local copy of the vocabulary.** The thesaurus CSVs in `collections/wereld_museum/` are exports of the same vocabulary, used by the ThesaurusMatcher.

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
└─ crm:P65_shows_visual_item → [E36_Visual_Item; la:digitally_shown_by → [la:access_point <image URL>]]
```

**Concepts** are `skos:Concept`s with:
- `skos:prefLabel` (Dutch) and `skos:altLabel` (English and Dutch synonyms);
- `skos:broader` / `skos:narrower`, and `skos:inScheme`;
- `skos:notation` (e.g. `OVM.AAG.AAM.AAE.AAM`);
- `skos:note` (scope notes and edit history);
- often a `skos:exactMatch` to the Getty AAT.

The app's field mapping ([`collections/wereld_museum/artifact_fields.json`](../collections/wereld_museum/artifact_fields.json)) follows these paths; see "Artifact Schema" in `DESIGN.md`.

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
| Functie en Context (`conceptscheme4`) | 1,291 | themes such as *begrafenis* → `context`: not an object's type, so the find queries leave them out; the text query looks them up as words |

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
- **Images.** An object can have several. Some links point to the museum's "image not available" placeholder (detected by perceptual hash, see ImageCache). Images are served only by `collectie.wereldculturen.nl`, and the originals are 0.5–3 MB.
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

### References

- Bates, M. J. (1989). The design of browsing and berrypicking techniques for the online search interface. *Online Review*, 13(5), 407–424.
- Carbonell, J., & Goldstein, J. (1998). The use of MMR, diversity-based reranking for reordering documents and producing summaries. *SIGIR '98*.
- Kool, W., van Hoof, H., & Welling, M. (2019). Stochastic beams and where to find them: The Gumbel-top-k trick for sampling sequences without replacement. *ICML 2019*.
- Rocchio, J. J. (1971). Relevance feedback in information retrieval. In *The SMART Retrieval System*, 313–323.
