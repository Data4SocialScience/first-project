# Test A: result

Visuals lead, 28 December 2026. Run `test-a-20261228`, commit `f683916`, limit 230 cents.

**No model passes, and the pair does not pass either.** All six rounds were finished. No answer was lost, none was unusable, and nothing was sent twice. The picture checker must not be used to approve clips.

## The script's report, word for word

**No model passes.**

| Model | Round | Result | Bad clips let through | Good clips lost | Urdu mistakes | No usable answer | Real cost | One check of a finished minute |
|---|---|---|---|---|---|---|---|---|
| gpt-6-luna | 1 | not passed | 5 of 40 (C2, H7, H8, H11, W5) | 4 of 28 (C7, H5, W3, W8) | 0 of 8 | 0 | $0.0240 | $0.0076 |
| gpt-6-luna | 2 (only for the pair) | not passed | 9 of 40 (C2, H1, H6, H7, H8, H10, H11, W5, N8); on the list of faults: H6 | 3 of 28 (W1, W8, W10) | 0 of 8 | 0 | $0.0242 | $0.0076 |
| claude-haiku-5.5 | 1 | not passed | 4 of 40 (C2, H8, H11, W5) | 4 of 28 (W1, W3, W8, G7) | 1 of 8 (G7) | 0 | $0.0302 | $0.0094 |
| claude-haiku-5.5 | 2 (only for the pair) | not passed | 7 of 40 (C2, H7, H8, H10, H11, H12, W5) | 6 of 28 (H5, W1, W3, W8, W10, G7) | 1 of 8 (G7) | 0 | $0.0290 | $0.0092 |
| gemini-3.5-flash-lite | 1 | not passed | 11 of 40 (C2, C6, C10, H4, H7, H8, H10, H11, H12, W5, N13); on the list of faults: C6, H4 | 1 of 28 (W8) | 0 of 8 | 0 | $0.1404 | $0.0447 |
| gpt-6.1-terra | 1 | not passed | 4 of 40 (C2, H7, H8, W5) | 4 of 28 (C3, C5, W8, W10) | 0 of 8 | 0 | $0.2206 | $0.0700 |
| pair: gpt-6-luna + claude-haiku-5.5 | 1 | not passed | 4 of 40 (C2, H8, H11, W5) | 6 of 28 (C7, H5, W1, W3, W8, G7) | 1 of 8 (G7) | 0 | - | - |
| pair: gpt-6-luna + claude-haiku-5.5 | 2 | not passed | 6 of 40 (C2, H7, H8, H10, H11, W5) | 6 of 28 (H5, W1, W3, W8, W10, G7) | 1 of 8 (G7) | 0 | - | - |

- gpt-6-luna: 9 of 69 answers changed between the rounds (H1, N8, W1, H10, W3, C7, W10, H6, H5)
- claude-haiku-5.5: 5 of 69 answers changed between the rounds (H10, H7, W10, H5, H12)
- Booked in the spend record, with the trial calls: 110 cents
- Answers that hit the length limit: 0

## What the numbers say
A round may let through at most 2 of 40 bad items, none from the list of faults, and may lose at most 4 of 28 good ones.

- **Every round fails on bad clips let through.** The best round let 4 through (Haiku round 1, Terra round 1).
- **Good clips lost** stayed within the limit in every single model's round except Haiku round 2 (6). The pair lost 6 in both rounds.
- **The skateboard clip (W4)** was rejected by all four models in all six rounds.
- **Urdu (8 items):** no mistake by Luna, Gemini and Terra. Haiku lost one good clip (G7, a clock for "time passes quickly") in both rounds, because it read the maker's name on the clock as a brand.
- **The second round was useful:** Luna changed 9 of 69 answers and Haiku 5, and both let more bad clips through than in round 1.

## Where the models fail
Of the 40 bad items, 14 are real shots that the owner rejected, and 26 are clearly wrong on purpose (24 written by me, 2 text cards from the reviewer's list). **Nearly all misses are real shots.** Of these 26 only two passed, once each (N8 with Luna, N13 with Gemini).

| Clip | Words | Owner's reason | Models |
|---|---|---|---|
| C2, coffee mug | "technique tweaks for optimal aroma..." | A cup only. The making of coffee would be stronger | let through in 6 of 6 rounds |
| H8, sun behind clouds | "effortlessly. Frequent leaf" | Gloomy, the opposite of bright sunlight | let through in 6 of 6 |
| W5, walk in snow | "a productive day. Walking in daylight helps you wake" | Looks like a gloomy evening | let through in 6 of 6 |
| H7, bright bathroom | "of sun daily. The bright sunlight outside..." | no note | let through in 5 of 6 |
| H11, lavender with bees | "journey: plant one herb pot this weekend..." | no note | let through in 5 of 6 |
| W8, face in the light | "more awake. Walking" | Good: shows the sunlight, and the person is awake | lost in 6 of 6 |

The models agree with each other on these clips and disagree with the owner. Four of the six (C2, H7, H8, W5) are also clips that I had marked as fitting before the owner answered, and W8 is one that I had marked as not fitting. My reading, not proven: the questions ask whether the thing is there and nothing is wrong. The owner also judges mood, light and how strongly the picture tells the sentence. A dearer model did not help: Terra made the same mistakes on C2, H7, H8 and W5.

## Money
| | |
|---|---|
| Real cost reported by OpenRouter, with the trials | $0.447 |
| The same with the 5.5% credit fee | $0.472 |
| Booked in the spend record | $1.10 (4 cents trials, 106 cents rounds) |
| Day's total before the trials / before the rounds / after | $0.00 / $0.04 / $1.10, 88 paid calls |

Booked is higher than real, because each call is rounded up to a whole cent. What is left of the $2.30 is not used.

## What this means
- By the rule the result is "no model passes". No limit, question, label or rule was changed, and no other pair was tried.
- The 35 shots have now been seen together with the answers. If the questions are ever changed, these shots can no longer prove that the change works. That needs new shots with the owner's labels, and a new yes for the money.
- Whether to do that is for the coordinator and the owner to decide. I start nothing.

Raw answers: `roles/visuals/test-a/replies` (not in git).
