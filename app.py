import json
import logging
import os
import random
import socket
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import numpy as np
from flask import Flask, Response, abort, jsonify, render_template, request, send_file

import config
from modules import map_layout
from modules.alternative_queries.base import MAIN, MAIN_SIDE, SURPRISE_SIDE, THEME, THEME_ANYWHERE, Source
from modules.artifact import Artifact
from modules.base import ChatModelError, SelectionHistory
from modules.concept_removal import concept_states, hidden_ids, removable, without
from modules.embedding.service import DISPLAYED, FEEDBACK, POOL
from modules.found_by import found_by
from modules.sampling import sample_order
from modules.search_session import SearchSession
from modules.text_query.base import TEXT

app = Flask(__name__)
log = logging.getLogger(__name__)
MODULES  = config.build_modules()
IMAGES   = MODULES["image_cache"]   # thumbnails + placeholder detection
SESSIONS = MODULES["sessions"]      # the server's memory of each search (modules/search_session.py)


# ── Pool normalisation ────────────────────────────────────────────────────────

def _build_pool(artifacts: list[Artifact]) -> list:
    """
    Convert Artifact objects into the internal pool item schema:
        { id, title, score, properties }   — properties is Artifact.to_dict()

    Images already known to be placeholders (from earlier thumbnail requests)
    are removed from each artifact; artifacts left without any image are
    dropped. Unknown images are kept: /thumb detects placeholders when the
    browser requests them, and the card falls through to the next image.
    """
    pool = []
    for a in artifacts:
        a.images = [url for url in a.images if not IMAGES.is_placeholder(url)]
        if not a.images:
            continue
        pool.append({
            "id":         a.id,
            "title":      a.title or "Untitled",
            "score":      1.0,
            "properties": a.to_dict(),
        })
    return pool


# ── Routes ────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    """The curation page (templates/index.html). The browser keeps the cards, the
    history and the selection; the server keeps each search's pool (/search)."""
    return render_template(
        "index.html",
        n_per_batch=config.N_PER_BATCH,
        default_surprise=config.DEFAULT_SURPRISE,
        chat_model_key=MODULES.get("chat_model_key"),
        chat_model_name=MODULES["curation_assistant"].model_name if "curation_assistant" in MODULES else "",
    )


MAP_THUMB_SIZE = 128   # px, the map's points (/thumb?size=128)


@app.route("/thumb")
def thumb():
    """
    Small cached thumbnail of a collection image: ?url=<original image URL>,
    optionally &size=128 for the map's smaller copy.
    404 when the image is the collection's "not available" placeholder (the
    card then tries the artifact's next image), 502 when it can't be fetched.
    """
    url = request.args.get("url", "")
    if not IMAGES.is_allowed(url):
        abort(403)
    size = request.args.get("size", type=int)
    if size is not None and size != MAP_THUMB_SIZE:
        abort(400)
    path, is_placeholder = IMAGES.small(url, size) if size else IMAGES.thumbnail(url)
    if path is None:
        abort(404 if is_placeholder else 502)
    return send_file(path, mimetype="image/jpeg", max_age=7 * 24 * 3600)


