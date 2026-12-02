# Exhibition Curation Tool — Design Document

> **Since phase 1 (November 2026)** the search runs as a funnel:
> 1. keywords, description and a surprise slider;
> 2. the main query plus alternative queries;
> 3. a text score per candidate (its metadata vs. the description);
> 4. surprise-aware sampling by that score into a working pool held in a server-side search session;
> 5. an infinite-scroll feed.
>
> That part is documented in [`documentation/README.md`](documentation/README.md) (Part I, the sections marked *Implemented*), together with a description of the dataset (Part II). This file still describes the modules phase 1 did not change; the sections it changed are corrected below or point there.

## Vision

A modular, graph-agnostic tool that helps museum curators build exhibitions by querying a collection in natural language, exploring results interactively, and exporting a curated set of artifacts. Every processing step is a **pluggable module** behind a stable interface — implementations can be swapped without touching anything else.

---

## User Flow

```
User types keywords, a description and sets surprise s (0 … 1)
        │
        ▼
  [QueryGeneration] ──▶ main find query q0 (SELECT DISTINCT ?artifact … LIMIT POOL_LIMIT)
        │   concept_query: [ConceptMatcher] text ──▶ concepts {uri, label, feature},
        │                  each expanded below itself first ([ConceptHierarchy], cached)
        │
        ├─ always: [TextQuery] ──▶ the keywords as words in titles and descriptions, within the
        │          searched places and materials (words: every keyword but places and materials)
        ├─ s > 0: [AlternativeQueries] ──▶ q1 … qk (broader: one per searched feature,
        │          the broader concept minus the original, climbing until it adds new objects)
        ▼
  [KnowledgeBase] ──▶ artifact URIs per query ──▶ [ArtifactFetcher] (parallel batches)
        ──▶ candidate pool: Artifact objects, each tagged with the queries that found it
        │
        ▼
  [TextRelevance] description ⋅ metadata text ──▶ z per candidate (short records shrunk)
        │
        ▼
  sampling (SAMPLING): by_query = share s per query, each query best first;
  pooled = every candidate by text score at temperature τ(s) ──▶ working pool (WORKING_POOL_SIZE,
        │                                      sampled order), held in a [SearchSession]
        ├─▶ [Embedding] vectors per object (optional, background, cached)
        ▼
  [SelectionStrategy] (rerank): the next cards in the sampled order ──▶ first feed chunk
        │
  User scrolls the feed, keeps (✓) or rejects (×) cards     [RunLogger] ← records search,
        │                                                      chunks, exports, chat
        ├─ near the end ──▶ /feed/next: the strategy picks the next N unseen objects,
        │                  re-ranked by the feedback so far, a share s still in the
        │                  sampled order (cards shown never change)
        │
        └─ enough kept ─┬─▶ [Exporter] ──▶ JSON download
                        ├─▶ [ExhibitionBuilder] ──▶ exhibition page (← back to selection)
                        └─▶ [CurationAssistant → ChatModel] ──▶ chat about the selection
```

---

## Module Specifications

| # | Module | Env var | Interface |
|---|--------|---------|-----------|
| 1 | QueryGeneration | `QUERY_GENERATION` | `convert(nl_query, context) -> str` |
| 2 | ConceptMatcher | `CONCEPT_MATCHER` | `match(nl_query) -> list[dict]` (used inside `concept_query`) |
| 3 | KnowledgeBase | `KNOWLEDGE_BASE` | `execute(sparql) -> list[dict]` |
| — | TextQuery | `TEXT_QUERY` | `generate(keywords) -> Source \| None`: the keywords as words in the records, the second query on the main side (`modules/text_query/README.md`) |
| — | AlternativeQueries | `ALTERNATIVE_QUERIES` | `generate(concepts, main_ids) -> list[Source]`: the surprise side, only when s > 0 (`modules/alternative_queries/README.md`) |
| — | ArtifactFetcher | `ARTIFACT_FIELDS_FILE` | `fetch(ids) -> list[Artifact]` (infrastructure, configured per graph) |
| 4 | SelectionStrategy | `SELECTION` | `select(pool, n, history) -> list[dict]` (`random` \| `clustering` \| `rerank`) |
| 5 | RetrievalEvaluator | — | `score(pool, query_features) -> dict` (offline CLI only; the app does not call it) |
| 6 | Exporter | `EXPORTER` | `export(items, meta) -> bytes` |
| 7 | RunLogger | `LOG_FILE`, `LOG_CONSOLE` | infrastructure, not pluggable |
| 8 | ExhibitionBuilder | `EXHIBITION_BUILDER` | `build(export_data) -> str` (HTML page), optional `render(...)` |
| 9 | ChatModel | `CHAT_MODEL` | `chat(messages) -> str` (used by the CurationAssistant, optional) |
| — | CurationAssistant | `CHAT_CONTEXT_FIELDS` | `reply(message, items, exhibition_theme, *, keywords, concepts, negatives, history) -> str` (infrastructure around the ChatModel) |
| — | Embedding | `EMBEDDING` | `ObjectEncoder.encode(objects) -> [{view: vector}]` behind an `EmbeddingService` (optional; object vectors for `clustering` / `rerank`, §4) |

All ABCs live in `modules/base.py` (RetrievalEvaluator sub-interfaces in `modules/retrieval_evaluator/base.py`, the ObjectEncoder in `modules/embedding/base.py`).

### 1. QueryGeneration

Converts user input into a SPARQL **find** query for the target graph. This is the module `app.py` talks to on `/search`. It only decides *which* artifacts match; their metadata is fetched afterwards by the ArtifactFetcher, so query generators never deal with display fields.

| | |
|--|--|
| **Input** | `nl_query: str` — the user's free-text input |
| | `context: dict` — optional per-call data for implementations that need it (ConceptQuery ignores it) |
| **Output** | `str` — a SPARQL `SELECT DISTINCT ?artifact` query; the `?artifact` column must hold artifact URIs, and `LIMIT` therefore counts artifacts |

```python
class QueryGeneration(ABC):
    def convert(self, nl_query: str, context: dict) -> str: ...          # abstract
    def match_concepts(self, nl_query: str) -> list[dict]: ...           # concepts for the UI; default []
    def get_query_features(self, nl_query: str) -> dict[str, str]: ...   # pinned features; default {}
```

**Implementation (shipped):**

