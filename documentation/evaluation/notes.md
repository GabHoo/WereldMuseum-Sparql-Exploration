# Evaluation 2: the evaluator's notes

**Decisions I took** (all also stated in `protocol.json` or the README):
- **B2's regex source is on the main side** (`Source.side = main`). With the default (surprise) side, at s = 0 the regex objects would only have appeared after all of q0.
- **First-evaluation verdicts were mapped onto the new three-way scale:** on → on; `borderline_on` / `borderline_off` → borderline; other listed objects → off. Borderline counts as off, so the first evaluation's "borderline on" calls (e.g. 9 in grafbeelden) now count off in the main numbers and on in the sensitivity range.
- **Feedback seeds:** W0.25 and W0.5 at seeds 1–3; B1 and B2 at seed 1 only.
- **Simulated curator:** borderline cards are neither kept nor rejected; 30 % is rounded half up.
- **The first chunk of the feedback runs** is the cold run's first 30 for seed 1, and the warm run's for seeds 2–3. Chunks 2 and 3 were requested in separate processes from the saved sessions, which is needed to judge in between.
- **Strict place sets** were recomputed with the app (`places.json`). They are identical to the first evaluation's, and all of B1's candidates pass them.

**Findings about the app worth knowing** (not bugs in the evaluation):
1. **The first chunk's near-duplicate filter depends on whether vectors exist yet.**
   - In a cold search the working pool is not yet encoded, so `_duplicate_filter` can only refuse records with identical metadata. On a repeat (or any later search over the same objects) it also refuses cosine > 0.97 neighbours.
   - The same seed and pool therefore give a different first 30: 22–30 cards overlap.
   - The effect on on-theme counts is up to ±6: grafbeelden W0 has 25 strict cold vs 19 on the repeat; initiatie B2 15 vs 19, and its serendipitous count 7 vs 13. Table "Seed 1: cold run vs warm repeat" in `tables/<search>.md`.
   - The main numbers mix seed 1 cold with seeds 2–3 warm (whose vectors were cached from seed 1).
   - With multimodal encoding, which is slower, the first chunk would almost never have vectors.
2. **The identical-metadata duplicate filter changes the first chunk's group shares.**
   - In initiatie, q0's bare "Helmmasker ; initiatiemasker" records are skipped.
   - At s = 0 the first chunk reaches position 62 of the order and shows 7–8 q0 cards instead of ~15. B2 and W0 behave alike.
   - The skipped masks come back in feedback chunks as ranked cards.
3. **grafbeelden W's broader-type alternative hit `ALTERNATIVE_LIMIT` (500 objects)** and contributed almost nothing on-theme.

**Incidents:**
- **A re-run of `dump_judging2.py` overwrote the three rounds' blind lists** with empty ones, because all objects had been judged by then. I made the script idempotent (it now excludes only verdicts of earlier rounds) and regenerated the lists. They match the verdict files object for object and in the same order.
- **Commit 27be7cf landed at 18:41, during the feedback runs.** It changed only `documentation/README.md` and the figures; the code is identical to 9428212, and the working tree stayed clean. I made no changes in the repo.
- **The endpoint was likely warm for some "cold" runs.** A development test at about 18:10 (`scratchpad/e2e_text.py`) had already sent `amuletten, Suriname` at s = 0.5 and `grafbeelden, Ghana, begrafenis, rouw` at s = 0 and 0.5. The first evaluation (30 Nov, ~16:00) had sent the original keywords' q0 and alternatives. So T0.5 in amuletten and all W runs in grafbeelden were probably endpoint-warm.
- **`hekserij` and `mannenhuis`:** in initiatie *mannenhuis* matched no thesaurus concept and is used only as a word, as designed. For amuletten, the theme words added four types with no Suriname objects (q0 unchanged) and seven context concepts.
- **No query failed or timed out.**

**Human check:**
- 41 of the 60 verdicts in the key come from the first evaluation, 19 from this one.
- The amuletten sample is 18 on / 1 off / 1 borderline, because most amuletten objects shown are on. A human check of the off calls would need a sample stratified by verdict.

**Data and scripts.** All are under `/private/tmp/claude-502/-Users-gabriel-hoogerwerfvu-nl-Pictures-MuseumHackaton/c42098cf-25c4-4645-8182-fc6f0d04e9d9/scratchpad/evaluation2/`. A `__pycache__/` folder of the local helper there is harmless.
- **Protocol and setup:** `protocol.json` (written before any run); `evalenv.py`, `run_eval2.py`, `run2.sh`, `feedback.py`, `judgelib.py`, `dump_judging2.py`, `reach2.py`, `analyze2.py`, `extra_reach.py`, `make_human_check.py`, `probe_config.py`.
- **Runs, per search (`results/<search>/`):**
  - `<setting>_seed<k>_<cold|warmrepeat|warm>.json`: response, working pool, full order, candidate list with group, r, z, timings;
  - `FB_<setting>_seed<k>.json`: three chunks, the history sent, `last_debug`;
  - `places.json` and `metrics2.json`.
- **Cross-search results:** `results/extra_reach.json`.
- **Judging (`judging/`):**
  - `<search>.json`: every verdict with its reason and origin;
  - `<search>_to_judge_<round>.txt`: the blind lists;
  - `<search>_<round>_verdicts.jsonl`: the new verdicts.
- **Tables:** `tables/<search>.md` (all tables, per-run rows, cold-vs-repeat check, routes, every serendipitous object), `tables/summary.md`, `tables/routes_compact.md`.
- **Human check:** `human_check.csv`, `human_check_key.json`.
- **Logs and sessions:** `run_output.txt`, `feedback_output.txt`, `runs.log` (the app's run log), `sessions/` (the saved sessions).
