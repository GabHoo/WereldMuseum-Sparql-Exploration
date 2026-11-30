# Evaluation 2: protocol, reproduction, limitations

**Start with [summary.md](summary.md).** Then one report per search: [amuletten](report_amuletten.md), [grafbeelden](report_grafbeelden.md), [initiatie](report_initiatie.md). The evaluator's own notes (decisions, incidents, findings about the app) are in [notes.md](notes.md).

| File | What it is |
|---|---|
| `summary.md`, `report_*.md` | the results |
| `protocol.json` | searches, descriptions, rubrics, regexes and theme words, fixed before any run |
| `tables/` | every table, per-run rows, routes, every serendipitous object |
| `judging/` | every verdict with its reason (`<search>.json`), the blind lists and the new verdicts per round |
| `human_check.csv` | 60 objects for a human to judge blind: fill in the `verdict` column (on / off / borderline) |
| `human_check_key.json` | the AI judge's verdicts for those 60. Open it only after the human check |
| `scripts/` | the scripts, for reference (see "How to reproduce") |

The raw runs (responses, sessions, run log; about 150 MB) were not added to the repository.

## What was evaluated

The human-in-the-loop exploration tool (branch `hitl-exploration`, code at commit 9428212). It was evaluated after four changes:
1. `SAMPLING=by_query` as the default;
2. the text query (`TEXT_QUERY=words`);
3. thesaurus themes as the feature "context";
4. surprise cards in the feed after feedback.

The question is what a curator encounters that the plain search hides, and at what cost in precision and time.

## Protocol

**Searches.** The same three searches as the first evaluation, with the same descriptions, rubrics, regexes and strict-place rules, copied verbatim from `../evaluation/protocol.json`:
- *amuletten, Suriname*: protection against evil (Winti);
- *grafbeelden, Ghana*: Akan funerals and mourning;
- *initiatiemaskers, Sepik*: initiation into the men's cult.

**Theme words.** Before any run I chose 2–3 Dutch theme words per search from the descriptions alone, and wrote them with their reasons into `protocol.json`. I did not probe the matcher or the endpoint first.
- amuletten: *bescherming, geesten, hekserij*;
- grafbeelden: *begrafenis, rouw*;
- initiatie: *initiatie, mannenhuis, geestenhuis*.

**Settings.**

| Setting | Keywords | TEXT_QUERY | s | Seeds |
|---|---|---|---|---|
| B1, the plain search | original | off | 0 | 1 |
| B2, the regex baseline | original | off | 0 | 1 |
| T0.5 | original | words | 0.5 | 1–3 |
| W0, W0.25, W0.5, W1 | original + theme words | words | 0 / 0.25 / 0.5 / 1 | 1–3 |

- **B2** is the first evaluation's regex baseline: q0 plus the protocol regex on title or description, constrained to the keywords' places and everything below them (`LIMIT` 1000). It runs through the app's own functions: `_retrieve`, `_build_pool`, `_score_and_sample`, a `SearchSession`, and the strategy's first chunk.
- The regex source is put on the **main side**, like the text query it stands in for. At s = 0, q0 and the regex share the feed 50/50 under `by_query`.

**Environment.** These are set explicitly before `import app`:
- `SAMPLING=by_query`;
- `EMBEDDING=metadata_text`, with `EMBEDDING_VIEW` empty, so the view is "text";
- `SELECTION=rerank`;
- `CHAT_MODEL=` and `PRELOAD_QUERIES=` empty;
- `TEXT_QUERY` set per process;
- log, sessions and image cache in the evaluation directory.

Other notes on the environment:
- The repo's 948 `*.placeholder` markers were copied into `thumbs/`.
- The background thumbnail prefetch was switched off.
- The text model ran one warm-up encode before timing.
- The app runs in-process through Flask's test client, not on a port.
- The curator's own app uses `EMBEDDING=multimodal` (EmbeddingGemma image + text). Encoding 300 objects per search that way is too slow for 50+ runs, so feedback here works on text-only vectors. These come from the same mpnet model as the text score.
- Resolved settings: `WORKING_POOL_SIZE` 300, `POOL_LIMIT` 1000, `ALTERNATIVE_LIMIT` 500, rerank = Rocchio with β 1, γ 0.5 and prior weight 3, near-duplicate threshold 0.97.