@app.route("/search", methods=["POST"])
def search():
    """
    A new search (DESIGN.md §4–5, the funnel in Figure 1).
    Body: {keywords, description?, surprise?, n?, seed?}

      1. _retrieve: the main query, the text query (the keywords as words in
         the records) and, if surprise > 0, the alternative queries; the
         candidates' metadata
      2. _score_and_sample: the text score of every candidate, then all
         candidates in sampled order (SAMPLING: pooled | by_query); the first
         WORKING_POOL_SIZE form the working pool
      3. the session is stored; the strategy picks the first chunk; the
         working pool's thumbnails and vectors are prepared in the background

    Returns {search_id, seed, sparql, concepts, sources, notes, displayed,
    pool_size, candidates, stats, timings}; notes (_search_notes) say which
    queries failed, found nothing or did not run. The browser keeps
    search_id and the cards; /feed/next serves the following chunks.

    removed (optional): concept URIs the curator removed, left out of every
    query (excluded, modules/concept_removal.py): the ones taken out when
    checking the concepts before the search, and, when the page searches
    again, the last concept of a keyword removed or a concept left out put
    back (and after a session expired). A keyword word left without
    concepts is looked up in the records (modules/text_query/).
    """
    data = request.get_json(silent=True) or {}
    keywords = (data.get("keywords") or "").strip()
    description = (data.get("description") or "").strip()
    try:
        surprise = min(max(float(data.get("surprise", config.DEFAULT_SURPRISE)), 0.0), 1.0)
        n = int(data.get("n", config.N_PER_BATCH))
        seed = int(data["seed"]) if data.get("seed") is not None else random.randrange(2 ** 31)
    except (TypeError, ValueError):
        return jsonify({"error": "surprise, n and seed must be numbers"}), 400
    if not keywords:
        return jsonify({"error": "keywords are required"}), 400

    timings, t0 = {}, time.perf_counter()
    _cancel_prefetch()   # the previous search's thumbnails would slow this one's queries

    def lap(name):
        timings[name] = round(time.perf_counter() - t0, 2)

    qg = MODULES["query_generation"]
    concepts       = qg.match_concepts(keywords)
    query_features = qg.get_query_features(keywords)
    excluded = _excluded(data.get("removed"), concepts)
    try:
        sparql, sources, artifacts = _retrieve(keywords, surprise, lap, excluded)
    except Exception as exc:
        # SPARQL or fetch errors are shown to the curator with the matched concepts.
        return jsonify({"error": str(exc), "concepts": concept_states(concepts, [], excluded)}), 500
    items = _build_pool(artifacts)
    # Each card's keywords and concepts, shown on it (modules/found_by.py).
    text_source = next((src.summary() for src in sources if src.id == TEXT), None)
    found_by(items, without(concepts, excluded), text_source, MODULES["concept_hierarchy"], keywords)
    lap("found_by")
    order = _score_and_sample(items, sources, description or keywords, surprise, seed, lap)

    session = SearchSession(
        id=SESSIONS.new_id(),
        inputs={"keywords": keywords, "description": description, "surprise": surprise},
        seed=seed, concepts=concepts, sources=[], items={item["id"]: item for item in items},
        order=order, n_working=min(config.WORKING_POOL_SIZE, len(order)),
        sparql=sparql, query_features=query_features,
        searched=(qg.searched_requirements(without(qg.concepts(keywords), excluded))
                  if hasattr(qg, "searched_requirements") else []),
        excluded=excluded,
    )
    working = session.working()
    session.sources = [src.summary() for src in sources]
    _count_sources(session)
    notes = _search_notes(keywords, sources, excluded)

    # First chunk. The working pool is queued for encoding (images +
    # multimodal vectors) in the background.
    embedding = MODULES.get("embedding")
    if embedding and working:
        embedding.ensure(working, POOL)
    displayed = []
    if working:
        MODULES["selection"].prepare(working)   # per-search work, e.g. clustering
        displayed = MODULES["selection"].select(working, n, SelectionHistory(),
                                                seed=_chunk_seed(seed, 0), surprise=surprise)
        if embedding:
            embedding.ensure(displayed, DISPLAYED)   # feedback on these comes next
    # The chunk on screen first, then the rest of the working pool in feed order.
    _prefetch_thumbnails(displayed + working)
    SESSIONS.put(session)
    lap("total")

    MODULES["logger"].log_search(
        keywords, sparql, working, displayed, query_features, description,
        selection_debug=getattr(MODULES["selection"], "last_debug", None),
        search_id=session.id, seed=seed, surprise=surprise, sampling=config.SAMPLING,
        sources=session.sources, notes=notes, excluded=excluded,
        n_candidates=session.n_candidates, timings=timings,
    )
    return jsonify({
        "search_id":  session.id,
        "seed":       seed,
        "sparql":     sparql,
        "concepts":   concept_states(concepts, session.removed, session.excluded),
        "sources":    session.sources,
        "notes":      notes,
        "displayed":  displayed,
        "pool_size":  len(working),
        "candidates": session.n_visible,
        "stats":      _feature_stats(working),
        "timings":    timings,
    })


