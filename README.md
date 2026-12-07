# Exhibition Curation Tool — Wereld Museum

A tool for curators to explore the Wereld Museum collection, a linked-data graph of about 430,000 objects, and build an exhibition from it. You describe what you are looking for; the tool searches the museum's own categories and the objects' own records, mixes in objects you did not ask for (as much as you choose), and learns from what you keep.

It works as a funnel. Your keywords retrieve candidates from the collection; your description decides which come first; your keeps and rejections steer what the feed and the map show next. A surprise slider lets objects in from beside the funnel at every step, and a chat assistant suggests where to look next.

**Where to read more**

| Document | What it covers |
|---|---|
| [DESIGN.md](DESIGN.md) | How the tool works and why (start with §2, the funnel), the dataset, and the modules, data formats and API |
| [modules/concept_matching/README.md](modules/concept_matching/README.md) | How keywords become thesaurus concepts, and what happens to abstract themes |
| [modules/theme_query/README.md](modules/theme_query/README.md) | The theme query: objects that depict your themes |
| [modules/text_query/README.md](modules/text_query/README.md) | The text query: your keywords as words in the records |
| [modules/alternative_queries/README.md](modules/alternative_queries/README.md) | The alternative queries (surprise side), and how to read the query chips above the feed |
| [modules/chat_model/README.md](modules/chat_model/README.md) | Plugging a language model into the chat assistant |

---

## Run locally

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # the settings; the defaults work as they are
python app.py
```

Open `http://127.0.0.1:5000`. The first search downloads the text and image models (about 2 GB, once). The chat assistant needs a language model: see *Configure* below. If port 5000 is taken (another checkout of the app, or macOS AirPlay Receiver), `app.py` uses the next free port — 5001, 5002, … — and prints the address it runs on.

Tests (no model or endpoint needed): `pip install pytest`, then `python -m pytest tests/`.

---

## Using it

1. **Keywords**, e.g. `masker, Ivoorkust` or `Ghana, begrafenis, rouw`.
   - They are matched to the museum's thesaurus: **your search** finds the objects catalogued under them.
   - Keywords that are not a place or material are also looked up as words in the objects' titles and descriptions, within your places: **the text query**. Dutch words find most; the records are Dutch.
   - Keywords that are themes (*slavernij*, *begrafenis*, *ongelijkheid*) also find the objects that depict them, mostly pictures, wherever they were made: **the theme query**. A theme alone is enough.
   - When a query fails, finds nothing or does not run (e.g. theme words without a place), a line under the query chips says so.
2. **Description:** what the exhibition is about, in your own words. It decides which objects of each query come first.
3. **Surprise** (0–1): how far to stray.
   - Above 0, alternative queries also look one concept broader (a neighbouring place or type), and get a share *s* of the feed.
   - The same share of every feed chunk ignores your keeps.
4. **The feed** loads in chunks as you scroll. Keep (✓) what fits and mark what doesn't (×); the next chunks follow your choices. Each card names the query that found it in one word: *main*, *words* (the text query, green) or *broader* (an alternative query, purple). Hover a card for a moment to see it bigger, with all its metadata; move onto that view to scroll a long description or copy text.
5. **The map** (the tab next to *Feed*): the same objects as thumbnails, placed by similarity. Scroll or pinch to zoom, drag to move, hover a thumbnail for the bigger picture, all its metadata and ✓ / ×. With `EMBEDDING=multimodal` it appears about a minute after a new search.
6. **With the selection:** export it as JSON, ask the chat assistant what to search next (it suggests searches, thesaurus terms and perspectives; you decide what to type), or build an exhibition wall.
7. **New session** (top right) starts over with an empty feed, selection and chat. A reload keeps everything; this clears it.

---

## Configure

Everything is set in `.env`. `.env.example` documents every setting in eight sections: the modules, the collection, the search funnel, the feed, object vectors, the chat assistant, the exhibition wall, and storage. The modules:

```ini
QUERY_GENERATION=concept_query    # keywords → thesaurus concepts → the main query
CONCEPT_MATCHER=thesaurus
KNOWLEDGE_BASE=sparql_endpoint    # sparql_endpoint | rdf_file (a local file)
TEXT_QUERY=words                  # keywords as words in the records | blank = off
THEME_QUERY=depicts               # objects that depict the matched themes | blank = off
ALTERNATIVE_QUERIES=broader       # alternative queries when surprise > 0 | blank = off
SELECTION=rerank                  # rerank | clustering, random (baselines)
EMBEDDING=multimodal              # multimodal | metadata_text | blank = off (no map, no feedback ranking)
CHAT_MODEL=local_hf               # openai_compatible | nebula | local_hf | blank = no chat
EXPORTER=json
EXHIBITION_BUILDER=digital_wall
```

