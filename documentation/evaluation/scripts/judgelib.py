"""
Shared judging helpers (no network, no repo imports).

Verdicts per search live in judging/<search>.json:
  {"verdicts": {inv: {"verdict": "on"|"off"|"borderline", "reason": str, "by": "evaluation1"|"evaluation2", "round": str}}}
built by build_judging() from
  - the first evaluation (../evaluation/judging/<search>.json + the object list of <search>_to_judge.txt):
      in "on" -> on; in borderline_on / borderline_off -> borderline; every other listed object -> off;
      the reason is the first evaluation's note where it has one;
  - this evaluation's verdict files judging/<search>_<round>_verdicts.jsonl (one JSON object per line:
      {"inv", "verdict", "reason"}), written while judging the blind lists judging/<search>_to_judge_<round>.txt.
"""
import glob
import json
import os
import re

EV = os.path.dirname(os.path.abspath(__file__))
OLD = os.path.join(os.path.dirname(EV), "evaluation")


def key(item):
    p = item.get("properties", {})
    return p.get("inventory_number") or item["id"].rsplit("/", 1)[-1]


def old_verdicts(search):
    j = json.load(open(f"{OLD}/judging/{search}.json", encoding="utf-8"))
    listed = re.findall(r"^## (\S+)", open(f"{OLD}/judging/{search}_to_judge.txt", encoding="utf-8").read(), re.M)
    on, notes = set(j["on"]), j.get("notes", {})
    border = set(j.get("borderline_on", [])) | set(j.get("borderline_off", []))
    out = {}
    for inv in listed:
        verdict = "borderline" if inv in border else ("on" if inv in on else "off")
        reason = notes.get(inv) or ("judged on in the first evaluation (no note)" if verdict == "on"
                                    else "judged off in the first evaluation (no note)")
        out[inv] = {"verdict": verdict, "reason": reason, "by": "evaluation1", "round": "evaluation1"}
    return out


def new_verdicts(search):
    out = {}
    for path in sorted(glob.glob(f"{EV}/judging/{search}_*_verdicts.jsonl")):
        rnd = os.path.basename(path)[len(search) + 1:-len("_verdicts.jsonl")]
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            d = json.loads(line)
            assert d["verdict"] in ("on", "off", "borderline"), d
            out[d["inv"]] = {"verdict": d["verdict"], "reason": d["reason"], "by": "evaluation2", "round": rnd}
    return out


def build_judging(search):
    v = old_verdicts(search)
    v.update(new_verdicts(search))
    json.dump({"_comment": __doc__, "verdicts": dict(sorted(v.items()))},
              open(f"{EV}/judging/{search}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return v


def record_text(item, limit=1500):
    p = item["properties"]
    desc = "\n".join(p.get("description") or [])
    return (f"title: {p.get('title')}\n"
            f"type: {'; '.join(p.get('type') or [])}\n"
            f"intended use: {p.get('intended_use') or ''}\n"
            f"place: {'; '.join(p.get('place') or [])}\n"
            f"material: {'; '.join(p.get('material') or [])}\n"
            f"date: {'; '.join(p.get('date') or []) if isinstance(p.get('date'), list) else (p.get('date') or '')}\n"
            f"description: {desc[:limit]}{' […]' if len(desc) > limit else ''}")