@app.route("/concepts", methods=["POST"])
def concepts_for():
    """
    The concepts {keywords} match, before the search runs (milliseconds: the
    thesaurus files), with removed (optional) as for /search. The page shows
    them at once, and warns when the search will look words up in every
    record of the collection, which takes about 40 s (modules/text_query/).
    Returns {concepts (as /search gives them), whole_collection: [words]}.
    """
    data = request.get_json(silent=True) or {}
    keywords = (data.get("keywords") or "").strip()
    if not keywords:
        return jsonify({"concepts": [], "whole_collection": []})
    concepts = MODULES["query_generation"].match_concepts(keywords)
    excluded = _excluded(data.get("removed"), concepts)
    text_query = MODULES.get("text_query")
    whole = text_query.whole_collection_words(keywords, excluded) if text_query else []
    return jsonify({"concepts": concept_states(concepts, [], excluded), "whole_collection": whole})


def _excluded(removed, concepts: list) -> list[str]:
    """The concept URIs a search leaves out: the ones in removed (from the
    page) that are among the matched concepts. Themes too: the curator can
    take any concept out before the search runs (the page's concept check);
    a theme left out is not asked for by the theme query."""
    ok = {c["uri"] for c in concepts}
    return list(dict.fromkeys(u for u in removed or [] if isinstance(u, str) and u in ok))


@app.route("/feed/next", methods=["POST"])
def feed_next():
    """
    The next chunk of the feed. Body: {search_id, n?, history: {seen,
    accepted, rejected}, feedback_items} (feedback_items: the full kept and
    negative items, so they can be encoded even when they come from an
    earlier search).

    Only the future changes: the strategy picks from the unseen objects of the
    working pool with the scores at this moment; a share s (the search's
    surprise) of the chunk continues the sampled order whatever the feedback. When fewer than n unseen
    objects are left, the working pool grows by WORKING_POOL_SIZE from the
    remaining candidates (in sampled order).

    Returns {displayed, pool_size, remaining, stats (only when the pool
    grew), debug}; 410 {expired: true} when the session is gone, and the page
    then runs the search again with the same inputs and seed.
    """
    data = request.get_json(silent=True) or {}
    session = SESSIONS.get(data.get("search_id"))
    if session is None:
        return jsonify({"error": "This search has expired.", "expired": True}), 410
    try:
        n = int(data.get("n", config.N_PER_BATCH))
    except (TypeError, ValueError):
        return jsonify({"error": "n must be a number"}), 400
    history = SelectionHistory.from_dict(data.get("history", {}))

    embedding = MODULES.get("embedding")
    if embedding:
        embedding.ensure(data.get("feedback_items", []), FEEDBACK)
    selection = MODULES["selection"]
    excluded = set(history.seen) | set(history.rejected)
    grown = []
    with session.lock:
        excluded |= session.hidden   # objects catalogued under a removed concept
        unseen = sum(1 for i in session.order[: session.n_working] if i not in excluded)
        if unseen < n and session.n_working < session.n_candidates:
            grown = session.grow(config.WORKING_POOL_SIZE)
            selection.prepare(session.working())
        working = session.working()
        displayed = selection.select(working, n, history, seed=_chunk_seed(session.seed, len(history.seen)),
                                     surprise=session.inputs.get("surprise", 0.0))
        debug = getattr(selection, "last_debug", None)
        shown = excluded | {item["id"] for item in displayed}
        remaining = sum(1 for i in session.order if i not in shown)   # shown includes the hidden
        stats = _feature_stats(working) if grown else None
    if grown:
        SESSIONS.save(session)
        _prefetch_thumbnails(grown)
        if embedding:
            embedding.ensure(grown, POOL)
    if embedding:
        embedding.ensure(displayed, DISPLAYED)

    MODULES["logger"].log_next(data.get("history", {}), displayed, selection_debug=debug,
                               search_id=session.id, pool_size=len(working))
    summary = {k: debug[k] for k in ("mode", "n_pos", "n_neg") if debug and k in debug}
    return jsonify({"displayed": displayed, "pool_size": len(working), "remaining": remaining,
                    "stats": stats, "debug": summary})


