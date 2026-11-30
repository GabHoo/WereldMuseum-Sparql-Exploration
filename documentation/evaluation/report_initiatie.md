# Evaluation 2: initiatiemaskers (Sepik): initiation into the men's cult

Same environment as the other reports: `SAMPLING=by_query`, `EMBEDDING=metadata_text`, n = 30, one AI judge, borderline counted as off.

## Inputs

| Setting | Keywords | TEXT_QUERY | s |
|---|---|---|---|
| B1, B2 | `initiatiemaskers, Sepik` | off | 0 |
| T0.5 | `initiatiemaskers, Sepik` | words | 0.5 |
| W0 / W0.25 / W0.5 / W1 | `initiatiemaskers, Sepik, initiatie, mannenhuis, geestenhuis` | words | 0 / 0.25 / 0.5 / 1 |

- **Theme words:** *initiatie*, *mannenhuis*, *geestenhuis*.
- **Matched concepts, original keywords:** type *initiatiemaskers*; places *Sepik -gebied*, *Sepik -culturen*, *Sepik-culturen -noordkust oost*.
- **Matched concepts, with theme words:**
  - types: *initiatiemaskers*, *geestenhuizen*, *initiatie-attributen*, *initiatiestaven*, *uitrusting voor initiaties*;
  - the same three places;
  - theme: *initiatie*.
  - *mannenhuis* matched no concept.
  - W's "your search" = B1's 80 objects.
- **Text query:**
  - T0.5: word `initiatiemasker`. Found 90; only 13 new candidates.
  - W: words `initiatiemasker, initiatie, mannenhuis, geestenhuis`. Found 596; 404 new candidates.
  - Constraints in both: the three Sepik places.
- **B2 regex:** `initiatie|inwijding|ingewijd|inwijdeling|novice|noviet|tambaran|geestenhuis|geesthuis|cultushuis|mannenhuis|mannencult`, within the 184 Sepik places. Found 670; 477 new candidates.
- **Alternatives:**
  - T0.5: broader place *Melanesië* (3 levels up, 3 objects); broader type *maskers naar functie* (120).
  - W: broader place *Melanesië* (5); broader type *religieuze bouwwerken, ceremoniële objecten, maskers naar functie, staven (ceremoniële uitrusting), uitrusting voor ceremoniëel en ritueel gebruik* (199).

## Rubric

On-theme if the record (title, type, intended use or description) says the object was made, worn, used or shown in an initiation, or that it belongs to the men's cult or the spirit house (tambaran, geesten-, cultus- or mannenhuis), or it is typed as an initiation mask or initiation attribute. Not on-theme: masks and other objects whose record names only another use (yam cult or yam festival decoration, dance, theatre, trade, souvenir) or no use at all.

Strict = on-theme and produced in the Sepik places or below them.

## Sources per setting

Each cell: found / in working pool / in first 30, mean over seeds.

| Setting | Your search | Text query | Regex | Broader place | Broader type |
|---|---|---|---|---|---|
| B1 | 82 / 80 / 30 | — | — | — | — |
| B2 | 82 / 80 / 8.0 | — | 670 / 220 / 22.0 | — | — |
| T0.5 | 82 / 80 / 6.3 | 90 / 13 / 6.0 | — | 3 / 3 / 3.0 | 120 / 118 / 14.7 |
| W0 | 82 / 80 / 7.3 | 596 / 220 / 22.7 | — | — | — |
| W0.25 | 82 / 80 / 7.0 | 596 / 149 / 12.3 | — | 5 / 5 / 4.0 | 199 / 66 / 6.7 |
| W0.5 | 82 / 74 / 6.7 | 596 / 77 / 11.3 | — | 5 / 5 / 4.0 | 199 / 144 / 8.0 |
| W1 | 82 / 57 / 0 | 596 / 47 / 0 | — | 5 / 5 / 4.0 | 199 / 191 / 26.0 |

**Why "your search" is under-represented at s = 0.** At s = 0, `by_query` places 16 of q0's objects among the first 30 positions. The feed's within-chunk duplicate filter then skips records with identical title, type, material, place, date and maker. Many q0 records are bare "Helmmasker ; initiatiemasker" entries, so the chunk reaches position 62 of the order and shows only 7–8 of them. B2 behaves the same way.

## Main table (first 30 cards)

