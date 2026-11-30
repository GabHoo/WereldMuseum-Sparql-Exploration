"""
The objects not judged yet, blind: judging/<search>_to_judge_<round>.txt.
Objects are listed by inventory number in a shuffled order
(random.Random("<search>/<round>")), with the record the judge prompt names
and nothing else (no setting, source, position or score).

    dump_judging2.py <round> <search> [...]
      round first30   every object in the first 30 cards of any run (results/<search>/*_seed*.json)
      round chunk2    every object of every feedback run's chunk 2 (results/<search>/FB_*.json)
      round chunk3    likewise, chunk 3
"""
import glob
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from judgelib import EV, key, new_verdicts, old_verdicts, record_text  # noqa: E402


ROUNDS = ["first30", "chunk2", "chunk3"]


def objects(search, rnd):
    objs = {}
    if rnd == "first30":
        for path in sorted(glob.glob(f"{EV}/results/{search}/*_seed*.json")):
            if os.path.basename(path).startswith("FB_"):
                continue
            for item in json.load(open(path, encoding="utf-8"))["displayed"]:
                objs[key(item)] = item
    else:
        c = int(rnd[-1])
        for path in sorted(glob.glob(f"{EV}/results/{search}/FB_*.json")):
            fb = json.load(open(path, encoding="utf-8"))
            if len(fb["chunks"]) >= c:
                for item in fb["chunks"][c - 1]["displayed"]:
                    objs[key(item)] = item
    return objs


def main():
    rnd = sys.argv[1]
    for search in sys.argv[2:]:
        p = json.load(open(f"{EV}/protocol.json", encoding="utf-8"))["searches"][search]
        # Idempotent: only verdicts of EARLIER rounds count as judged, so re-running a
        # round rewrites the same blind list it produced the first time.
        earlier = ROUNDS[:ROUNDS.index(rnd)]
        judged = set(old_verdicts(search)) | {inv for inv, v in new_verdicts(search).items() if v["round"] in earlier}
        objs = objects(search, rnd)
        todo = sorted(k for k in objs if k not in judged)
        random.Random(f"{search}/{rnd}").shuffle(todo)
        with open(f"{EV}/judging/{search}_to_judge_{rnd}.txt", "w", encoding="utf-8") as f:
            f.write(f"Theme: {p['description']}\nRule: {p['rubric']}\n{len(todo)} objects\n\n")
            for inv in todo:
                f.write(f"## {inv}\n{record_text(objs[inv])}\n\n")
        print(search, rnd, f"{len(objs)} objects shown, {len(objs) - len(todo)} already judged, {len(todo)} to judge")


if __name__ == "__main__":
    main()
