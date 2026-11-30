# Evaluation 2: amuletten (Suriname): protection against evil (Winti)

Branch `hitl-exploration`. Code at commit 9428212 (the later commit 27be7cf, which landed during the feedback runs, changed only documentation). Settings: `SAMPLING=by_query`, `EMBEDDING=metadata_text`, n = 30. The judge is one AI. Borderline counts as off; the sensitivity range is given further down.

## Inputs

| Setting | Keywords | TEXT_QUERY | s |
|---|---|---|---|
| B1, B2 | `amuletten, Suriname` | off | 0 |
| T0.5 | `amuletten, Suriname` | words | 0.5 |
| W0 / W0.25 / W0.5 / W1 | `amuletten, Suriname, bescherming, geesten, hekserij` | words | 0 / 0.25 / 0.5 / 1 |

- **Theme words** (chosen before any run; reasons in `protocol.json`): *bescherming*, *geesten*, *hekserij*.
- **Matched concepts, original keywords:** type *amuletten*; place *Suriname*.
- **Matched concepts, with theme words:**
  - types: *amuletten*, *geestenhuizen*, *voorouderpalen*, *voorouderstoelen*, *voorouderprauwen*;
  - place: *Suriname*;
  - themes (feature "context", used only as words): *bescherming van het lichaam*, *verering van geesten (, voorouders en heiligen)*, *verblijfplaatsen voor voorouders, geestwezens en goden*, *persoon omgeven van geesten*, *reis naar de wereld van geesten…*, *kwade krachten*.
  - None of the added types has objects in Suriname, so W's "your search" has the same 40 objects as B1.
- **Text query:**
  - T0.5: words `amulet`, constraint Suriname. Found 63; 28 are new candidates with an image.
  - W: words `amulet, bescherming, geest, hekserij`, constraint Suriname. Found 202; 159 new candidates.
- **B2 regex:** `amulet|talisman|bescherm|afweer|afweren|afwerend|geest|ziekte|hekserij|tover|wisi|ongeluk|onheil|winti`, on title or description, within Suriname and the 153 places below it. Found 333, of which 292 are not in q0; 279 are candidates.
- **Alternatives:**
  - T0.5: broader place *Midden- en Zuid-Amerika* (2 levels up, 135 objects); broader type *objectgenres naar functie* (248).
  - W: the same broader place (135); broader type *religieuze bouwwerken, paalbeelden, ceremoniële stoelen, ceremoniële vaartuigen, objectgenres naar functie* (253). This broader type comes from the added types.

## Rubric

On-theme if the record (title, type, intended use or description) says the object protects against evil, spirits, illness, witchcraft or misfortune, or it is an amulet, charm, talisman, obia or power object; or it is a Winti or Indigenous (piai, shaman) ritual object whose stated use is protective or healing. Not on-theme: ritual objects with another stated purpose (divination, offering, harmful magic), souvenirs, models, ornaments, tools, and records that state no protective use.

Strict = on-theme and produced in Suriname or a place below it.

## Sources per setting

Each cell: found / in working pool / in first 30, as the mean over seeds.

| Setting | Your search | Text query | Regex | Broader place | Broader type |
|---|---|---|---|---|---|
| B1 | 41 / 40 / 30 | — | — | — | — |
| B2 | 41 / 40 / 15 | — | 333 / 260 / 15 | — | — |
| T0.5 | 41 / 40 / 6.7 | 63 / 28 / 9.3 | — | 135 / 121 / 7.7 | 248 / 111 / 6.3 |
| W0 | 41 / 40 / 16.0 | 202 / 159 / 14.0 | — | — | — |
| W0.25 | 41 / 40 / 11.7 | 202 / 159 / 11.7 | — | 135 / 52 / 3.0 | 253 / 49 / 3.7 |
| W0.5 | 41 / 40 / 7.0 | 202 / 111 / 9.0 | — | 135 / 77 / 8.3 | 253 / 71 / 5.7 |
| W1 | 41 / 0 / 0 | 202 / 0 / 0 | — | 135 / 131 / 19.0 | 253 / 169 / 11.0 |

## Main table (first 30 cards)

T and W settings: mean ± sd over seeds 1–3. B1 and B2: one seed.