| Setting | Time cold / warm (s) | Shannon | On-theme strict (theme) | Serendipitous strict (theme) | Mean r |
|---|---|---|---|---|---|
| B1 | 1.16 / 0.30 | 0.99 | 30 (30) | 0 (0) | 0.362 |
| B2 | 3.93 / 0.84 | 1.92 | 15 (15) | 7 (7) | 0.552 |
| T0.5 | 6.08 / 0.74 ± 0.02 | 1.59 ± 0.06 | 12.3 ± 0.6 (15.3 ± 0.6) | 6.0 ± 0 (9.0 ± 0) | 0.462 |
| W0 | 11.01 / 1.15 ± 0.37 | 1.96 ± 0.05 | 17.3 ± 2.9 (17.3 ± 2.9) | 10.0 ± 3.5 (10.0 ± 3.5) | 0.548 |
| W0.25 | 23.15 / 1.09 ± 0.12 | 2.14 ± 0.09 | 9.7 ± 0.6 (13.7 ± 0.6) | 2.7 ± 0.6 (6.7 ± 0.6) | 0.536 |
| W0.5 | 5.37 / 1.29 ± 0.41 | 2.14 ± 0.09 | 9.3 ± 1.2 (13.3 ± 1.2) | 2.7 ± 0.6 (6.7 ± 0.6) | 0.540 |
| W1 | 6.83 / 1.04 ± 0.01 | 1.82 ± 0.02 | 0 (4.0) | 0 (4.0) | 0.555 |

**Sensitivity, borderline counted as on.**

Strict on-theme:
- B2: 15 → 24
- W0: 17.3 → 23.7
- W0.25: 9.7 → 16.0 (theme 13.7 → 20.0)
- W0.5: 9.3 → 15.7

Serendipitous strict:
- B2: 7 → 16
- W0: 10 → 16.3
- W0.25 and W0.5: 2.7 → 9.0

Most borderlines are masks whose only initiation link is the shared Sepik or Abelam boilerplate.

**Cold vs warm repeat (NOTES).** On the warm repeat of seed 1, B2 shows 19 strict and 13 serendipitous (cold: 15 and 7), and W0 shows 18 and 12 (cold: 14 and 6).

**Who paid the cold cost.**
- Process order: w0 → w0.25 → w0.5 → w1 → b1 → b2 → t.
- W0 paid for the W concept lookups, the W "your search" (4.0 s) and the 596-object text query (11.0 s in total).
- W0.25 paid for the broader-type climbs of the four added types (23.2 s).
- T0.5 paid for the original keywords' alternatives (6.1 s).

## Feedback (3 chunks of 30)

B1 and B2: seed 1. W0.25 and W0.5: mean ± sd over seeds 1–3.

| Setting | Chunk | Cards | On-theme strict (theme) | Serendipitous strict (theme) | Shannon | On-theme among ranked / surprise cards |
|---|---|---|---|---|---|---|
| B1 | 1 | 30 | 30 (30) | 0 (0) | 0.99 | — |
| B1 | 2 | 30 | 30 (30) | 0 (0) | 0.77 | 30 of 30 / — |
| B1 | 3 | 20 (pool exhausted) | 20 (20) | 0 (0) | 0.75 | 20 of 20 / — |
| B2 | 1 | 30 | 15 (15) | 7 (7) | 1.92 | — |
| B2 | 2 | 30 | 19 (19) | 9 (9) | 2.06 | 19 of 30 / — |
| B2 | 3 | 30 | 22 (22) | 14 (14) | 1.69 | 22 of 30 / — |
| W0.25 | 1 | 30 | 9.7 ± 0.6 (13.7 ± 0.6) | 2.7 ± 0.6 (6.7 ± 0.6) | 2.14 ± 0.09 | — |
| W0.25 | 2 | 30 | 20.7 ± 2.5 (21.7 ± 2.5) | 10.7 ± 2.5 (11.7 ± 2.5) | 2.20 ± 0.13 | 16.7 of 22.3 / 5.0 of 7.7 |
| W0.25 | 3 | 30 | 18.7 ± 0.6 (18.7 ± 0.6) | 11.0 ± 1.0 (11.0 ± 1.0) | 1.97 ± 0.06 | 13.3 of 22.3 / 5.3 of 7.7 |
| W0.5 | 1 | 30 | 9.3 ± 1.2 (13.3 ± 1.2) | 2.7 ± 0.6 (6.7 ± 0.6) | 2.14 ± 0.09 | — |
| W0.5 | 2 | 30 | 11.3 ± 1.5 (12.3 ± 1.5) | 1.7 ± 0.6 (2.7 ± 0.6) | 1.93 ± 0.10 | 11.0 of 15 / 1.3 of 15 |
| W0.5 | 3 | 30 | 10.7 ± 1.5 (10.7 ± 1.5) | 4.0 ± 1.0 (4.0 ± 1.0) | 1.87 ± 0.03 | 9.0 of 15 / 1.7 of 15 |

