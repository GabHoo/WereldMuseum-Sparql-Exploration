"""Of each setting's serendipitous objects (on-theme, not in B1), how many B2's
candidates also contain (the regex baseline could show them), and the union over
seeds and feedback chunks. Writes results/extra_reach.json. No network."""
import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from judgelib import key
EV = os.path.dirname(os.path.abspath(__file__))
out = {}
for s in ["amuletten", "grafbeelden", "initiatie"]:
    V = json.load(open(f"{EV}/judging/{s}.json"))["verdicts"]
    pl = set(json.load(open(f"{EV}/results/{s}/places.json"))["places"])
    b1 = set(json.load(open(f"{EV}/results/{s}/B1_seed1_cold.json"))["order"])
    b2 = set(json.load(open(f"{EV}/results/{s}/B2_seed1_cold.json"))["order"])
    out[s] = {}
    for st in ["B2", "T0.5", "W0", "W0.25", "W0.5", "W1"]:
        runs = [f"{st}_seed1_cold"] if st == "B2" else [f"{st}_seed1_cold", f"{st}_seed2_warm", f"{st}_seed3_warm"]
        ser_s, ser_t = set(), set()
        for n in runs:
            for it in json.load(open(f"{EV}/results/{s}/{n}.json"))["displayed"]:
                if V[key(it)]["verdict"] == "on" and it["id"] not in b1:
                    ser_t.add(it["id"])
                    if pl & set(it["properties"].get("place_uris") or []):
                        ser_s.add(it["id"])
        fb = set()
        if st in ("B2", "W0.25", "W0.5"):
            for seed in ([1] if st == "B2" else [1, 2, 3]):
                f = json.load(open(f"{EV}/results/{s}/FB_{st}_seed{seed}.json"))
                for ch in f["chunks"]:
                    for it in ch["displayed"]:
                        if V[key(it)]["verdict"] == "on" and it["id"] not in b1 and pl & set(it["properties"].get("place_uris") or []):
                            fb.add(it["id"])
        out[s][st] = {"first30_union_ser_strict": len(ser_s), "of_which_in_B2_reach": len(ser_s & b2),
                      "first30_union_ser_theme": len(ser_t), "theme_in_B2_reach": len(ser_t & b2),
                      "with_feedback_union_ser_strict": len(fb | ser_s) if fb else None,
                      "with_feedback_in_B2_reach": len((fb | ser_s) & b2) if fb else None}
        print(s, st, out[s][st])
json.dump(out, open(f"{EV}/results/extra_reach.json", "w"), indent=1)
