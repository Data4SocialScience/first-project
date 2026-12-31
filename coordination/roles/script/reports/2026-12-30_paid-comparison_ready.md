# Paid comparison of the Urdu scripts: prepared, not started

Written by the Script lead, 30 December 2026. **Nothing was paid. Nobody has asked the owner yet.**

## What it is for
Does the new way of writing give scripts that sound more like a person speaking Urdu than today's way? If yes, it can be
switched on for a first real video. If no, it stays off.

## What happens
- Three topics, one minute each: AI and society, how solar panels make electricity, why cities flood in heavy rain.
- Both ways get the same pages and the same writing model. Only the way of writing differs. Six scripts, no voice, no pictures.
- The new way uses what the owner decided on 30 December: the preferred text as a model, the ten approved pairs, the voice
  of a good teacher, English words only when people really say them.
- It also makes the picture notes. They are not in the owner's sheet; Visuals and I read them afterwards.

## What it costs
At most $1.00. It starts no further step when 95 cents could be passed. Estimate: 58 to 88 cents booked, less on the bill.
If the money runs out early, the last topic is missing and the result says so.

## Before it may start
1. Done: both pull requests are merged, my copy stands on main `9be35b2` (branch `test/urdu-comparison`, no changes).
2. The owner types this in the chat of the Script lead: **Run the test: the Urdu comparison with three topics, at most $1.00.**
3. The coordinator says that no other paid run is going until this one ends, and writes the approval file
   `coordination\approvals\urdu-comparison-20261230.json` with the owner's words:
   `{"provider": "openrouter", "max_budget_minor": 100, "currency": "USD", "purpose": "Urdu comparison: three topics, today's way and the new way, main 9be35b2", "approved_by": "Raza", "approved_how": "<the owner's words, place and date>", "expires_at": "<12 hours later, with +00:00>"}`
4. **Best after 05:00 Pakistan time.** On 31 December at 03:20 there were $1.21 left of the day's $4.00. The start needs $1.00 free.

## The start
`tools\urdu_comparison\start.py`, with the `.venv` of `work\script`, through the waiting line. `--check` and `--rehearse` are free.
`--paid` starts only when all checks pass: right main, no changes, key there, $1.00 left today, no kill switch, approval for
exactly 100 cents and still valid, never started before. It cannot be started twice.

## Gone through free of charge on 31 December
- `--rehearse` (twice, the second time through the waiting line): the same command with made-up replies, its own spend record and no real key. Six scripts, 36 calls, no step failed. The real spend record was not touched.
- `--check`: stops only because there is no approval file yet. Seven wrong or missing conditions were tried, each one stops the start.
- The key is there and works; $4.66 credit is left at OpenRouter (free question).
- The sheet: `tools\urdu_comparison\sheet.py` builds it from the result, then the coordinator's `make_sheet.py`. Tried with a real one-minute text and with one topic missing, gone through to the end.
- **Not shown by this:** how the real models answer, how long it takes, and whether the app lets the paid start through. On 28 December the app blocked a paid start; if that happens again I stop and say so.

## What the result means
Written before the run: `sheet_urdu-comparison\WHAT_THE_ANSWERS_MEAN.md`. In short, the new way passes when the owner takes its
text in at least 2 of 3 topics without knowing which is which, the last fact check refuses none of its sentences, and each of its
scripts reaches at least 85% of the asked length.

## The sheet for the owner
About 10 minutes: three topics in two halves each, then the text about washing hands alone, then two questions. The coordinator checks it and hands it over.
