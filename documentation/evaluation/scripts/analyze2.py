"""
All measures of the second evaluation from the saved runs (results/<search>/*.json),
the feedback runs (results/<search>/FB_*.json), the strict-place sets
(results/<search>/places.json) and the verdicts (judging/<search>.json). No network.
Writes results/<search>/metrics2.json, tables/<search>.md and tables/summary.md.

Usage (from the repo root, so the repo's modules import; no .pyc written):
    PYTHONDONTWRITEBYTECODE=1 .venv/bin/python <this dir>/analyze2.py

Measures
  Shannon        modules/retrieval_evaluator/selection_diversity.calculate_selection_diversity
                 (default fields), on the first 30 cards and on every feedback chunk.
  on-theme       verdict "on" (borderline counts as off); strict = on-theme AND a place URI
                 among the original keywords' place concepts or below them.
  serendipitous  on-theme AND not among B1's candidates (everything the plain search returns).
  lenient        the same counts with "borderline" as on (sensitivity range).
  mean r         mean text relevance (cosine of description vs. record text) of the first 30.
"""
import json
import os
import statistics
import sys
from collections import Counter

EV = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, EV)
sys.path.insert(0, os.getcwd())
from judgelib import build_judging, key  # noqa: E402
from modules.retrieval_evaluator.selection_diversity import calculate_selection_diversity  # noqa: E402
from modules.words import word_matcher  # noqa: E402

PROTOCOL = json.load(open(f"{EV}/protocol.json", encoding="utf-8"))
SEARCHES = list(PROTOCOL["searches"])
ORDER = ["B1", "B2", "T0.5", "W0", "W0.25", "W0.5", "W1"]


def spec(setting):
    if setting in ("B1", "B2"):
        return {"runs": [f"{setting}_seed1_cold"], "cold": f"{setting}_seed1_cold", "warm": [f"{setting}_seed1_warm"]}
    return {"runs": [f"{setting}_seed1_cold", f"{setting}_seed2_warm", f"{setting}_seed3_warm"],
            "cold": f"{setting}_seed1_cold",
            "warm": [f"{setting}_seed1_warmrepeat", f"{setting}_seed2_warm", f"{setting}_seed3_warm"]}


def load(search, name):
    path = f"{EV}/results/{search}/{name}.json"
    return json.load(open(path, encoding="utf-8")) if os.path.exists(path) else None


