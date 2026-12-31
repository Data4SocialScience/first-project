# Coordinator handover: content engine and avatar engine

**Last updated: 30 Dec 2026 (new Claude account, all leads started again).** A new coordinator can start from this file alone. Update sections 4 to 6 after every merge, plan approval or owner decision. This is the only live copy, on E since 26 Dec. The old folder on C is history.

**New coordinator:** read this file, tell the owner in a few lines what you understood, then wait for the owner's yes.

## 0. Start here in another Claude Code (owner, 29 Dec 2026)
The owner may continue in another Claude Code when the weekly allowance runs out (99% used on 29 Dec 02:20, full again on 2 Jan 13:00 Pakistan). Chats and session ids do not come along; files do. Same PC, same Windows account `codex` (the spend record, the Hugging Face login and GitHub belong to it).
**The owner opens only the coordinator, in the folder `E:\content-engine\coordination`. When the owner says so, the coordinator starts the leads (owner, 29 Dec):** one session per role, same folder, named after the role ("Script lead", "Platform lead" ...), first only those that have work now: Script and Platform. If this Claude Code has no tool for starting sessions, give the owner the sentences to paste. Put the new session ids into the table in section 4.
- Coordinator: `Read and follow E:\content-engine\coordination\HANDOVER.md`
- First message for a lead: `You are the Script lead. Read roles\RULES_FOR_LEADS.md, roles\TURNS_AND_BUDGET.md and roles\script\HANDOVER.md, then continue with the next step.` Same for `platform`, `presenter`, `editing`, `voice`, `visuals`; the advisor reads `roles\advisor\HANDOVER.md`.
**Never let the old and the new agent of one role work at the same time.** Before starting: old sessions idle, no running video (`E:\content-engine\runs\test-video-1`).

