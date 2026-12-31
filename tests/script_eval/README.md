# Planted errors: how good is the fact check?

`planted_errors.yaml` holds 120 sentences about 12 invented pages, half Urdu and half English. 60 are true and 60
are false in one planted way: number, name, date, a dropped "not", too strong, invented promise, wider group,
cause, or an added detail.

| Command | Cost |
|---|---|
| `uv run python -m tests.script_eval.fact_check_eval` | free: prints size and estimated cost |
| the same with `--paid --run-id ID --out FILE` | paid: needs the owner's approval file and the shared spend record |

The paid run uses the pipeline's own evidence review, so it tests what really runs, and every call counts in the
shared spend record.

**Pass line:** every wrong number and name is caught, at least 95% of all false sentences are caught, and at most
10% of the true ones are refused.

**The model and the code are reported apart.** `caught_share` is what the whole check catches. `model_alone` is
what the model said before code overruled it, so a miss by the model stays visible even when code repairs it.
The free tests use replies written by hand. They cannot show whether `gpt-4o` catches false sentences; only
the paid run can.

An unusable reply accepts nothing, is listed, and means the run has not passed. The result is saved after every group.

## The test for at most $1.00
1. The whole set once on `gpt-4o`, today's model. Estimate 16 to 30 cents; the run stops itself at 70.
2. If money is left: the same set on a model from another company, or a second run to see whether the result is stable.

## Real scripts, old way against new way (`real_scripts.py`)
The topic of the owner's test videos, the impact of AI on society, in Urdu and English, one minute each. For each language the pages are searched once, and three
scripts are written from them: the new stage with `gpt-6.2-sol`, the new stage with `gpt-6-luna`, the old stage with
`gpt-6-luna`. Then both possible checkers of the new stage judge the 120 planted sentences, each alone and both together. It goes through OpenRouter,
needs an approval file for at most $1.00, and stops itself at 95 cents. `scripts.md` shows the scripts under letters;
`key.json` says who wrote them. `uv run python -m tests.script_eval.real_scripts` is free and prints the plan.

**When the new stage is good enough to write the test videos (written on 28 December, before the first paid call):**
1. A checker passes the line above. If only both together pass it, both must agree in the stage.
2. The new stage finishes both scripts, and its last look refuses no sentence.
3. Read without knowing the writer, a new script is preferred to the old one in both languages. An Urdu reader judges
   the Urdu one.

If 1 fails, the stage stays off for every video that nobody reads first.

## Does the new way sound more spoken? (`real_scripts.py --spoken-urdu`)
Only Urdu, three topics (AI and society, solar panels, floods in cities). Both ways get the same pages and the same writing
model, `gpt-6-luna`, so only the way of writing differs. Six scripts of one minute, no voice, no pictures.
Needs an approval file for at most $1.00 and stops itself at 95 cents. Estimate: 58 to 88 cents booked, less on the real bill.
The new way also makes its picture notes here, one call for each script (at most 3 cents together). They are saved in
`scripts.json` and not shown to the reader, because they would give away the writer.

**The new way is better for spoken Urdu when (written on 30 December, before any paid run):**
1. A person who speaks Urdu reads `scripts.md` without knowing the writer and prefers the new script in at least 2 of 3 topics.
2. The last look refuses no sentence of a new script.
3. Every new script reaches at least 85% of the asked length.

`key.json` holds the writer and the counts of `vp.scripting.spoken`. The counts explain a result; they do not decide it.
Three topics show a clear difference only. The old writer runs once here, without its search-and-rewrite round.
`--count FILE...` counts any saved script, free.

## The script part of a real video (`script_part.py`)
One sentence in, a checked script out, through the real pipeline and the real models, then a stop where a person would
approve. No voice, no pictures. `uv run python -m tests.script_eval.script_part` is free and prints the brief. The paid run
needs `VP_NETWORK_POLICY=allow_listed`, an approval file for the run, and the shared spend record. Estimate: 15 to 35 cents a run.

**When the old writer with its repairs is good enough for the next test video (written on 28 December, before the first
paid run).** The topic of the test videos, two runs in Urdu, and one in English if the money allows it:
1. Every run reaches approval 1 by itself.
2. The last fact check of each script read all of its sentences and refused none.
3. Each script has 85% to 100% of the asked length, a closing sentence, and no announced part that stays empty.
4. A person who reads Urdu says that it answers the topic and would let it be spoken.

## What this smaller test cannot prove
- Which model writes best, or how good the Urdu sounds. The planned comparison of writers is not in the budget.
- That whole videos finish. The 12 hidden briefs are not approved.
- That long, messy pages work as well. These pages are short; real ones have up to 12,000 characters each.
- Small differences. With 60 false sentences, one miss is almost 2 points, and one run says little about luck.
- That the Urdu is natural. An AI model wrote it, and a native reader has not checked it yet.
