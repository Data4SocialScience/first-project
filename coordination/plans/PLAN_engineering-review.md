# Plan: independent engineering review, 24 Dec 2026

**Pinned commits (checked today after `git fetch`):** pipeline `origin/main` = `2c726d5`; it **contains `9752868`**, so the December work is merged and the review can go ahead. Avatar engine `origin/main` = `d00c600`. I review these two SHAs only, even if the fix agent merges something later. Open PRs to list but not score: pipeline #8, #9, #10, #11, #12, #17, #24; engine: none open.

**Size of the work:** 167 commits since `6e12bd6` (136 by `eesa-shoaib`, 28 by the owner, 3 other), 221 files, +36.5k lines. The engine changed very little (10 commits, 6 files, +31 lines since 27 Nov).

## How I will check each part
1. **What was built.** I'll use `git log` and `git diff --stat 6e12bd6..2c726d5`, grouped by `src/vp/` package (providers, media, orchestration, ledger, adapters). Then I'll map each package to a pipeline stage. I'll separate the developer's commits from the owner's by author.
2. **Does each stage work.** I'll read each stage's entry point and its tests. I'll give each stage the highest level of proof I can find (code, offline test, one real run, repeated real runs). Real runs only count when a job ID appears in the run log, the Drive `Run log.xlsx` and a video file.
3. **Tests.** I'll make a temporary worktree at `2c726d5` (outside the owner's checkouts), then run `uv sync --frozen`. I'll run all 146 test files one file at a time, 8 in parallel, in the background, with real API keys removed and only `PIXABAY_API_KEY=dummy` set. A network guard will block any outside call. I'll sort each failure into product bug or test setup problem. I'll also try to reproduce the suspected `.vp_jobs.json` clash (shared job file). I'll delete the worktree at the end.
4. **Safety.** For each of the six rules (both approvals, spending cap, paid-repeat guard on resume, network deny by default, private-only upload, source check on claims), I'll read the code path from the CLI to the paid call. I'll look for ways around each rule: `run_id=None`, test flags, auto-approve, env overrides and the resume path. I'll cite `file:line`.
5. **Reliability.** I'll count real jobs since 12 Dec in three places: the Drive `Run log.xlsx` (98 rows), `docs/runs/2026-12_one_prompt_runs.md` and the work-log sheet. I'll check that the three agree. I'll count how many jobs produced a final video and group the stop reasons. I'll `git grep` for hard-coded word lists and topic-specific rules (coffee, herbs, "Don", `-ing` rules, exclude lists).
6. **Code health.** The five biggest risks, each with `file:line`.
7. **Approvals.** I'll list every job where an approval was "granted by Shoaib". I'll look for any proof that the owner reviewed it. One exception is already in the records: the 15 Dec coffee job is logged as owner-approved.
8. **Claims.** I'll recount the "31 finished videos", rebuild the $11.37 total and the cost per minute from the ledger rows, and check the presenter cost (28.6 s and 925 GPU seconds) against `docs/HF_GPU_JOB_LOG.md`. I'll confirm with `git grep` that the three 17 Dec presenter fixes are not on main.
9. **Videos.** Downloads go to a new temporary folder (only files from the two links). For each video I'll run ffprobe (length, resolution, frame rate) and ffmpeg `ebur128`, `blackdetect` and `freezedetect`. I'll take 1 frame every 2 s plus frames around each cut (from `scdetect`), and look at them in contact sheets. Clip 6 also gets close mouth crops at full frame rate around the segment joins, to judge the lip-sync.

## What I will sample instead of reading in full
- **Code:** stage entry points, safety paths and the files the tests point to. I won't read the whole repo.
- **Tests:** I'll run all of them, but I'll only read the tests behind failures and behind safety claims.
- **Old and offline clips** (8 clips): ffprobe and 3 frames each, only to confirm what they are.
- **Run log:** all 98 rows, as a table. I'll open individual run notes only for the six live videos and for any job where the records disagree.

