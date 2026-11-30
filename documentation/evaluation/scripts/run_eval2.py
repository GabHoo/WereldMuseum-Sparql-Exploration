"""
Runs one search under one setting in a fresh process and saves every
response, working pool, candidate list and timing under results/<search>/.
Adapted from ../evaluation/run_eval.py.

    run_eval2.py <search> <proc>
      b1     B1 cold, B1 warm                (TEXT_QUERY='', s = 0, seed 1)
      b2     B2 cold, B2 warm                (TEXT_QUERY='', s = 0, seed 1, q0 + regex R on the main side)
      t      T0.5 seed 1 cold, seed 1 warm repeat, seeds 2, 3   (TEXT_QUERY=words, original keywords)
      w0 | w0.25 | w0.5 | w1   W<s> likewise (TEXT_QUERY=words, keywords + theme words)

<search> is a key of protocol.json. Run from the repository root with the
repo's .venv python and PYTHONDONTWRITEBYTECODE=1 (run2.sh does this).

B1, T and W go through POST /search (Flask test client, no server). B2 is
the same code path with one more Source, as in the first evaluation: R is
the protocol regex on title or description within the keywords' places,
here with side = main (it stands in for the text query).

Before the first timed search the text model is run once ("warm-up encode").
After every search the process waits until the working pool is encoded
(EMBEDDING=metadata_text, background thread) before the next timed search.
"""
import json
import logging
import os
import sys
import time

PROC = sys.argv[2] if len(sys.argv) > 2 else ""
os.environ["TEXT_QUERY"] = "" if PROC in ("b1", "b2") else "words"

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from evalenv import EV, M, app, client  # noqa: E402

import config  # noqa: E402
from modules.alternative_queries.base import MAIN_SIDE, Source  # noqa: E402
from modules.base import SelectionHistory  # noqa: E402
from modules.embedding.service import DISPLAYED, POOL  # noqa: E402
from modules.query_generation.concept_query import by_feature  # noqa: E402
from modules.search_session import SearchSession  # noqa: E402

PROTOCOL = json.load(open(f"{EV}/protocol.json", encoding="utf-8"))
N = PROTOCOL["n"]
REGEX_LIMIT = config.POOL_LIMIT   # same cap as q0


class _Capture(logging.Handler):
    def __init__(self):
        super().__init__(logging.WARNING)
        self.records = []

    def emit(self, record):
        self.records.append(f"{record.name}: {record.getMessage()}"
                            + (f" [{record.exc_info[1]!r}]" if record.exc_info else ""))


CAPTURE = _Capture()
logging.getLogger("modules").addHandler(CAPTURE)


def _is_timeout(exc: Exception) -> bool:
    text = f"{type(exc).__name__} {exc}"
    return isinstance(exc, TimeoutError) or "504" in text or "timed out" in text.lower()


