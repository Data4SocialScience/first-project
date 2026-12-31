# Presenter report: no video without the person

28 December 2026, Presenter lead. No paid calls. Pull requests: https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/71 and https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/74

## Answer (updated 28 December, later the same day)
**With PR 71 and the new PR 74 together, no run is finished without the person when a person was asked for.** This holds for one prompt, a hand-written brief, a new run and a resumed job, with every planner. Neither is merged yet. The check looks at the plan: at least one scene, or the split-screen video, must show the person. It does not check how long, and in split screen the 16:9 video still has no person.

**It also means:** until a planner can plan the person, a real profile makes a presenter video only as **split screen, in the extra vertical video of a long-form job**. Everything else is refused, most of it before the script is paid.

## Done in PR 71
1. **`brief.py`:** a brief with lip-sync settings but no `presenter` line is refused.
2. **`session_driver.py`:** `presenter footage` and `photo` are refused at the start, from the prompt and from the owner's profile, with "not connected yet". Two more ways are closed: the same words without the bar ` | `, and typed as a correction. Both were ignored without a word.
3. **Style note:** corrected, the setting is the same. It is only true once PR 54 is merged.

Runs without a presenter, offline runs and the rehearsal start as before.

**Proof:** the new tests failed on `main`; the refused prompts ended there as "delivered". Now 289 passed, 12 skipped, for this area only.

**Merge after PR 54 and PR 67.** `docs/PROGRESS.md` needs the usual merge of `main`.

## The third fault, solved by PR 74
**The real shot planner never plans the person.** `src/vp/providers/ollama.py` tells the text model that every scene must be stock footage. It does not read the list of allowed sources that `pipeline.py` sends. Nothing refuses a plan without the person.

| Hand-written brief with `presenter: footage` | What happens without PR 74 |
|---|---|
| Presenter profile, full picture | Paid video **without the person** |
| Presenter profile, split screen | The person is only in the extra vertical video |
| Normal profile (presenter switched off), full picture | Paid video **without the person**; the brief check only warns if the lip-sync part is missing |

I read this from the code, on all branches. I did not run it with a real text model. **My report of 27 December said the old route works from start to finish. That was only tested with a stand-in planner; I corrected it.**

## The guard in `pipeline.py` (https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/74, on top of PR 70)
It stops the run with a clear message:
1. **Before the script is paid,** when it is already certain: the profile has no presenter, or its planner plans only stock footage.
2. **Right after the shot plan,** for every other planner.
3. **On every resume,** also for older jobs waiting at approval 1 or 2.

**A fourth way to lose the person, found while building:** split screen shows the person only in the extra vertical video of a long-form job. The 16:9 video stays stock footage; the manual says so. A short, or a job with the vertical video switched off, was finished without the person. The guard refuses those too.

**One rehearsal changes, please check:** the example kit with an own vertical video (1080x1920) makes a short in split screen. That rehearsal used to finish without the person and is now refused. All other rehearsals are the same.

**Proof:** the new tests fail without the guard and pass with it. 348 tests of this area pass, 12 are skipped, 3 fail; none of the 3 comes from this change (one is the known one; two came from the older PR 70 and Editing has repaired them since). Together with PR 67 and PR 71: 114 passed, with the real example kit and split screen.

**Still to do when the new route is connected:** teach the planner, or Editing's cut plan, which scenes the person speaks, and then take the planner off the list `STOCK_ONLY_PLANNERS` in `pipeline.py`. A test reminds us.

## Not tested
The full suite, and anything with a real text model.
