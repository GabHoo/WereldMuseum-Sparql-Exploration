# Evaluation 2: grafbeelden (Ghana): Akan funerals and mourning

Same environment as the other reports: `SAMPLING=by_query`, `EMBEDDING=metadata_text`, n = 30, one AI judge, borderline counted as off.

## Inputs

| Setting | Keywords | TEXT_QUERY | s |
|---|---|---|---|
| B1, B2 | `grafbeelden, Ghana` | off | 0 |
| T0.5 | `grafbeelden, Ghana` | words | 0.5 |
| W0 / W0.25 / W0.5 / W1 | `grafbeelden, Ghana, begrafenis, rouw` | words | 0 / 0.25 / 0.5 / 1 |

- **Theme words:** *begrafenis*, *rouw*.
- **Matched concepts, original keywords:** type *grafbeelden*; places *Ghana*, *Tema -Ghana*, *Koma- Ghana*.
- **Matched concepts, with theme words:**
  - types: *grafbeelden*, *begrafenisvoorbereidende gebouwen*, *rouwlinten*, *rouwjuwelen*, *rouwsluiers*, *rouwkleding*, *rouwbanden*, *begrafenismaskers*, *rouwborden*;
  - the same three places;
  - themes: *uiting van rouw*, *rouwritueel*, *begrafenis*, *tweede begrafenis*.
  - W's "your search" has 4 objects: B1's 3 plus RV-5899-244, a cloth typed *rouwkleding*.
- **Text query:**
  - T0.5: word `grafbeeld`, constraints the three Ghana places. Found 6; 3 new candidates.
  - W: words `grafbeeld, begrafenis, rouw`. Found 89; 48 new candidates.
- **B2 regex:** `begrafenis|begraaf|begraven|(^|[^o])graf|uitvaart|(^|[^v])rouw|overleden|gestorven|dood|dode|herdenk|gedenk`, within Ghana and the 27 places below it. Found 248; 197 candidates.
- **Alternatives:**
  - T0.5: broader place *Afrika, Afrikaans* (3 levels up, 27 objects); broader type *beeldhouwwerken* (3 levels up, 55).
  - W: broader place *Afrika* (32); broader type *funeraire bouwconstructies, beeldhouwwerken naar functie, objectgenres naar vorm, sieraden naar functie, hoofddoeken, kleding +2* (2 levels up). This one returned 500 objects, the `ALTERNATIVE_LIMIT`.

## Rubric

