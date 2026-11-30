"""
The strict-place sets, per search, saved to results/<search>/places.json:
the ORIGINAL keywords' place concepts and every place below them (the place
block of q0), computed with the app's own matcher and hierarchy. Compared with
the first evaluation's reach.json. Also checks that every B1 candidate passes
the place test (it must: q0 is constrained to these places).
Run from the repository root with PYTHONDONTWRITEBYTECODE=1.
"""
import json
import os
import sys

os.environ["TEXT_QUERY"] = ""
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from evalenv import EV, M  # noqa: E402
from modules.query_generation.concept_query import by_feature  # noqa: E402

PROTOCOL = json.load(open(f"{EV}/protocol.json", encoding="utf-8"))
qg = M["query_generation"]
for search, p in PROTOCOL["searches"].items():
    concepts = qg.concepts(p["keywords"])
    place_concepts = [c for c in concepts if c["feature"] == "place"]
    places = qg._hierarchy.expand(by_feature(concepts)["place"])
    old = json.load(open(f"{os.path.dirname(EV)}/evaluation/results/{search}/reach.json", encoding="utf-8"))
    b1 = json.load(open(f"{EV}/results/{search}/B1_seed1_cold.json", encoding="utf-8"))
    bad = [c["id"] for c in b1["candidate_list"] if not set(c["place_uris"]) & set(places)]
    out = {"place_concepts": place_concepts, "places": places, "same_as_evaluation1": set(places) == set(old["places"]),
           "b1_candidates_failing_place_test": bad}
    json.dump(out, open(f"{EV}/results/{search}/places.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(search, len(places), "places; same as evaluation 1:", out["same_as_evaluation1"],
          "; B1 candidates failing:", len(bad), [c["label"] for c in place_concepts])