| Setting | Time cold / warm (s) | Shannon | On-theme strict (theme) | Serendipitous strict (theme) | Mean r |
|---|---|---|---|---|---|
| B1 | 1.02 / 0.28 | 1.48 | 30 (30) | 0 (0) | 0.657 |
| B2 | 2.48 / 0.65 | 1.81 | 27 (27) | 12 (12) | 0.692 |
| T0.5 | 3.07 / 0.79 ± 0.03 | 2.12 ± 0.06 | 20.0 ± 1.0 (27.7 ± 0.6) | 13.3 ± 2.3 (21.0 ± 1.0) | 0.688 |
| W0 | 18.58 / 0.98 ± 0.40 | 1.82 ± 0.05 | 28.0 ± 1.0 (28.0 ± 1.0) | 12.0 ± 0 (12.0 ± 0) | 0.695 |
| W0.25 | 31.82 / 0.85 ± 0.01 | 2.05 ± 0.04 | 23.7 ± 1.5 (26.7 ± 0.6) | 12.0 ± 0 (15.0 ± 1.0) | 0.695 |
| W0.5 | 4.53 / 0.82 ± 0.01 | 2.14 ± 0.07 | 17.0 ± 1.0 (25.3 ± 1.2) | 10.0 ± 1.7 (18.3 ± 0.6) | 0.689 |
| W1 | 4.70 / 1.22 ± 0.69 | 2.01 ± 0.01 | 2.0 ± 0 (21.0 ± 0) | 2.0 ± 0 (21.0 ± 0) | 0.637 |

**Sensitivity, borderline counted as on.**

Strict on-theme:
- B2: 27 → 30
- W0: 28.0 → 29.7
- W0.25: 23.7 → 24.7
- W0.5: 17.0 → 18.0
- other settings unchanged

Serendipitous strict:
- B2: 12 → 15
- W0: 12.0 → 13.7
- W0.25: 12.0 → 13.0
- W0.5: 10.0 → 11.0

**Who paid the cold cost.**
- Process order: b1 → b2 → t → w0 → w0.25 → w0.5 → w1, one fresh process each.
- W0 paid for the theme words: new concept lookups, the W "your search" query (6.6 s) and the W text query.
- W0.25 paid for the broader climbs of the four added types: 27.7 s in the parallel-query step.
- W0.5 and W1 then ran the same queries cold in the process but warm at the endpoint (4.5–4.7 s).
- A development test at about 18:10 had already sent `amuletten, Suriname` at s = 0.5, so T0.5's cold 3.1 s is probably endpoint-warm.

## Feedback (3 chunks of 30)

B1 and B2: seed 1. W0.25 and W0.5: mean ± sd over seeds 1–3.

| Setting | Chunk | Cards | On-theme strict (theme) | Serendipitous strict (theme) | Shannon | On-theme among ranked / surprise cards |
|---|---|---|---|---|---|---|
| B1 | 1 | 30 | 30 (30) | 0 (0) | 1.48 | — |
| B1 | 2 | 10 (pool exhausted) | 10 (10) | 0 (0) | 0.72 | 10 of 10 / — |
| B1 | 3 | 0 | — | — | — | — |
| B2 | 1 | 30 | 27 (27) | 12 (12) | 1.81 | — |
| B2 | 2 | 30 | 18 (18) | 8 (8) | 1.97 | 18 of 30 / — |
| B2 | 3 | 30 | 19 (19) | 11 (11) | 2.17 | 19 of 30 / — |
| W0.25 | 1 | 30 | 23.7 ± 1.5 (26.7 ± 0.6) | 12.0 ± 0 (15.0 ± 1.0) | 2.05 ± 0.04 | — |
| W0.25 | 2 | 30 | 15.3 ± 0.6 (22.7 ± 0.6) | 4.7 ± 0.6 (12.0 ± 1.0) | 2.01 ± 0.03 | 20.0 of 22.3 / 2.7 of 7.7 |
| W0.25 | 3 | 30 | 11.3 ± 2.1 (23.7 ± 0.6) | 5.3 ± 1.5 (17.7 ± 1.2) | 2.04 ± 0.06 | 21.0 of 22.3 / 2.7 of 7.7 |
| W0.5 | 1 | 30 | 17.0 ± 1.0 (25.3 ± 1.2) | 10.0 ± 1.7 (18.3 ± 0.6) | 2.14 ± 0.07 | — |
| W0.5 | 2 | 30 | 14.3 ± 1.2 (24.7 ± 0.6) | 4.3 ± 2.1 (14.7 ± 1.5) | 1.95 ± 0.06 | 14.3 of 15 / 10.3 of 15 |
| W0.5 | 3 | 30 | 7.3 ± 0.6 (20.7 ± 0.6) | 1.0 ± 1.0 (14.3 ± 0.6) | 2.07 ± 0.05 | 14.3 of 15 / 6.3 of 15 |