**Processes and timing.**
- One fresh process per (search, setting): b1, b2, t, w0, w0.25, w0.5, w1.
- In each process: seed 1 cold, seed 1 again (warm repeat), then seeds 2 and 3.
- The process order is rotated over the searches:
  - amuletten: b1, b2, t, w0, w0.25, w0.5, w1;
  - grafbeelden: reversed;
  - initiatie: starts at w0.
- **Time** is the response's `timings.total`:
  - cold = seed 1 in the fresh process;
  - warm = the mean of the repeat and seeds 2–3 (for B1 and B2, the repeat alone).
- After every search the process waits until the working pool is encoded, untimed, so encoding never competes with the next timed search.

**Feedback simulation.**
- Runs: B1 seed 1, B2 seed 1, and W0.25 and W0.5 at seeds 1–3. Each run has 3 chunks of 30; chunk 1 is the search's first 30.
- After each chunk the simulated curator:
  - keeps every card the judge calls "on" (theme only; place ignored);
  - marks round-half-up(30 %) of the "off" cards not relevant, drawn with `random.Random(seed)`: one generator per run, chunk after chunk, from the off cards in the order shown;
  - neither keeps nor rejects borderline cards.
- Then it calls `POST /feed/next` with n = 30, the full history (seen, accepted, rejected) and `feedback_items`.
- Before chunks 2 and 3 the process waits until the whole working pool is encoded (`MODULES["embedding"].wait(ids, timeout=600)`).
- The judge is needed between chunks, so each chunk is requested in its own process. The process loads the saved session by its `search_id`, as the app does after a restart. `selection.last_debug` (`ranked_ids`, `surprise_ids`) is saved with each chunk.

**The judge.** Objects judged in the first evaluation keep that verdict:
- listed under "on" → on;
- `borderline_on` or `borderline_off` → borderline;
- every other listed object → off.

Every new object was judged by me, one by one, with exactly this prompt:

```
You judge whether a museum object fits a curator's exhibition theme.
Theme: {description}
Rule: {rubric}
Record: title, type, intended use, place, material, date, description (first 1,500 characters)
Judge only from the record: if it says nothing that fits the rule, answer "off",
even if the object might fit.
Answer as JSON: {"verdict": "on" | "off" | "borderline", "reason": "<one sentence, quoting the record>"}
```

- **Blind:** the objects were listed by inventory number in a shuffled order, with no setting, source or score.
- **Rounds:** first 30s, then chunk 2, then chunk 3.
- **Volume:** 324 new verdicts (93 / 98 / 133 per search) on top of 331 reused ones.
- **Borderline** counts as off in every main number; the count with borderline as on is the sensitivity range.

**Measures.**
- **Time:** as above.
- **Shannon:** `modules/retrieval_evaluator/selection_diversity.calculate_selection_diversity`, on its default fields (type, material, place, date, maker, intended use, acquisition, acquired from), on the first 30 and on every feedback chunk. No KL.
- **On-theme:** strict = judged on and one of its place URIs is a place concept of the *original* keywords or below it. Theme-only in parentheses.
- **Serendipitous:** on-theme (strict, and theme-only) and not among B1's candidates, i.e. everything the plain search returns.
- **Mean r:** the mean text relevance (cosine of description vs. record text) of the first 30.
- **Routes:** for every on-theme card of W0.5 seed 1 (first 30 and chunks 2–3):
  - its group;
  - for text-query cards, the words that match its record;
  - its rank within the group by text score z (the order `by_query` uses);
  - its position in the feed;
  - for chunks 2–3, whether it was a ranked or a surprise card.
- **Additionally:** how many of each setting's serendipitous objects B2's candidates also contain (`results/extra_reach.json`).

**Human check.** `human_check.csv` holds 60 objects, 20 per search, stratified over eight strata:
- the seven settings' first 30s;
- "feedback chunks 2–3".

Each object is assigned to one stratum at random among those that showed it; the strata take turns with `random.Random(2026)`. The CSV contains no settings or verdicts. The judge's verdicts, reasons and strata are in `human_check_key.json`.

## How to reproduce

