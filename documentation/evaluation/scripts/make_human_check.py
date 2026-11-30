"""
human_check.csv: 60 objects (20 per search) for a human to judge against the
same rubric, stratified over settings; human_check_key.json: the judge's
verdicts for them (kept apart, so the CSV is blind).

Strata per search: the seven settings' first 30 cards (B1, B2, T0.5, W0, W0.25,
W0.5, W1) and an eighth, "feedback" (the cards of chunks 2-3 of every feedback
run). Every object is assigned to ONE stratum, drawn at random among those that
showed it, so no object is picked twice. Then, with random.Random(2026), the
strata take turns (in a shuffled order) drawing one object each until 20 are
drawn. Rows are shuffled within each search. No setting, source, score or
verdict is in the CSV.
"""
import csv
import glob
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from judgelib import EV, key  # noqa: E402

PROTOCOL = json.load(open(f"{EV}/protocol.json", encoding="utf-8"))
STRATA = ["B1", "B2", "T0.5", "W0", "W0.25", "W0.5", "W1", "feedback"]
rng = random.Random(2026)
rows, key_out = [], {}
for search, p in PROTOCOL["searches"].items():
    verdicts = json.load(open(f"{EV}/judging/{search}.json", encoding="utf-8"))["verdicts"]
    shown = {}   # inv -> (item, set of strata)
    for path in sorted(glob.glob(f"{EV}/results/{search}/*_seed*.json")):
        if os.path.basename(path).startswith("FB_"):
            continue
        setting = os.path.basename(path).split("_seed")[0]
        for it in json.load(open(path, encoding="utf-8"))["displayed"]:
            shown.setdefault(key(it), [it, set()])[1].add(setting)
    for path in sorted(glob.glob(f"{EV}/results/{search}/FB_*.json")):
        for ch in json.load(open(path, encoding="utf-8"))["chunks"][1:]:
            for it in ch["displayed"]:
                shown.setdefault(key(it), [it, set()])[1].add("feedback")
    pools = {s: [] for s in STRATA}
    for inv in sorted(shown):
        it, strata = shown[inv]
        pools[rng.choice(sorted(strata))].append(inv)
    for s in pools:
        rng.shuffle(pools[s])
    order = STRATA[:]
    rng.shuffle(order)
    picked = []
    while len(picked) < 20 and any(pools.values()):
        for s in order:
            if len(picked) < 20 and pools[s]:
                picked.append((pools[s].pop(), s))
    rng.shuffle(picked)
    for inv, stratum in picked:
        it = shown[inv][0]
        pr = it["properties"]
        desc = "\n".join(pr.get("description") or [])
        rows.append({"search": search, "theme": p["description"], "rubric": p["rubric"], "inventory_number": inv,
                     "title": pr.get("title") or "", "type": "; ".join(pr.get("type") or []),
                     "intended_use": pr.get("intended_use") or "", "place": "; ".join(pr.get("place") or []),
                     "material": "; ".join(pr.get("material") or []),
                     "description": desc[:1500] + (" […]" if len(desc) > 1500 else ""), "verdict": ""})
        key_out[f"{search}/{inv}"] = {"search": search, "inventory_number": inv, "stratum": stratum, **verdicts[inv]}
with open(f"{EV}/human_check.csv", "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
json.dump(key_out, open(f"{EV}/human_check_key.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
from collections import Counter
print(len(rows), "rows;", Counter(v["search"] for v in key_out.values()))
print("strata:", Counter((v["search"], v["stratum"]) for v in key_out.values()))
print("verdicts:", Counter((v["search"], v["verdict"]) for v in key_out.values()))
print("by:", Counter(v["by"] for v in key_out.values()))