Chunks 1–3 together:

| Setting | Cards | On-theme strict (theme) | Serendipitous strict (theme) | Shannon |
|---|---|---|---|---|
| B1 | 40 | 40 (40) | 0 (0) | 1.49 |
| B2 | 90 | 64 (64) | 31 (31) | 2.33 |
| W0.25 | 90 | 50.3 ± 3.1 (73.0) | 22.0 ± 2.0 (44.7 ± 1.2) | 2.32 |
| W0.5 | 90 | 38.7 ± 0.6 (70.7 ± 2.3) | 15.3 ± 0.6 (47.3 ± 2.1) | 2.31 |

## Routes: every on-theme card of W0.5 seed 1 (first 30 and feedback chunks 2–3)

- **How to read a line:**
  - "card N" is the position in the feed: 1–30 is chunk 1, 31–60 chunk 2, 61–90 chunk 3. Within chunks 2–3 it is the shown order, which the strategy shuffles.
  - The rank is within the card's group by text score (z), which is the order `by_query` takes them in.
- **Count:** 68 on-theme cards in 90.
  - By group: your search 23 (all also in B1), text query 14, broader place 29 (none from Suriname), broader type 2.
  - 39 are strict; 16 are serendipitous strict (14 from the text query, 2 from the broader type).
  - In chunks 2–3: 28 ranked cards, 16 surprise cards.