@app.route("/concepts/remove", methods=["POST"])
def remove_concept():
    """
    Remove a matched concept from the current search, or put it back
    (restore: true), without searching again (modules/concept_removal.py).
    Body: {search_id, uri, restore?}.

    The objects catalogued under a removed concept, and under no other
    concept of the same keyword, are hidden, whichever query found them
    (modules/concept_removal.py); no query is run or changed. They leave the
    working pool and never come in a chunk. Objects already shown stay shown
    until the page removes them; the page keeps the ones the curator kept.
    A theme cannot be removed, and the last concept left for a keyword word
    is removed by searching again without it (/search removed), as is one
    left out that way put back (400 for these).

    Returns {concepts (each with removed, excluded, removable, last), hidden
    (ids), sources, pool_size, candidates, stats}; 410 {expired: true} when
    the session is gone.
    """
    data = request.get_json(silent=True) or {}
    session = SESSIONS.get(data.get("search_id"))
    if session is None:
        return jsonify({"error": "This search has expired.", "expired": True}), 410
    uri = data.get("uri")
    if not isinstance(uri, str):
        return jsonify({"error": "uri is required"}), 400
    with session.lock:
        removed, excluded = list(session.removed), list(session.excluded)
    if uri in excluded:
        return jsonify({"error": "This concept was left out of the search: search again to put it back."}), 400
    if data.get("restore"):
        removed = [u for u in removed if u != uri]
    elif uri not in removed:
        if uri not in removable(session.concepts, removed + excluded):
            return jsonify({"error": "This concept can't be removed this way: it is a theme, or the last one "
                                     "left for its keyword, which is removed by searching again."}), 400
        removed.append(uri)
    hidden = hidden_ids(list(session.items.values()), session.searched, removed, MODULES["concept_hierarchy"])
    with session.lock:
        session.removed, session.hidden = removed, hidden
        working = session.working()
        _count_sources(session)
        body = {
            "concepts":   concept_states(session.concepts, removed, excluded),
            "hidden":     sorted(hidden),
            "sources":    session.sources,
            "pool_size":  len(working),
            "candidates": session.n_visible,
            "stats":      _feature_stats(working),
        }
    SESSIONS.save(session)
    MODULES["logger"].log_concepts(removed, len(hidden), search_id=session.id,
                                   uri=uri, restore=bool(data.get("restore")))
    return jsonify(body)


_MAP_LOCK = threading.Lock()   # one layout computation at a time: positions are only ever added


@app.route("/map/<search_id>")
def map_points(search_id):
    """
    The map tab (DESIGN.md §7.2): the working pool as 2D
    positions of its object vectors (modules/map_layout.py). ?from=k returns
    only the points after the first k, so the page asks for what is new.

    Positions never move once placed: the first layout waits until about
    half the working pool has vectors, later objects are placed near their
    most similar placed ones. The page polls until placed == total.

    Returns {points: [{x, y, item}], placed, ready, total} (x, y in [-1, 1];
    ready: working-pool objects with a vector); 410 {expired: true} when the
    session is gone; 503 without EMBEDDING.
    """
    session = SESSIONS.get(search_id)
    if session is None:
        return jsonify({"error": "This search has expired.", "expired": True}), 410
    embedding = MODULES.get("embedding")
    if embedding is None:
        return jsonify({"error": "The map needs object vectors: set EMBEDDING in .env."}), 503
    start = max(request.args.get("from", 0, type=int), 0)

    with session.lock:
        working = session.working()
    embedding.ensure(working, POOL)   # cached ones are skipped; queues any the cache lost (e.g. after a restart)
    ids, vectors = embedding.matrix([item["id"] for item in working], embedding.encoder.views[0])
    with _MAP_LOCK:
        new = map_layout.extend(session.layout, ids, vectors, len(working), seed=session.seed)
        if new:
            with session.lock:
                session.layout.update(new)
            SESSIONS.save(session)
    with session.lock:
        placed = [(i, xy) for i, xy in session.layout.items() if i not in session.hidden]
        points = [{"x": xy[0], "y": xy[1], "item": session.items[i]} for i, xy in placed[start:]]
    return jsonify({"points": points, "placed": len(placed), "ready": len(ids), "total": len(working)})


# Thumbnail prefetch: the first real thumbnail of each working-pool object,
# downloaded in feed order in the background, so /thumb answers from disk.
# Otherwise each new card makes the server fetch a 0.5–3 MB original, and the
# browser queues /feed/next behind those image requests. A new search
# cancels the queue of the previous one as soon as it starts, so the old
# downloads do not compete with its SPARQL queries and metadata fetch.
_THUMB_PREFETCH = ThreadPoolExecutor(4, thread_name_prefix="thumbs")
_prefetch_generation = [0]