The scripts ran from a temporary folder (`EV` below), next to the first evaluation's folder (`../evaluation/`, whose verdicts `judgelib.py` reuses). Neither folder is kept; `scripts/` here holds copies of the scripts. To rerun, put them in a folder of their own next to a copy of the first evaluation's `judging/` and `protocol.json`.

All paths are under `EV=/private/tmp/claude-502/-Users-gabriel-hoogerwerfvu-nl-Pictures-MuseumHackaton/c42098cf-25c4-4645-8182-fc6f0d04e9d9/scratchpad/evaluation2`. Run from the repo root (`/Users/gabriel.hoogerwerfvu.nl/Pictures/MuseumHackaton`).

```sh
cp .cache/thumbnails/*.placeholder $EV/thumbs/
sh $EV/run2.sh                                                  # 21 processes, ~7 min; results/<search>/*_seed*.json
python3 $EV/dump_judging2.py first30 amuletten grafbeelden initiatie   # blind lists judging/<search>_to_judge_first30.txt
#   judge → judging/<search>_first30_verdicts.jsonl  ({"inv","verdict","reason"} per line)
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python $EV/feedback.py 2 amuletten grafbeelden initiatie   # results/<search>/FB_*.json
python3 $EV/dump_judging2.py chunk2 amuletten grafbeelden initiatie    # judge → *_chunk2_verdicts.jsonl
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python $EV/feedback.py 3 amuletten grafbeelden initiatie
python3 $EV/dump_judging2.py chunk3 amuletten grafbeelden initiatie    # judge → *_chunk3_verdicts.jsonl
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python $EV/reach2.py         # results/<search>/places.json (strict-place sets)
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python $EV/analyze2.py       # judging/<search>.json, results/<search>/metrics2.json, tables/*.md
python3 $EV/extra_reach.py                                       # results/extra_reach.json
python3 $EV/make_human_check.py                                  # human_check.csv, human_check_key.json
```

The scripts and what each was adapted from:

| Script | Adapted from | What it does |
|---|---|---|
| `evalenv.py` | `../evaluation/evalenv.py` | in-process app with the overrides |
| `run_eval2.py` | `../evaluation/run_eval.py` | the runs |
| `feedback.py` | new | the simulated curator |
| `judgelib.py` | new | verdict reuse and merging |
| `dump_judging2.py` | `../evaluation/dump_judging.py` | blind lists; idempotent per round |
| `reach2.py` | `../evaluation/reach.py` | strict-place sets |
| `analyze2.py` | `../evaluation/analyze.py` | measures and tables |
| `extra_reach.py` | new | B2-reach comparison |
| `make_human_check.py` | new | human-check sample |
| `probe_config.py` | new | prints resolved settings; no secrets |

## Limitations

- **One AI judge.** Every verdict, old and new, comes from an AI model, and I judged the new objects myself. The first evaluation judged from 700-character dumps (reading full descriptions where they were cut); this one uses the first 1,500 characters. This makes a few calls inconsistent across rounds: kente cloths were "on, generous" there and are borderline here; new kente records whose funeral mention falls beyond 1,500 characters are off. The human check exists to measure this.
- **Text vectors, not multimodal.** Feedback acts on `metadata_text` vectors, which are the same mpnet space as the text score. With the curator's multimodal vectors, kept objects could pull in look-alikes that the text does not reveal, and encoding would be slower. Neither is measured here.
- **3 seeds** for T and W, and **one** for B1 and B2. Seed-to-seed sd is reported. The first chunk also differs between a cold run and its warm repeat (see NOTES), which adds variance the seeds do not capture.
- **The theme words were chosen by the evaluator.** They were chosen from the descriptions and fixed before any run, but a real curator might choose others. W's results depend on them; T0.5 shows the keywords alone.
- **Cold times depend on the endpoint's cache.** The endpoint's own result cache persists across processes. Some queries had been sent earlier the same day by a development test and by the first evaluation, so some "cold" times are endpoint-warm.
- **Small pools.** B1's pools are tiny: 3 objects for grafbeelden, 40 for amuletten. Its feedback chunks run out.
- **A generous amuletten rubric.** It counts every amulet, including Mexican lucky charms, so theme-only counts for the broader-place alternative are generous.