On-theme if the record says the object was made or used for a burial, a funeral, mourning or commemorating the dead: a funerary terracotta head or figure, a grave figure, a coffin, a mourning cloth, a funerary vessel, an object found in or placed on a grave. Not on-theme: other figures (akua'mma fertility figures, gold weights, shrine figures), cloths and vessels without a stated funerary use, terracottas whose use is unknown.

Strict = on-theme and produced in Ghana, Tema-Ghana or Koma-Ghana, or a place below them.

## Sources per setting

Each cell: found / in working pool / in first 30, mean over seeds.

| Setting | Your search | Text query | Regex | Broader place | Broader type |
|---|---|---|---|---|---|
| B1 | 3 / 3 / 3 | — | — | — | — |
| B2 | 3 / 3 / 2 | — | 248 / 197 / 28 | — | — |
| T0.5 | 3 / 3 / 2.0 | 6 / 3 / 2.3 | — | 27 / 25 / 11.3 | 55 / 52 / 14.3 |
| W0 | 4 / 4 / 3.0 | 89 / 48 / 27.0 | — | — | — |
| W0.25 | 4 / 4 / 3.0 | 89 / 48 / 17.7 | — | 32 / 29 / 4.7 | 500 / 219 / 4.7 |
| W0.5 | 4 / 4 / 3.0 | 89 / 48 / 10.3 | — | 32 / 29 / 9.7 | 500 / 219 / 7.0 |
| W1 | 4 / 0 / 0 | 89 / 0 / 0 | — | 32 / 29 / 15.0 | 500 / 271 / 15.0 |

## Main table (first 30 cards)

T and W settings: mean ± sd over seeds 1–3.

| Setting | Time cold / warm (s) | Shannon | On-theme strict (theme) | Serendipitous strict (theme) | Mean r |
|---|---|---|---|---|---|
| B1 (only 3 cards) | 0.83 / 0.21 | 0.53 | 3 (3) | 0 (0) | 0.588 |
| B2 | 2.25 / 0.57 | 2.14 | 20 (20) | 18 (18) | 0.620 |
| T0.5 | 4.90 / 0.80 ± 0.03 | 2.12 ± 0.00 | 6.3 ± 0.6 (17.7 ± 1.2) | 4.3 ± 0.6 (15.7 ± 1.2) | 0.614 |
| W0 (pool of 52) | 2.42 / 0.50 ± 0.08 | 2.29 ± 0.09 | 21.0 ± 3.5 (21.0 ± 3.5) | 19.0 ± 3.5 (19.0 ± 3.5) | 0.585 |
| W0.25 | 7.56 / 1.18 ± 0.21 | 2.25 ± 0.01 | 18.3 ± 0.6 (23.0 ± 1.0) | 16.3 ± 0.6 (21.0 ± 1.0) | 0.625 |
| W0.5 | 5.29 / 1.48 ± 0.85 | 2.31 ± 0.04 | 13.3 ± 1.5 (23.0 ± 1.7) | 11.3 ± 1.5 (21.0 ± 1.7) | 0.621 |
| W1 | 5.36 / 0.98 ± 0.02 | 2.21 ± 0.04 | 0 (15.0 ± 1.0) | 0 (15.0 ± 1.0) | 0.575 |

**Sensitivity, borderline counted as on.**

Strict on-theme:
- B2: 20 → 29. These are mostly kente cloths that the first evaluation called "on, generous"; they now count as borderline.
- W0: 21.0 → 25.7
- W0.25: 18.3 → 21.3 (theme 23 → 26)
- W0.5: 13.3 → 14.3 (theme 23 → 24)
- W1: 0 → 1 (theme 15 → 16)

Serendipitous strict:
- B2: 18 → 27
- W0: 19 → 23.7
- W0.25: 16.3 → 19.3

**Cold vs warm repeat.** The seed-1 warm repeat has the same pool but a different first chunk, because the near-duplicate filter only has vectors on the repeat. W0 drops from 25 to 19 strict on the repeat; W0.25 from 19 to 16 (NOTES).

**Who paid the cold cost.**
- Process order: w1 → w0.5 → w0.25 → w0 → t → b2 → b1.
- W1 sent the W queries first (5.4 s).
- T0.5 paid for the original keywords' alternatives and text query (4.9 s).
- The same W keywords had been run in a development test at about 18:10, so the W "cold" times (2.4–7.6 s) probably understate a truly cold endpoint.

## Feedback (3 chunks of 30)

B1 and B2: seed 1. W0.25 and W0.5: mean ± sd over seeds 1–3.

| Setting | Chunk | Cards | On-theme strict (theme) | Serendipitous strict (theme) | Shannon | On-theme among ranked / surprise cards |
|---|---|---|---|---|---|---|
| B1 | 1 | 3 | 3 (3) | 0 (0) | 0.53 | — |
| B1 | 2, 3 | 0 (pool exhausted) | — | — | — | — |
| B2 | 1 | 30 | 20 (20) | 18 (18) | 2.14 | — |
| B2 | 2 | 30 | 11 (11) | 10 (10) | 2.38 | 11 of 30 / — |
| B2 | 3 | 30 | 3 (3) | 3 (3) | 1.97 | 3 of 30 / — |
| W0.25 | 1 | 30 | 18.3 ± 0.6 (23.0 ± 1.0) | 16.3 ± 0.6 (21.0 ± 1.0) | 2.25 ± 0.01 | — |
| W0.25 | 2 | 30 | 8.3 ± 0.6 (21.3 ± 2.1) | 7.3 ± 0.6 (20.3 ± 2.1) | 2.36 ± 0.15 | 18.3 of 22.3 / 3.0 of 7.7 |
| W0.25 | 3 | 30 | 2.7 ± 0.6 (12.0 ± 0) | 2.7 ± 0.6 (12.0 ± 0) | 2.43 ± 0.07 | 11.3 of 22.3 / 0.7 of 7.7 |
| W0.5 | 1 | 30 | 13.3 ± 1.5 (23.0 ± 1.7) | 11.3 ± 1.5 (21.0 ± 1.7) | 2.31 ± 0.04 | — |
| W0.5 | 2 | 30 | 10.3 ± 1.5 (21.0 ± 0) | 9.3 ± 1.5 (20.0 ± 0) | 2.38 ± 0.03 | 13.7 of 15 / 7.3 of 15 |
| W0.5 | 3 | 30 | 5.0 ± 1.0 (12.7 ± 1.2) | 5.0 ± 1.0 (12.7 ± 1.2) | 2.37 ± 0.04 | 10.0 of 15 / 2.7 of 15 |

Chunks 1–3 together:

| Setting | Cards | On-theme strict (theme) | Serendipitous strict (theme) | Shannon |
|---|---|---|---|---|
| B2 | 90 | 34 (34) | 31 (31) | 2.49 |
| W0.25 | 90 | 29.3 ± 0.6 (56.3 ± 2.1) | 26.3 ± 0.6 (53.3 ± 2.1) | 2.71 |
| W0.5 | 90 | 28.7 ± 1.2 (56.7 ± 0.6) | 25.7 ± 1.2 (53.7 ± 0.6) | 2.68 |

## Routes: every on-theme card of W0.5 seed 1

- **Count:** 56 on-theme cards in 90.
  - By group: your search 4, text query 26, broader place 26 (grave figures and funeral masks from elsewhere in Africa, none from Ghana), broader type 0 (500 objects, none judged on-theme among those shown).
  - 30 are strict; 27 are serendipitous strict.
  - In chunks 2–3: 23 ranked cards, 12 surprise cards.

- card 1 · broader place (Afrika) · 1st of 29 by text score · WM-41460 Grafbeeld (not Ghana)
- card 3 · your search · 1st of 4 · RV-5143-1 Grafbeeld (also in B1)
- card 5 · text query (words: begrafenis) · 1st of 48 · TM-4363-2 Aardewerken hoofd, gebruikt bij begrafenisriten
- card 7 · text query (words: grafbeeld, begrafenis) · 3rd of 48 · TM-3613-5b Zetel van aardewerken grafbeeld…
- card 8 · broader place · 2nd of 29 · WM-57533 Grafbeeld (not Ghana)
- card 9 · your search · 2nd of 4 · RV-1996-1 Grafbeeld (also in B1)
- card 11 · broader place · 3rd of 29 · TM-3931-1 Knielende mensfiguur van aardewerk (not Ghana)
- card 12 · text query (words: grafbeeld, begrafenis) · 4th of 48 · TM-3613-5a Aardewerken grafbeeld in de vorm van een mens op zetel
- card 14 · text query (words: grafbeeld, begrafenis) · 5th of 48 · TM-3669-1 Aardewerken grafbeeld in de vorm van een menselijk hoofd
- card 15 · text query (words: begrafenis) · 6th of 48 · TM-3114-3 Aardewerken voorouderportret
- card 16 · text query (words: begrafenis) · 7th of 48 · TM-4918-36a Aardewerken pot met deksel versierd met slangen…
- card 17 · your search · 4th of 4 · RV-5899-244 fufutoma mmaban (voor het verven)
- card 18 · text query (words: begrafenis) · 8th of 48 · TM-4918-36b Aardewerken deksel met slang versierd…
- card 20 · text query (words: begrafenis) · 9th of 48 · TM-6223-1 Doodskist in de vorm van een vis
- card 21 · text query (words: begrafenis) · 10th of 48 · TM-2354-1a Bronzen pot … als gift aan overledenen
- card 24 · broader place · 4th of 29 · WM-28650 Grafbeeld (not Ghana)
- card 25 · broader place · 5th of 29 · WM-3746 Grafbeeld (not Ghana)
- card 26 · text query (words: begrafenis) · 11th of 48 · TM-6095-16 Hoofddoek … gedragen bij begrafenissen
- card 27 · text query (words: begrafenis) · 12th of 48 · TM-4398-1b Koperen deksel van pot … gift aan overledenen
- card 29 · broader place · 6th of 29 · WM-61863 Grafbeeld (not Ghana)
- card 30 · text query (words: begrafenis) · 13th of 48 · TM-2663-4a Bronzen pot … gift aan overledenen
- card 31 · broader place · 22nd of 29 · ranked card · WM-28510 mintadi (not Ghana)
- card 32 · broader place · 18th of 29 · ranked card · RV-3152-1 Grafbeeld (not Ghana)
- card 33 · broader place · 24th of 29 · ranked card · RV-2668-2102 Grafbeeld (not Ghana)
- card 34 · broader place · 16th of 29 · ranked card · RV-480-23 Grafbeeld (not Ghana)
- card 35 · broader place · 25th of 29 · ranked card · RV-445-15 Grafbeeld (not Ghana)
- card 36 · your search · 3rd of 4 · ranked card · RV-1996-2 Grafbeeld (also in B1)
- card 37 · text query (words: begrafenis) · 28th of 48 · surprise card · TM-6095-30 Katoenen kentedoek … gedragen als begrafeniskleding
- card 41 · text query (words: begrafenis, rouw) · 14th of 48 · surprise card · TM-6325-13 Doek Ashanti begrafenisstof
- card 44 · text query (words: begrafenis) · 2nd of 48 · ranked card · TM-4363-3 Aardewerken hoofd, gebruikt bij begrafenisriten
- card 45 · broader place · 14th of 29 · ranked card · WM-61862 Grafbeeld (not Ghana)
- card 46 · broader place · 10th of 29 · ranked card · WM-61865 Grafbeeld (not Ghana)
- card 47 · text query (words: begrafenis, rouw) · 15th of 48 · surprise card · TM-6095-39 Schouderdoek … gedragen als begrafenis…
- card 48 · broader place · 7th of 29 · ranked card · TM-6424-68 Houten grafbeeld op sokkel (not Ghana)
- card 50 · text query (words: begrafenis) · 20th of 48 · surprise card · TM-6095-21 Hoofddoek … gedragen bij begrafenissen
- card 54 · broader place · 8th of 29 · ranked card · WM-70917 Grafbeeld / grafsculptuur (not Ghana)
- card 55 · text query (words: begrafenis) · 21st of 48 · surprise card · TM-6095-11 Katoenen doek … gedragen als begrafeniskleding
- card 56 · text query (words: begrafenis) · 16th of 48 · ranked card · TM-2354-1b Bronzen deksel van pot … gift aan overledenen
- card 57 · broader place · 20th of 29 · ranked card · RV-445-14 Grafbeeld (not Ghana)
- card 58 · broader place · 13th of 29 · surprise card · TM-3925-35 Masker … (begrafenismasker) (not Ghana)
- card 59 · broader place · 11th of 29 · ranked card · WM-28649 Grafbeeld (not Ghana)
- card 60 · text query (words: begrafenis) · 25th of 48 · surprise card · TM-6095-8 Katoenen doek, gedragen als begrafeniskleding
- card 61 · broader place · 28th of 29 · ranked card · RV-3119-1 Grafbeeld (not Ghana)
- card 65 · broader place · 15th of 29 · ranked card · WM-61861 Grafbeeld (not Ghana)
- card 67 · text query (words: begrafenis) · 26th of 48 · surprise card · TM-6095-10 Katoenen doek, gedragen als begrafeniskleding
- card 68 · text query (words: rouw) · 29th of 48 · ranked card · RV-5899-493 Twee kralensnoeren … voor een rouwceremonie
- card 70 · broader place · 26th of 29 · surprise card · TM-3962-3 Houten dierenmasker, begrafenismasker (not Ghana)
- card 72 · text query (words: begrafenis) · 17th of 48 · ranked card · TM-4398-1a Koperen pot … gift aan overledenen
- card 77 · text query (words: rouw) · 39th of 48 · surprise card · TM-4523-8 Rouwdoek, als wikkelkleding gedragen door mannen
- card 79 · broader place · 19th of 29 · ranked card · RV-2668-839 Grafbeeld (not Ghana)
- card 80 · broader place · 9th of 29 · ranked card · WM-61860 Grafbeeld (not Ghana)
- card 83 · broader place · 21st of 29 · ranked card · RV-2668-1229 Grafbeeld (not Ghana)
- card 84 · broader place · 23rd of 29 · ranked card · RV-945-5 Begrafenismasker (not Ghana)
- card 85 · broader place · 17th of 29 · ranked card · RV-480-24 Grafbeeld (not Ghana)
- card 88 · text query (words: begrafenis) · 22nd of 48 · surprise card · TM-6095-13 Katoenen doek … gedragen als begrafeniskleding
- card 90 · text query (words: rouw) · 30th of 48 · surprise card · RV-5899-388 Kralensnoer voor de pols tijdens rouw

## Serendipitous objects

| Inv. nr | Title | Type | How it was found |
|---|---|---|---|
| TM-3669-1 | Aardewerken grafbeeld in de vorm van een menselijk hoofd | beelden (not typed *grafbeelden*) | Text query (grafbeeld, begrafenis). Even T0.5's keyword-only text query finds it. |
| TM-6223-1 | Doodskist in de vorm van een vis (Ga fish coffin) | — (no type) | Text query (begrafenis). In every W0.25 and W0.5 first 30. |
| TM-2354-1a | Bronzen pot voor ceremonieel gebruik en als gift aan overledenen (kuduo) | — | Text query (begrafenis). |
| TM-6325-13 | Doek Ashanti begrafenisstof | — | Text query (begrafenis, rouw). |
| RV-5899-388 | Kralensnoer voor de pols tijdens rouw | — | Text query (rouw). Shown mostly through feedback chunks 2–3 (30th of 48 by text score). |

From outside Ghana, theme only: WM-41460, a Grafbeeld from Ivoorkust (Anyi), found by the broader place *Afrika*. It is the first card at s = 0.5.

## Interpretation

- **The plain search shows three grave figures and nothing else.** Every relevant object the curator meets beyond them is serendipitous by definition.
- **Two theme words match the expert regex.**
  - W0 (*begrafenis*, *rouw*, s = 0) fills the first 30 with the funerary record of Ghana: terracotta funerary heads typed as "beelden", a fish coffin, kuduo vessels "as a gift to the dead", mourning cloths, mourning beads. That is 21 strict, 19 of them serendipitous.
  - It matches the 12-stem regex baseline (20 strict, 18 serendipitous).
  - W0's pool has only 52 objects, so the first 30 are more than half of everything it can show.
  - All of W's in-place finds but one are within B2's reach. The exception is RV-5899-244, which reaches W through the *rouwkleding* type.
- **Without theme words the text query adds little.** The keywords alone (T0.5) give 6.3 strict, because the word *grafbeeld* appears in only 6 Ghana records.
- **Surprise widens the region.**
  - From s = 0.25 the broader place brings grave figures from Congo, Mali, Ivoorkust and Madagascar: theme on, place off. Theme-only stays at 23 while strict falls to 18.3 and 13.3.
  - The broader type is huge (500, limit hit) and contributes almost nothing on-theme.
- **Feedback.** Ghana's reachable funerary objects run out by chunk 3, for W (2.7 strict) and for B2 (3) alike.
  - Over 90 cards B2 has the most strict: 34 on-theme, 31 serendipitous.
  - W0.25 and W0.5 have about 29 strict / 26 serendipitous, but 56 theme / 53 theme-serendipitous, because they keep offering funerary objects from elsewhere in Africa.
  - Diversity is highest for W (2.68–2.71 over 90 cards).
- **Time:** warm searches take under 1.5 s.