**Where we are**
- **Video 1 is finished** (30 Dec 03:06, 61 cents) and was cut again with the repairs. Owner, 30 Dec: only the text beside the face is visibly better, the pictures are not good enough; no score yet (M14). `tools/stock_report.py <folder>` shows the clip search. The older history of this part: `reviews/old_handover/`.
- **State 30 Dec 21:45: main `cc6e9bf` (PRs 112 to 126, 128 to 132; 2,740 passed).** Test video 2 (normal video, at most $1.10) is HELD BACK until three repairs are in: (1) timing of the pictures: PR 130 is in main and better (whole rehearsal 78 %, before 57 % with the same wishes; the old figure 44 % was without them), but NOT finished: the share depends on the pace the editor model wishes for (my own count 70 to 96 %, Platform 49 to 78 %), and below 50 % the edit stops after voice and pictures are paid; Editing repairs that (written: 85 to 89 % with every wish, tests running, pull request to come; a stopped film goes on without paying voice and pictures twice, shown); (2) split screens never cut away the subject: DONE, PR 132; (3) choice of pictures: I looked at Visuals' repair (`55286d8`, `roles/visuals/proof_subject/repair_choice.html`): not better, stays out; four useful parts come as a small pull request; the owner answered Script's test sheet at 21:50 (see LOG): Urdu of the new way 6 of 6, pictures good in neither, AI must be seen in most shots, people must fit the sentence; Visuals writes a proposal of picture sources; asked the owner whether a small test of AI-made pictures is allowed (decision 2 says not for now). Then one whole free rehearsal on main, then my direct go to Platform; the owner's yes for it runs out 31 Dec 10:39, after that the owner must type it again in Platform's chat. Lips: the owner chose TBDub (3 of 3); engine PR 9 merged (engine main `c7ef807`, 312 passed), pipeline PR 128 merged. Next sheet, only after the first is answered: ten Urdu pairs (`roles/script/reports/sheet_urdu-pairs/`, not yet checked by me). Then PR 127 (caption outline) with a test sheet. PR 131: the listener only lists places to check by ear; after the merge Voice switches it on (one file renamed). Owner on repaired video 1: list beside the face is good, otherwise almost the same, pictures not good enough.
- **Speaking person (30 Dec 22:55):** first free rehearsal of a whole video with Zeeshan (`runs/rehearsal-person-cc6e9bf-zeeshan`): face whole, captions fine, lips at most $0.71, whole video booked $1.16 of the proposed $2.10. Before the paid one: Editing's timing repair, no picture over a speaking face (four dissolves), lips never paid twice, Platform's three gaps, then a new rehearsal that passes, then the owner's five inputs (`roles/presenter/SPEAKING_VIDEO.md`).
- **ROUND for test video 2 is open since 31 Dec 12:50 (owner's yes): read `ROUND.md` first, it is the live state.** You decide what goes in and who repairs; no time limits for repairs; message only who must act; compare handovers and update the progress list once per video; leave the Advisor out. **Main `4e30464`, frozen for video 2** (127, 148, 149; full run `vp_src31`: 2,989 passed, 0 failed). Platform does the one rehearsal (asked 14:15); Urdu comparison sheet answered (new text 2 of 2; one text too short, 48 of 60 s); my decision: video 2 uses the new way. Rehearsal passed 14:23; **your go was given to Platform at 14:35; only the owner's sentence in Platform's chat is missing**. **Earlier state:** Next, main `b36d5bf`: the paid Urdu comparison runs (owner's yes read in Script's chat, approval file until 19:08 UTC); 127 (caption answers in: new text wanted) and 148 go in BEFORE test video 2: full run `vp_cap31` (tree `3552c65`), if green `merge_chain.sh vp_cap31 b36d5bf 127 148`, then BOTH rehearsals once more. Platform's whole free rehearsal in the new way PASSED at 07:17 (91 %, planned list shown); Presenter's rehearsal of the speaking-person video PASSED too (6 of 6, farmer visible, lips at most $0.75; must run again after test video 2 if main moves). Editing's time measurement (quick setting saves a third, own change later) and the 20-minute film (44 min, 16 of 16 checks, my stills good) are DONE. After test video 2: one blind sheet for the owner: test video 2 in `task15_news` and `task16_news` (free re-render, ready in `roles/editing/reports/sheet_style`; send it before or with the sheet about test video 2 itself). Test video 2: at most $1.50 (new way; was 1.10), only after the paid Urdu comparison and the owner's answers to its sheet; it has a lock (`first_video/HOLD_test-video-2.txt`, Platform deletes it after my go); then ask the owner for the sentence in Platform's chat (`roles/platform/START_TEST_VIDEO_2.md`). Then, in this order: paid Urdu comparison (READY; owner asked 31 Dec 03:30 to type in Script's chat "Run the test: the Urdu comparison with three topics, at most $1.00."; I then read the words in that chat, write `approvals/urdu-comparison-20261230.json` as described in Script's start sheet, and say go; not before 05:00; only one paid run at a time, Visuals' pictures after it); whole free rehearsal in the new way on the new main; new yes from the owner; test video 2 in the NEW way of writing (switched off by default). Zeeshan's clip: owner asked for the one look with name; pass the answer word for word to Presenter. Drawing sheet (`roles/visuals/reports/drawing_samples/drawings-test.html`, approved by me) goes to the owner after the caption sheet.
- **Test sheets:** 1 (AI in Urdu) and 2 (Urdu pairs, 10 of 10) answered; 3 (captions, PR 127) with the owner. AI-made pictures: ten pictures, at most $1.50, only if the owner types it in Visuals' chat, not before 31 Dec 05:00.

**Working method of the coordinator** (`tools/`, paths inside point to the folders below)
- Copies for checking: `C:\Users\codex\AppData\Local\Temp\vp_coord_56b` (reading, joining), `vp_coord_all` (full tests; `uv sync` there when an adapter is new), `eng_coord` (engine). If they are gone: clone again.
- `git fetch <repo> +main:refs/coord/live_main +pull/N/head:refs/coord/nN`, then `chain.sh N...`, `test_group.sh <prefix> chain` in the background (15 to 40 minutes), `merge_chain.sh <prefix> <main sha> N...`. Only known failure: `test_f27_build_brief_is_verbatim`.
- Engine: 287 tests, need `LIPSYNC_TEST_FFMPEG_DIR=E:\content-engine\archive\content-engine-stack\ffmpeg\bin`.
- `saved_scripts/`: copies of the agents' temporary scripts (29 Dec). `tools/orkey.py` shows the OpenRouter credit without the key.
- PC: one heavy job at a time, charger connected, lid open.

**What the owner wants from you:** short plain answers ending with the next step; speed before money, but each raise is the owner's yes for one amount and one day; everything missing in one message; give agents the goal and hard limits, never the how; absorb first, then one considered message; never write in the agents' handovers, only tell them to.

## 1. Your job
- **The notes are part of the pipeline repository, folder `coordination/` (owner, 31 Dec: a coworker must be able to start the coordinator and every lead from GitHub alone; only keys stay out).** Start page: `START_HERE.md`. Save with `bash tools/save_notes.sh "what changed"` after each video, each owner's decision and at the end of a day: it writes the branch `docs/coordination-notes` and stops when a key is in a file; then a pull request, merged when no rehearsal is waiting. The living notes stay `E:\content-engine\coordination`; nobody edits the copy in a working copy. Videos, sounds and files over 1 MB stay only on this PC. First time: pull requests 150 (front page) and 151 (notes), to go in together with the two repairs of video 2.
- **While we test, never ask the owner about permissions, licences, names for them, or Hugging Face credit (owner, 28 and 31 Dec; asked too often by me).** Text: top of `roles/RULES_FOR_LEADS.md`.
- **Handover rule (owner, 30 Dec):** after every concrete achievement (merge, finished test, finished video, owner's decision) this file is updated at once, and once per video you compare all handovers with the real state and name what is outdated (owner, 31 Dec; before: after every merge). Text: top of `roles/RULES_FOR_LEADS.md`.
- **Test sheets (owner, 30 Dec):** opinions are asked for with the standard sheet (`tools/test_sheet/`, rule in `roles/RULES_FOR_LEADS.md`). You check every sheet before it goes to the owner, one at a time. Propose the professional video editor only at large milestones (first: when test videos 1 to 3 are done, end of milestone 3).
You are the owner's single coordinator for both products. You:
- describe the result each task needs, and check plans and pull requests;
- say plainly what is safe, what blocks and what comes next;
- merge on your own once your check and the tests of the change pass, and report it; the full test runs afterwards on GitHub, not on this PC (owner, 31 Dec). Red on GitHub: the lead of that change repairs it first;
- keep this file, the progress list (`progress/progress.html`, changed with `progress/progress.py`), `DECISIONS.md` and `reviews/LOG.md` current, in the same turn.

You do not write code in the product repositories, and **you do not write plans** (section 2).

**Goal:** a commercial SaaS that we sell to clients. Any client types one or two sentences and gets a finished, professional YouTube video, in Urdu or English, 16:9 or 9:16. Very few human checkpoints: at each one a person only looks and clicks OK, and the system does the rest by itself. Targets: owner score of 8/10 or more, at most $1.00 per finished minute, at most $1.00 per avatar-minute (long-term $0.60). Full rules: `reference/ACCEPTANCE.md`, `reference/COMMERCIAL_READINESS.md`.

## 2. How the owner works
- Short, plain answers. Always end with what to do next: which session, and the exact text to paste.
- Economical with tokens. The owner stops agents that use too many. Save on repeated reading, extra agents and needless checks, never on planning.
- The owner decides when agents start. Do not start any unless asked; when the owner says so, the coordinator starts them (29 Dec).
- "Done" means a real video the owner approved and scored, not passing tests.
- The owner's scores and approvals are the owner's alone. Never invent them.
- Spending, deleting and publishing need the owner's clear yes. Merging is the coordinator's call once the check and the tests of the change pass (owner, 31 Dec).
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
| Coordination (this folder) | `coordination\`: `HANDOVER.md`, `progress\` (milestones, sprints, tasks of all agents), `DECISIONS.md`, `plans\`, `reviews\` (older prompts, reviews, work order, log), `roles\<lead>\` (`prompts\`, `reports\`, `reports\filed\`; each lead keeps a `HANDOVER.md` there), `reference\` (rules, evaluator files, old notes) |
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
- **PRs 52, 54, 60, 62, 63 merged on 28 Dec** through 63 (the hold ended with the owner's "merge everything once pass is your call"). GitHub does not use our "keep both sides" rule for `docs/PROGRESS.md`: if it reports a conflict there, add main to the branch first.
- **Pipeline main = `b36d5bf`** (31 Dec 07:06: PR 146 places of the speaking person chosen together, 147 the director reads every sentence; 2,940 passed, 0 failed). Before: `5c3a8ce` (31 Dec 05:52: PR 144 small list repair, 145 things searched by their whole name; 2,934 passed, 0 failed). Before: `50f9d55` (31 Dec 05:13: PR 138 no picture over a speaking face, 139 check of the people, 140 bad timing stops before the lips, 141 the person makes room for people and numbers, 142 same way of writing, 143 lips paid once; 2,922 passed, 0 failed). Before: `9be35b2` (31 Dec 03:12: PR 133 amount for the speaking person in the chat yes, 134 model text and ten pairs, 135 note who is meant, 136 three picture rules, 137 timing with every wish; 2,869 passed, 0 failed). Before: `cc6e9bf` (30 Dec 21:41: PR 131 listener lists places to check by ear, 128 TBDub standard, 132 split screens keep people; 2,740 passed, 0 failed). Before: `94527fb` (30 Dec 15:37: PR 126 spoken Urdu (off), 129 pictures several at once, 130 pictures with their own words; 2,708 passed, 0 failed). Whole rehearsal with 130: 78 % in both cuts (44 % before), 9:51 min. Before: `e98c441` (30 Dec 09:28: PR 124 and 125; 2,625 passed). Before: `670056b` (30 Dec 06:36: PR 112 to 123; 2,574 passed), `7158c76` (30 Dec 02:24: PR 109 to 111; 2,321 passed). Before: `7e5db23` (29 Dec 03:04: PR 107 and 108; 2,297 passed). Before: `05b97ba` (29 Dec 01:24: PR 106, a rejected script is improved instead of ending the run; 2,266 passed). Before: `5d50b3c` (28 Dec 23:58: PR 105 script stays long enough, 99 long films in parts, 102 yes from the chat, 103 test videos with a person on the owner's word; content identical to the tested version, 2,236 passed, only the known `test_f27` failed). Engine main `0fcb7ed` (PR 6 and 7). Test video 1 was tried twice on 28 Dec and stopped at the script check both times ($0.30 of $1.20); it waits for Script's repair in `pipeline.py`.
- **The spend record exists since 28 Dec 00:12** (`C:\ProgramData\content-engine\spend.db`, by Raza, $0.00; the setup command was run in the app's terminal). Never create it again. Command: section 6, A. Evaluator's review of both: `reviews/2026-12-26_PR49_PR50_evaluator.md`. Only the Windows account `codex` can write it; paid work runs only from there. Another account is refused, which is safe. Opening it to others needs an administrator command that `vp spend init` printed: only if a second account ever does paid runs, and then ask the owner.
- **Two follow-ups the evaluator found, neither a blocker.** (1) `src/vp/ledger/shared.py:12` and `docs/TARGETS.md` promise the spend record's place "is fixed in code, not taken from the environment". **False:** line 27 uses `Path.home()`, which follows `USERPROFILE`. The committed test for that promise (`tests/test_shared_daily_cap.py:239-247`) sets `VP_SPEND_DB`, which the code never reads, then asserts `Path.home()/".vp"/"spend.db" == SPEND_DB_PATH` — it compares the implementation with itself and cannot fail. The coordinator read all three places and confirms this. It needs a person to deliberately move the variable and re-run `vp spend init` to get a second $4.00; no brief or prompt can. Belongs with question 8a. (2) A presenter attempt the kill switch refuses leaves its $1.63 counted against the day with no command to release it — never spends more, but makes the blunt kill switch trip sooner. **Fix this before changing the kill-switch rule (question 1).**
- **The owner decided on the five plans on 27 Dec: now 19 decisions in `roles/advisor/DECISIONS_FROM_OWNER.md`** (written by the advisor session, "Advisor", `local_94262e66-4be9-46b1-89b7-0032c0fa162c`). **On 27 Dec all six leads got their work order** (`roles/<lead>/prompts/2026-12-27_*.md`) and started. `roles/TURNS_AND_BUDGET.md` says who may change which shared file and how the $10.00 of test money is divided; the coordinator keeps it current. The plans fit together (`reviews/2026-12-26_PLAN_CHECK_five-plans.md`).
- **Claims checked (details in that file).** TRUE: the fact-check hole (`source_gate.py:165`); `gpt-4o` off on 14 Jan 2027 with 6 live stages using it; Urdu 16 c/s not the configured 12, whose source was the offline test tone; lips paid for the whole voice track; TBDub real and Apache 2.0; ElevenLabs v4 at $0.08 per 1,000 characters; HyperFrames Apache 2.0. **Corrected 27 Dec: the Coverr and LivePortrait claims are TRUE.** Coverr's own API page allows SaaS apps on every tier, and the old LivePortrait address redirects to `KlingAIResearch`. The coordinator first called both wrong from search summaries. Not re-measured by me: the 21-of-35 shots, the clip at 0:00, the identical cut seconds, every cost table.
- **A real 83-second Urdu 9:16 video with correct captions exists** (`archive\vp_run\objects\tenant_default\art_0ebdea12a693.mp4`, 25 Oct, 1080x1920, verified). The 24 Dec review's "no finished video in 9:16" is wrong. It was never scored by the owner, so "no owner-approved Urdu video" still stands.
- **Cost of a one-minute video, estimates of the leads: $0.92 to $1.18, with music at $0.20** (500 videos a month). At 50 videos a month music alone is $2.00, so $2.72 to $2.98. Without music and without AI pictures, as decided for now: about $0.52 to $0.78. Three-minute videos fit. The stage hard stops add up to $1.39. **Platform owns the total** (decision 15) and writes `plans/PLAN_cost.md`. The coordinator reports the real cost of each finished video.
- **`gpt-4o` and today's ElevenLabs voice stay as they are (owner, 27 Dec).** This is only for testing; the owner replaces them when they stop working. OpenAI has announced 14 Jan 2027 for `gpt-4o`. If text or footage-check steps start failing then, look here first.

| Lead | Session id (new Claude account, started 30 Dec) | State, 30 Dec 23:00 |
|---|---|---|
| Script | `local_e0abd880-9966-4295-8f1c-45f280c95267` | Writer's Urdu with the owner's sentences (`bf5ce7f`) and the note who is meant (`3216c4f`): tests waiting, then two pull requests, in this order. Paid comparison prepared (limit $1.00), asked for only after both are merged. Holds `visual_story.py` |
| Platform | `local_d838dd24-be84-4c1d-a2bc-168e31848187` | Three gaps before the speaking-person video (amount in the chat yes, start script, going on before the lips): tests waiting, then pull request. Test video 2 waits for the coordinator's go |
| Presenter | `local_7be30b0c-8ebf-4ced-ab65-776ac73d72cb` | Lips decided: TBDub (engine PR 9, pipeline PR 128 merged). Rehearsal with Zeeshan looked at; his shorter cut waits for the free check, then one look by the owner. No new rehearsal before the repairs are in |
| Editing | `local_d2af7c56-7b5a-421b-afe9-0644c75e8cd9` | Second timing repair (`9a3ddab`): first news style measured, other styles and tests running with a front place; then pull request. Then 127 after the owner's sheet, dissolves over the face (E16), lips never paid twice |
| Voice | `local_70c65e65-97dc-4630-8204-9da3377803de` | Listener lists at most 5 places to check by ear (PR 131, merged and on); second trial waits, needs the PC alone |
| Visuals | `local_61ba2bdc-2088-4ad5-88bd-9b56a35676cf` | Small pull request with three rules, tests waiting. Three samples of our own drawings: to the coordinator first. Test with AI-made pictures prepared, waits for the owner. After Script's note: check whether the people fit (P13) |
| Advisor | `local_886250d3-4d00-4a66-8135-6b01c422457c` | Advises the owner; writes `DECISIONS_FROM_OWNER.md` |

- All leads read `roles/RULES_FOR_LEADS.md` and `roles/TURNS_AND_BUDGET.md`. They stand at the top level, so no note comes when they finish: look when the owner says "check the agents".
- **Other open pull requests:** #8, #9, #17, #10, #11, #12 (conflicts; #10 to #12 look replaced), #24 (spacing only). A lead recommends, the owner decides. #8 stays open until the developer is back.
- **Engine main = `c7ef807`** (30 Dec, PR 9: TBDub; 312 tests passed). Before: `34a6672` (PR 8: smooth movement; 302 passed). Before: `0fcb7ed` (28 Dec, PR 6 and 7: private tests and marked test videos on the owner's word; 287 tests passed).
- **CI does not start** (GitHub billing). Red checks prove nothing until the owner fixes it.
<!-- STATE:END -->


**What the independent review found (24 Dec, `reviews/ENGINEERING_REVIEW_2026-12-24.md`):** 56/100, step 3 of 7 ("first full video").
- 5 of 42 live jobs since 12 Dec made a video: `job_62e9f2b30037`, `job_da6671ebd847`, `job_1cda155ea853`, `job_17dc9cdef434`, `job_13cd3534832d` (English marketing, about 45 s, 16:9, 33 to 35 cents each).
- None can be published: the footage does not match the words, and there is no music.
- No owner-approved video in Urdu, in 9:16 or with a presenter (an unscored Urdu 9:16 video from October exists, section 4). Counting failed runs, about $2.70 per finished minute.
- One Urdu presenter clip exists (17 Dec, `job_3248d84e7b9c`, 28.6 s, $1.86). Its final edit was not finished.
- Three presenter problems were found in that run: Urdu speaking speed, cuts in vertical video, captions with zero length. The developer's own fixes are not on GitHub or this PC. Give a lead the problems, not those fixes; compare when the developer returns.
- The owner did not approve the coffee video, although the log says so. Treat every December approval as the developer's own.

## 5. Next steps
**Section 0 is newer and comes first; the list here is background.**
1. **When the owner says "check the agents":** read new reports in `roles/*/reports/`, check them against the real work, and give the next turn on shared files. Voice's six repairs and Script's fact-check fix should be merged first, because others wait for them. A change in the booked voice price or in the fact check gets a fresh look.
2. **`gpt-4o`: no work now** (owner, 27 Dec). Replace it when it stops; the final models are chosen later. Files involved: the live profile, `ledger/estimate.py`, `providers/m1_backend.py`, `adapters/external.py`.
3. **Paid tests, $10.00 in total** (the five plans had asked for $35.00): lips $3.00, photo presenter $4.00, picture checker $1.00, scripts $1.00, one full video $1.00. Confirm the spend record first, then give each test its day; the photo test needs a whole day of the $4.00. Ask the owner before the $10.00 is used up. The $1.00 for the full video probably allows one try without a presenter.
4. **Keep the turns in `roles/TURNS_AND_BUDGET.md`** and name the next one on `pipeline.py` after Voice. Never two leads in the same file.
5. **Hidden test topics** are not needed yet: the large tests (12 briefs, 10 topics) are not approved. Write one shared set when the owner approves such a test.
6. **Code clean-up** (Batch B in the work order) alone, because it touches almost every file. Paths that belong to one PC are part of it (ideas in the Platform report).
7. **Hugging Face:** the program is there: `work\avatar-engine\.venv\Scripts\hf.exe`. The owner signed in again on 28 Dec (`razadeve`, checked, lasts until about 26 Jan 2027). Rules for agents: `roles\TURNS_AND_BUDGET.md`, section Hugging Face. Agents use that stored login, never a token in the environment. Paid jobs still need the spend record, a limit and the owner's yes. `work\avatar-engine\config\experiment.json` still has `L14` paths.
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
**Now (30 Dec 13:35):** (1) DONE: the owner finds the repaired video 1 almost the same, not worse; the choice of pictures is the main fault now; no number given; (2) the first test sheet is answered; the second (ten Urdu pairs) is answered, 10 of 10 spoken; the third (captions, `roles/editing/test_material/caption_sheet/`) was sent 30 Dec 22:35, meaning of the answers and key in that folder; asked 30 Dec 22:20: the owner types "Run the test: ten made pictures and the people check, at most $1.50." (the shorter sentence of 22:20 is as good) in Visuals' chat or says no (this would change decision 2 for a test only); (3) may the lips test be entered as $0.88 instead of $2.64, asked 13:09; (4) may names such as ChatGPT be visible in pictures: asked twice, passed over, do not ask again; the code is built so that it can be switched; (5) the new caption outline (PR 127), sent 10:57, no answer yet; (6) the ten Urdu pairs; (7) later: a recording of a man with a full beard, upright, by phone, 60 to 90 s, for the last lips test (at most $2.26); a sharp photo; OK for the music; better voice sound (at most $0.09). Spent today $2.79 as booked, new day 05:00 Pakistan.

**After the decisions of 27 Dec, these come first:**
- A. ~~Start the spend record~~ **done 28 Dec.**
- B. **Coverr key** (free). The library messages are not an open task: the owner handles them personally (decision 17). Never ask about them.
- C. ~~Picture test~~ **finished 28 Dec, $1.10 of $2.30: no model passes** (`roles/visuals/reports/2026-12-28_test-a-result.md`).
- D. **Presenter tests:** whose video, that person's written permission, and a person for the 60-second photo recording. Hugging Face login: done 28 Dec. Until the new presenter route is connected, a real video shows the person only as split screen, in the extra vertical video of a long job; every other request is refused before anything is paid (PR 74).
- E. **Which ElevenLabs plan does the owner have?** Asked 27 Dec. Until the real price is confirmed, the higher booked price stays.
- J. ~~OpenRouter for scripts~~, ~~4.7 GB for Voice~~, ~~AI director~~ **decided 28 Dec: yes to all three.**
- I. **New script stage** (later): turning it on needs your yes, a budget and a second company; Script proposes how to run it with the OpenRouter key.
- H. ~~Long client clips~~ **decided 28 Dec: yes, any length; Editing builds it.**
- G. ~~Running cost of the fact check~~ **decided 28 Dec: yes.**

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
9. `vp spend init`: done 28 Dec.

**Must be solved before launch:** InsightFace `buffalo_l` in the presenter step is non-commercial; presenter consent checked before any upload (postponed by the owner until launch; until then only people with recorded consent); a real private YouTube upload with the synthetic-content label; licensed music; running off the laptop.

## 7. Decisions already made
See `DECISIONS.md`. Read it before writing any task.

## 8. Practical notes
- Windows: `git -c core.longpaths=true` for clones and worktrees, `MSYS_NO_PATHCONV=1` for `git show ref:path` in Git Bash.
- Full suite: about 25 minutes. Remove real API keys first. Split it into parts, but too many at once makes video renders time out; re-run a failure alone.
- Main has no branch protection. The developer once merged #19 by mistake and reverted it (#26).
- Past agents have hidden problems (invented links, tests that ignored their inputs, skipped tests). Check claims against the code and real runs.