def _cancel_prefetch() -> None:
    """Skip every queued prefetch (at most the 4 running downloads finish)."""
    _prefetch_generation[0] += 1


def _prefetch_thumbnails(items: list) -> None:
    generation = _prefetch_generation[0]
    for item in items:
        _THUMB_PREFETCH.submit(_first_thumbnail, item, generation)


def _first_thumbnail(item: dict, generation: int) -> None:
    if generation != _prefetch_generation[0]:
        return   # superseded by a newer search
    for url in item.get("properties", {}).get("images") or []:
        try:
            if IMAGES.is_allowed(url) and IMAGES.thumbnail(url)[0] is not None:
                return
        except Exception:
            return


def _find_ids(sparql: str) -> list:
    rows = MODULES["knowledge_base"].execute(sparql)
    return [r["artifact"] for r in rows if r.get("artifact")]


def _retrieve(keywords: str, surprise: float, lap, excluded=()) -> tuple[str, list, list]:
    """
    The search's queries (DESIGN.md §4): the main find query
    (served from the preload cache when warmed); then, while the main
    query's metadata is fetched, the text query and the theme query (at
    every s) and, when surprise > 0, the alternative queries (and the theme
    query from anywhere, when it found nothing in your places); then the
    metadata of the objects only those found.

    The main query may not run or may fail without stopping the search:
      - keywords that match only themes give it nothing to search on; the
        theme query can still find objects that depict them
        (detail["skipped"]);
      - keywords that match no concept at all ("afgunst"): the text query
        looks them up in every record of the collection (detail["skipped"]);
      - the endpoint may give up after about a minute, e.g. when theme words
        add many types (detail["error"]).
    Only when the other queries find nothing either is the reason raised.
    excluded: concept URIs the curator removed, left out of every query.
    Returns (main query, sources: q0, the text query, the theme query, the
    alternatives; fetched artifacts).
    """
    qg, fetcher = MODULES["query_generation"], MODULES["artifact_fetcher"]
    text_query = MODULES.get("text_query")
    alternatives = MODULES.get("alternative_queries") if surprise > 0 else None
    concepts = without(qg.concepts(keywords), excluded) if hasattr(qg, "concepts") else []
    themes = qg.themes(concepts) if hasattr(qg, "themes") else []

    main_error = main_skipped = None
    try:
        sparql = qg.convert(keywords, {"excluded": list(excluded)})
    except ValueError as exc:   # no type, place or material to search on
        if not themes and not (text_query and text_query.whole_collection_words(keywords, excluded)):
            raise
        sparql, main_skipped = "", exc
    pool_cache = MODULES.get("pool_cache")
    cached = pool_cache.get(sparql) if pool_cache and sparql else None
    if main_skipped:
        main_ids = []
    elif cached is not None:
        main_ids = [a.id for a in cached]
    else:
        try:
            main_ids = _find_ids(sparql)
        except Exception as exc:
            log.warning("Main query for %r failed, going on without it: %s", keywords, exc)
            main_ids, main_error = [], exc
    lap("main_query")

    with ThreadPoolExecutor(4, thread_name_prefix="search") as pool:
        main_job = pool.submit(lambda: cached if cached is not None else fetcher.fetch(main_ids))
        text_job = pool.submit(text_query.generate, keywords, excluded) if text_query else None
        theme_job = pool.submit(_theme_sources, themes, concepts, surprise > 0) if themes else None
        alt_job = (pool.submit(alternatives.generate, concepts, set(main_ids))
                   if alternatives and concepts and not main_skipped else None)
        artifacts = main_job.result()
        text_source = text_job.result() if text_job else None
        theme_sources = theme_job.result() if theme_job else []
        alt_sources = alt_job.result() if alt_job else []
    lap("main_fetch_and_parallel_queries")

    # Order matters: an object several queries found belongs to the first
    # (modules/sampling.py groups), so q0, then the text query, the theme
    # query (and its fallback from anywhere), then the alternatives.
    detail = ({"error": str(main_error)} if main_error
              else {"skipped": str(main_skipped)} if main_skipped else {})
    main_source = Source(id=MAIN, label="your search", sparql=sparql, ids=main_ids, side=MAIN_SIDE,
                         detail=detail)
    sources = ([main_source] + ([text_source] if text_source else [])
               + theme_sources + alt_sources)
    reason = main_error or main_skipped
    if reason and not any(src.ids for src in sources[1:]):
        raise reason   # nothing to show: the curator sees why
    in_main = set(main_ids)
    extra_ids = list(dict.fromkeys(i for src in sources[1:] for i in src.ids if i not in in_main))
    if extra_ids:
        artifacts = artifacts + fetcher.fetch(extra_ids)
    lap("extra_fetch")
    return sparql, sources, artifacts