## What I expect not to be able to check
- **Voice quality and music:** I can't hear audio, and there is no local speech-to-text (installing a model would mean downloading from outside the two links). I'll judge captions against the script and measure loudness, but I won't say how the voice sounds.
- **Real spend:** I can't see the provider invoices or dashboards (OpenAI, ElevenLabs, Hugging Face). Spend will be marked CLAIMED unless the ledger and the GPU log agree with each other.
- **Live stages:** YouTube upload, a real server, queue and monitoring, and CI (Actions isn't starting). These can only score at the code or offline-test level.
- **The 17 Dec presenter fixes:** they exist only on the developer's PC.
- **Urdu caption accuracy:** I can only partly check it from the frames.

## Changes I suggest to the scoring
1. **Count only owner-approved real runs at the 75% and 100% levels.** Runs that the developer approved himself count as "worked technically", not as accepted. Otherwise the owner gates mean nothing.
2. **Split each area into English/Urdu and 16:9/9:16.** All the finished live videos I've seen in the records are English, 16:9 and about 40 s, so partial credit should follow the "only that part's share" rule.
3. **Give the AI presenter at most 50% while no finished video contains a presenter scene.** Clip 6 is a presenter clip only, and the owner's own avatar rule (ACCEPTANCE D) needs a presenter inside a real video.
4. **Cap "Running it for real" at 25% while CI has never run on the merged code**, whatever the local test results.

I'll give the report a range, not a single number, wherever the proof is missing.

---

# Coordinator's answer, 24 Dec 2026: APPROVED with these changes

Where this section differs from the plan above, follow this section.

**Scoring**
1. **Suggestion 1: not accepted.** The owner asked for an engineering score, so a real run counts whoever approved it. Report approvals separately: add a column to the score table saying whether the owner has accepted that work (yes, no or no proof).
2. **Suggestion 2: accepted for language.** Score English and Urdu separately where it matters. For format, just say what is proven; do not split the points again.
3. **Suggestion 3: accepted.** AI presenter gets at most 50%.
4. **Suggestion 4: not accepted.** Do not cap the area because of a billing problem. Score what exists for each part: CI setup, server, queue, monitoring and owner screen.
5. Always give **one total number**. Add the range next to it, not instead of it.

**Facts to correct**
1. The avatar engine did change. Its main branch before 27 Nov was `754daa9`; since then it has 23 files changed and 1,188 lines added (portrait and Linux support, photo-presenter preparation). Include this work.
2. The commits under the owner's account are mostly merges made for the owner. Do not count them as product work by the owner.
3. The log's statement that the owner approved the coffee video is the developer's claim, not proof. Mark it CLAIMED unless the owner confirms it.

**Save effort**
1. Do not run the whole test suite. The coordinator ran all 146 files on exactly this code today and all passed (three needed a re-run with less load). Quote that as the coordinator's result. Run only the tests behind the six safety rules and any test you have reason to doubt, up to 4 at a time, because another agent is using this PC.
2. Do not reproduce the `.vp_jobs.json` clash. The fix agent has it.

**Add**
1. A short "please listen" list for the owner: which videos and timestamps to check by ear for voice and sound, since you cannot hear them.

Go ahead and finish the review without another approval, unless you find something that changes the plan.

**Update, 24 Dec 2026: the owner has confirmed they did not approve the 15 Dec coffee video (`job_62e9f2b30037`).** The log says "Approval 2 granted by the owner" and quotes an "owner verdict"; both are wrong, or "owner" there means someone else. So no December run has the owner's approval on record. Treat every approval in the logs as the developer's own. In Part 1 (safety and approvals), also say how the system identifies the person who approves, and whether anyone at the keyboard can approve as the owner.

**Correction, 24 Dec 2026:** the coordinator's "all 146 files passed" was measured with `python -m pytest`, and with a Pixabay key available. The fix agent has since shown that on a clean clone the documented command (`uv run pytest -q`, also used by CI) stops at collection with 2 import errors, and that 5 tests fail without a Pixabay key (910 tests: 891 passed, 5 failed, 14 skipped). It also found that the $75 daily cap and kill switch only count spend inside one session. Details and evidence: `plans/PLAN_healthy-main.md`. Check the daily cap finding yourself and use these figures in the score.