Chunks 1–3 together:

| Setting | Cards | On-theme strict (theme) | Serendipitous strict (theme) | Shannon |
|---|---|---|---|---|
| B1 | 80 | 80 (80) | 0 (0) | 0.91 |
| B2 | 90 | 56 (56) | 30 (30) | 2.08 |
| W0.25 | 90 | 49.0 ± 3.6 (54.0 ± 3.6) | 24.3 ± 4.0 (29.3 ± 4.0) | 2.23 |
| W0.5 | 90 | 31.3 ± 2.1 (36.3 ± 2.1) | 8.3 ± 0.6 (13.3 ± 0.6) | 2.18 |

## Routes: every on-theme card of W0.5 seed 1

- **Count:** 37 on-theme cards in 90.
  - By group: your search 24 (all in B1, mostly helmet masks), text query 8, broader place 5 (Melanesia, not Sepik).
  - 32 are strict; 8 are serendipitous strict, all from the text query.
  - In chunks 2–3: 22 ranked cards, 3 surprise cards.

- card 1 · broader place (Melanesië) · 1st of 5 by text score · WM-76691 Dansmasker (not Sepik)
- card 3 · your search · 1st of 80 · WM-55508 Initiatie-masker (also in B1)
- card 9 · broader place · 2nd of 5 · WM-71734 Tubuan-masker (not Sepik)
- card 10 · your search · 2nd of 80 · WM-52541 didagur (also in B1)
- card 12 · broader place · 3rd of 5 · WM-71735 dukduk (not Sepik)
- card 16 · your search · 3rd of 80 · WM-50525 Helmmasker ; initiatiemasker (also in B1)
- card 18 · your search · 4th of 80 · WM-52538 Helmmasker ; initiatiemasker (also in B1)
- card 22 · text query (words: initiatie) · 10th of 404 · RV-6000-130 Dierfiguur: een varaan
- card 24 · broader place · 4th of 5 · RV-4247-118 Houten initiatiestok (not Sepik)
- card 26 · your search · 5th of 80 · WM-50530 Helmmasker ; initiatiemasker (also in B1)
- card 27 · your search · 6th of 80 · WM-54270 Helmmasker ; initiatiemasker (also in B1)
- card 29 · text query (words: initiatie, mannenhuis) · 12th of 404 · RV-5002-15 Voorouderhoofd
- card 31 · your search · 56th of 80 · ranked card · WM-52622 Helmmasker ; initiatiemasker (also in B1)
- card 32 · your search · 68th of 80 · ranked card · TM-6424-21 Gevlochten stulpmasker (also in B1)
- card 33 · broader place · 5th of 5 · ranked card · RV-4247-117 Houten initiatiestok (not Sepik)
- card 34 · text query (words: initiatiemasker, initiatie) · 47th of 404 · ranked card · TM-2670-623 Initiatiemasker in de vorm van een mensengelaat…
- card 35 · your search · 60th of 80 · ranked card · WM-49812 Helmmasker ; initiatiemasker (also in B1)
- card 36 · your search · 37th of 80 · ranked card · WM-53063 Helmmasker ; initiatiemasker (also in B1)
- card 44 · your search · 7th of 80 · ranked card · WM-54272 Helmmasker ; initiatiemasker (also in B1)
- card 45 · your search · 15th of 80 · ranked card · WM-50529 Helmmasker ; initiatiemasker (also in B1)
- card 46 · your search · 39th of 80 · ranked card · WM-53074 Helmmasker ; initiatiemasker (also in B1)
- card 48 · your search · 69th of 80 · ranked card · WM-53057 Helmmasker ; initiatiemasker (also in B1)
- card 50 · text query (words: initiatie) · 16th of 404 · surprise card · RV-6000-40 Ceremoniële dolk
- card 54 · your search · 14th of 80 · ranked card · WM-51850 Helmmasker (also in B1)
- card 56 · your search · 43rd of 80 · ranked card · WM-53054 Helmmasker ; initiatiemasker (also in B1)
- card 59 · your search · 13th of 80 · ranked card · WM-51794 Helmmasker ; initiatiemasker (also in B1)
- card 61 · your search · 52nd of 80 · ranked card · WM-53107 Helmmasker ; initiatiemasker (also in B1)
- card 65 · your search · 16th of 80 · ranked card · WM-50536 Helmmasker ; initiatiemasker (also in B1)
- card 70 · text query (words: initiatie) · 31st of 404 · surprise card · RV-6000-129 Dierenfiguur: python
- card 72 · text query (words: initiatiemasker, initiatie) · 51st of 404 · ranked card · TM-2670-622 Initiatiemasker in de vorm van een mensengelaat…
- card 79 · your search · 8th of 80 · ranked card · WM-52539 Helmmasker ; initiatiemasker (also in B1)
- card 80 · your search · 44th of 80 · ranked card · WM-52613 Helmmasker ; initiatiemasker (also in B1)
- card 83 · your search · 40th of 80 · ranked card · WM-53075 Helmmasker ; initiatiemasker (also in B1)
- card 84 · your search · 70th of 80 · ranked card · WM-53053 Helmmasker ; initiatiemasker (also in B1)
- card 85 · your search · 36th of 80 · ranked card · WM-53103 Helmmasker ; initiatiemasker (also in B1)
- card 89 · text query (words: initiatiemasker, initiatie) · 68th of 404 · ranked card · TM-2670-245 Initiatiemasker
- card 90 · text query (words: initiatie) · 17th of 404 · surprise card · RV-6000-37 Ceremoniële dolk

