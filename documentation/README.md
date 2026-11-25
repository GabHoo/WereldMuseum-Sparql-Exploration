# Exhibition Curation Tool — Documentation

> **Status: draft for discussion, 25 November 2026.**
> Part I proposes the next version of the tool: human-in-the-loop, multimodal exploration with a surprise control. Part II describes the Wereld Museum dataset it runs on.
> `DESIGN.md` still describes the code as it is today; the two will be merged once this design settles.
> Choices still open are marked **Decision** and collected in §12.

**Part I — Design**
[1 Why](#1-why) · [2 Overview](#2-overview) · [3 Inputs](#3-inputs) · [4 Retrieve](#4-stage-1--retrieve-candidates-text-only) · [5 Rank and sample](#5-stage-2--rank-and-sample-n) · [6 Multimodal](#6-stage-3--multimodal-enrichment) · [7 Explore and select](#7-stage-4--explore-and-select) · [8 Feedback loops](#8-feedback-loops) · [9 State and API](#9-state-and-api) · [10 Cost](#10-cost-budget) · [11 Phases](#11-implementation-phases) · [12 Open decisions](#12-open-decisions)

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

A keyword search through this thesaurus retrieves what the institution's categories make findable. Any ranking based on that text puts well-documented objects first.

The design responds on three fronts:

- **Several ways in.** Keywords go through the thesaurus, which is the institution's view. A free-text description ranks objects in the curator's own words, outside the thesaurus categories. Images add what objects look like, independent of how they were catalogued.
- **Controlled surprise.** One knob, *s*, decides how far the tool strays from the keywords by mixing in objects found by alternative queries.
- **The curator stays in the loop.** Every selection steers what is shown next. The chat assistant can propose new directions; the curator accepts or ignores them.

## 2. Overview

![Pipeline: four stages from user input to selection, with two feedback loops](figures/pipeline.svg)

*Figure 1. The pipeline. Dashed: runs only when s > 0, or proposed by the assistant and applied only after the curator confirms. To edit the figure, open [`figures/pipeline.drawio`](figures/pipeline.drawio) in draw.io: the desktop app, [app.diagrams.net](https://app.diagrams.net) (Open from → Device), or the VS Code extension "Draw.io Integration". Then export it as SVG over `pipeline.svg`. For PowerPoint, insert the SVG and use Convert to Shape to get editable boxes.*

The stages form a funnel from cheap to expensive:

| Stage | Works on | Modality | Cost per object (§10) |
|---|---|---|---|
| 1 Retrieve | 10³–10⁴ candidates | text metadata | ~4 ms to fetch |
| 2 Rank and sample | the same candidates | text | ~3 ms (mpnet) to ~15 ms (EmbeddingGemma 2, text only) |
| 3 Multimodal | N ≈ a few hundred | image + text | ~0.1–0.8 s |
| 4 Explore and select | the N objects | two views: feed and map | — |

There are two loops:
- Selections re-rank what the feed shows next and what the map highlights.
- The chat assistant proposes new keywords (a new query in stage 1) or a sharper description (new relevance scores in stage 2). Either is applied only when the curator confirms.

## 3. Inputs

| Input | Used in | Role |
|---|---|---|
| **Keywords** | stage 1: ConceptMatcher → SPARQL | *what* to fetch: precise, but limited to the thesaurus |
| **Description** | stage 2 (text relevance), stage 3 (multimodal relevance) | *how to order* what was fetched, in the curator's own words |
| **Surprise** *s* ∈ [0, 1] | stage 1 (alternative queries), stage 2 (sampling), stage 4 (feed) | *how far to stray* from the keywords |

Without a description, the keywords also serve as the description text.

## 4. Stage 1 — Retrieve candidates (text only)

**Main query q₀.** This is today's `concept_query` find query with a much higher `LIMIT` (`POOL_LIMIT`, e.g. 5,000 instead of 100). A single concept already matches thousands of objects (§16): *maskers (kleding)* 2,148, costume by function 6,422, the place *Ivoorkust* 722.

`LIMIT` without `ORDER BY` returns rows in the store's internal order. That is not a random sample, and it may lean toward particular acquisitions. When q₀ has more matches than `POOL_LIMIT`, we should either order randomly (`ORDER BY RAND()`, cost to be measured) or page through every match. **Decision:** the value of `POOL_LIMIT`, and random order or paging.

**Alternative queries q₁ … q_k** run only when s > 0, in parallel with q₀. Each one becomes a *source*, and every object remembers which sources found it. What these queries should retrieve is still open; the sampling in §5 works for any set of sources. Candidates, all cheap to build from the graph:

| Kind | Example for "masker, Ivoorkust" | Graph route |
|---|---|---|
| Relaxation: drop one constraint | all masks; all objects from Ivoorkust | leave out one feature block of q₀ |
| Siblings in the thesaurus | objects under the same parent concept as *maskers* | `skos:broader`, then `skos:narrower*` |
| Cross-feature | the same place, other object types | keep the place, vary the type |
| Provenance | objects from the same collector, expedition or acquisition | `P24i_changed_ownership_through` → `P23_transferred_title_from` or `P9i_forms_part_of` |
| Curated sets | objects the museum grouped into the same story (196 sets, 51,124 objects) | `la:member_of` |
| Description-driven | concepts whose labels are close to the description | embed the thesaurus labels, take nearest neighbours |
| Assistant-proposed | keywords the curator accepted in the chat (§8.2) | through the ConceptMatcher |

A new pluggable module would produce them:

```python
class AlternativeQueries(ABC):
    def generate(self, concepts, keywords, description) -> list[Source]: ...
# Source: id, label shown to the curator (e.g. "same collector: …"), find query (SPARQL)
```

The label matters, because the UI can then show *why* an object is in the pool.

**Fetch.** q₀ and the alternatives return URIs only. The ArtifactFetcher then fetches the objects' text metadata (no images) in parallel batches of 100. Measured: 1,000 objects in 3.9 s with 8 batches in parallel.

## 5. Stage 2 — Rank and sample N

### 5.1 Text relevance

Each candidate becomes one line of text, using the existing `metadata_linearization` (e.g. `title · type · material · place · intended use · description`). That line is embedded once and cached per object. The description is embedded as a query, and the relevance of object *i* is

$$r_i = \cos\big(e(\text{description}),\ e(\text{text}_i)\big)$$

This is then standardised over the candidate pool ($z_i$ = r_i minus the pool mean, divided by the pool standard deviation), so the temperature below works on a fixed scale.

If the curator changes the description later, only that one sentence is embedded again. The object vectors stay the same, so re-scoring 5,000 objects is a single matrix product and takes no noticeable time.

**Decision: which text model.**
- *mpnet* (the current `metadata_text` model): ~3 ms per object, but its vectors live in a different space from the image vectors.
- *EmbeddingGemma 2, text only*: ~15 ms per object, in the same space as the stage-3 image vectors.

Recommendation: mpnet for stage 2, and EmbeddingGemma 2 from stage 3 on, where relevance is computed again anyway.

**Thinly documented objects.** An object described only as "kokosnoot · Liberia" gets a less reliable score than one with a page of description. A pure relevance ranking pushes such objects down, which reproduces the documentation gap this design is meant to counter. Proposed fix: shrink short texts' scores toward the pool mean,

$$z_i \leftarrow \lambda_i\, z_i, \qquad \lambda_i = \frac{\ell_i}{\ell_i + \ell_0}$$

where $\ell_i$ is the length of the text in tokens and $\ell_0 \approx 20$–$30$. At this stage such objects are then neither buried nor boosted. Their images give them a fairer score in stage 3.

### 5.2 Surprise-aware sampling

Each object belongs to one *group*:
- g = 0: every object that q₀ found, even if an alternative query found it too;
- g = 1 … k: one group per alternative query. An object found only by alternatives goes to the first one that found it.

Each object's sampling probability is

$$p_i \;=\; \pi_{g(i)} \cdot \frac{\exp(z_i/\tau)}{\sum_{j \in g(i)} \exp(z_j/\tau)}$$

- **Group weights:** $\pi_0 = 1 - s$. The alternatives share $s$, either equally or in proportion to how well each matches the description (e.g. its mean top-10 relevance).
- **Temperature:** $\tau(s) = \tau_{\min} + s\,(\tau_{\max} - \tau_{\min})$. At low surprise the sample stays at the top of the ranking; at high surprise relevance matters less.
- **Group size doesn't matter.** Probabilities are normalised within each group, so 5,000 main-query objects don't drown 200 alternative ones. Adding a third alternative query also doesn't raise the total share of alternatives.

To draw N objects without replacement, use the **Gumbel-top-k trick** (Kool et al. 2019):
1. For each object, compute $\text{key}_i = \log p_i + G_i$, with $G_i \sim \text{Gumbel}(0,1)$ drawn independently.
2. Take the N largest keys.

This gives exactly the same result as drawing one object at a time, without replacement, from *p*, and it is one vectorised line of numpy.

| s | Resulting sample |
|---|---|
| 0 | only q₀ ($\log \pi_{\text{alt}} = -\infty$); with $\tau_{\min}$ this is effectively the top N by relevance |
| 0.3 | ≈ 70 % from q₀, ≈ 30 % from alternatives, still fairly sharp |
| 1 | only alternatives, almost flat within each |

With N in the hundreds the share is tight. At N = 300 and s = 0.3 you get 90 ± 8 alternative objects. If a group has fewer objects than its share, sampling without replacement moves the remaining slots to the other groups.

**Order.** The working pool keeps the order of the keys, so alternative objects are spread through the feed from the very first chunk. Ordering by relevance instead would put them all at the bottom, where nobody scrolls, and the surprise would exist only on paper.

Starting values to tune: $\tau_{\min} = 0.25$, $\tau_{\max} = 2$ (both in standard deviations of *z*), N = 300.

The feed (§7.1) reuses this formula, with the score updated by feedback, so the whole tool has one sampling rule.

## 6. Stage 3 — Multimodal enrichment

Only the N objects in the working pool get images:
- thumbnails from the ImageCache, including the placeholder check;
- EmbeddingGemma 2 *fused* vectors (image + text) from the existing EmbeddingService, which encodes in the background, caches per object and serves by priority.

EmbeddingGemma 2 puts text and images in one space, so the description can be compared with each object's fused vector directly:

$$r^{\text{mm}}_i = \cos\big(e_{\text{gemma}}(\text{description}),\ v^{\text{fused}}_i\big)$$

From here on this is the relevance the feed uses, and the image now speaks for objects whose text is thin.

**Cost.** A fused vector takes 0.3–0.8 s per object at 280 image tokens on Apple MPS. For N = 300 that is 1.5–4 minutes; at 70 image tokens it is about 4× faster (≈ 25–60 s). The interface doesn't wait:
- The feed starts in stage-2 order and switches to multimodal scores as vectors arrive. The current rerank strategy already handles objects that are not encoded yet.
- The map draws the points that have vectors and fills in the rest as they arrive.

**Decision:** N, and `EMBEDDING_IMAGE_TOKENS` for this mode (proposal: 70 or 140).

## 7. Stage 4 — Explore and select

Two tabs show the same working pool and share one selection. Keeping or rejecting an object in one tab shows in the other.

### 7.1 Feed

The feed is a vertical list that loads chunks of k objects (e.g. 12) as the curator nears the end. In practice this is `/next`, triggered by scrolling (an IntersectionObserver on a marker below the last card) instead of a button.

**Scrolling vs. re-ranking: only the future changes.** Cards already on screen stay where they are. Each new chunk is chosen from the unseen objects using the scores at that moment, so a keep influences the next chunk and never the cards the curator has already seen. This is also how batches work today, so `SelectionStrategy.select(pool, k, history)` keeps its interface.

**Choosing the next chunk.** Use the §5.2 formula again, with this score:

$$\text{score}_i = (1-\alpha)\, z(r^{\text{mm}}_i) + \alpha\, z(f_i), \qquad \alpha = \frac{|P|}{|P| + m}$$

- $f_i$ is the feedback score from the existing RerankStrategy: Rocchio or kNN on the fused vectors, where kept objects pull and rejected ones push.
- *P* is the set of kept objects. α grows as the curator keeps more ($m \approx 3$).
- The group weights π stay as set by *s*, so feedback does not erase the surprise. If the curator keeps only main-query objects, alternative objects still appear at rate *s*, ranked by similarity to what was kept.
- MMR within each chunk still prevents near-duplicates, as now.

**Making changes visible:**
- a thin divider between chunks when feedback changed the ranking ("following your 3 keeps");
- optionally, a small tag on each card naming its source ("same collector", "sibling type"), so the curator knows why it is there.

A card counts as *seen* once it is rendered. Negatives stay explicit: the × on a card, as today.

### 7.2 Map

A 2D projection of the working pool's fused vectors:
- **points:** thumbnails when zoomed in, dots when zoomed out;
- **colour:** the source (main query, or which alternative). This shows where the surprising objects land relative to the main ones;
- **ring:** kept;
- **opacity:** the current score, which shows where feedback is pulling;
- **captions:** cluster labels from the existing `ClusteringStrategy` (the most common title in each cluster).

Clicking an object keeps or rejects it, the same as in the feed.

**Stability.** Positions are computed once per working pool and do not move when the curator selects. A map that rearranges itself destroys orientation. Objects added later (by chat queries) are placed at the similarity-weighted mean position of their 5 nearest existing objects. That works with any projection and needs no re-layout.

**Decision: which projection.**
- t-SNE: already available in scikit-learn; ~1–2 s for 300 points.
- UMAP: often keeps clusters better separated, but adds `umap-learn` as a dependency.
- PCA: instant, but crowded.

Recommendation: start with t-SNE.

Rendering: a canvas with zoom and pan. 300 thumbnails at today's 480 px are 6–12 MB, so the map should use a smaller thumbnail size (e.g. 128 px) from the ImageCache.

## 8. Feedback loops

### 8.1 Selection → ranking

Covered in §7: kept and rejected objects decide the next feed chunk and the map's highlighting. Both views write to the same history.

### 8.2 Chat assistant → queries

Today the assistant summarises the selection. In this design it can also return *proposed actions*:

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

The group weights π could learn from what the curator keeps, e.g. a Beta–Bernoulli estimate per source with Thompson sampling. The risk is that adaptivity works against surprise: a curator who keeps only main-query objects would make the alternatives disappear. If we add it, π_alt should have a floor (e.g. π_alt ≥ s/2). Not in the first version.

## 9. State and API

Today the server is stateless: the browser sends the whole pool, 100 objects, with every `/next`. With thousands of candidates that is no longer practical (several MB per request). Chat-added queries also need the candidate pool on the server.

**Proposal: a server-side search session.**
- It is a cache keyed by `search_id` (LRU with a time limit), holding the candidate pool with sources and scores, and the working pool's ids in sampled order.
- The browser keeps the history and the selection, as now, and sends the `search_id`.
- If a session has expired (e.g. after a restart), the server answers `410`. The page then reruns the search with the same inputs; storing the random seed makes the result identical.
- The server still keeps no curator decisions: what was kept, rejected or seen lives in the browser.

**Decision:** is this departure from the stateless server acceptable?

| Method | Path | Request | Response |
|---|---|---|---|
| `POST` | `/search` | `{keywords, description, surprise, n}` | `{search_id, sources, pool (N objects, sampled order), first chunk, concepts, metrics}` |
| `POST` | `/feed/next` | `{search_id, k, history}` | `{chunk, selection_debug}` |
| `GET` | `/map/<search_id>` | — | `{points: [{id, x, y, cluster, source}], ready, total}`, polled until every vector is ready |
| `POST` | `/query/add` | `{search_id, keywords}` | `{source, added}` |
| `POST` | `/description` | `{search_id, description}` | `{ok}` |
| `POST` | `/api/chat` | `{message, search_id, items, …}` | `{reply, actions}` |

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

So the first feed chunk arrives after **~35 s**, and the fused vectors take another ~25–60 s in the background. That is too slow for a first impression. Mitigations:
- **Progressive start:** score and show the first chunk from q₀'s first ~500 objects while the rest is fetched.
- **Caching:** objects already embedded by earlier searches are free.
- **Preloading:** demo queries are already warmed up at startup (`PRELOAD_QUERIES`).

## 11. Implementation phases

1. **Inputs, stages 1–2 and the feed.**
   - Add the description and surprise inputs.
   - Run q₀ with `POOL_LIMIT`.
   - Add one simple kind of alternative query (relaxation) to exercise the math.
   - Rank with mpnet and sample with Gumbel-top-k.
   - Add the search session.
   - Build the infinite-scroll feed on the existing RerankStrategy, with group-aware chunks.
2. **Multimodal re-scoring and the map tab.**
3. **Chat actions:** the JSON contract, chips, `/query/add`, `/description`.
4. **Extensions and evaluation:** more kinds of alternative queries, adaptive source weights, and evaluation.

Evaluation measures for phase 4:
- the measured surprise of the working pool against *s*;
- the share of kept objects per source;
- how well documented the kept objects are.

The existing RetrievalEvaluator already computes surprise, but today it is 0 by construction because every object matches the query (`DESIGN.md` §5). With alternative sources it becomes meaningful, and comparing it with *s* is a natural first experiment.

Reused as they are: ConceptMatcher, ConceptQuery (as q₀), ArtifactFetcher, ImageCache, EmbeddingService, RerankStrategy, the cluster labels from ClusteringStrategy, CurationAssistant and RunLogger.

## 12. Open decisions

1. What the alternative queries retrieve (§4), and how many run per search.
2. `POOL_LIMIT`; random order or paging when q₀ has more matches.
3. N and the number of image tokens (the compute budget).
4. The stage-2 text model: mpnet or EmbeddingGemma 2.
5. τ_min and τ_max; an equal or relevance-weighted split of π among the alternatives.
6. The map projection: t-SNE, UMAP or PCA.
7. A server-side search session instead of a stateless server.
8. The chunk size k, and whether cards show their source.
9. Δ, the number of objects a chat-added query brings into the working pool.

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

Within one search result (1,000 masks that have an image), the share of objects with each field:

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
| Functie en techniek (`conceptscheme4`) | 1,291 | not used yet |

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
- **Digitisation.** About 392,000 records have an image link. The find query requires an image, so objects that were never photographed are invisible to the tool.

These are the reasons behind several choices in Part I:
- ranking by the curator's own description, outside the thesaurus categories (§5.1);
- images as a source that does not depend on catalogue text (§6);
- shrinking the scores of thin records instead of burying them (§5.1);
- provenance and curated sets as alternative routes into the collection (§4).

---

### References

- Bates, M. J. (1989). The design of browsing and berrypicking techniques for the online search interface. *Online Review*, 13(5), 407–424.
- Carbonell, J., & Goldstein, J. (1998). The use of MMR, diversity-based reranking for reordering documents and producing summaries. *SIGIR '98*.
- Kool, W., van Hoof, H., & Welling, M. (2019). Stochastic beams and where to find them: The Gumbel-top-k trick for sampling sequences without replacement. *ICML 2019*.
- Rocchio, J. J. (1971). Relevance feedback in information retrieval. In *The SMART Retrieval System*, 313–323.
