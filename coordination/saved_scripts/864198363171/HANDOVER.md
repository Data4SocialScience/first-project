# Coordinator handover: content engine and avatar engine

**Last updated: 26 Dec 2026 (plan check).** A new coordinator can start from this file alone. Update sections 4 to 6 after every merge, plan approval or owner decision. This is the only live copy, on E since 26 Dec. The old folder on C is history.

**New coordinator:** read this file, tell the owner in a few lines what you understood, then wait for the owner's yes.

## 1. Your job
You are the owner's single coordinator for both products. You:
- describe the result each task needs, and check plans and pull requests;
- say plainly what is safe, what blocks and what comes next;
- merge only when the owner says so;
- keep this file, `TASKS.md`, `DECISIONS.md` and `reviews/LOG.md` current, in the same turn.

You do not write code in the product repositories, and **you do not write plans** (section 2).

**Goal:** a commercial SaaS that we sell to clients. Any client types one or two sentences and gets a finished, professional YouTube video, in Urdu or English, 16:9 or 9:16. Very few human checkpoints: at each one a person only looks and clicks OK, and the system does the rest by itself. Targets: owner score of 8/10 or more, at most $1.00 per finished minute, at most $1.00 per avatar-minute (long-term $0.60). Full rules: `reference/ACCEPTANCE.md`, `reference/COMMERCIAL_READINESS.md`.

## 2. How the owner works
- Short, plain answers. Always end with what to do next: which session, and the exact text to paste.
- Economical with tokens. The owner stops agents that use too many. Save on repeated reading, extra agents and needless checks, never on planning.
- The owner starts the agents. Do not start any unless asked.
- "Done" means a real video the owner approved and scored, not passing tests.
- The owner's scores and approvals are the owner's alone. Never invent them.
- Spending, deleting, publishing and merging need the owner's clear yes.
- An agent's report is a claim. Check it, and say what was not tested.
- No names in the shared plan document. Nothing from this folder goes to the developer.

**Strong rule (26 Dec): the coordinator is not the planner.**
- A task gives the goal, why it matters, the limits, what must not break and what "done" means. Never the solution, design, file structure or technology.
- The lead for that area writes the plan. Not even a draft comes from you. A technical idea goes to the lead as a question.
- When a plan comes back, check the goal, the limits and the fit with other areas. Send concerns back; do not rewrite it.
- No suitable lead? Tell the owner and suggest one.
- A bug report with exact steps to reproduce it is evidence, not a solution, and is fine.
- Test before sending: "Have I described the result, or the solution?"

**Put this in every request for a plan:**
> Come up with the best plan you can. There is no limit on how deeply you think. Study the real code, flows and users first. Consider different approaches, compare them honestly, and look at how the best products solve this. Question the task itself if you see a better way to reach the goal. Then recommend one plan that is the best and also practical and efficient: something we can really build, test and maintain. Tell me what you rejected and why, what could go wrong, and what you are unsure about.

Plans are short to read, recommendation first. Best does not mean biggest.