def _theme_sources(themes: list, concepts: list, anywhere: bool) -> list[Source]:
    """
    The theme query (DESIGN.md §4): the objects that depict the matched
    themes or a theme below them, built by the QueryGeneration and run like
    q0; with places in the keywords, only those made there or showing one
    of them in a picture ("slavernij, Suriname").

    When it keeps to places and finds nothing there ("begrafenis, Ghana"),
    and anywhere (surprise > 0), it runs again without them: those objects
    are not from your places, so they go on the surprise side, with the
    alternatives (id THEME_ANYWHERE, detail not_from: your place words).

    Returns [the theme query] or [the theme query, from anywhere]; [] when
    it fails: like the text query, it never stops a search.
    """
    qg = MODULES["query_generation"]
    labels = [t["label"] for t in themes if t.get("label")]
    label = f"depicts: {', '.join(labels)}"
    concept_refs = [{"uri": t["uri"], "label": t.get("label")} for t in themes]
    try:
        places = qg.theme_places(concepts) if hasattr(qg, "theme_places") else []
        sparql = qg.theme_query(themes, places=places)
        ids = list(dict.fromkeys(_find_ids(sparql)))
    except Exception:
        log.exception("Theme query for %s failed; skipped", labels)
        return []
    if not places:
        return [Source(id=THEME, label=label, sparql=sparql, ids=ids, side=MAIN_SIDE, concepts=concept_refs)]

    in_places = {u for uris in places for u in uris}
    names = list(dict.fromkeys(c["label"] for c in concepts if c["uri"] in in_places and c.get("label")))
    where = ", ".join(names[:3]) + (f" +{len(names) - 3}" if len(names) > 3 else "")
    sources = [Source(id=THEME, label=f"{label} · made in or showing {where}", sparql=sparql, ids=ids,
                      side=MAIN_SIDE, concepts=concept_refs, detail={"places": len(places)})]
    if ids or not anywhere:
        return sources
    try:
        sparql = qg.theme_query(themes)
        ids = list(dict.fromkeys(_find_ids(sparql)))
    except Exception:
        log.exception("Theme query from anywhere for %s failed; skipped", labels)
        return sources
    words = qg.theme_place_words(concepts) if hasattr(qg, "theme_place_words") else []
    sources.append(Source(id=THEME_ANYWHERE, label=f"{label} · none made in or showing {where}, so from anywhere",
                          sparql=sparql, ids=ids, side=SURPRISE_SIDE, concepts=concept_refs,
                          detail={"not_from": words}))
    return sources


def _search_notes(keywords: str, sources: list, excluded=()) -> list[str]:
    """
    Sentences for the curator, shown above the feed: the main query failed
    or found nothing, or the text query did not run. Without them an empty
    or thin feed has no explanation (e.g. "jaloezie" matched only a type,
    window blinds, that no object has, and with no place the words were not
    looked up).
    """
    notes = []
    main = sources[0]
    whole = next((src for src in sources if src.id == TEXT and src.detail.get("whole_collection")), None)
    if whole:
        words = ", ".join(whole.detail["words"])
        why = ("no concept left in your search (you removed them, or the museum's thesaurus has none)"
               if excluded else "not in the museum's thesaurus")
        notes.append(f"{words}: {why}, so your search can't ask for it. Instead, the feed "
                     f"shows objects whose title or description uses the word, from the whole collection "
                     f"({len(whole.ids)} found).")
    if main.detail.get("skipped") and whole:
        pass   # said above
    elif main.detail.get("skipped"):
        notes.append("Your keywords matched only themes, which no object has as its type, so your "
                     "search did not run: the feed shows objects that depict them.")
    elif main.detail.get("error"):
        notes.append("Your search got no answer from the collection (its chip shows the error), "
                     "so the feed holds only what the other queries found.")
    elif not main.ids:
        notes.append("Your search found no object that matches all your keywords at once "
                     "(keywords of the same kind, such as two types, count as either).")
    text_query = MODULES.get("text_query")
    if text_query and not any(src.id == TEXT for src in sources):
        note = text_query.explain_skip(keywords, excluded)
        if note:
            notes.append(note)
    return notes