| Name | Key | How it works |
|------|-----|-------------|
| `ConceptQuery` | `concept_query` | UI shows a free-text box. Delegates text → concepts to the configured **ConceptMatcher** (§2), then only builds SPARQL: URIs are grouped by `feature`, each concept is expanded with everything below it (ConceptHierarchy, one cached query per concept), and each group becomes one required `VALUES` block (AND across features, OR within one; `skos:narrower*` in the query only without a hierarchy, which is far slower). The outer template returns their URIs; it does not check for an image (that times out on large concepts), so objects without an image link are dropped after fetching (documentation/README.md §4). The matcher runs once per query string; `match_concepts`, `get_query_features` and `convert` reuse the cached result (the cache is read into a local first, so concurrent requests can't swap concepts). `keyword_matching` is a legacy alias key. |

**Why the split.** Before, one `KeywordMatching` module both matched text to thesaurus concepts and filled the SPARQL template. Now *which concepts the user meant* (ConceptMatcher) is separate from *what to fetch for them* (ConceptQuery), so a new matcher (embeddings, an LLM) reuses the same templates, and template changes don't touch matching. ConceptQuery receives its matcher by constructor injection from `config.py`; `app.py` is unaware of the matcher.

#### Shared feature schema

Feature names are **Artifact field names**. A ConceptMatcher tags each concept with one of them, `get_query_features()` returns `{feature: [labels]}` with those keys, and every pool item's `properties` (an Artifact dict) has a field of the same name:

| Feature | Find-query anchor (in `concept_query`) | Artifact fields (labels / concept URIs) |
|---------|----------------------------------------|----------------|
| `type` | `?artifact crm:P2_has_type` | `type`, `type_uris` |
| `material` | `?artifact crm:P45_consists_of` | `material`, `material_uris` |
| `place` | `?artifact crm:P108i_was_produced_by/crm:P7_took_place_at` | `place`, `place_uris` |
| `context` | none: themes (*Functie en Context*, e.g. *begrafenis*) are never an object's type, so find queries leave them out; the text query looks them up as words | — |

`get_query_features()` returns the searched **concept URIs** per feature, e.g. `{"type": ["https://hdl.handle.net/…/termmaster10069604"]}`, which compare directly with `properties["type_uris"]` of every item — this is how the `RetrievalEvaluator` measures surprise, without any key translation or label matching.

`get_query_features()` returns `{}` on implementations that don't produce typed concept matches, in which case the evaluator treats the query as unpinned and reports only diversity.

---

### 2. ConceptMatcher

Maps free text to concepts in the collection's vocabulary. Knows nothing about SPARQL templates. Used by `ConceptQuery`; selected with `CONCEPT_MATCHER`.

| | |
|--|--|
| **Input** | `nl_query: str` — free text typed by the user |
| **Output** | `list[dict]` — one entry per concept: `{"uri": str, "label": str \| None, "feature": str}` |

- `uri` — concept URI to anchor the query on.
- `label` — human-readable label, or `None` when the URI is outside the vocabulary (e.g. an ancestor reached by generalisation). Unlabelled concepts are still queried but not shown in the UI or used as query features.
- `feature` — which item feature the concept constrains, from the shared feature schema above.

```python
class ConceptMatcher(ABC):
    def match(self, nl_query: str) -> list[dict]: ...
```

**Implementations:**

| Name | Key | How it works |
|------|-----|-------------|
| `ThesaurusMatcher` | `thesaurus` | Words (minus filler words) are matched against thesaurus labels (CSV: concept, prefLabel, broad, altLabels; files via `KEYWORD_MATCHING_THESAURUS_FILES`): a word of 5+ letters anywhere in a label, a shorter word only at the start of a word (`modules/words.py`, shared with the text query; `modules/concept_matching/README.md`). Each word's matches are collapsed to coherent superconcepts by walking the `broad` column up while two or more matches share a parent; a concept whose label is the word itself is kept as well, unless a kept concept contains it (`japan` keeps *Japan*, not only *Japanse stijlen en perioden*). Each concept's top-level `skos:broader*` ancestor, looked up on `SPARQL_ENDPOINT_URL` and cached, names its feature: `Objecttrefwoord` → `type`, `Culturele Herkomst` / `Geografische Herkomst` → `place`, `Materiaal en techniek` → `material`, `Functie en Context` → `context`. Without an endpoint every concept falls back to `type`. |

Known limitations of `thesaurus` (to fix inside the matcher): substring matching is noisy (`houten` hits unrelated tool concepts; theme words such as `jaloezie` match stray types like window blinds), matches whose parent is not shared are dropped during collapsing (except the concept the word names, since 2 December 2026), and collapsing can climb close to a tree root. See `modules/concept_matching/README.md`, "Abstract themes".

Future swap-ins: embedding-based matching over thesaurus labels; LLM-based matching that maps text to URIs + features.

---

### 3. KnowledgeBase

Executes a SPARQL query against a knowledge graph and returns raw results. The caller never needs to know whether the graph is remote or local.

| | |
|--|--|
| **Input** | `sparql: str` — a valid SPARQL SELECT query |
| **Output** | `list[dict]` — one dict per result row; keys are variable names, values are strings |

```python
class KnowledgeBase(ABC):
    def execute(self, sparql: str) -> list[dict]: ...
```

**Skeleton implementations (both shipped):**

| Name | Key | How it works |
|------|-----|-------------|
| `SPARQLEndpoint` | `sparql_endpoint` | Fires query at a remote HTTP endpoint via SPARQLWrapper. Configured with `endpoint_url`. |
| `RDFFile` | `rdf_file` | Loads a local `.ttl` / `.n3` / `.rdf` file with rdflib, executes SPARQL in-process. Configured with `file_path`. |

---

#### ArtifactFetcher (infrastructure on top of the KnowledgeBase)

Turns the artifact URIs from the find query into `Artifact` objects (see *Artifact Schema* below). Not a pluggable module type: the mechanism is generic, and what is graph-specific — how each field is reached in the graph — is configuration in a JSON file (`ARTIFACT_FIELDS_FILE`, default `collections/wereld_museum/artifact_fields.json`):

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

Each pattern binds `?value` for `?artifact`. The fetcher builds one query per batch of 100 URIs with one `UNION` branch per field, so every row is a single `(artifact, field, value)` triple — multi-valued fields never multiply each other and nothing is concatenated:

```sparql
SELECT ?artifact ?field ?value WHERE {
  VALUES ?artifact { <uri1> <uri2> … }
  { ?artifact dct:title ?value . BIND("title" AS ?field) }
  UNION { ?artifact crm:P45_consists_of/skos:prefLabel ?value . BIND("material" AS ?field) }
  UNION …
}
```

Rows are folded into `{field: [values]}` and then into `Artifact.from_values()`. Field names in the file must be Artifact fields (checked at startup); Artifact fields missing from the file stay empty. Labels use `skos:prefLabel` (one Dutch label per concept), not `skos:altLabel` (mixed-language synonyms).

---

### 4. SelectionStrategy

Picks which N items to show the user from the remaining pool, using feedback history. This is where the curator's feedback turns into recommendations; every strategy is one module behind the interface below.

| | |
|--|--|
| **Input** | `pool: list[dict]` — the working pool in sampled order (`id`, `title`, `score`, `properties`, `sampling`, optional `selection`) |
| | `n: int` — number of items to return |
| | `history: SelectionHistory` — `accepted` (ids of every kept item, also from earlier searches), `rejected` (ids explicitly marked not relevant, also from earlier searches), `seen` (every id shown in this search) |
| | `seed: int \| None` — when given, every random choice of the call comes from it. `app.py` derives one per chunk from the search seed and the number of cards seen, so the same search with the same keeps and rejections gives the same feed |
| | `surprise: float` — the search's *s*. `rerank` gives this share of each chunk to the sampled order, whatever the feedback (documentation/README.md §7.1); other strategies may ignore it |
| **Output** | `list[dict]` — up to n items from pool, none of them in `history.seen` or `history.rejected` |
| **Side effect** | May write `item["score"]` / `item["selection"]`; they are saved with the search session |

```python
class SelectionStrategy(ABC):
    def prepare(self, pool: list[dict]) -> None: ...                                  # optional, once per /search
    def select(self, pool: list[dict], n: int, history: SelectionHistory,
               seed: int | None = None, surprise: float = 0.0) -> list[dict]: ...
```

**State lives on the items; the pool lives in the search session.** Since phase 1, `/search` keeps the pool (the *working pool*: the sampled objects the feed draws from) in a server-side search session (`modules/search_session.py`, documentation/README.md §9). `/feed/next` hands the strategy the session's working pool. The browser builds `history` from what it has shown: `seen` from its feed, `accepted` from its kept list, `rejected` from its negatives. A strategy that needs per-search data (clusters, scores) computes it in `prepare()` (called by `/search` on the fresh working pool, and again when the pool grows) and stores small, JSON-serialisable results in `item["selection"]`. These are saved with the session. Never store vectors there; they live in the Embedding module's cache (below). `item["sampling"] = {group, z, r}` is written by `/search` (the object's query group, which the page shows as the card's source tag, and its text score); strategies must not overwrite it. Several tabs or curators can work side by side: each search has its own session.

**Reusable building blocks** for new strategies:

| Piece | File | What it does |
|-------|------|--------------|
| `unseen(pool, history)` | `modules/selection/utils.py` | items not shown yet, in pool order |
| `empty_streak(history, n)` | `modules/selection/utils.py` | batches in a row (latest first) without a keep |
| `metadata_linearization(fields)` | `modules/selection/utils.py` | returns item → one text line from the given Artifact fields (validated at startup) |
| `largest_remainder(weights, total)` | `modules/selection/utils.py` | splits a number of slots over keys proportionally, in whole numbers |
| `Clusterer` / `KMeansClusterer` | `modules/selection/clustering.py` | vectors → cluster labels (swap in another algorithm by implementing `fit`) |
| `EmbeddingService` | `modules/embedding/service.py` | object vectors (`vector`, `matrix`, `wait`); `config.py` injects it into embedding-based strategies |

**Implementations.** Two independent choices: `SELECTION` picks the strategy, `EMBEDDING` the vectors the embedding-based strategies work on. Every embedding-based strategy works with every embedding; other strategies (e.g. nearest neighbours of kept items) and other embeddings plug in the same way.

| Name | Key | How it works |
|------|-----|--------------|
| `RerankStrategy` | `rerank` (default) | Follows the sampled order until there is feedback, then blends toward the kept items and away from the explicit negatives (below). |
| `ClusteringStrategy` | `clustering` | Baseline. Clusters the pool on its vectors, shows one item per cluster first, then steers towards the clusters the user keeps from (below). It ignores *s*: its own exploration plays that role. |
| `RandomStrategy` | `random` | Baseline. `random.sample` over unseen items; ignores feedback and the sampled order. |

| | `EMBEDDING=metadata_text` (Artifact fields as text) | `EMBEDDING=multimodal` (image + metadata, EmbeddingGemma 2) |
|--|--|--|
| `rerank` | fast, no 1.5 GB model | feedback on what objects look like, too |
| `clustering` | groups that read alike; ready at the first batch | groups that also look alike; first batch random while encoding (~30 s) |

Without `EMBEDDING`, `rerank` keeps the sampled order and `clustering` selects at random; both log a warning. What the strategy did in each chunk (mode, and for `rerank` α, |P|, |N|, coverage, ranked and surprise ids) goes into the `selection_debug` field of the `search` and `next` log records.

#### ClusteringStrategy (`clustering`)

*prepare (once per search):* waits up to `CLUSTERING_WAIT` seconds (default 3) for the pool's vectors, which `/search` has just queued, in the `EMBEDDING_VIEW` space. `metadata_text` is ready in about a second, so the first batch is clustered. If not every item has a vector by then (`multimodal`, ~30 s per pool), the first batches are random and the pool is clustered in the first `select()` that finds every vector ready; set `CLUSTERING_WAIT=0` with `multimodal` to skip the wait. Clustering is k-means into `CLUSTERING_N_CLUSTERS` clusters (default = 2 × batch size, 18, so clusters remain unshown after the first batch); each item gets `item["selection"] = {"cluster": <k>, "cluster_label": <most common title in the cluster>}`, which travels with the pool, so this happens once per search.

*select (every batch):*

```
streak  = batches in a row (most recent first) in which nothing was kept   (from history.seen order)
r       = min(1, s · streak)          (s = CLUSTERING_SHUFFLE_STEP, default 0.25)
steered = round(w · (1 − r) · n)      (w = CLUSTERING_STEERING_WEIGHT, default 0.6)
          only once something is kept: shared over the clusters of history.accepted,
          in proportion to how many items were kept from each (largest remainder)
random  = round(r · remaining) slots: uniform over all unseen items, ignoring clusters
explore = the rest: one item per cluster, least-shown clusters first (never-shown first),
          cycling until the batch is full
within a cluster: random among its unseen items
order:  steered, then exploration, then random
```

* **First batch** (nothing shown yet): one item from each of 9 of the 18 clusters.
* **After a keep**: the streak is 0, so ~60 % of the next batch comes from the kept item's cluster(s), the rest explores — never-shown clusters first.
* **After a batch with no keep**: the next batch prefers the never-shown clusters, and randomness grows by `s` per empty batch in a row — steering towards earlier keeps fades (`w · (1 − r)`) and a growing share of slots is drawn purely at random. With `s = 0.25`, four empty batches in a row make the batch fully random. Any keep resets the streak.
* `w = 0` never steers; `w = 1` fills the batch from kept clusters. `s = 0` disables the shuffling (empty batches change nothing).
* Paging through the whole pool shows every item exactly once.

Simulated on the *masker* pool (95 objects, 18 clusters, `metadata_text`), a curator who never keeps: batch 2 shows 8 never-shown clusters, then `r` = 0.25 → 0.50 → 0.75 → 1.0. Keeping in batch 1, nothing in 2–4, keeping again in 5: steering fades to 0 and returns right after the second keep.

*Trade-off: number of clusters.* More clusters leave unshown clusters to rotate to, but make clusters small: with 18 clusters the *masker* pool's sizes are 17, 15, 13, 9, 8, 5, 4, 3, 3, 3, 3, 3, 2, 2, 2, 1, 1, 1. Keeping an item from a cluster of 3 can steer at most 2 more cards; the remaining steered slots fall back to exploration. `CLUSTERING_N_CLUSTERS=9` gives bigger clusters (stronger steering) but nothing left unshown after batch 1. k-means never makes more clusters than there are distinct vectors (e.g. distinct texts with `metadata_text`).

#### RerankStrategy (`rerank`)

`RerankStrategy` decides which unseen object fills each slot. Without feedback it follows the sampled order (the working pool's order from `/search`). With feedback it blends toward the curator's feedback, using the Embedding module's vectors in the `EMBEDDING_VIEW` space; it only needs L2-normalised vectors, so it works with any embedding. Feedback accumulates over the query and comes with every `/feed/next`:

- **Positives P**: `history.accepted` — every kept item, including one kept after going back to an earlier batch and ones kept under earlier searches. With `RERANK_CROSS_QUERY=false`, only kept items that are in the current pool count.
- **Negatives N**: `history.rejected` minus P. These are the objects the curator explicitly marked not relevant with the × on a pool card. Being shown and not kept, or being removed from the selection, is not a negative. N weighs less than P (`RERANK_GAMMA=0.5` against `RERANK_BETA=1.0`). Negatives persist across searches, follow `RERANK_CROSS_QUERY` as positives do, and are never shown again.

`/feed/next` also receives the full kept and negative items (`feedback_items`), so their vectors are encoded first even when they come from an earlier search or the cache has dropped them.

In the browser, the × appears when the mouse is over a card that isn't kept. Clicking it again un-marks the card, and Keep on a negative moves it to the selection. The selection panel has two tabs, **Selection** and **Negatives**, and a negative can be removed from the second. Changes take effect on the next chunk.

Each unseen candidate with a vector gets a feedback score *f*:

| `RERANK_SCORING` | Score |
|--|--|
| `rocchio` (default) | `c · (β·centroid(P) − γ·centroid(N))` |
| `knn` | `β · mean top-k sim(c, P) − γ · mean top-k sim(c, N)` (`RERANK_K`); better when the selection has several themes |

The score that orders the candidates is `(1 − α) · z(prior) + α · z(f)` with `α = |F| / (|F| + RERANK_PRIOR_WEIGHT)` (default 3: one keep gives 0.25, three 0.5, nine 0.75), where *prior* is the candidate's place in the sampled order (earlier = higher) and *F* the encoded feedback objects. A share *s* of each chunk (the search's surprise, rounded at random) are *surprise cards*: the next unseen candidates in the sampled order, whatever the feedback. The other slots get the highest scores. So s = 0 is pure feedback and s = 1 ignores it; in between, every chunk holds both. Near-duplicates (cosine above `RERANK_DUPLICATE_THRESHOLD=0.97`, or identical title, type, material, place, date and maker) are not shown in the same chunk; this replaced the earlier MMR step. The chunk is shuffled, so ranked and surprise items cannot be told apart by position. Scores are written to `item["score"]`.

Vectors are filled in the background, so the strategy:
- gives candidates without a vector a feedback score of 0, so they keep their place in the sampled order;
- waits at most `RERANK_WAIT` seconds for the feedback items' own vectors, which are usually ready because `/search` and `/feed/next` queue the chunk on screen first.

Without feedback (the first chunk of a query), without encoded feedback, or without `EMBEDDING`, it follows the sampled order.

To compare it offline with the sampled order and with random selection, run `python -m modules.selection.rerank_strategy <pool.json | export.json | runs.log> --target <concept URI> [--neg-rate 0.3]` (uses the configured `EMBEDDING`, default `metadata_text`). A simulated curator keeps the objects that have the target type, material or place, and marks a share `--neg-rate` of the other objects shown as negatives. The command prints the acceptance rate, cumulative recall and batch diversity per batch. Without `--target`, it lists the most common concepts in the pool. Design notes from before it was built: `modules/selection/reranking_plan.md`.

#### Embedding (`EMBEDDING`, optional)

Turns collection objects into vectors for the embedding-based strategies. Enabled by setting `EMBEDDING`; when unset, no model is loaded and nothing else changes. Everything lives in `modules/embedding/`.

```python
class ObjectEncoder(ABC):
    views: tuple                      # subset of ("fused", "image", "text")
    def encode(self, objects: list[dict]) -> list[dict]: ...   # [{id, text, image_path}] → [{view: vec}]
    def object_text(self, properties: dict) -> str: ...       # Artifact dict → text to embed
    needs_images: bool                # property: True when a view uses the image
```

| Name | Key | Vectors from |
|------|-----|--------------|
| `MetadataTextEncoder` | `metadata_text` | the Artifact fields in `EMBEDDING_TEXT_FIELDS` as one line of text, embedded with the multilingual sentence-transformer `EMBEDDING_MODEL` (shared with the RetrievalEvaluator). One view, `text`. |
| `MultimodalEncoder` | `multimodal` | image + metadata with [EmbeddingGemma 2](https://huggingface.co/google/embeddinggemma-2) (`EMBEDDING_MULTIMODAL_MODEL`), which maps text and images into one 768-d space. View `EMBEDDING_VIEW`: `fused` (default), `image` or `text`. Needs `transformers` 5.19+. |

Vectors are L2-normalised, so cosine similarity is a dot product.

*metadata_text.* A comma-separated list of Artifact fields; their values are joined with ` · ` (list fields contribute all values joined with `, `, empty fields are skipped), and objects with no text become `(untitled)`. Field names are checked against `Artifact` at startup. Each distinct text is embedded once, so identical texts get identical vectors (encoded in different batches, the model's output differs in the last digits). A 100-object pool takes about a second.

| `EMBEDDING_TEXT_FIELDS` | Text for an object |
|------|--------------------|
| `title` | `HOUTEN VROUWENFIGUUR VERBONDEN MET HET YASSI-GENOOTSCHAP` |
| `title,type,material,place` | `HOUTEN VROUWENFIGUUR … · beelden · glas (materiaal), hout, tand (dierlijk), katoen · Liberia` |
| `title,type,material,place` (untitled object) | `kokosnoot · Liberia` |

*Choosing the fields.* Titles are often missing or generic in this collection (51 of 95 *masker* objects have none), which puts half the pool into one "(untitled)" cluster. Clustering on `EMBEDDING_TEXT_FIELDS=title,type,material,place` gives far more balanced and readable groups:

| Search | Fields | Cluster sizes |
|--------|--------|---------------|
| masker | `title` | 51, 24, 12, 3, 1, 1, 1, 1, 1 |
| masker | `title,type,material,place` | 23, 17, 16, 11, 11, 6, 5, 4, 2 |
| Liberia | `title` | 26, 21, 12, 6, 5, 4, 3, 1, 1 |
| Liberia | `title,type,material,place` | 18, 15, 14, 8, 7, 5, 5, 5, 2 (e.g. "gras · Liberia", "hout · Liberia", "hoeden · plantenvezel · Liberia") |

*multimodal.* Views:

| View | Input |
|------|-------|
| `fused` | metadata text + `<\|image\|>` with the object's image, as one input (text only if no image is available) |
| `image` | the image alone |
| `text` | the metadata text alone |

The text is in the model's document format: `title: <title> | text: type: …; material: …; place: …; date: …; maker: …; intended use: …; description: …` (description cut at 500 characters). The image is the first non-placeholder image, taken from ImageCache's on-disk thumbnail, so no second download path exists. `EMBEDDING_DIM` truncates the vectors (Matryoshka: 512 / 256 / 128) and re-normalises them. The audio encoder is never loaded; float16 is refused because it silently breaks this model.

*Cost (multimodal).* Images dominate: at the model's default 280 vision tokens per image, a fused vector takes ~0.3–0.8 s per object on Apple MPS (~3× slower on CPU), so a 100-object pool fills in ~30 s to ~1.5 min; text-only is ~100× cheaper. `EMBEDDING_IMAGE_TOKENS=140` (or `70`) is ~2× (~4×) faster, with vectors at cosine ~0.98 (~0.97) to the default ones. The worker fetches each batch's thumbnails 4 at a time.

**EmbeddingService** (`service.py`) computes the vectors on one background thread, in batches (`EMBEDDING_BATCH_SIZE`), so `/search` is as fast as without the module, and caches them per object id (LRU, `EMBEDDING_CACHE_SIZE`), so objects returning in later queries are free. Requests are served by priority — the kept items and negatives sent with `/feed/next`, then the chunk on screen, then the rest of the working pool, then demo preloading — and within a priority the newest request first: a new search is encoded before the leftovers of an older one, and objects queued again move to the front again. A batch that fails is not cached, so the next request queues it again.

```python
emb = MODULES["embedding"]
emb.ensure(pool, POOL)                     # queue for encoding (cached items are skipped)
ids, mat = emb.matrix(pool_ids, "fused")   # the ids that have a vector, in order; n × d
vec = emb.vector(item_id, "fused")         # None while not encoded
emb.wait(ids, timeout=1.0)                 # block until these are encoded
emb.status()                               # {enabled, views, cached, queued} — GET /embedding/status
```

**State.** The service holds no per-curator state — no "current search", no "kept items": every request says which objects it needs, and the cache only holds vectors, which are the same for everyone. Two tabs searching different queries therefore both get their pools encoded and ranked.

CLI check, without the app: `python -m modules.embedding.service export.json [--k 3]` embeds an export with the configured `EMBEDDING` and prints each object's nearest neighbours.

---

### 5. RetrievalEvaluator (offline)

Scores the whole retrieved pool on two separate axes. The app does not call it (switched off after phase 1, when the page stopped showing the numbers); the code is kept for evaluation. Run it on an export or pool file:

```
python -m modules.retrieval_evaluator.diversity_evaluator export.json [--pinned type=<concept URI> ...]
```

or call `build_default(knowledge_base).score(pool, query_features)` from `diversity_evaluator.py`.

| | |
|--|--|
| **Input** | `pool: list[dict]` — normalised pool items |
| | `query: dict` — `{feature: [concept URIs]}` from `QueryGeneration.get_query_features()`; `{}` means all features free |
| **Output** | `{"diversity": float, "surprise": float \| null}` |

```python
class RetrievalEvaluator(ABC):
    def score(self, pool: list[dict], query: dict) -> dict: ...
```

`DiversityEvaluator` is composed of three sub-modules (interfaces in `modules/retrieval_evaluator/base.py`):

- `FeatureEncoder` — `MultilingualFeatureEncoder` turns feature values into vectors.
- `MetricsCalculator` — `PairwiseDiversityCalculator` turns those vectors into **diversity**.
- `SurpriseCalculator` — `ConceptSurpriseCalculator` computes **surprise** from concept URIs (no embeddings).

#### How the metrics are calculated

**Pinned vs free.** *Pinned* features are the ones the query searched on (keys of `get_query_features()`); *free* features are all others present on any item. Diversity looks only at free features; surprise only at pinned ones.

**Diversity** — "how varied is the pool where the user left it open?"

1. *Features per item*: the item's Artifact fields minus non-semantic keys (`id`, `images`, `inventory_number`, `dimensions`, `description`, and the `*_uris` fields). Typically `title`, `type`, `material`, `place`, `date`, `maker`, `intended_use`, `acquisition`, `acquired_from`; empty fields are dropped.
2. *Encode*: every text value is embedded with a multilingual sentence-transformer (`EMBEDDING_MODEL`, default `paraphrase-multilingual-mpnet-base-v2`) into an L2-normalised vector, so `cosine_distance(a, b) = 1 − a·b`. A list field (e.g. `material: ["hout", "kleurstof"]`) becomes the re-normalised **mean** of its values' vectors. A single value that parses as a number becomes a float. Embeddings are cached per text for the server's lifetime.
3. *Score*:

```
for each free feature f:
    V_f = vectors of the items that have f            (skip f if fewer than 2)
    diversity_f = mean over all pairs (i, j) in V_f of (1 − v_i · v_j)
diversity = unweighted mean of diversity_f over free features
```

Numeric features use mean pairwise `|a − b|` instead. If a feature mixes numbers and text across items (e.g. a title that is just a number), the minority kind is ignored. With sentence embeddings, values cluster in a narrow middle band (~0.2–0.5), so compare pools against each other rather than reading the number absolutely.

**Surprise** — "how much of the pool falls outside what was searched?"

For each pinned feature, the searched concepts are first expanded with everything below them in the thesaurus (`skos:narrower*`, one SPARQL query per feature, cached) — the same expansion the find query uses, so a *dansmasker* counts as within *maskers (kleding)*. Then:

```
k = number of pinned features (0 → surprise = 0)
for each item, for each pinned feature f:
    deviates on f  ⇔  item has ≥ 1 concept for f   (properties["<f>_uris"])
                      and none of them is a searched concept or below one
d(item)  = number of pinned features the item deviates on
surprise = mean over the pool of d(item) / k        (0 … 1)
```

- **Surprise > 0 exactly when some item deviates.** With two searched concepts on one feature (e.g. place = Ivoorkust, Liberia), an item deviates only if its places include *neither* of them (nor anything below them) — something else entirely.
- **Not recorded is not surprising.** An item with no value for a pinned feature does not count as deviating on it.
- **Concepts are compared by URI**, so differences in label wording never create surprise; extra values do not either (an object typed both *maskers* and *diapositieven* still contains the searched type).
- **It is 0 for the main query by construction.** The find query requires every pinned feature, so every object it retrieves is within the searched concepts. Since phase 1 the alternative queries add objects outside them, so the working pool's surprise is informative (0.348 for "masker, Ivoorkust" at s = 0.3).
- If the expansion query fails, surprise is reported as `null` rather than a wrong number.

Worked example (checked against the live collection): scoring the 95-object *masker* pool against `place = Ivoorkust` → 93 items deviate on 1 of 1 feature → surprise `93/95 = 0.979`; against `place = Ivoorkust, Liberia` → 92 deviate → `0.968`; against `type = maskers` **and** `place = Ivoorkust` → 93 items deviate on 1 of 2 → `93 × 0.5 / 95 = 0.489`.

**Both scores describe the whole pool** (up to 100 objects), not the batch on screen.

The method and its rationale are in `modules/retrieval_evaluator/diversity_recommender_design.md`.

---

### 6. Exporter

Serialises the final selection into a downloadable file.

| | |
|--|--|
| **Input** | `items: list[dict]` — the Yes-selected items (pool format, score stripped) |
| | `meta: dict` — `{ query, sparql, exhibition_theme, timestamp }` |
| **Output** | `bytes` — file content ready for HTTP download |

```python
class Exporter(ABC):
    def export(self, items: list[dict], meta: dict) -> bytes: ...
```

---

### 7. RunLogger

Records every curation event to a **JSON Lines** file (one JSON object per line) and/or stdout. This is not a pluggable processing step — it is infrastructure that observes the pipeline without influencing it.

| | |
|--|--|
| **Events logged** | `search` — query, exhibition_theme, query_features, generated SPARQL, full pool, first displayed batch, `selection_debug` (what the selection strategy did) |
| | `next` — current history (accepted / rejected / seen), next displayed batch, `selection_debug`. Since explicit negatives, `rejected` holds only the objects marked not relevant and `accepted` every kept object; older logs recorded every shown-but-not-kept object in `rejected` and only this search's keeps in `accepted` (and `rerank` instead of `selection_debug`) |
| | `export` — exported items and metadata |
| | `chat` — curator message, exhibition_theme, keywords, selected item ids, assistant reply |
| **Format** | JSON Lines (`.jsonl` / `.log`): one `json.loads()`-able object per line, append-only |
| **Config** | `LOG_FILE` — path to log file (default `runs.log`, gitignored via `*.log`) |
| | `LOG_CONSOLE` — `"true"` to also print each record to stdout |

```python
class RunLogger:
    def log_search(self, query: str, sparql: str, pool: list, displayed: list, query_features: dict = None,
                   exhibition_theme: str = "", selection_debug: dict = None) -> None: ...
    def log_next(self, history: dict, displayed: list, selection_debug: dict = None) -> None: ...
    def log_export(self, items: list, meta: dict) -> None: ...
    def log_chat(self, message: str, reply: str, items: list, exhibition_theme: str = "", **extra) -> None: ...
```

Each record automatically gets a `timestamp` field (UTC ISO-8601).

### 8. ExhibitionBuilder

Turns the selection into an exhibition. *Build Exhibition* posts `{ items, meta }` as a form to `POST /exhibition`, which replaces the curation page in the same tab; the route shapes it like the export file and returns the builder's page. The curation page saves its state to `sessionStorage` when you leave it (see *Curation UI*), so the exhibition page's *← Back to selection* link (`/`) returns to the same search and selection, and a second *Build Exhibition* sends the updated selection.

```python
class ExhibitionBuilder(ABC):
    def build(self, export_data: dict) -> str: ...      # { meta, items } → HTML page
    def render(self, scene_png: bytes, description: str, variation: int) -> bytes: ...  # optional
```

`render()` is optional (default `NotImplementedError` → `/exhibition/render` answers 501); it is for builders whose page lets the curator compose a scene.

| Name | Key | How it works |
|------|-----|--------------|
| `DigitalWall` | `digital_wall` | `templates/digital_wall.html` + `static/digital_wall/` (Fabric.js): the selection appears as thumbnails (via `/thumb`, so the canvas stays exportable) to drag onto a gallery wall, with pen, eraser, text, undo and props (pillar, frame). Every change is saved to `sessionStorage` (`digital-wall`), so the wall survives a trip back to the selection; *← Back to selection* links to `/`. *Done* sends the flattened scene, a description and a variation count (1–5) to `/exhibition/render`, one call per variation: variation 0 renders the arrangement faithfully, 1–4 reimagine it in fixed gallery styles. Uses the OpenAI image-edit API via the `openai` client (`OPENAI_API_KEY`, `DIGITAL_WALL_IMAGE_MODEL` default `gpt-image-2`, `DIGITAL_WALL_IMAGE_SIZE` default `1024x1024`); without a key the editor works and Generate shows the error. |

---

### 9. ChatModel (curation assistant)

The chat box under the selection recommends where to look next: new searches, thesaurus terms and perspectives (documentation/README.md §8.2). It sends the curator's message to `POST /api/chat` with the kept items, the exhibition description, the current keywords and matched concepts, the last 10 negatives and the last 6 chat messages. The route hands them to the `CurationAssistant` (`modules/curation_assistant.py`), which config.py builds around the configured ChatModel and a `ThesaurusNeighbourhood` (`modules/concept_matching/neighbourhood.py`, from `KEYWORD_MATCHING_THESAURUS_FILES`). The server keeps no chat state.

The model receives the system prompt, the history (strict user/assistant turns: a failed question is dropped) and one user message: the context, then the question. The context lists the description, the search, each kept item as one line from the Artifact fields in `CHAT_CONTEXT_FIELDS` (default `title,type,material,place,date,maker,intended_use`, via `metadata_linearization`; at most 40), the negatives' titles, and the thesaurus terms near the searched concepts and the kept items' types, places and materials (broader, narrower and related terms; themes matching words of the description).

The system prompt (`SYSTEM_PROMPT` in `curation_assistant.py`) asks for at most four ideas, one per line, each starting with its kind (*Search:*, *Term:*, *Perspective:*), grounded in the listed thesaurus terms, the description and the kept objects, with Dutch keywords, in plain text under about 150 words. It explains how a search works so the suggestions can be typed as they are. The assistant only talks: it runs no queries and calls no tools (proposed actions are planned, documentation/README.md §8.2).

```python
class CurationAssistant:
    def reply(self, message: str, items: list, exhibition_theme: str = "", *, keywords: str = "",
              concepts: list = None, negatives: list = None, history: list = None) -> str: ...   # raises ChatModelError
```

```python
class ChatModel(ABC):
    def chat(self, messages: list[dict]) -> str: ...   # [{"role", "content"}, ...] → reply
    def describe(self) -> str: ...                     # the model's name for the chat header (optional)
```

Implementations raise `ChatModelError` with one readable sentence (missing key, key refused, unknown model, busy, no answer in time, unreachable, empty answer); `/api/chat` returns it with 503, and the page shows it in the chat with *Try again*. How to plug in a model: `modules/chat_model/README.md`.

| Name | Key | How it works |
|------|-----|--------------|
| `LocalHFChatModel` | `local_hf` | Hugging Face `transformers` pipeline on this machine (`CHAT_LOCAL_MODEL`, default `meta-llama/Llama-3.2-1B-Instruct`; `CHAT_DEVICE` mps → cuda → cpu). Loaded on the first chat, not at startup. At startup it looks for a token (`HF_TOKEN`, then a saved Hugging Face login); with none and a terminal attached it starts the Hugging Face login prompt. Gated models give a message that says whether you are logged in and lack access (request it on the model page, or set `CHAT_LOCAL_MODEL` to an open model such as `Qwen/Qwen2.5-1.5B-Instruct`) or are not logged in. |
| `OpenAICompatibleChatModel` | `openai_compatible` | Any service with an OpenAI-style API (OpenAI, Ollama, LM Studio, vLLM, OpenRouter, …): `CHAT_BASE_URL` (empty: OpenAI), `CHAT_API_KEY` (empty for local servers), `CHAT_MODEL_NAME`, `CHAT_TIMEOUT` (90 s), `CHAT_MAX_TOKENS` (1024). No retries. `<think>…</think>` is stripped; an empty answer is an error. |
| `NebulaChatModel` | `nebula` | The VU Nebula service (`https://nebula.cs.vu.nl/api/`, OpenAI-compatible) via the official `openai` client, as in `networkinstitutevu/nebula-api-examples`. `NEBULA_API_KEY`, `NEBULA_MODEL` (default `deepseek-r1:1.5b`). A preset of `OpenAICompatibleChatModel`, with its errors. `python -m modules.chat_model.nebula` lists the models your key can use. |

Leave `CHAT_MODEL` blank to disable the assistant: the chat box is not shown and `/api/chat` answers 503. Each chat is logged as a `chat` event. New models: an OpenAI-style service needs only `.env`; anything else, copy `modules/chat_model/_stub.py`.

---

## Default Configuration & Implementation Selection

Configuration lives in two files:

**`.env`** (not committed, copied from `.env.example`):
```ini
QUERY_GENERATION=concept_query     # concept_query
CONCEPT_MATCHER=thesaurus          # used by concept_query
KNOWLEDGE_BASE=sparql_endpoint
SELECTION=rerank                   # rerank | clustering | random
ALTERNATIVE_QUERIES=broader        # broader | blank = off
EMBEDDING=                         # metadata_text | multimodal | blank = off
EXPORTER=json
EXHIBITION_BUILDER=digital_wall
EMBEDDING_TEXT_FIELDS=title,type,material,place,intended_use,description   # used by EMBEDDING=metadata_text
CLUSTERING_STEERING_WEIGHT=0.6     # used by SELECTION=clustering
CLUSTERING_SHUFFLE_STEP=0.25
ARTIFACT_FIELDS_FILE=collections/wereld_museum/artifact_fields.json

# Module settings (only the relevant ones are used)
SPARQL_ENDPOINT_URL=https://api.colonialcollections.nl/datasets/nmvw/collection-archives/sparql
RDF_FILE_PATH=
KEYWORD_MATCHING_THESAURUS_FILES=collections/wereld_museum/thesaurus1.csv,...
```

**`config.py`** reads `.env` and resolves each key to a concrete class:

```python
REGISTRY = {
    "query_generation": {
        "concept_query":    "modules.query_generation.concept_query.ConceptQuery",
        "keyword_matching": "modules.query_generation.concept_query.ConceptQuery",  # legacy alias
    },
    "concept_matcher": {
        "thesaurus": "modules.concept_matching.thesaurus_matcher.ThesaurusMatcher",
    },
    "knowledge_base": {
        "sparql_endpoint": "modules.knowledge_base.sparql_endpoint.SPARQLEndpoint",
        "rdf_file":        "modules.knowledge_base.rdf_file.RDFFile",
    },
    "selection": {
        "random":                      "modules.selection.random_strategy.RandomStrategy",
        "clustering":                  "modules.selection.clustering_strategy.ClusteringStrategy",
        "rerank":                      "modules.selection.rerank_strategy.RerankStrategy",
    },
    "alternative_queries": {
        "broader": "modules.alternative_queries.broader.BroaderAlternatives",
    },
    "text_query": {
        "words": "modules.text_query.words_in_records.WordsInRecords",
    },
    "exporter": {
        "json": "modules.exporter.json_exporter.JSONExporter",
    },
    "exhibition_builder": {
        "digital_wall": "modules.exhibition_builder.digital_wall.DigitalWall",
    },
    "embedding": {
        "metadata_text": "modules.embedding.metadata_text.MetadataTextEncoder",
        "multimodal":    "modules.embedding.multimodal.MultimodalEncoder",
    },
}
```

Each module type has a `_build_<type>()` function in `config.py` that passes constructor arguments from `.env`. `build_modules()` also builds the `ArtifactFetcher` around the chosen KnowledgeBase. Composition happens there too: `_build_query_generation("concept_query")` calls `_build_concept_matcher(CONCEPT_MATCHER)` and injects the result; `build_embedding` wraps the encoder (`_build_encoder`) in an `EmbeddingService` with the shared ImageCache, and `_build_selection` injects that service and `EMBEDDING_VIEW` into `clustering` and `rerank`.

Adding a new implementation = add one registry entry + set the env var (plus a `_build_*` branch if it needs constructor args). No other files change.

---

## Artifact Schema (internal)

`modules/artifact.py` defines one dataclass that every search result is turned into, whatever the graph. Each field's type decides whether it is single- or multi-valued; missing data is `None` or `[]`, so **every artifact always has every key**.

| Field | Type | Wereld Museum source (`artifact_fields.json`) |
|-------|------|-----------------------------------------------|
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
| `type_uris` | `list[str]` | `P2_has_type` concept URIs |
| `material_uris` | `list[str]` | `P45_consists_of` concept URIs |
| `place_uris` | `list[str]` | production `P7_took_place_at` concept URIs |

Pool items wrap an artifact for the UI and the selection loop:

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
    "place_uris": ["…/termmaster10054917"]
  }
}
```

`properties` is `Artifact.to_dict()`. `title` is repeated at the top level (`"Untitled"` when missing) for display. Images already known to be placeholders are removed; artifacts left without images are dropped. `score` is internal and stripped on export.

---

## Export JSON

```json
{
  "meta": {
    "query": "funerary objects from West Africa",
    "sparql": "SELECT ...",
    "exhibition_theme": "masks and their role in funerary rites",
    "timestamp": "2026-07-02T12:00:00Z"
  },
  "items": [
    {
      "id": "...",
      "title": "...",
      "properties": { "id": "...", "title": "...", "type": ["..."], "material": ["..."], "images": ["..."], ... }
    }
  ]
}
```

---

## Curation UI (`templates/index.html`)

A single page. The pool lives in the server's search session; the curator's state (cards shown, history, selection, negatives, chat messages, inputs) lives in the browser. On leaving the page (`pagehide`: going to the exhibition page, reloading) it is saved to `sessionStorage` under `curation-state-v2` and restored on the next load in the same tab, without asking the server. Closing the tab clears it.

```
┌ Keywords ─ text box · Description ─ free text · Surprise ─ slider · Search ┐
├ Concepts: chips for each matched concept (link to its URI)                 ┤
├ Pool section ──────────────────────────────────────────────────────────────┤
│  EXPLORING  40 shown · 300 in the pool, sampled from 1,414 candidates      │
│  QUERIES  your search · 218   broader type: kleding naar functie · 82      │
│ ┌ In this pool ┐ ┌ FEED | MAP ───────────────────────────────────────────┐ │
│ │              │ │ Feed: cards in their own scroll area                  │ │
│ │ TYPE         │ │ thumbnail · query tag · title · Keep / ×              │ │
│ │  [searched]  │ │ …                                                     │ │
│ │ MATERIAL  ▾  │ │ ── Re-ranked from your 3 kept ──                      │ │
│ │ PLACE     ▾  │ │ … the next chunk loads as the end comes into view     │ │
│ └──────────────┘ └───────────────────────────────────────────────────────┘ │
├ Selection | Negatives: kept items → Export / Build Exhibition · Chat       ┤
└────────────────────────────────────────────────────────────────────────────┘
```

The RetrievalEvaluator's diversity and surprise are not shown on the page and not computed by the app any more (switched off after phase 1); run it offline on an export (§5).

**Feature sidebar ("In this pool").** One block per main feature — `type`, `material`, `place` (the shared feature schema; `MAIN_FEATURES` in the page script):

- A feature the query **searched on** (some concept in `/search`'s `concepts` has that `feature`) shows the searched labels as fixed chips marked *searched*.
- Every **other** feature is a collapsible list: the summary shows the most common value and the number of distinct values; expanded, it lists every value with its count and a bar, most common first, plus *not recorded* for objects without that field.
- Counts are computed by the server (`/search`, and `/feed/next` when the pool grows) over the working pool's Artifact dicts: each object counts **once per distinct value**, so an object with two materials counts for both and totals can exceed the pool size. Counts cover the **whole working pool**, not the cards shown. A searched feature shows its distribution too, since alternative queries may have broadened it.

**Feed** (since phase 1; replaces the batches with Previous / Next). The query bar has Keywords, Description (formerly "Theme") and a Surprise slider. `/search` returns the first `N` cards (`N_PER_BATCH`, default 9); the feed asks `/feed/next` for `N` more whenever its end comes within 400 px of view, in its own scroll area, so the selection and chat below stay within reach. Cards are only appended. Feedback changes the cards that come next, and a divider marks where re-ranking started. Cards from alternative queries carry the query's label, and the queries are listed above the feed. Details: documentation/README.md §7.1 and §9.

**Map** (the *Map* tab; documentation/README.md §7.2). The same working pool as 128 px thumbnails at 2D positions of their `EMBEDDING` vectors, from `GET /map/<search_id>` (`modules/map_layout.py`: t-SNE, positions fixed per pool and saved in the session). The page polls every 3 s until every object is placed. Wheel or pinch zooms, dragging pans. Hovering a thumbnail shows its detail card, `cardHTML(item, true)` (a bigger picture and every metadata field), with the same ✓ and ×; an object kept or rejected there is added to `seen`, so the feed won't show it later. The same detail card floats beside a feed card on hover. Behind the map: a repeating depot-shelving background (an SVG in the CSS).

**Card grid.** CSS `auto-fill` columns of at least 140 px.

**Images: thumbnails, placeholders, prefetch.** The museum's image proxy only serves full-size originals (often 0.5–3 MB, no resize parameters). Cards therefore load `/thumb?url=<original>` instead (see *ImageCache* below), ~20–40 KB each, lazily. After a search, the server prefetches the first real thumbnail of every working-pool object in feed order, 4 at a time (a newer search supersedes the queue), so `/thumb` answers from disk. Without that, the browser would queue `/feed/next` behind slow image requests. If an image is the collection's "image not available" placeholder, `/thumb` answers 404 and the card falls through to the object's next image; only when every image is a placeholder does it show a neutral *no image* box.

---

### ImageCache (`modules/image_cache.py`)

Infrastructure behind `/thumb`. On the first request for an image URL it downloads the original once, shrinks it to a JPEG thumbnail (`THUMBNAIL_SIZE`, default 480 px longest side) and stores it under `THUMBNAIL_CACHE_DIR` (default `.cache/thumbnails/`, gitignored) as `<sha1(url)>.jpg`; later requests are served from disk in ~2 ms, across server restarts. `/thumb?size=128` serves a smaller copy for the map, made once from that thumbnail (`<sha1(url)>-128.jpg`, ~2 KB). The same download is compared (perceptual average hash, Hamming distance ≤ 5) with `PLACEHOLDER_IMAGE_FILE`; a match is recorded as `<sha1(url)>.placeholder` and the image is never shown. `_build_pool` drops images already known to be placeholders, and artifacts left with no image at all. A per-URL lock makes concurrent requests download an image only once. Only `http(s)` URLs on `IMAGE_HOSTS` (default `collectie.wereldculturen.nl`) are fetched, so `/thumb` is not an open proxy.

---

## Flask API

**The curator's state lives in the browser; each search's pool lives on the server** (since phase 1). The browser keeps the cards it has shown, the history (seen, kept, not relevant) and the selection, and sends them with every request. The server keeps each search's candidates and working pool in a search session (`modules/search_session.py`: in memory and on disk, see documentation/README.md §9). Besides that, it only has caches that are the same for every user: thumbnails, text relevance vectors and the Embedding module's vectors (§4). Several tabs or curators can work side by side.

| Method | Path | Request body | Response |
|--------|------|-------------|----------|
| `GET` | `/` | — | Serves `index.html` |
| `POST` | `/search` | `{ keywords: str, description?: str, surprise?: float, n?: int, seed?: int }` | `{ search_id, seed, sparql, concepts: [{label, uri, feature}], sources: [{id, label, found, candidates, in_pool, …}], displayed: [...], pool_size, candidates, stats, timings }` |
| `POST` | `/feed/next` | `{ search_id, n?: int, history: {seen, accepted, rejected}, feedback_items: [...] }` (`feedback_items` are the full kept and negative items) | `{ displayed: [...], pool_size, remaining, stats \| null, debug }`; `410 {expired: true}` when the session is gone (the page reruns the search with the same seed) |
| `POST` | `/export` | `{ items: [...], meta: {...} }` | JSON file download |
| `POST` | `/exhibition` | form field `export` = JSON `{ items, meta }` | HTML page from the ExhibitionBuilder |
| `POST` | `/exhibition/render` | multipart: `scene` (PNG), `description`, `variation` | Rendered PNG; `501` if the builder doesn't render, `500` with `{error}` on failure |
| `POST` | `/api/chat` | `{ message: str, items: [...], exhibition_theme: str, keywords: str, concepts: [...], negatives: [...], history: [{role, text}] }` | `{ reply: str }`; `503` with `{ error }` when no model is configured or it cannot answer |
| `GET` | `/embedding/status` | — | `{enabled, views, cached, queued}` (+ `preload` with `PRELOAD_QUERIES`), or `{enabled: false}` |
| `GET` | `/map/<search_id>?from=k` | — | `{ points: [{x, y, item}], placed, ready, total }`: the map's positions after the first `k`; `410` without the session, `503` without `EMBEDDING` |
| `GET` | `/thumb?url=…[&size=128]` | — | Cached JPEG thumbnail (480 px, or the map's 128 px); `404` if the image is a placeholder, `403` if the host is not allowed, `502` if it can't be fetched |

---

## File Structure

```
museum_curation/
├── modules/
│   ├── base.py                          # ABCs + SelectionHistory dataclass
│   ├── artifact.py                      # Artifact dataclass — the fixed object schema
│   ├── artifact_fetcher.py              # artifact URIs → Artifact objects (fetch query)
│   ├── image_cache.py                   # /thumb: cached thumbnails + placeholder detection
│   ├── run_logger.py                    # RunLogger — append-only JSON Lines event log
│   ├── curation_assistant.py            # CurationAssistant — system prompt + context (selection, search, thesaurus) for a ChatModel
│   ├── concept_hierarchy.py             # concept → itself + everything below it; parents (cached)
│   ├── words.py                         # keyword words, plural stems, the word-matching rule
│   ├── relevance.py                     # text score: description vs. each candidate's metadata
│   ├── sampling.py                      # sampled order: by_query (sides, shares) | pooled
│   ├── search_session.py                # a search's candidates, order and working pool (memory + disk)
│   ├── map_layout.py                    # the map: t-SNE positions, late arrivals placed near similar ones
│   ├── preload.py                       # demo queries warmed at startup (PRELOAD_QUERIES)
│   ├── alternative_queries/             # surprise side (README.md)
│   │   ├── base.py                      # Source (id, label, side, ids), AlternativeQueries ABC
│   │   ├── _stub.py
│   │   └── broader.py                   # one concept broader per searched feature, climbing
│   ├── text_query/                      # main side, next to q0 (README.md)
│   │   ├── base.py                      # TextQuery ABC, TEXT source id
│   │   ├── _stub.py
│   │   └── words_in_records.py          # keywords as words in titles and descriptions
│   ├── query_generation/
│   │   ├── _stub.py                     # copy-paste template for new impls
│   │   └── concept_query.py             # matched concepts → SPARQL (VALUES + narrower*)
│   ├── concept_matching/                # README.md: steps, features, surprises
│   │   ├── _stub.py
│   │   ├── thesaurus_matcher.py         # text → concept URIs via thesaurus CSVs
│   │   └── neighbourhood.py             # thesaurus terms near a search and selection, for the chat
│   ├── knowledge_base/
│   │   ├── _stub.py
│   │   ├── sparql_endpoint.py           # remote HTTP endpoint via SPARQLWrapper
│   │   └── rdf_file.py                  # local TTL/RDF file via rdflib
│   ├── selection/
│   │   ├── _stub.py
│   │   ├── utils.py                     # unseen(), largest_remainder(), metadata_linearization()
│   │   ├── clustering.py                # Clusterer ABC + KMeansClusterer
│   │   ├── rerank_strategy.py           # sampled order, then feedback on the vectors (+ simulation CLI)
│   │   ├── clustering_strategy.py       # cluster → one per cluster → steer to kept clusters
│   │   ├── random_strategy.py           # random.sample(unseen, n)
│   │   └── reranking_plan.md            # design notes behind rerank_strategy.py
│   ├── retrieval_evaluator/             # offline only: not called by the app
│   │   ├── _stub.py
│   │   ├── base.py                      # FeatureEncoder, MetricsCalculator, SurpriseCalculator ABCs
│   │   ├── diversity_evaluator.py       # DiversityEvaluator (+ CLI)
│   │   ├── feature_encoder.py           # multilingual sentence-transformer encoder
│   │   ├── metrics_calculator.py        # diversity (pairwise embedding distance)
│   │   ├── surprise_calculator.py       # surprise (items outside the searched concepts)
│   │   └── diversity_recommender_design.md
│   ├── embedding/                       # optional: object vectors for selection
│   │   ├── base.py                      # ObjectEncoder ABC
│   │   ├── _stub.py
│   │   ├── sentence_model.py            # shared sentence-transformer (also the evaluator's)
│   │   ├── metadata_text.py             # MetadataTextEncoder (EMBEDDING=metadata_text)
│   │   ├── multimodal.py                # MultimodalEncoder, EmbeddingGemma 2 (EMBEDDING=multimodal)
│   │   └── service.py                   # EmbeddingService: background encoding + cache (+ CLI)
│   ├── exporter/
│   │   ├── _stub.py
│   │   └── json_exporter.py
│   ├── chat_model/                      # README.md: plugging in a language model
│   │   ├── _stub.py
│   │   ├── openai_compatible.py         # any OpenAI-style API (OpenAI, Ollama, LM Studio, …)
│   │   ├── local_hf.py                  # local transformers pipeline + HF login
│   │   └── nebula.py                    # VU Nebula: an openai_compatible preset
│   └── exhibition_builder/              # exhibition page built from the selection
│       ├── _stub.py
│       └── digital_wall.py              # wall editor + OpenAI photorealistic render
├── collections/
│   └── wereld_museum/                   # graph-specific utility space
│       ├── thesaurus1-3.csv             # vocabulary for the thesaurus ConceptMatcher
│       ├── artifact_fields.json         # Artifact field → SPARQL pattern for this graph
│       └── notavailable.jpg             # reference placeholder image for perceptual hash filter
├── config.py                            # module registry, reads from .env
├── .env                                 # not committed
├── .env.example                         # committed, documents all options
├── app.py                               # Flask: thin orchestration only
├── templates/
│   ├── index.html
│   └── digital_wall.html                # DigitalWall editor page
├── static/digital_wall/                 # editor script, styles, prop images
├── tests/                               # unit tests, no model needed: python -m pytest tests/
│   ├── test_embedding_service.py        # queueing, priorities, two tabs, retries (fake encoder)
│   ├── test_clustering_strategy.py      # clustered vs random first batch, steering
│   ├── test_rerank_strategy.py          # sampled order, feedback blend, surprise share, duplicates
│   ├── test_sampling.py                 # pooled and by-query sampling
│   ├── test_alternative_queries.py      # broader alternatives on a fake thesaurus
│   ├── test_text_query.py               # constraints vs. words, the query, skipping
│   ├── test_words.py                    # splitting, stems, the matching rule (also in the matcher)
│   └── test_search_session.py           # session store: memory, disk, expiry
├── requirements.txt
├── .cache/thumbnails/                 # gitignored; written by ImageCache
└── runs.log                             # gitignored; written by RunLogger
```

---

## How to Implement a New Module

1. Copy `modules/<module>/_stub.py` to a new file in the same folder.
2. Implement the single abstract method.
3. Add an entry to the `REGISTRY` in `config.py`.
4. Set the env var in `.env`.

### Example stub (SelectionStrategy)

```python
# modules/selection/_stub.py
from modules.base import SelectionStrategy, SelectionHistory

class MySelectionStrategy(SelectionStrategy):
    def select(self, pool: list[dict], n: int, history: SelectionHistory) -> list[dict]:
        unseen = [item for item in pool if item["id"] not in history.seen]
        # your logic here — may mutate item["score"]
        return unseen[:n]
```

---

## Graph-Specific Utility Space (`collections/`)

Each graph (knowledge base) that the tool connects to gets its own subfolder under `collections/`. These folders are the only place where graph-specific, non-code assets live. The rest of the codebase stays graph-agnostic.

```
collections/
└── wereld_museum/
    ├── thesaurus1-3.csv               # concept vocabulary (concept, prefLabel, broad, altLabels)
    ├── artifact_fields.json           # how each Artifact field is read from this graph
    └── notavailable.jpg               # reference "image not available" placeholder
```

**What belongs here:**
- Thesaurus vocabularies for concept matching (`KEYWORD_MATCHING_THESAURUS_FILES`)
- The Artifact field mapping (`ARTIFACT_FIELDS_FILE`)
- Placeholder / dummy images (`PLACEHOLDER_IMAGE_FILE` — perceptual hash comparison via imagehash + Pillow, done by ImageCache when a thumbnail is first made; results persist in `THUMBNAIL_CACHE_DIR`)
- Future: schema snippets for LLM prompts, local RDF dumps, domain vocabulary files

**How it's used:**
- Env vars in `.env` point to these files
- `config.py` reads the env vars and passes file paths as constructor args to the relevant modules
- The modules themselves load and use the files — `config.py` never inspects their content

Switching to a different graph = create a new `collections/<graph>/` folder, point the env vars there, done.

---

## Out of Scope (for now)

- LLM- or embedding-based ConceptMatcher (interface ready, impl deferred)
- Relaxed retrieval and MMR-style diversity-aware selection (see the diversity design doc)
- Further feedback-driven SelectionStrategies (e.g. nearest neighbours of kept items, rejected-cluster down-weighting)
- Using the query text as a ranking anchor, so the first batch of a query is ranked rather than random
- Object validation
- User accounts or persistent sessions
- Docker / container deployment