## Serendipitous objects

| Inv. nr | Title | Type | How it was found |
|---|---|---|---|
| RV-5002-15 | Voorouderhoofd (set up in the men's house in an early stage of the initiation) | voorouderbeelden | Text query (initiatie, mannenhuis). In every W0.25 and W0.5 first 30. |
| RV-6000-40 | Ceremoniële dolk (stuck in the ground before the central figure of the initiation tableaux) | — | Text query (initiatie). W0.5 seed 1 shows it as a surprise card in chunk 2. |
| TM-2670-624 | Bamboe fluit met houten stop in de vorm van een staande mensfiguur (sacred flute blown at the initiation rites in the men's house) | buisvormige fluiten | Text query (initiatie, mannenhuis). In W0 seeds 2–3, and in W0.25 feedback chunks 2–3. |
| WM-53044 | Trom (drum from the men's house of Chambri) | trommen | Text query (mannenhuis). In W0 and in W0.25 chunk 3. |
| TM-6324-23 | Beschilderde aardewerken kom (food bowls given to the initiands in men's-house rituals) | potten | Text query (mannenhuis). Reached only through feedback: W0.25 seeds 2–3, chunk 3. |

From outside the Sepik, theme only: WM-71734, the Tubuan-masker (Gazelle peninsula, typed *initiatiemaskers*), found by the broader place *Melanesië*.

## Interpretation

- **The plain search is precise but uniform.** B1 is 30 of 30 on-theme, as initiation masks are the core of the theme. But its 80 records are near-identical helmet masks, and diversity is lowest here (0.99).
- **The theme words reach the rest of the initiation, at no loss against the regex.**
  - W0 reaches ancestor heads set up in the men's house, initiation daggers, sacred flutes, a men's-house drum and gable carvings.
  - That is 10 serendipitous strict in the first 30, against B2's 7 (on the warm repeat: 12 vs 13).
  - It uses 3 curator words instead of 12 regex stems, with a lower strict count than B1 (17 vs 30) but much more variety.
  - Again, all of W's in-place finds are within the regex's reach.
- **Surprise costs a lot in this search.**
  - The broader type (religious buildings, ceremonial objects, staffs) brings Sepik dance ornaments, dance staffs and yam masks, which are off-theme by the rubric. At s = 0.25 and 0.5 the first 30 hold only 9–10 strict and 2.7 serendipitous strict.
  - The broader place adds four initiation masks and staffs from elsewhere in Melanesia: theme on, place off.
- **Feedback recovers at s = 0.25.**
  - Chunks 2–3 hold 19–21 strict, about 11 of them serendipitous per chunk.
  - Over 90 cards: 49 strict and 24 serendipitous, close to B2's 56 and 30.
  - At s = 0.5 the ranked half mostly brings back the plain search's helmet masks, and the surprise half follows the sampled order, which is mostly off-theme alternative objects. Serendipity over 90 cards is only 8.3.
- **Time.** The first W searches cost 11 s (s = 0) and 23 s (s = 0.25); warm searches take about 1 s.
- **Where the baselines win.** B1 on precision, B2 on strict counts with feedback.