- card 1 · broader place (Midden- en Zuid-Amerika) · 1st of 131 by text score · WM-3217 Amulet (not Suriname)
- card 2 · broader type (religieuze bouwwerken, paalbeelden, … +2) · 1st of 203 · TM-3215-119 Rituele bezem van een Winti priester
- card 3 · your search · 1st of 40 · TM-A-6170 Polsband met magische bescherming tegen ziekte e… (also in B1)
- card 5 · text query (words: amulet, geest) · 1st of 159 · TM-H-2966 Magische bezem, waarmee de wintipriester…
- card 6 · text query (words: geest) · 2nd of 159 · TM-H-2965 Rituele bezem voor het wegvegen van negatieve krachten
- card 8 · text query (words: amulet, bescherming, geest, hekserij) · 3rd of 159 · TM-A-6403 Van een tak vervaardigde armband die bescherming…
- card 9 · broader place · 2nd of 131 · TM-4294-47 Flesje met amuletten… (not Suriname)
- card 10 · your search · 2nd of 40 · TM-H-3082 Halssnoer met magische beschermende krachten (also in B1)
- card 11 · broader type · 4th of 203 · WM-9797 Armring met talisman
- card 12 · broader place · 3rd of 131 · TM-5290-393 Pakket amuletten bestaande uit heiligenprenten… (not Suriname)
- card 13 · text query (words: geest) · 4th of 159 · TM-4926-3 Magische bezem waarmee de Winti priester boze krachten…
- card 16 · text query (words: geest) · 6th of 159 · TM-3215-109 Rituele bezem waarmee een Winti priester geesten verjaagt
- card 17 · your search · 3rd of 40 · RV-2352-86 Amulet voor de bescherming van een huis (also in B1)
- card 18 · text query (words: amulet, bescherming) · 7th of 159 · TM-3215-111 Gevlochten amuletkoord
- card 19 · text query (words: bescherming) · 8th of 159 · TM-6395-18 Schaal met slang
- card 20 · text query (words: bescherming, geest, hekserij) · 9th of 159 · TM-H-2432 Bovenarmring met kaurischelpen en witte klei
- card 21 · text query (words: bescherming, geest, hekserij) · 10th of 159 · TM-H-2435 Bovenarmring met witte klei en kaurischelpen
- card 22 · broader place · 4th of 131 · TM-5290-394 Karton vol amuletten ter bescherming… (not Suriname)
- card 23 · broader place · 5th of 131 · TM-4294-48b Gipsen amulet tegen maagstoornissen (not Suriname)
- card 24 · text query (words: amulet, geest) · 11th of 159 · TM-3401-437 Brokken witte klei in een sigarenkist
- card 25 · your search · 5th of 40 · TM-H-2430 Bovenarmring (also in B1)
- card 27 · your search · 6th of 40 · TM-A-6173b Snoer gebruikt als amulet (also in B1)
- card 28 · broader place · 8th of 131 · TM-4294-54 Albasten amulet… (not Suriname)
- card 30 · your search · 7th of 40 · TM-H-2407 Halsketting met schelpen en belletjes… (also in B1)
- card 32 · broader place · 27th of 131 · ranked card · TM-5290-512 Leren snoer met een gedroogde slangenkop als amulet… (not Suriname)
- card 33 · your search · 13th of 40 · ranked card · RV-2352-88 Amulet (also in B1)
- card 34 · your search · 10th of 40 · ranked card · RV-2352-87 Amulet om onzichtbaar te worden (also in B1)
- card 35 · broader place · 6th of 131 · ranked card · TM-4294-48c Gipsen amulet tegen maagstoornissen (not Suriname)
- card 36 · your search · 15th of 40 · ranked card · TM-2500-20 Ziektewerend amulet, gedragen door mannen (also in B1)
- card 37 · text query (words: amulet) · 14th of 159 · surprise card · RV-2363-71 Godentouw (amulet)
- card 38 · broader place · 11th of 131 · surprise card · TM-5290-313 Amulet met een afbeelding van de Heilige Maagd… (not Suriname)
- card 39 · broader place · 10th of 131 · surprise card · TM-4294-50 Amulet in de vorm van een handje met muntstuk (not Suriname)
- card 41 · broader place · 9th of 131 · surprise card · TM-4294-49 Weefamulet… (not Suriname)
- card 43 · your search · 11th of 40 · surprise card · TM-H-3083 Armband met magische beschermende krachten (also in B1)
- card 44 · your search · 14th of 40 · ranked card · TM-2500-19 Amulet dat om de bovenarm wordt gedragen (also in B1)
- card 45 · your search · 9th of 40 · ranked card · TM-H-2431a Armring met witte klei en kaurischelpen (also in B1)
- card 46 · your search · 17th of 40 · ranked card · TM-H-3081 Halssnoer met magische beschermende krachten (also in B1)
- card 47 · text query (words: amulet) · 12th of 159 · surprise card · TM-4440-251 Witte klei in poedervorm
- card 48 · your search · 4th of 40 · ranked card · RV-2352-85 Amulet voor de bescherming van een huis (also in B1)
- card 49 · broader place · 14th of 131 · surprise card · TM-5290-477 Metalen amulethanger in de vorm van een dolk… (not Suriname)
- card 50 · broader place · 13th of 131 · surprise card · TM-4365-4 Amuletplaatje voor in de auto… (not Suriname)
- card 51 · broader place · 26th of 131 · ranked card · TM-4294-55 Gipsen amulet in de vorm van een hand… (not Suriname)
- card 54 · broader place · 24th of 131 · ranked card · WM-17776 Amulet (not Suriname)
- card 56 · broader place · 16th of 131 · ranked card · TM-5290-511 Leren snoer met de klauw van een gordeldier… (not Suriname)
- card 57 · broader place · 12th of 131 · ranked card · TM-4294-53 Albasten amulet met ingesneden huisjes… (not Suriname)
- card 58 · your search · 8th of 40 · surprise card · RV-2352-84 Amulet (also in B1)
- card 59 · your search · 18th of 40 · ranked card · TM-0-500 Halssnoer met amulet, gedragen bij een winti dans (also in B1)
- card 60 · your search · 12th of 40 · surprise card · RV-2352-90 Amulet (also in B1)
- card 61 · broader place · 21st of 131 · ranked card · TM-5290-471 Vertinde amulethanger… (not Suriname)
- card 62 · broader place · 18th of 131 · surprise card · TM-5290-391 Driehoek met heiligenprenten… (not Suriname)
- card 63 · broader place · 65th of 131 · ranked card · RV-3569-10 Amulet (not Suriname)
- card 64 · broader place · 17th of 131 · surprise card · TM-4356-241 Plastic amuletbuidel gewijd aan de god Xango (not Suriname)
- card 65 · broader place · 7th of 131 · ranked card · TM-4294-48a Gipsen amulet tegen maagstoornissen (not Suriname)
- card 66 · text query (words: amulet) · 45th of 159 · ranked card · WM-71299 Amulethouder
- card 72 · broader place · 44th of 131 · ranked card · TM-5290-478 Kunststoffen amulethanger… (not Suriname)
- card 77 · your search · 16th of 40 · surprise card · TM-A-6169 Amulet van touw met een stukje hout (also in B1)
- card 78 · text query (words: amulet) · 16th of 159 · surprise card · TM-H-3084 Witte klei in een glazen stoppot
- card 79 · broader place · 54th of 131 · ranked card · TM-5290-312 Amulet met een noot (hertenoog)… (not Suriname)
- card 80 · your search · 19th of 40 · ranked card · RV-2352-89 Amulet (also in B1)
- card 81 · your search · 30th of 40 · ranked card · TM-H-2977 Amulet van acht hangers… (also in B1)
- card 82 · broader place · 31st of 131 · ranked card · TM-4294-56 Gipsen amulet… (not Suriname)
- card 83 · broader place · 46th of 131 · ranked card · TM-4294-46 Zak met een wapenschild, als amulet gebruikt (not Suriname)
- card 84 · broader place · 28th of 131 · ranked card · TM-5290-472 Vergulde amulethanger… (not Suriname)
- card 85 · your search · 20th of 40 · ranked card · WM-9794 Magisch snoer / amulet (also in B1)
- card 86 · broader place · 19th of 131 · surprise card · TM-4356-247 Plastic amuletbuidel gewijd aan de god Oxossi (not Suriname)
- card 87 · your search · 21st of 40 · ranked card · RV-399-30 Amulet (also in B1)
- card 89 · your search · 32nd of 40 · ranked card · WM-76636 Amulet (also in B1)
- card 90 · broader place · 15th of 131 · surprise card · TM-4294-52 Gedroogde lamafoetus als amulet (not Suriname)

