"""
Simulated feedback: chunk 2 or chunk 3 of every feedback run, in a fresh
process, from the session saved by the run (SESSION_DIR) and the judge's
verdicts on the earlier chunks. Saves results/<search>/FB_<setting>_seed<k>.json.

    feedback.py <2|3> <search> [...]

Feedback runs (protocol.json "feedback"): B1 seed 1, B2 seed 1, W0.25 and
W0.5 seeds 1-3. Chunk 1 is the run's first 30 (seed 1: the cold run's session;
seeds 2, 3: their warm run's session).

The simulated curator, after each chunk, in the order the cards were shown:
  keep    every card judged "on" (theme; place ignored)
  reject  round-half-up(0.3 * #off) of the "off" cards, drawn with
          rng = random.Random(seed) (one rng per run, chunk after chunk)
  borderline cards: neither
Then POST /feed/next {search_id, n: 30, history: {seen, accepted, rejected},
feedback_items: the kept and rejected items}, after waiting until the whole
working pool is encoded (embedding.wait(ids, timeout=600)).
"""
import json
import os
import random
import sys
import time

os.environ["TEXT_QUERY"] = "words"   # not used by /feed/next; the app needs a value
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from evalenv import EV, M, app, client  # noqa: E402
from judgelib import key, new_verdicts, old_verdicts  # noqa: E402
from modules.embedding.service import POOL  # noqa: E402

N = 30
RUNS = [("B1", 1, "B1_seed1_cold"), ("B2", 1, "B2_seed1_cold"),
        ("W0.25", 1, "W0.25_seed1_cold"), ("W0.25", 2, "W0.25_seed2_warm"), ("W0.25", 3, "W0.25_seed3_warm"),
        ("W0.5", 1, "W0.5_seed1_cold"), ("W0.5", 2, "W0.5_seed2_warm"), ("W0.5", 3, "W0.5_seed3_warm")]


def curator(chunks, verdicts, seed):
    """(seen, accepted, rejected, accepted items, rejected items) after `chunks`."""
    rng = random.Random(seed)
    seen, acc, rej, items = [], [], [], {}
    for ch in chunks:
        off = []
        for item in ch["displayed"]:
            v = verdicts.get(key(item))
            if v is None:
                raise SystemExit(f"no verdict for {key(item)}: judge chunk first")
            seen.append(item["id"])
            items[item["id"]] = item
            if v["verdict"] == "on":
                acc.append(item["id"])
            elif v["verdict"] == "off":
                off.append(item["id"])
        k = int(0.3 * len(off) + 0.5)
        rej += rng.sample(off, k)
    return seen, acc, rej, [items[i] for i in acc], [items[i] for i in rej]


def main():
    chunk_no = int(sys.argv[1])
    for search in sys.argv[2:]:
        verdicts = {**old_verdicts(search), **new_verdicts(search)}
        for setting, seed, run_name in RUNS:
            path = f"{EV}/results/{search}/FB_{setting}_seed{seed}.json"
            if chunk_no == 2:
                run = json.load(open(f"{EV}/results/{search}/{run_name}.json", encoding="utf-8"))
                fb = {"search": search, "setting": setting, "seed": seed, "run": run_name,
                      "search_id": run["search_id"], "surprise": run["surprise"],
                      "chunks": [{"chunk": 1, "displayed": run["displayed"], "debug": {"mode": "order"}}]}
            else:
                fb = json.load(open(path, encoding="utf-8"))
                assert len(fb["chunks"]) == 2, (path, len(fb["chunks"]))
            session = app.SESSIONS.get(fb["search_id"])
            working = session.working()
            t = time.perf_counter()
            M["embedding"].ensure(working, POOL)
            ok = M["embedding"].wait([i["id"] for i in working], timeout=600)
            waited = round(time.perf_counter() - t, 2)
            seen, acc, rej, acc_items, rej_items = curator(fb["chunks"], verdicts, seed)
            history = {"seen": seen, "accepted": acc, "rejected": rej}
            r = client.post("/feed/next", json={"search_id": fb["search_id"], "n": N, "history": history,
                                                "feedback_items": acc_items + rej_items})
            data = r.get_json()
            debug = dict(getattr(M["selection"], "last_debug", {}) or {})
            fb["chunks"].append({"chunk": chunk_no, "displayed": data.get("displayed", []), "debug": debug,
                                 "status": r.status_code, "remaining": data.get("remaining"),
                                 "pool_size": data.get("pool_size"), "history_sent": history,
                                 "encode_wait": waited, "encoded_ok": ok})
            json.dump(fb, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            print(f"  {search} {setting} seed {seed} chunk {chunk_no}: status {r.status_code} · "
                  f"{len(data.get('displayed', []))} cards · kept {len(acc)} · rejected {len(rej)} · "
                  f"mode {debug.get('mode')} α {debug.get('alpha')} ranked {len(debug.get('ranked_ids', []))} "
                  f"surprise {len(debug.get('surprise_ids', []))} coverage {debug.get('coverage')} · "
                  f"encode wait {waited} s ok {ok}", flush=True)


if __name__ == "__main__":
    main()