def _save(search: str, name: str, record: dict) -> None:
    d = f"{EV}/results/{search}"
    os.makedirs(d, exist_ok=True)
    with open(f"{d}/{name}.json", "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=1)
    t = record.get("timings", {})
    print(f"  {name:24s} total {t.get('total')} s · candidates {record.get('candidates')} · "
          f"pool {len(record.get('working', []))} · first {len(record.get('displayed', []))} · "
          f"sources {[(s['id'], s.get('found'), s.get('candidates'), s.get('in_pool')) for s in record.get('sources', [])]}"
          f" · encode wait {record.get('encode_wait')} s"
          f"{' · FAILURES ' + str(record['failures']) if record.get('failures') else ''}", flush=True)


def _wait_encoded(working: list) -> float:
    """Block (untimed) until the working pool is encoded; returns the seconds waited."""
    t = time.perf_counter()
    ok = M["embedding"].wait([i["id"] for i in working], timeout=600)
    if not ok:
        print("  WARNING: encoding of the working pool timed out", flush=True)
    return round(time.perf_counter() - t, 2)


def _record(setting, keywords, s, seed, kind, search_id, response, wall, failures, attempts):
    session = app.SESSIONS.get(search_id)
    working = session.working()
    cands = [{"id": it["id"], "inv": it["properties"].get("inventory_number"), "group": it["sampling"]["group"],
              "sources": it.get("sources"), "r": it["sampling"]["r"], "z": it["sampling"]["z"],
              "place_uris": it["properties"].get("place_uris") or []}
             for it in session.items.values()]
    return {
        "setting": setting, "keywords": keywords, "surprise": s, "seed": seed, "kind": kind,
        "search_id": search_id, "proc": PROC, "started_at": time.strftime("%H:%M:%S"),
        "timings": response["timings"], "wall": round(wall, 2),
        "candidates": response["candidates"], "sources": response["sources"],
        "concepts": response.get("concepts"), "sparql": response.get("sparql"),
        "displayed": response["displayed"], "working": working, "order": session.order,
        "candidate_list": cands, "failures": failures, "attempts": attempts,
    }, session


# ── B1, T and W: the app's own /search ────────────────────────────────────────

def app_search(search, setting, keywords, s, seed, kind):
    p = PROTOCOL["searches"][search]
    attempts = []
    for attempt in (1, 2):
        CAPTURE.records.clear()
        t = time.perf_counter()
        r = client.post("/search", json={"keywords": keywords, "description": p["description"],
                                         "surprise": s, "seed": seed, "n": N})
        wall = time.perf_counter() - t
        data = r.get_json()
        failures = list(CAPTURE.records)
        attempts.append({"status": r.status_code, "wall": round(wall, 2),
                         "total": (data.get("timings") or {}).get("total"),
                         "error": data.get("error"), "failures": failures})
        if r.status_code == 200 and not failures:
            break
        print(f"  {setting} seed {seed} attempt {attempt} failed: {data.get('error') or failures}", flush=True)
        if r.status_code == 200:
            _wait_encoded(app.SESSIONS.get(data["search_id"]).working())
    if r.status_code != 200:
        print(f"  {setting} seed {seed}: gave up after a retry", flush=True)
        return None, None
    rec, session = _record(setting, keywords, s, seed, kind, data["search_id"], data, wall, failures, attempts)
    rec["encode_wait"] = _wait_encoded(session.working())
    return rec, session


# ── B2: q0 ∪ R through the same functions as /search ──────────────────────────

_REGEX_QUERY = """PREFIX crm:  <http://www.cidoc-crm.org/cidoc-crm/>
PREFIX dct:  <http://purl.org/dc/terms/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT DISTINCT ?artifact WHERE {{
  {place_block}
  {{ ?artifact dct:title ?text . }}
  UNION
  {{ ?artifact crm:P67i_is_referred_to_by ?d . ?d rdfs:label "Description" ; crm:P190_has_symbolic_content ?text . }}
  FILTER(REGEX(STR(?text), "{regex}", "i"))
}}
LIMIT {limit}"""


def regex_query(regex, places):
    block = ""
    if places:
        block = ("VALUES ?place { " + " ".join(f"<{u}>" for u in places) + " }\n"
                 "  ?production crm:P7_took_place_at ?place .\n"
                 "  ?artifact crm:P108i_was_produced_by ?production .")
    return _REGEX_QUERY.format(place_block=block, regex=regex, limit=REGEX_LIMIT)


def run_regex(sparql):
    attempts = []
    for attempt in (1, 2):
        t = time.perf_counter()
        try:
            rows = M["knowledge_base"].execute(sparql)
            attempts.append({"ok": True, "seconds": round(time.perf_counter() - t, 2), "rows": len(rows)})
            return [r["artifact"] for r in rows if r.get("artifact")], attempts
        except Exception as exc:
            attempts.append({"ok": False, "seconds": round(time.perf_counter() - t, 2),
                             "error": f"{type(exc).__name__}: {str(exc)[:200]}"})
            print(f"  regex attempt {attempt} failed after {attempts[-1]['seconds']} s: {attempts[-1]['error']}",
                  flush=True)
            if not _is_timeout(exc):
                break
    return None, attempts


def b2_search(search, seed, kind):
    """B2, timed end to end like /search: B1's steps + the regex query + R's metadata."""
    p = PROTOCOL["searches"][search]
    keywords, description, surprise = p["keywords"], p["description"], 0.0
    qg, fetcher, sessions = M["query_generation"], M["artifact_fetcher"], app.SESSIONS
    embedding = M.get("embedding")
    CAPTURE.records.clear()
    timings, t0 = {}, time.perf_counter()
    app._cancel_prefetch()

    def lap(name):
        timings[name] = round(time.perf_counter() - t0, 2)

    concepts = qg.match_concepts(keywords)
    query_features = qg.get_query_features(keywords)
    sparql, sources, artifacts = app._retrieve(keywords, surprise, lap)   # q0 and its metadata

    places = qg._hierarchy.expand(by_feature(qg.concepts(keywords))["place"])
    r_sparql = regex_query(p["regex"], places)
    r_ids, r_attempts = run_regex(r_sparql)
    lap("regex_query")
    if r_ids is None:
        raise RuntimeError(f"regex query failed: {r_attempts}")
    in_main = set(sources[0].ids)
    extra = [i for i in dict.fromkeys(r_ids) if i not in in_main]
    if extra:
        artifacts = artifacts + fetcher.fetch(extra)
    lap("regex_fetch")
    sources.append(Source(id="regex", label="regex on title/description", sparql=r_sparql, ids=r_ids,
                          side=MAIN_SIDE, detail={"new": len(extra), "places": len(places)}))

    items = app._build_pool(artifacts)
    order = app._score_and_sample(items, sources, description or keywords, surprise, seed, lap)
    session = SearchSession(
        id=sessions.new_id(),
        inputs={"keywords": keywords, "description": description, "surprise": surprise},
        seed=seed, concepts=concepts, sources=[], items={item["id"]: item for item in items},
        order=order, n_working=min(config.WORKING_POOL_SIZE, len(order)),
        sparql=sparql, query_features=query_features,
    )
    working = session.working()
    session.sources = app._source_summaries(sources, items, working)
    if embedding and working:
        embedding.ensure(working, POOL)
    displayed = []
    if working:
        M["selection"].prepare(working)
        displayed = M["selection"].select(working, N, SelectionHistory(),
                                          seed=app._chunk_seed(seed, 0), surprise=surprise)
        if embedding:
            embedding.ensure(displayed, DISPLAYED)
    sessions.put(session)
    lap("total")
    response = {"timings": timings, "candidates": session.n_candidates, "sources": session.sources,
                "concepts": concepts, "sparql": sparql, "displayed": displayed}
    rec, session = _record("B2", keywords, 0.0, seed, kind, session.id, response, timings["total"],
                           list(CAPTURE.records), [{"regex_attempts": r_attempts}])
    rec.update({"regex": p["regex"], "regex_sparql": r_sparql, "regex_found": len(r_ids),
                "regex_new": len(extra), "regex_places": len(places), "regex_attempts": r_attempts,
                "regex_limit_hit": len(r_ids) >= REGEX_LIMIT})
    rec["encode_wait"] = _wait_encoded(session.working())
    return rec, session


def warm_up_model():
    t = time.perf_counter()
    M["relevance"].model.encode(["warm-up"], normalize_embeddings=True, show_progress_bar=False)
    print(f"  text model loaded and run once in {time.perf_counter() - t:.1f} s (not timed)", flush=True)


def main():
    search, proc = sys.argv[1], sys.argv[2]
    p = PROTOCOL["searches"][search]
    print(f"== {search} · {proc} · {time.strftime('%H:%M:%S')} · SAMPLING={config.SAMPLING} "
          f"TEXT_QUERY={os.environ['TEXT_QUERY']!r} text_query module={'text_query' in M} "
          f"POOL_LIMIT={config.POOL_LIMIT} N={config.WORKING_POOL_SIZE}", flush=True)
    warm_up_model()
    if proc == "b1":
        for kind in ("cold", "warm"):
            rec, _ = app_search(search, "B1", p["keywords"], 0.0, 1, kind)
            if rec:
                _save(search, f"B1_seed1_{kind}", rec)
    elif proc == "b2":
        for kind in ("cold", "warm"):
            rec, _ = b2_search(search, 1, kind)
            _save(search, f"B2_seed1_{kind}", rec)
    elif proc == "t" or proc.startswith("w"):
        if proc == "t":
            setting, keywords, s = "T0.5", p["keywords"], 0.5
        else:
            s = float(proc[1:])
            setting, keywords = f"W{proc[1:]}", p["keywords_with_theme_words"]
        plan = [(1, "cold", "cold"), (1, "warm", "warmrepeat"), (2, "warm", "warm"), (3, "warm", "warm")]
        for seed, kind, tag in plan:
            rec, _ = app_search(search, setting, keywords, s, seed, kind)
            if rec:
                _save(search, f"{setting}_seed{seed}_{tag}", rec)
    else:
        raise SystemExit(f"unknown proc {proc}")


if __name__ == "__main__":
    main()