def _score_and_sample(items: list, sources: list, text: str, surprise: float, seed: int, lap) -> list:
    """
    All candidate ids in sampled order (DESIGN.md §5; the
    method is SAMPLING, modules/sampling.py). Writes on each item the sources
    that found it (item["sources"]) and item["sampling"] = {group, z, r}: its
    group is q0 when the main query found it, else the first source that did;
    r and z are its text score against `text` (the description, or the
    keywords).
    """
    sources_of = defaultdict(list)
    for src in sources:
        for i in src.ids:
            sources_of[i].append(src.id)
    for item in items:
        item["sources"] = sources_of.get(item["id"]) or [MAIN]
    groups = [MAIN if MAIN in item["sources"] else item["sources"][0] for item in items]

    relevance = MODULES.get("relevance")
    if relevance and items:
        r, z = relevance.scores(text, items)
    else:
        r = z = np.zeros(len(items), dtype=np.float32)
    lap("relevance")

    for item, g, ri, zi in zip(items, groups, r, z):
        item["sampling"] = {"group": g, "z": round(float(zi), 4), "r": round(float(ri), 4)}
    main_side = tuple(src.id for src in sources if src.side == MAIN_SIDE)
    order = sample_order(config.SAMPLING, z, groups, surprise, np.random.default_rng(seed),
                         tau_half=config.SURPRISE_TAU, main_side=main_side)
    return [items[i]["id"] for i in order]


def _chunk_seed(search_seed: int, n_seen: int) -> int:
    """The selection's seed for one feed chunk: the same search at the same
    place in the feed (n_seen cards shown) draws the same chunk, given the
    same keeps and rejections."""
    return int(np.random.SeedSequence([search_seed, n_seen]).generate_state(1)[0])


def _count_sources(session: SearchSession) -> None:
    """Write on each source summary how many objects it contributes (its
    group): candidates and in the working pool, both without the hidden
    ones, and hidden (by removed concepts)."""
    def group(i):
        return session.items[i]["sampling"]["group"]
    candidates = Counter(group(i) for i in session.order if i not in session.hidden)
    hidden = Counter(group(i) for i in session.hidden)
    in_pool = Counter(item["sampling"]["group"] for item in session.working())
    for s in session.sources:
        s.update(candidates=candidates.get(s["id"], 0), in_pool=in_pool.get(s["id"], 0),
                 hidden=hidden.get(s["id"], 0))


_STAT_FEATURES = ("type", "material", "place")


def _feature_stats(items: list) -> dict:
    """
    For the page's "In this pool" sidebar: per main feature, every value with
    the number of objects that have it (most common first) and the number of
    objects with none. An object counts once per distinct value.
    """
    out = {}
    for feature in _STAT_FEATURES:
        counts, missing = Counter(), 0
        for item in items:
            values = set(item.get("properties", {}).get(feature) or [])
            if not values:
                missing += 1
            counts.update(values)
        out[feature] = {"values": sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])),
                        "missing": missing}
    return out


@app.route("/embedding/status")
def embedding_status():
    """For debugging: how many vectors are cached / queued, and the demo preload's progress."""
    embedding = MODULES.get("embedding")
    status = embedding.status() if embedding else {"enabled": False}
    if PRELOADER:
        status["preload"] = PRELOADER.status()
    return jsonify(status)


@app.route("/export", methods=["POST"])
def export():
    """Download the selection, serialised by the configured Exporter. Body: {items, meta}."""
    data = request.get_json(silent=True) or {}
    items = data.get("items", [])
    meta = data.get("meta", {})
    meta.setdefault("timestamp", datetime.now(timezone.utc).isoformat())

    if not items:
        return jsonify({"error": "No items to export"}), 400

    MODULES["logger"].log_export(items, meta)
    payload = MODULES["exporter"].export(items, meta)
    return Response(
        payload,
        mimetype="application/json",
        headers={"Content-Disposition": "attachment; filename=exhibition.json"},
    )