## Serendipitous objects (on-theme, from Suriname, not in the plain search)

| Inv. nr | Title | Type | How it was found |
|---|---|---|---|
| TM-H-2966 | Magische bezem, waarmee de wintipriester tijdens rituelen boze geesten verjaagt | magische objecten; bezems | Text query (words matched: amulet, geest). First of 159 in W's text query. In every first 30 of T0.5, W0.25 and W0.5. |
| TM-A-6403 | Van een tak vervaardigde armband die bescherming biedt tegen krokodillenbeten | armbanden | Text query (all four words). Typed as an armband, not an amulet. |
| TM-6395-18 | Schaal met slang (a Winti bowl for a herbal bath that "protects against evil or heals the sick") | uitrusting voor ceremoniëel en ritueel gebruik | Text query, through the theme word *bescherming* only. T0.5 never shows it. |
| TM-3215-109 | Rituele bezem waarmee een Winti priester geesten verjaagt | bezweringsattributen; vegers | W: text query (word: geest). T0.5: broader type *objectgenres naar functie*. |
| WM-9797 | Armring met talisman | talismans; armbanden | W: the broader-type alternative (4th of 203), not the text query. |

## Interpretation

- **The plain search is perfect but small.** B1 is 30 of 30 on-theme, because the type *amuletten* in Suriname is the theme. But it holds only 40 objects. A curator never sees the Winti priests' brooms, the white clay for anointing amulets or a bracelet against crocodile bites, all typed otherwise.
- **Three theme words do what the expert regex does.**
  - W0 shows as many of these objects as the hand-written regex baseline (12 vs 12 serendipitous strict in the first 30), at the same precision (28 vs 27).
  - It needs three curator words instead of 14 stems.
  - It does not go further: every in-place serendipitous object W showed is also within B2's reach.
- **Surprise widens the region at a cost in strict precision.**
  - With s > 0 the curator meets protective objects from the wider region: Mexican and Bolivian amulets, Afro-Brazilian amulet bags. Theme-only stays at 25–27 for s ≤ 0.5.
  - Strict on-theme drops from 28 (W0) to 17 (W0.5) and to 2 (W1).
  - Diversity rises from 1.81 (B2) to 2.05–2.14.
- **Feedback.**
  - At s = 0.25 the ranked cards are nearly all on-theme (20–21 of 22).
  - Over 90 cards W0.25 yields 50 strict / 73 theme and 22 / 45 serendipitous.
  - B2 is better strictly: 64 on-theme and 31 serendipitous strict.
  - At s = 0.5 the Suriname serendipity runs out by chunk 3 (1.0). Ranking pulls back B1's amulets and Latin-American amulets.
- **Time.**
  - Warm searches take under 1.3 s.
  - The first W search costs 18.6 s at s = 0 and 31.8 s at s = 0.25. The theme words matched four extra object types with no Suriname objects, and the broader alternative had to be climbed for them.
- **Where the baselines win.**
  - B1 on precision.
  - B2 on strict counts with feedback.
  - Note: the rubric counts every amulet, including Mexican lucky charms, so the theme-only counts for the broader place are generous.