def mean_sd(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return (None, None)
    return (statistics.mean(xs), statistics.stdev(xs) if len(xs) > 1 else 0.0)


def fmt(ms, d=1, sd=True):
    m, s = ms
    if m is None:
        return "—"
    return f"{m:.{d}f} ± {s:.{d}f}" if sd and s is not None and s > 0 else (f"{m:.{d}f}" if not sd or s is None else f"{m:.{d}f} ± 0")


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


class Search:
    def __init__(self, search):
        self.search = search
        self.p = PROTOCOL["searches"][search]
        self.verdicts = json.load(open(f"{EV}/judging/{search}.json", encoding="utf-8"))["verdicts"]
        self.places = set(json.load(open(f"{EV}/results/{search}/places.json", encoding="utf-8"))["places"])
        b1 = load(search, "B1_seed1_cold")
        self.b1_ids = set(b1["order"])

    def v(self, item):
        return self.verdicts[key(item)]["verdict"]

    def in_place(self, item):
        return bool(self.places & set(item["properties"].get("place_uris") or []))

    def counts(self, items):
        out = Counter()
        for it in items:
            vd, place, new = self.v(it), self.in_place(it), it["id"] not in self.b1_ids
            for lenient in (False, True):
                ok = vd == "on" or (lenient and vd == "borderline")
                sfx = "_len" if lenient else ""
                out["theme" + sfx] += ok
                out["strict" + sfx] += ok and place
                out["ser_theme" + sfx] += ok and new
                out["ser_strict" + sfx] += ok and place and new
        out["n"] = len(items)
        out["shannon"] = calculate_selection_diversity(items) if items else None
        return out


def run_measures(S, rec):
    first = rec["displayed"]
    c = S.counts(first)
    c["mean_r"] = statistics.mean(i["sampling"]["r"] for i in first) if first else None
    c["groups_first"] = dict(Counter(i["sampling"]["group"] for i in first))
    c["groups_pool"] = dict(Counter(i["sampling"]["group"] for i in rec["working"]))
    return c


def text_words(rec):
    for s in rec["sources"]:
        if s["id"] == "text":
            return s.get("words") or []
    return []


def matched_words(item, words):
    p = item["properties"]
    text = " ".join([p.get("title") or ""] + list(p.get("description") or []))
    return [w for w in words if word_matcher(w)(text)]


def group_label(rec, group):
    for s in rec["sources"]:
        if s["id"] == group:
            if group == "q0":
                return "your search"
            if group == "text":
                return "text query"
            return s["label"]
    return group


def analyse(search):
    S = Search(search)
    out = {"search": search, "settings": {}, "feedback": {}, "checks": {}}
    for setting in ORDER:
        sp = spec(setting)
        runs = {n: load(search, n) for n in set(sp["runs"] + sp["warm"] + [sp["cold"]])}
        ms = [run_measures(S, runs[n]) for n in sp["runs"]]
        agg = {k: mean_sd([m[k] for m in ms]) for k in
               ("n", "shannon", "theme", "strict", "ser_theme", "ser_strict", "theme_len", "strict_len",
                "ser_theme_len", "ser_strict_len", "mean_r")}
        agg["cold"] = runs[sp["cold"]]["timings"]["total"]
        agg["cold_laps"] = runs[sp["cold"]]["timings"]
        agg["warm"] = mean_sd([runs[n]["timings"]["total"] for n in sp["warm"]])
        agg["proc_started"] = runs[sp["cold"]]["started_at"]
        rec0 = runs[sp["cold"]]
        agg["keywords"] = rec0["keywords"]
        agg["concepts"] = [(c["label"], c["feature"]) for c in rec0["concepts"]]
        agg["candidates"] = rec0["candidates"]
        srcs = []
        for s in rec0["sources"]:
            srcs.append({"id": s["id"], "label": s["label"], "found": s["found"], "candidates": s["candidates"],
                         "words": s.get("words"), "constraints": [c["label"] for c in s.get("concepts") or []]
                         if s["id"] == "text" else None,
                         "in_pool": statistics.mean(m["groups_pool"].get(s["id"], 0) for m in ms),
                         "in_first": statistics.mean(m["groups_first"].get(s["id"], 0) for m in ms)})
        agg["sources"] = srcs
        agg["per_run"] = [{"run": n, **{k: m[k] for k in ("shannon", "theme", "strict", "ser_theme", "ser_strict",
                                                            "theme_len", "strict_len", "mean_r", "groups_first")}}
                          for n, m in zip(sp["runs"], ms)]
        if setting == "B2":
            agg["regex"] = rec0["regex"]
            agg["regex_found"] = rec0["regex_found"]
            agg["regex_new"] = rec0["regex_new"]
            agg["regex_limit_hit"] = rec0["regex_limit_hit"]
        q0_ids = {c["id"] for c in rec0["candidate_list"] if c["group"] == "q0"}
        agg["q0_candidates_vs_B1"] = {"same": q0_ids == S.b1_ids, "extra": len(q0_ids - S.b1_ids),
                                      "missing": len(S.b1_ids - q0_ids)}
        out["settings"][setting] = agg
        # determinism: seed 1 cold vs warm repeat
        rep = runs.get(sp["warm"][0])
        cw = S.counts(rep["displayed"])
        out["checks"][setting] = {"first30_same_order": [i["id"] for i in rec0["displayed"]] == [i["id"] for i in rep["displayed"]],
                                  "first30_overlap": len({i["id"] for i in rec0["displayed"]} & {i["id"] for i in rep["displayed"]}),
                                  "pool_same": [i["id"] for i in rec0["working"]] == [i["id"] for i in rep["working"]],
                                  "cold_strict_theme": [ms[0]["strict"], ms[0]["theme"]],
                                  "warmrepeat_strict_theme": [cw["strict"], cw["theme"]],
                                  "cold_ser_strict_theme": [ms[0]["ser_strict"], ms[0]["ser_theme"]],
                                  "warmrepeat_ser_strict_theme": [cw["ser_strict"], cw["ser_theme"]]}

    # feedback
    for setting in ("B1", "B2", "W0.25", "W0.5"):
        seeds = [1] if setting in ("B1", "B2") else [1, 2, 3]
        per_seed = []
        for seed in seeds:
            fb = load(search, f"FB_{setting}_seed{seed}")
            chunks = []
            for ch in fb["chunks"]:
                c = S.counts(ch["displayed"])
                dbg = ch.get("debug") or {}
                ranked, surprise = set(dbg.get("ranked_ids") or []), set(dbg.get("surprise_ids") or [])
                c["ranked"] = len(ranked)
                c["surprise"] = len(surprise)
                c["theme_ranked"] = sum(1 for i in ch["displayed"] if i["id"] in ranked and S.v(i) == "on")
                c["theme_surprise"] = sum(1 for i in ch["displayed"] if i["id"] in surprise and S.v(i) == "on")
                c["ser_theme_surprise"] = sum(1 for i in ch["displayed"] if i["id"] in surprise and S.v(i) == "on"
                                              and i["id"] not in S.b1_ids)
                c["alpha"] = dbg.get("alpha")
                chunks.append(c)
            all_items = [i for ch in fb["chunks"] for i in ch["displayed"]]
            tot = S.counts(all_items)
            per_seed.append({"chunks": chunks, "total": tot})
        agg = []
        for ci in range(3):
            row = {}
            for k in ("n", "theme", "strict", "ser_theme", "ser_strict", "theme_len", "strict_len", "ser_strict_len",
                      "ser_theme_len", "shannon", "ranked", "surprise", "theme_ranked", "theme_surprise", "ser_theme_surprise"):
                row[k] = mean_sd([ps["chunks"][ci][k] if ci < len(ps["chunks"]) else None for ps in per_seed])
            agg.append(row)
        tot = {k: mean_sd([ps["total"][k] for ps in per_seed]) for k in
               ("n", "theme", "strict", "ser_theme", "ser_strict", "theme_len", "strict_len", "shannon")}
        out["feedback"][setting] = {"chunks": agg, "total": tot, "seeds": seeds,
                                    "per_seed": [{"chunks": [{k: v for k, v in c.items()} for c in ps["chunks"]]} for ps in per_seed]}

    # routes: W0.5 seed 1
    rec = load(search, "W0.5_seed1_cold")
    fb = load(search, "FB_W0.5_seed1")
    cands = rec["candidate_list"]
    by_group = {}
    for c in cands:
        by_group.setdefault(c["group"], []).append(c)
    rank = {}
    for g, cs in by_group.items():
        for r_, c in enumerate(sorted(cs, key=lambda c: -c["z"]), 1):
            rank[c["id"]] = (r_, len(cs))
    words = text_words(rec)
    routes = []
    for ci, ch in enumerate(fb["chunks"], 1):
        dbg = ch.get("debug") or {}
        ranked, surprise = set(dbg.get("ranked_ids") or []), set(dbg.get("surprise_ids") or [])
        for pos, it in enumerate(ch["displayed"], 1):
            vd = S.v(it)
            if vd != "on":
                continue
            g = it["sampling"]["group"]
            r_, n_ = rank[it["id"]]
            label = group_label(rec, g)
            if g == "text":
                mw = matched_words(it, words)
                label = f"text query (words: {', '.join(mw) if mw else '—'})"
            kind = "" if ci == 1 else (" · ranked card" if it["id"] in ranked else (" · surprise card" if it["id"] in surprise else " · ?"))
            card = (ci - 1) * 30 + pos
            routes.append({"chunk": ci, "card": card, "inv": key(it), "title": it["title"], "group": g, "label": label,
                           "rank": r_, "of": n_, "strict": S.in_place(it), "new": it["id"] not in S.b1_ids,
                           "kind": kind.strip(" ·"),
                           "line": f"card {card} · {label} · {ordinal(r_)} of {n_} by text score{kind}"
                                   f" · {key(it)} {it['title'][:60]}{'' if S.in_place(it) else ' (outside the searched place)'}"
                                   f"{'' if it['id'] not in S.b1_ids else ' (also in B1)'}"})
    out["routes"] = routes

    # serendipitous examples: on-theme, not in B1, shown in T or W (first 30 or feedback chunks)
    seen = {}
    for setting in ("W0.5", "W0.25", "W0", "W1", "T0.5"):
        for n in spec(setting)["runs"]:
            r = load(search, n)
            for pos, it in enumerate(r["displayed"], 1):
                e = seen.setdefault(it["id"], {"item": it, "where": [], "recs": {}})
                e["where"].append(f"{setting}/{n.split('_')[1]} first 30")
                e["recs"].setdefault(setting, (r, it))
    for setting in ("W0.25", "W0.5"):
        for seed in (1, 2, 3):
            f = load(search, f"FB_{setting}_seed{seed}")
            rr = load(search, f["run"])
            for ci, ch in enumerate(f["chunks"][1:], 2):
                for it in ch["displayed"]:
                    e = seen.setdefault(it["id"], {"item": it, "where": [], "recs": {}})
                    e["where"].append(f"{setting}/seed{seed} chunk {ci}")
                    e["recs"].setdefault(setting, (rr, it))
    ex = []
    for iid, e in seen.items():
        it = e["item"]
        if S.v(it) != "on" or iid in S.b1_ids:
            continue
        labels = []
        for setting, (rr, it2) in e["recs"].items():
            g = it2["sampling"]["group"]
            label = group_label(rr, g)
            if g == "text":
                label = f"text query (words: {', '.join(matched_words(it2, text_words(rr))) or '—'})"
            labels.append(f"{setting}: {label}")
        label = "; ".join(dict.fromkeys(labels))
        g = it["sampling"]["group"]
        p = it["properties"]
        ex.append({"inv": key(it), "title": it["title"], "type": "; ".join(p.get("type") or []) or "(none)",
                   "use": p.get("intended_use") or "", "place": "; ".join(p.get("place") or []), "strict": S.in_place(it),
                   "found_by": label, "group": g, "n_shown": len(e["where"]), "where": sorted(set(e["where"])),
                   "reason": S.verdicts[key(it)]["reason"]})
    ex.sort(key=lambda d: (not d["strict"], -d["n_shown"]))
    out["examples"] = ex
    out["b1_candidates"] = len(S.b1_ids)
    return out


# ── Tables ─────────────────────────────────────────────────────────────────────

def main_table(m):
    rows = ["| Setting | Time cold / warm (s) | Shannon (first 30) | On-theme strict (theme) | Serendipitous strict (theme) | Mean r |",
            "|---|---|---|---|---|---|"]
    for s in ORDER:
        a = m["settings"][s]
        one = s in ("B1", "B2")
        n = a["n"][0]
        nn = "" if n == 30 else f" (of {n:.0f} cards)"
        rows.append(f"| {s}{nn} | {a['cold']:.2f} / {fmt(a['warm'], 2, not one)} | {fmt(a['shannon'], 2, not one)} | "
                    f"{fmt(a['strict'], 1, not one)} ({fmt(a['theme'], 1, not one)}) | "
                    f"{fmt(a['ser_strict'], 1, not one)} ({fmt(a['ser_theme'], 1, not one)}) | {fmt(a['mean_r'], 3, not one)} |")
    return "\n".join(rows)


def sensitivity_table(m):
    rows = ["| Setting | On-theme strict (theme): borderline off → on | Serendipitous strict (theme): borderline off → on |",
            "|---|---|---|"]
    for s in ORDER:
        a = m["settings"][s]
        one = s in ("B1", "B2")
        f = lambda k: fmt(a[k], 1, False)
        rows.append(f"| {s} | {f('strict')} → {f('strict_len')} ({f('theme')} → {f('theme_len')}) | "
                    f"{f('ser_strict')} → {f('ser_strict_len')} ({f('ser_theme')} → {f('ser_theme_len')}) |")
    return "\n".join(rows)


def sources_table(m):
    rows = ["| Setting | Source | Found | Candidates | In pool (mean) | In first 30 (mean) |", "|---|---|---|---|---|---|"]
    for s in ORDER:
        for src in m["settings"][s]["sources"]:
            label = src["label"]
            rows.append(f"| {s} | {label} | {src['found']} | {src['candidates']} | {src['in_pool']:.1f} | {src['in_first']:.1f} |")
    return "\n".join(rows)


def feedback_table(m):
    rows = ["| Setting | Chunk | Cards | On-theme strict (theme) | Serendipitous strict (theme) | Shannon | Ranked / surprise cards | On-theme among ranked / surprise |",
            "|---|---|---|---|---|---|---|---|"]
    for s in ("B1", "B2", "W0.25", "W0.5"):
        f = m["feedback"][s]
        one = len(f["seeds"]) == 1
        for ci, row in enumerate(f["chunks"], 1):
            if row["n"][0] is None:
                continue
            g = lambda k, d=1: fmt(row[k], d, not one)
            rk = "—" if ci == 1 else f"{g('ranked', 1)} / {g('surprise', 1)}"
            th = "—" if ci == 1 else f"{g('theme_ranked')} / {g('theme_surprise')}"
            rows.append(f"| {s}{'' if one else ' (3 seeds)'} | {ci} | {g('n', 0)} | {g('strict')} ({g('theme')}) | "
                        f"{g('ser_strict')} ({g('ser_theme')}) | {g('shannon', 2) if row['n'][0] else '—'} | {rk} | {th} |")
        t = f["total"]
        g = lambda k, d=1: fmt(t[k], d, not one)
        rows.append(f"| {s} | **1–3** | {g('n', 0)} | **{g('strict')} ({g('theme')})** | **{g('ser_strict')} ({g('ser_theme')})** | {g('shannon', 2)} | | |")
    return "\n".join(rows)


def main():
    os.makedirs(f"{EV}/tables", exist_ok=True)
    allm = {}
    for search in SEARCHES:
        build_judging(search)   # judging/<search>.json from evaluation 1 + this evaluation's verdict files
        m = analyse(search)
        allm[search] = m
        json.dump(m, open(f"{EV}/results/{search}/metrics2.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1,
                  default=list)
        md = [f"# {search}", "", f"B1 candidates (the plain search's reach): {m['b1_candidates']}", "",
              "## Main table (first 30 cards; mean ± sd over seeds 1-3 where 3 seeds)", main_table(m), "",
              "## Sensitivity (borderline counted as on)", sensitivity_table(m), "",
              "## Sources", sources_table(m), "",
              "## Feedback", feedback_table(m), "",
              "## Inputs"]
        for s in ORDER:
            a = m["settings"][s]
            md.append(f"- {s}: keywords `{a['keywords']}`; concepts {a['concepts']}; candidates {a['candidates']}; "
                      f"q0 vs B1 {a['q0_candidates_vs_B1']}; cold laps {a['cold_laps']}; process started {a['proc_started']}"
                      + (f"; regex `{a['regex']}` found {a['regex_found']} (new {a['regex_new']}, limit hit {a['regex_limit_hit']})" if s == "B2" else ""))
            for src in a["sources"]:
                if src["id"] == "text":
                    md.append(f"  - text query: words {src['words']}, constraints {src['constraints']}, found {src['found']}")
        md += ["", "## Per run", "| Run | Shannon | strict (theme) | ser. strict (theme) | lenient strict (theme) | mean r | groups in first 30 |",
               "|---|---|---|---|---|---|---|"]
        for s in ORDER:
            for r in m["settings"][s]["per_run"]:
                md.append(f"| {r['run']} | {r['shannon']:.2f} | {r['strict']} ({r['theme']}) | {r.get('ser_strict', '')} | "
                          f"{r['strict_len']} ({r['theme_len']}) | {r['mean_r']:.3f} | {r['groups_first']} |")
        md += ["", "## Seed 1: cold run vs warm repeat (same pool; the first chunk's near-duplicate filter has vectors only on the repeat)",
               "| Setting | Same order | Overlap of first 30 | Pool same | Cold: strict (theme) | Repeat: strict (theme) | Cold ser. strict (theme) | Repeat ser. strict (theme) |",
               "|---|---|---|---|---|---|---|---|"]
        md += [f"| {s} | {c['first30_same_order']} | {c['first30_overlap']} | {c['pool_same']} | {c['cold_strict_theme'][0]} ({c['cold_strict_theme'][1]}) | "
               f"{c['warmrepeat_strict_theme'][0]} ({c['warmrepeat_strict_theme'][1]}) | {c['cold_ser_strict_theme'][0]} ({c['cold_ser_strict_theme'][1]}) | "
               f"{c['warmrepeat_ser_strict_theme'][0]} ({c['warmrepeat_ser_strict_theme'][1]}) |" for s, c in m["checks"].items()]
        md += ["",
               f"## Routes: on-theme cards of W0.5 seed 1 ({len(m['routes'])})"]
        md += [f"- {r['line']}" for r in m["routes"]]
        md += ["", f"## Serendipitous objects seen in T/W runs ({len(m['examples'])}; strict first)"]
        md += [f"- {e['inv']} · {e['title'][:80]} · type {e['type'][:50]} · use {e['use'][:30]} · {e['place'][:30]} · "
               f"strict {e['strict']} · {e['found_by']} · shown {e['n_shown']}× · {e['reason'][:140]}" for e in m["examples"]]
        open(f"{EV}/tables/{search}.md", "w", encoding="utf-8").write("\n".join(md))
    # summary
    rows = ["| Search | Setting | On-theme strict (theme) | Serendipitous strict (theme) | Shannon | Time cold / warm (s) |",
            "|---|---|---|---|---|---|"]
    for search, m in allm.items():
        for s in ORDER:
            a = m["settings"][s]
            one = s in ("B1", "B2")
            rows.append(f"| {search} | {s} | {fmt(a['strict'], 1, not one)} ({fmt(a['theme'], 1, not one)}) | "
                        f"{fmt(a['ser_strict'], 1, not one)} ({fmt(a['ser_theme'], 1, not one)}) | {fmt(a['shannon'], 2, not one)} | "
                        f"{a['cold']:.1f} / {fmt(a['warm'], 1, False)} |")
    rows += ["", "Feedback, chunks 1-3 together (90 cards; B1 fewer):", "",
             "| Search | Setting | Cards | On-theme strict (theme) | Serendipitous strict (theme) |", "|---|---|---|---|---|"]
    for search, m in allm.items():
        for s in ("B1", "B2", "W0.25", "W0.5"):
            t = m["feedback"][s]["total"]
            one = s in ("B1", "B2")
            rows.append(f"| {search} | {s} | {fmt(t['n'], 0, False)} | {fmt(t['strict'], 1, not one)} ({fmt(t['theme'], 1, not one)}) | "
                        f"{fmt(t['ser_strict'], 1, not one)} ({fmt(t['ser_theme'], 1, not one)}) |")
    open(f"{EV}/tables/summary.md", "w", encoding="utf-8").write("\n".join(rows))
    print("\n".join(rows))


if __name__ == "__main__":
    main()
