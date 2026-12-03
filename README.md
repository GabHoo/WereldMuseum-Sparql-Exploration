# Exhibition Curation Tool — Wereld Museum

A tool for curators to explore the Wereld Museum collection, a linked-data graph of about 430,000 objects, and build an exhibition from it. You describe what you are looking for; the tool searches the museum's own categories and the objects' own records, mixes in objects you did not ask for (as much as you choose), and learns from what you keep.

It works as a funnel. Your keywords retrieve candidates from the collection; your description decides which come first; your keeps and rejections steer what the feed and the map show next. A surprise slider lets objects in from beside the funnel at every step, and a chat assistant suggests where to look next.

**Where to read more**

| Document | What it covers |
|---|---|
| [DESIGN.md](DESIGN.md) | How the tool works and why (start with §2, the funnel), the dataset, and the modules, data formats and API |
| [modules/concept_matching/README.md](modules/concept_matching/README.md) | How keywords become thesaurus concepts, and what happens to abstract themes |
| [modules/text_query/README.md](modules/text_query/README.md) | The text query: your keywords as words in the records |
| [modules/alternative_queries/README.md](modules/alternative_queries/README.md) | The alternative queries (surprise side), and how to read the query chips above the feed |
| [modules/chat_model/README.md](modules/chat_model/README.md) | Plugging a language model into the chat assistant |

---

## Run locally

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # configure modules (defaults work out of the box)
python app.py
```

Open `http://127.0.0.1:5000`. If port 5000 is taken (another checkout of the app, or macOS AirPlay Receiver), `app.py` uses the next free port — 5001, 5002, … — and prints the address it runs on.

Tests (no model or endpoint needed): `pip install pytest`, then `python -m pytest tests/`.

---

## Using it

1. **Keywords**, e.g. `masker, Ivoorkust` or `Ghana, begrafenis, rouw`.
   - They are matched to the museum's thesaurus: **your search** finds the objects catalogued under them.
   - Keywords that are not a place or material are also looked up as words in the objects' titles and descriptions, within your places: **the text query**. Dutch words find most; the records are Dutch.
   - When a query fails, finds nothing or does not run (e.g. theme words without a place), a line under the query chips says so.
2. **Description:** what the exhibition is about, in your own words. It decides which objects of each query come first.
3. **Surprise** (0–1): how far to stray.
   - Above 0, alternative queries also look one concept broader (a neighbouring place or type), and get a share *s* of the feed.
   - The same share of every feed chunk ignores your keeps.
4. **The feed** loads in chunks as you scroll. Keep (✓) what fits and mark what doesn't (×); the next chunks follow your choices. Each card names the query that found it in one word: *main*, *words* (the text query, green) or *broader* (an alternative query, purple). Hover a card for a moment to see it bigger, with all its metadata.
5. **The map** (the tab next to *Feed*): the same objects as thumbnails, placed by similarity. Scroll or pinch to zoom, drag to move, hover a thumbnail for the bigger picture, all its metadata and ✓ / ×. With `EMBEDDING=multimodal` it appears about a minute after a new search.
6. **With the selection:** export it as JSON, ask the chat assistant what to search next (it suggests searches, thesaurus terms and perspectives; you decide what to type), or build an exhibition wall.

---

## Configure

All modules are chosen in `.env` (`.env.example` documents every option):

```ini
QUERY_GENERATION=concept_query    # keywords → thesaurus concepts → SPARQL
CONCEPT_MATCHER=thesaurus
KNOWLEDGE_BASE=sparql_endpoint    # sparql_endpoint (SPARQL_ENDPOINT_URL) | rdf_file (RDF_FILE_PATH)
TEXT_QUERY=words                  # keywords as words in the records | blank = off
ALTERNATIVE_QUERIES=broader       # alternative queries when surprise > 0 | blank = off
SAMPLING=by_query                 # by_query | pooled
SELECTION=rerank                  # rerank | clustering | random
EMBEDDING=multimodal              # multimodal | metadata_text | blank = off (vectors for feedback)
CHAT_MODEL=nebula                 # openai_compatible | nebula | local_hf | blank = off (curation assistant)
EXPORTER=json
EXHIBITION_BUILDER=digital_wall
```

Search settings: `POOL_LIMIT` (objects per main query, 1,000), `WORKING_POOL_SIZE` (objects sampled for the feed, 300), `N_PER_BATCH` (cards per chunk), `DEFAULT_SURPRISE` (the slider's start).

**Artifact fields.** How each field of an object (title, type, material, place, description, images, …) is read from the graph is set in a JSON file, so the tool works on other graphs too: `ARTIFACT_FIELDS_FILE=collections/wereld_museum/artifact_fields.json`.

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
  alternative_queries/ Broader queries when surprise > 0 (README.md)
  knowledge_base/   SPARQL execution backends
  selection/        The feed: rerank, clustering, random
  embedding/        Object vectors (multimodal, metadata_text) + EmbeddingService
  retrieval_evaluator/ Diversity and surprise metrics (offline; not called by the app)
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