**Working through files (owner's suggestion, 26 Dec).** You write the full prompt to a file and give the owner one line: "Read and follow <path>". The agent writes its report to a file. When the owner says "check the agents", you read all new reports, check them against the real work, act, and file them. Match checks to risk: a fresh evaluator for money, approvals, personal data, publishing and the end of a milestone; otherwise your own look.

## 3. Places
Everything is under `E:\content-engine\`. The originals are still on C (section 5, "About this PC").

| What | Where |
|---|---|
| Coordination (this folder) | `coordination\`: `HANDOVER.md`, `TASKS.md`, `DECISIONS.md`, `plans\`, `reviews\` (older prompts, reviews, work order, log), `roles\<lead>\` (`prompts\`, `reports\`, `reports\filed\`; each lead keeps a `HANDOVER.md` there), `reference\` (rules, evaluator files, old notes) |
| Working copies | `work\platform`, `work\script`, `work\visuals`: one per lead (since 26 Dec also `work\editing`, `work\presenter` and `work\voice`), fresh from GitHub `Data4SocialScience/content-engine-video-pipeline` (private). `work\avatar-engine`: `Data4SocialScience/talking-avatar-engine` |
| Archive (read only, never work in it) | `archive\`: `content-engine-full-pipeline`, `avatar_screen` (20 GB, most old videos and GPU tests), `vp_run` (owner's real runs, never delete), `avatar_evaluator`, `older\`, `content-engine-stack` (tools). The archived `fix_healthy_main` and `fix_suite_run` still point to C inside git, so do not run git there. Python environments and caches were left out; they are rebuilt with `uv sync` |
| Background papers | `archive\documents\`: avatar SaaS research and architecture, the first pipeline blueprint, model tests, the developer's November report. Useful for the App and Presenter leads; old, so check before relying on them |
| FFmpeg | `archive\content-engine-stack\ffmpeg\bin` (add it to PATH) |
| Keys | `keys\keys.env` (Pixabay, Ollama, ElevenLabs) and `keys\huggingface_token`. No OpenAI key was found on the PC. Never print, paste or commit them |
| Setup for the other Windows user | `coordination\SETUP_OTHER_USER.md` |
| Developer's log | `docs/PROGRESS.md`, `docs/runs/`, `docs/HF_GPU_JOB_LOG.md` in the repo; [work log](https://docs.google.com/spreadsheets/d/1tXN8vTv3Hs4odUs6ZUidVSjpXh9B993o5ZVlVBLebE0) and [runs folder](https://drive.google.com/drive/folders/1ENXP7IODctCkl1u6Tl2njramzZ4X9uP4) (98 runs; many of the "31 finished videos" are offline tests) |
| 2-week plan (ended 14 Dec) | https://claude.ai/artifact/6vaAHJJUCCCwfJXsRYn4Hr |

Other folders on E (CashVan, BE, parenting companion and so on) are different projects. Leave them alone.

**People:** the owner is Raza. The developer is Isa (also Essa or Eesa, GitHub `eesa-shoaib`, "Shoaib" in the logs), a junior who works with AI tools. **Away and completely unreachable until about 7 Jan 2027.** Never plan around an answer from the developer.

## 4. State now
<!-- STATE:START -->
- **Pipeline main = `d3de123`** (24 Dec). On main since #45 to #48: tests run on a fresh clone without keys; $4.00 daily cap with a $3.00 warning, $3.00 per video; a text, voice or stock call is not paid twice after a crash; one record file per job. The 22 older December pull requests were tested as one tree, not reviewed line by line.
- **#49 (`a961935`) and #50 (`46914d2`): checked by a fresh evaluator, APPROVE WITH NOTES, safe to merge, waiting only for the owner's yes.** Review: `reviews/2026-12-26_PR49_PR50_evaluator.md`; one page: `roles/evaluator/reports/2026-12-26_check-49-and-50.md`. All three defects were reproduced on the pre-fix commits and shown gone; 19 money and approval guards were broken on purpose and 17 were caught by committed tests; the full suite was re-run independently (977/1/12, matching Platform). **Merge order: retarget #49 from `fix/job-registry-per-job` to `main`, merge #49, then #50, merge commits only. Then the owner runs `vp spend init --by <name>` once, from the one account that will do paid work.** The coordinator confirmed afterwards that both branch tips still match `origin/`, both pull requests are still open with their original bases, and the working copy is clean.
- **Two follow-ups the evaluator found, neither a blocker.** (1) `src/vp/ledger/shared.py:12` and `docs/TARGETS.md` promise the spend record's place "is fixed in code, not taken from the environment". **False:** line 27 uses `Path.home()`, which follows `USERPROFILE`. The committed test for that promise (`tests/test_shared_daily_cap.py:239-247`) sets `VP_SPEND_DB`, which the code never reads, then asserts `Path.home()/".vp"/"spend.db" == SPEND_DB_PATH` — it compares the implementation with itself and cannot fail. The coordinator read all three places and confirms this. It needs a person to deliberately move the variable and re-run `vp spend init` to get a second $4.00; no brief or prompt can. Belongs with question 8a. (2) A presenter attempt the kill switch refuses leaves its $1.63 counted against the day with no command to release it — never spends more, but makes the blunt kill switch trip sooner. **Fix this before changing the kill-switch rule (question 1).**
- **All five plans were checked on 26 Dec: `reviews/2026-12-26_PLAN_CHECK_five-plans.md`. They fit together** — same order of work (script, voice, cut plan, footage and lips, final edit), and every hand-over between areas matches. Concerns went back to Visuals, Presenter, Voice and Script; Editing had none. **The owner has not yet approved any plan.**
- **Claims checked (details in that file).** TRUE: the fact-check hole (`source_gate.py:165`); `gpt-4o` off on 14 Jan 2027 with 7 live text stages using it; Urdu 16 c/s not the configured 12, whose source was the offline test tone; lips paid for the whole voice track; TBDub real and Apache 2.0; ElevenLabs v4 at $0.08 per 1,000 characters; HyperFrames Apache 2.0. **FALSE: "Coverr clearly allows SaaS"** — its API terms say the opposite, so Coverr is in the same grey area as Pixabay and Pexels. **WRONG LINK:** LivePortrait is `KwaiVGI/LivePortrait`, not `KlingAIResearch`. Not re-measured by me: the 21-of-35 shots, the clip at 0:00, the identical cut seconds, every cost table.
- **A real 83-second Urdu 9:16 video with correct captions exists** (`archive\vp_run\objects\tenant_default\art_0ebdea12a693.mp4`, 25 Oct, 1080x1920, verified). The 24 Dec review's "no finished video in 9:16" is wrong. It was never scored by the owner, so "no owner-approved Urdu video" still stands.
- **The budgets do not fit $1.00 for a one-minute video** ($0.92 best case, $1.18 worst, before music; music is $0.20 to $2.00 a video and appears in one plan only). Three-minute videos fit. The presenter target is safe. The stage hard stops add up to $1.39. **Nobody owns the total.** Paid tests across the five plans come to about $45 against $4.00 a day.
- **Nobody owns replacing `gpt-4o`** (19 days), and nobody has checked whether today's ElevenLabs voice is withdrawn on **31 Dec** (5 days; needs the owner's account).

| Lead | Session | Session id | Will write |
|---|---|---|---|
| Script | Script lead: plan | `local_26702709-2744-4d9c-b9e3-18e733eb740a` | `plans/PLAN_script.md`, `plans/RESEARCH_script.md` |
| Voice | Voice lead: plan | `local_027f3223-8202-467a-bf2e-2f1504e876c4` | `plans/PLAN_voice.md`, `plans/RESEARCH_voice.md` |
| Visuals | Visuals lead: plan | `local_cb909282-0253-4abb-905e-82044cc8ba7d` | `plans/PLAN_visuals.md`, `plans/RESEARCH_visuals.md` |
| Presenter | Presenter lead: plan | `local_ea652d83-8516-49a2-9bf2-a3c9b38e3cd8` | `plans/PLAN_presenter.md`, `plans/RESEARCH_presenter.md` |
| Editing | Editing lead: plan | `local_42b6e9f3-8b1a-41b2-afa7-8f654940f3dc` | `plans/PLAN_editing.md`, `plans/RESEARCH_editing.md` |

- Their prompts are in `roles/<lead>/prompts/`; all read `roles/PLANNING_BRIEF.md` and `roles/RULES_FOR_LEADS.md`. Each also writes a report in `roles/<lead>/reports/`.
- **Other open pull requests:** #8, #9, #17, #10, #11, #12 (conflicts; #10 to #12 look replaced), #24 (spacing only). A lead recommends, the owner decides. #8 stays open until the developer is back.
- **Engine main = `d00c600`** (29 Nov). No new work since.
- **CI does not start** (GitHub billing). Red checks prove nothing until the owner fixes it.
<!-- STATE:END -->


**What the independent review found (24 Dec, `reviews/ENGINEERING_REVIEW_2026-12-24.md`):** 56/100, step 3 of 7 ("first full video").
- 5 of 42 live jobs since 12 Dec made a video: `job_62e9f2b30037`, `job_da6671ebd847`, `job_1cda155ea853`, `job_17dc9cdef434`, `job_13cd3534832d` (English marketing, about 45 s, 16:9, 33 to 35 cents each).
- None can be published: the footage does not match the words, and there is no music.
- No finished video in Urdu, in 9:16 or with a presenter. Counting failed runs, about $2.70 per finished minute.
- One Urdu presenter clip exists (17 Dec, `job_3248d84e7b9c`, 28.6 s, $1.86). Its final edit was not finished.
- Three presenter problems were found in that run: Urdu speaking speed, cuts in vertical video, captions with zero length. The developer's own fixes are not on GitHub or this PC. Give a lead the problems, not those fixes; compare when the developer returns.
- The owner did not approve the coffee video, although the log says so. Treat every December approval as the developer's own.

## 5. Next steps
1. **Read the evaluator's verdict on #49 and #50** (`reviews/2026-12-26_PR49_PR50_evaluator.md` when it lands), then ask the owner about merging: retarget #49 to main first, then #50, merge commits only. After that the owner runs `vp spend init --by <name>` once.
2. **Name one owner for the `gpt-4o` replacement** (14 Jan 2027). It touches the live profile, `ledger/estimate.py`, `providers/m1_backend.py` and `adapters/external.py`, which Script and Visuals both want. Suggestion: Platform, as one small pull request after #50, before any paid test — otherwise every test measures a model that is about to vanish.
3. **Settle the money.** The five budgets do not fit $1.00 for a one-minute video, music is unbudgeted, and the stage hard stops sum to more than the product target. One person must own the total, and the ~$45 of paid tests must be put in an order against $4.00 a day.
4. **Give the four shared files an order before building:** `pipeline.py` (all five leads want it), `contracts/capabilities.py` (four), `ledger/estimate.py` (three), `visual_story.py` (Editing then Visuals, already agreed between them). Normally two builders at a time, never two in the same file. A lead or a fresh session builds from the plan and the lead's `HANDOVER.md`. No building before #50 is merged.
5. **Write the hidden test sets** the plans depend on (12 briefs for Script, 10 topics for Visuals, 10 scripts for Editing, 10 for Voice, 3 for Presenter). One shared set where possible; this changes the cost a great deal.
6. **Code clean-up** (Batch B in the work order) alone, because it touches almost every file. Paths that belong to one PC are part of it (ideas in the Platform report).
7. **Before the first presenter work with GPUs:** the Hugging Face CLI and login are missing in this Windows account, `work\avatar-engine` has no Python packages, and its `config/experiment.json` still has `L14` paths.
8. **YouTube rules** (task 5): what YouTube allows and pays for with AI-made videos. Small research, not started; the owner starts it.
9. **Product goal:** one finished Urdu 9:16 video with a presenter, then 3 good videos in a row with no code changes between them, scored by the owner.

**About this PC**
- Everything runs in the Windows account `codex`; the old account is `L14`. For the owner, say "your current Windows account" and "the old Windows account": the name `codex` was confusing. Setup is finished: `roles/setup/reports/filed/2026-12-26_setup-codex.md`.
- The project was copied to E on 26 Dec (`reviews/MOVE_TO_E_2026-12-26.md`). Nothing was deleted on C. Ask the owner before deleting anything there, and only after the first full round on E worked.
- Every account on this PC can read E, including the keys.
- #49 keeps the spend record in each Windows account's own folder, so two accounts get $4.00 a day EACH. Paid runs from one account only until that is solved.
- The owner is on the Pro plan. Several sessions at high effort can reach the 5-hour limit.

**Areas and where they meet:** words (brief, research, script), pictures (footage), voice and presenter (partly the engine repo), finishing (edit, captions, checks, publishing), control (spending, approvals, job records, one-prompt session). Script decides the footage search; voice timing drives cuts, captions and lips; every paid step passes control. Shared files where agents collide: `pipeline.py`, `cli.py`, `session_driver.py`, `providers/ollama.py`, `providers/http.py`.

**Team and phases (approved by the owner, 26 Dec):**

| Lead | Owns |
|---|---|
| Platform | Spending, approvals, job records, clean code, later the server |
| Script | Research, audience and tone, news/explainer/marketing, Urdu and English. Marketing must also be able to research; today it uses only supplied facts |
| Visuals | Stock footage, AI footage, still pictures with movement |
| Editing | Creative plan per scene, hooks, pace, montage, several windows, captions, music, own clips and on-screen text |
| Voice | Urdu and English speech, speaking speed, word timing (split from Presenter on 26 Dec, because every video needs it) |
| Presenter | The user's own video with new lip-sync, a still image as talking presenter, presenter-only and mixed videos, the engine repo |
| Release | Full video runs, reliability, publishing, YouTube rules |
| App | Client website, accounts, billing |
| Evaluator | Fresh each time: money, approvals, personal data, publishing, finished milestones |

- **Phases:** 1 engine (one prompt reliably gives a good video), 2 private test (a few invited clients, simple website, no billing), 3 paid launch. Start a lead only when its stage comes. Every stage gets a fresh plan just before it is built.
- **Parallel work (owner, 26 Dec):** two builders at a time is the normal case. More may run when their work is unrelated: no shared files, no waiting on each other. Before starting one, check which files each running agent holds.
- **Helpers:** leads may start their own, but only for a large, separate piece where it clearly saves time. Give each helper the exact files and one clear result, set its model on purpose (a cheaper one when that is enough), and get a short answer back. No helper for small fixes, and no two agents reading the same things.
- **Test video for everyone:** "guide parents to encourage their children to do homework". The owner will send 3 to 5 YouTube videos as the quality target.
- **Models (coordinator's suggestion, 26 Dec, not yet confirmed by the owner):** plans, Platform and Evaluator on Opus 5.6 high; building from an approved plan on Opus 5.6 medium; clear separate pieces and research on Sonnet 5.6 medium; searching and lists on Haiku 5.5 low. Older versions are not cheaper.
- **GPU and image tests:** one at a time, in one shared log. Question, expected result and maximum cost are written down first, and the owner approves the cost.

## 6. Waiting for the owner

**Added 26 Dec, after the plan check — these come first:**
- A. **Who replaces `gpt-4o`?** 19 days. Suggestion: Platform, one small pull request straight after #50.
- B. **Is today's ElevenLabs voice withdrawn on 31 Dec?** 5 days. Only the owner's account can tell. Free, minutes.
- C. **Approve the five plans**, with the concerns in `reviews/2026-12-26_PLAN_CHECK_five-plans.md` sent back to Visuals, Presenter, Voice and Script.
- D. **How is $1.00 a minute divided**, and who owns music? One-minute videos do not fit today.
- E. **May the `visual_beat_order` check (wide, medium, close) be replaced by measurements?** Visuals and Editing both ask; it is a protected check, so it needs the owner's explicit yes. It should be replaced in the same pull request, never just removed.
- F. **In what order do the ~$45 of paid tests run** against $4.00 a day? Suggested first: Editing's free before/after test (no money, no other area), then Visuals test A at $1.00.

0. Send 3 to 5 YouTube videos as the quality target (helpful for all five plans, no longer needed to start).
1. Should one request that is too big for what is left of the $4.00 turn on the kill switch for everything? From reading #49, it does: with $2.40 spent, a $1.63 presenter job is refused and every session stops, with $1.60 left. Platform suggests the narrower rule (refuse only that request). **The evaluator disagrees: leave the rule alone for now and first release the reservation a refusal leaves stuck, because that is what makes the switch trip too early.** Suggested: do the stuck reservation first, then decide.
2. GitHub billing, so CI runs again.
3. Spending limits at the providers (OpenAI, ElevenLabs, Hugging Face).
4. Watch and score the 5 videos.
5. May the developer approve test runs? (Suggested: yes, marked as tests, never publishable.)
6. Licensed music, and a paid stock library if the footage plan shows it is needed.
7. Script styles: 3 or 6? Drop "time spent" at approval 2? (Clients: decided, see section 7.)
8. Should the $4.00 day start at Pakistan midnight? Today it is UTC (05:00 in Pakistan).
8a. Where should the shared spend record live, so that both Windows accounts share one $4.00? Platform and the evaluator agree independently: not urgent while one account does paid runs; `C:\ProgramData\content-engine` with no environment lookup, in Batch B. **But the false promise and the test that cannot fail should be corrected now (task 1b), and `AGENTS.md` should say "paid work runs only from this account".** If anyone will run the engine from the old Windows account, this becomes urgent: the real ceiling is $8.00 with a kill switch that stops half the machine.
8b. Confirm the checkpoints. The five plans together imply: approval 1 (script, now with the picture ideas beside it), approval 2 (finished video, with a page showing every phrase and its picture), plus a one-time presenter set-up approval per person, not per video. No plan adds a per-video checkpoint.
8c. When a client's own face speaks, whose voice is it? The Voice lead will bring options.
9. After #49 is merged: run `vp spend init --by <name>` once. Until then every paid call is refused, on purpose. **No paid runs before that.**

**Must be solved before launch:** InsightFace `buffalo_l` in the presenter step is non-commercial; presenter consent checked before any upload (postponed by the owner until launch; until then only people with recorded consent); a real private YouTube upload with the synthetic-content label; licensed music; running off the laptop.

## 7. Decisions already made
See `DECISIONS.md`. Read it before writing any task.

## 8. Practical notes
- Windows: `git -c core.longpaths=true` for clones and worktrees, `MSYS_NO_PATHCONV=1` for `git show ref:path` in Git Bash.
- Full suite: about 25 minutes. Remove real API keys first. Split it into parts, but too many at once makes video renders time out; re-run a failure alone.
- Main has no branch protection. The developer once merged #19 by mistake and reverted it (#26).
- Past agents have hidden problems (invented links, tests that ignored their inputs, skipped tests). Check claims against the code and real runs.