@app.route("/api/chat", methods=["POST"])
def chat():
    """
    The curator's chat message → the assistant's reply (modules/curation_assistant.py).
    Body: {message, items (kept), exhibition_theme?, keywords?, concepts?,
    negatives?, history?}. The assistant only suggests: no queries are run.
    Errors come back as {error: one readable sentence}, shown in the chat.
    """
    data = request.get_json(silent=True) or {}
    message = str(data.get("message") or "").strip()
    if not message:
        return jsonify({"error": "Type a question first."}), 400

    assistant = MODULES.get("curation_assistant")
    if assistant is None:
        return jsonify({"error": "No chat model is configured: set CHAT_MODEL in .env and restart the app."}), 503

    def as_list(key):
        value = data.get(key)
        return value if isinstance(value, list) else []

    items = as_list("items")
    exhibition_theme = str(data.get("exhibition_theme") or "").strip()
    keywords = str(data.get("keywords") or "").strip()
    try:
        reply = assistant.reply(message, items, exhibition_theme, keywords=keywords,
                                concepts=as_list("concepts"), negatives=as_list("negatives"),
                                history=as_list("history"))
    except ChatModelError as e:
        log.warning("Chat model could not answer: %s", e)
        return jsonify({"error": str(e)}), 503
    except Exception as e:
        log.exception("Chat failed")
        return jsonify({"error": f"The assistant failed unexpectedly ({type(e).__name__}: {e})."}), 500

    MODULES["logger"].log_chat(message, reply, items, exhibition_theme, keywords=keywords)
    return jsonify({"reply": reply})


@app.route("/exhibition", methods=["POST"])
def exhibition():
    """
    Build Exhibition: the curation page posts the selection as a form field
    `export` = JSON { items, meta }. Returns the page produced by the
    configured ExhibitionBuilder.
    """
    try:
        data = json.loads(request.form.get("export", "{}"))
    except ValueError:
        return jsonify({"error": "export is not valid JSON"}), 400
    items = data.get("items", [])
    meta = data.get("meta", {})
    meta.setdefault("timestamp", datetime.now(timezone.utc).isoformat())

    if not items:
        return jsonify({"error": "No items to build an exhibition from"}), 400

    export_data = {
        "meta":  meta,
        "items": [
            {"id": item["id"], "title": item["title"], "properties": item.get("properties", {})}
            for item in items
        ],
    }
    return MODULES["exhibition_builder"].build(export_data)


@app.route("/exhibition/render", methods=["POST"])
def exhibition_render():
    """
    Multipart form: scene (PNG composed on the exhibition page), description,
    variation (0 = faithful). Returns the rendered exhibition as a PNG.
    """
    scene = request.files.get("scene")
    if scene is None:
        return jsonify({"error": "scene image is required"}), 400
    try:
        png = MODULES["exhibition_builder"].render(
            scene.read(),
            request.form.get("description", "").strip(),
            int(request.form.get("variation", 0)),
        )
    except NotImplementedError:
        return jsonify({"error": "This exhibition builder does not render scenes"}), 501
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500
    return Response(png, mimetype="image/png")


# Demo warm-up (PRELOAD_QUERIES). Under the debug reloader this module is
# loaded twice; only the serving child process (WERKZEUG_RUN_MAIN) preloads.
_SERVING = __name__ != "__main__" or os.environ.get("WERKZEUG_RUN_MAIN") == "true"
PRELOADER = config.build_preloader(MODULES, _build_pool)
if PRELOADER and _SERVING:
    PRELOADER.start()
# Load the relevance model now, in the background, so the first search
# doesn't wait for it (~7 s).
if MODULES.get("relevance") and _SERVING:
    threading.Thread(target=lambda: MODULES["relevance"].model, name="relevance-warmup", daemon=True).start()


def _free_port(start: int) -> int:
    """First port from `start` up that nothing on localhost is listening on."""
    port = start
    while True:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
        port += 1


if __name__ == "__main__":
    # Several checkouts (git worktrees) can run side by side: 5000, 5001, …
    # The debug reloader re-runs this file in a child process, which must
    # reuse the parent's choice, so it is passed on through the environment.
    port = int(os.environ.get("APP_PORT") or _free_port(5000))
    os.environ["APP_PORT"] = str(port)
    app.run(debug=True, port=port)
