# Evaluation 2: summary

Setup:
- Three abstract themes; seven settings each; n = 30.
- `SAMPLING=by_query`, `EMBEDDING=metadata_text`.
- One AI judge, borderline counted as off.
- Strict = on-theme and from the searched place.
- Serendipitous = on-theme and not among the plain search's (B1's) candidates.
- T and W: mean over seeds 1–3.

## First 30 cards

| Search | Setting | On-theme strict (theme) | Serendipitous strict (theme) | Shannon | Time cold / warm (s) |
|---|---|---|---|---|---|
| amuletten | B1 | 30 (30) | 0 (0) | 1.48 | 1.0 / 0.3 |
| amuletten | B2 | 27 (27) | 12 (12) | 1.81 | 2.5 / 0.7 |
| amuletten | T0.5 | 20.0 (27.7) | 13.3 (21.0) | 2.12 | 3.1 / 0.8 |
| amuletten | W0 | 28.0 (28.0) | 12.0 (12.0) | 1.82 | 18.6 / 1.0 |
| amuletten | W0.25 | 23.7 (26.7) | 12.0 (15.0) | 2.05 | 31.8 / 0.8 |
| amuletten | W0.5 | 17.0 (25.3) | 10.0 (18.3) | 2.14 | 4.5 / 0.8 |
| amuletten | W1 | 2.0 (21.0) | 2.0 (21.0) | 2.01 | 4.7 / 1.2 |
| grafbeelden | B1 | 3 of 3 (3) | 0 (0) | 0.53 | 0.8 / 0.2 |
| grafbeelden | B2 | 20 (20) | 18 (18) | 2.14 | 2.2 / 0.6 |
| grafbeelden | T0.5 | 6.3 (17.7) | 4.3 (15.7) | 2.12 | 4.9 / 0.8 |
| grafbeelden | W0 | 21.0 (21.0) | 19.0 (19.0) | 2.29 | 2.4 / 0.5 |
| grafbeelden | W0.25 | 18.3 (23.0) | 16.3 (21.0) | 2.25 | 7.6 / 1.2 |
| grafbeelden | W0.5 | 13.3 (23.0) | 11.3 (21.0) | 2.31 | 5.3 / 1.5 |
| grafbeelden | W1 | 0 (15.0) | 0 (15.0) | 2.21 | 5.4 / 1.0 |
| initiatie | B1 | 30 (30) | 0 (0) | 0.99 | 1.2 / 0.3 |
| initiatie | B2 | 15 (15) | 7 (7) | 1.92 | 3.9 / 0.8 |
| initiatie | T0.5 | 12.3 (15.3) | 6.0 (9.0) | 1.59 | 6.1 / 0.7 |
| initiatie | W0 | 17.3 (17.3) | 10.0 (10.0) | 1.96 | 11.0 / 1.1 |
| initiatie | W0.25 | 9.7 (13.7) | 2.7 (6.7) | 2.14 | 23.2 / 1.1 |
| initiatie | W0.5 | 9.3 (13.3) | 2.7 (6.7) | 2.14 | 5.4 / 1.3 |
| initiatie | W1 | 0 (4.0) | 0 (4.0) | 1.82 | 6.8 / 1.0 |

## With simulated feedback: chunks 1–3 together (90 cards; B1 has fewer)

| Search | Setting | Cards | On-theme strict (theme) | Serendipitous strict (theme) |
|---|---|---|---|---|
| amuletten | B1 | 40 | 40 (40) | 0 (0) |
| amuletten | B2 | 90 | 64 (64) | 31 (31) |
| amuletten | W0.25 | 90 | 50.3 (73.0) | 22.0 (44.7) |
| amuletten | W0.5 | 90 | 38.7 (70.7) | 15.3 (47.3) |
| grafbeelden | B1 | 3 | 3 (3) | 0 (0) |
| grafbeelden | B2 | 90 | 34 (34) | 31 (31) |
| grafbeelden | W0.25 | 90 | 29.3 (56.3) | 26.3 (53.3) |
| grafbeelden | W0.5 | 90 | 28.7 (56.7) | 25.7 (53.7) |
| initiatie | B1 | 80 | 80 (80) | 0 (0) |
| initiatie | B2 | 90 | 56 (56) | 30 (30) |
| initiatie | W0.25 | 90 | 49.0 (54.0) | 24.3 (29.3) |
| initiatie | W0.5 | 90 | 31.3 (36.3) | 8.3 (13.3) |

## Conclusion

With two or three Dutch theme words and no surprise (W0), the text query shows the curator as many relevant objects the plain search hides as the hand-written regex baseline does: 12, 19 and 10 serendipitous strict cards in the first 30, against 12, 18 and 7. Precision is similar or higher (28, 21 and 17 strict, against 27, 20 and 15). So it turns a few curator words into what took an expert 12–14 regex stems. But it does not go beyond that baseline: all but one of its in-place finds lie within the regex's reach. The keywords alone (T0.5) are not enough when the type word is rare in the records, as with *grafbeeld* (6 Ghana records). The surprise knob changes what is serendipitous rather than how much: from s = 0.25 the broader place brings on-theme objects from the wider region (Latin-American amulets, grave figures from across Africa, Melanesian initiation masks), while strict counts fall by a third to a half at s = 0.5. In initiatie the broader type is mostly off-theme. Shannon diversity rises modestly (about +0.2–0.3 over B2 at s = 0.25–0.5). With feedback, s = 0.25 keeps the ranked cards mostly on-theme and the discoveries coming (22–26 serendipitous strict per 90 cards), close to but below B2's 30–31; at s = 0.5 the surprise half dilutes them, and in initiatie the ranking steers back to the plain search's masks. The plain search stays the most precise whenever its type is the theme, but it holds only 3–80 objects. The price of the theme words is a first-search latency of 11–32 s when they add object types whose broader alternatives must be climbed; repeated searches take 1–1.5 s.