Search settings: `POOL_LIMIT` (objects per main query, 1,000), `WORKING_POOL_SIZE` (objects sampled for the feed, 300), `N_PER_BATCH` (cards per chunk, 9), `DEFAULT_SURPRISE` (the slider's start, 0.25), `SAMPLING` (`by_query` or `pooled`).

**Another collection.** The collection is set in section 2 of `.env`, not in the code. To use another linked-data collection, put its files in `collections/<name>/` and point the settings at them:
- `SPARQL_ENDPOINT_URL`: its SPARQL endpoint (or `KNOWLEDGE_BASE=rdf_file` with `RDF_FILE_PATH` for a local `.ttl` / `.rdf` file);
- `KEYWORD_MATCHING_THESAURUS_FILES`: its vocabulary as CSV files with the columns `concept, prefLabel, broad, altLabels`;
- `ARTIFACT_FIELDS_FILE`: how each object field (title, type, material, place, description, images, …) is read from the graph, one SPARQL pattern per field, like [`collections/wereld_museum/artifact_fields.json`](collections/wereld_museum/artifact_fields.json);
- `PLACEHOLDER_IMAGE_FILE` and `IMAGE_HOSTS`: its "image not available" picture and the hosts its images come from.

A graph with another data model needs small changes in code as well: which top categories of the thesaurus mean type, place, material or theme (`_CATEGORY_FEATURE_MAP` in `modules/concept_matching/thesaurus_matcher.py`), how an object links to its type, material and place in the main query (CIDOC-CRM / Linked Art, `_EXPANDED_PATTERNS` in `modules/query_generation/concept_query.py`), and how it links to what it depicts (`_QUERY` in `modules/theme_query/depicted.py`). DESIGN.md §19.3.

**Feedback and vectors.**
- `SELECTION=rerank` follows the sampled order until you keep or reject something.
- After that, it ranks the next cards by similarity to your keeps (and away from your rejections), using the `EMBEDDING` vectors: `multimodal` uses image + text with EmbeddingGemma 2, `metadata_text` uses text only. A share *s* of every chunk keeps following the sampled order.
- Vectors are computed in the background for the working pool and cached per object.
- Compare strategies offline: `python -m modules.selection.rerank_strategy <pool or runs.log> --target <concept URI>`.

**State.**
- The server keeps each search's candidates and order in a search session (memory and `.cache/sessions/`).
- The browser keeps your cards, keeps, rejections and selection, and sends them with each request, so several tabs work side by side.

**Curation assistant.** The chat box under the selection suggests new searches, thesaurus terms and perspectives, from your description, your search, the objects you kept and the thesaurus terms around them. It runs nothing itself.
- Any language model with an OpenAI-style API works through `.env` alone (`openai_compatible`: Ollama, LM Studio, OpenAI, …).
- `nebula` uses the VU Nebula service (`NEBULA_API_KEY`); `local_hf` uses a Hugging Face model on this machine.
- `CHAT_CONTEXT_FIELDS` sets which fields of the kept objects the model sees.
- Errors appear in the chat with *Try again*.
- How to plug in a model: [modules/chat_model/README.md](modules/chat_model/README.md).

**Exhibition builder.** *Build Exhibition* opens the selection in a wall editor (`digital_wall`): arrange the objects, draw, add text and props. *Generate* renders the wall photorealistically with the OpenAI image API (`OPENAI_API_KEY`). *← Back to selection* returns to the curation page as you left it.

---

## Add a module implementation

1. Copy `modules/<type>/_stub.py` to a new file in the same folder.
2. Implement the abstract method (instructions are in the stub; some folders have a README.md explaining the module).
3. Add an entry to `REGISTRY[<type>]` in `config.py` (and a branch in its `_build_<type>()` if it needs settings).
4. Set the env var in `.env`.

Interfaces and wiring: [DESIGN.md](DESIGN.md) §19–20.

---

## Files

```
app.py              Flask app — thin orchestration layer
config.py           Module registry and wiring; reads .env
modules/
  base.py           ABCs and SelectionHistory
  artifact.py       Artifact — the fixed fields of every object
  artifact_fetcher.py  Fetches the fields of found objects
  words.py          Keyword words, plural stems, the word-matching rule
  relevance.py      Text score: description vs. each object's metadata
  sampling.py       The sampled order (by_query | pooled)
  search_session.py A search's candidates, order and working pool
  map_layout.py     The map: 2D positions of the object vectors
  concept_hierarchy.py  Concepts expanded with everything below them
  image_cache.py    Cached card thumbnails (/thumb) + placeholder detection
  query_generation/ Your search: concepts → SPARQL
  concept_matching/ Keywords → thesaurus concepts (README.md)
  text_query/       Your keywords as words in the records (README.md)
  theme_query/      Objects that depict your themes (README.md)
  alternative_queries/ Broader queries when surprise > 0 (README.md)
  knowledge_base/   SPARQL execution backends
  selection/        The feed: rerank, clustering, random
  embedding/        Object vectors (multimodal, metadata_text) + EmbeddingService
  retrieval_evaluator/ Offline diversity and surprise metrics: outdated, not used by the app, kept for reference
  exporter/         Export formats
  chat_model/       Chat models for the curation assistant (README.md: plugging in a model)
  curation_assistant.py  System prompt + context (selection, search, thesaurus terms)
  exhibition_builder/ Exhibition pages built from the selection (digital_wall)
templates/          index.html (curation page), digital_wall.html (wall editor)
static/             Wall editor script, styles and props
collections/        Graph-specific files: thesaurus, field mapping, placeholder image
tests/              Unit tests, no model or endpoint needed
.env.example        Every environment variable, documented
DESIGN.md           How it works, the dataset, modules and API
documentation/      figures/funnel.drawio.png (used in DESIGN.md); other figures and the evaluations stay local
```
