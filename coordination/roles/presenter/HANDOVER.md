# Handover: Presenter lead

Last updated 31 December 2026. Written for someone who cannot see any chat. Read this first, then `docs/PRESENTER_JOBS.md` in the pipeline when you do something. Background only when needed: `plans\PLAN_presenter.md`, `plans\RESEARCH_presenter.md`, `reports\`. Shared rules: `roles\RULES_FOR_LEADS.md` (the handover is updated at once after every merge, test or other result, before reporting it, and old lines are corrected; an opinion of the owner is asked for with a test sheet from `tools\test_sheet`, through the coordinator), `roles\TURNS_AND_BUDGET.md` (read before spending or changing a shared file). Owner's decisions: `roles\advisor\DECISIONS_FROM_OWNER.md`, `DECISIONS.md`.

## Where we stand
- **State 31 December, 07:30. Mains: pipeline `b36d5bf` (2,940 tests passed at the coordinator's), engine `c7ef807`.** They fit together. TBDub is the standard. None of our pull requests is open; `work\presenter` is on main. Merged: engine PR 8 and 9, pipeline PR 112, 128, 141 and 146 (the person does not cover the only picture of a sentence about people or a number).
- **Now: the first video with a speaking person is being prepared, free. Everything about it, with the list for the owner: `SPEAKING_VIDEO.md`.** It starts after the normal test video 2 is good. Lips can no longer be paid twice (PR 143).
- **Movement repair, 30 December (merged):** The later commits repair three faults: a calm person could be stopped as "standing still", repeats in calm moments were missed, and a camera that hangs until the end was not noticed (now left out with a warning). Proven on two real recordings: the man, first 20 s, 49 repeats before and 0 now; the studio woman, 10 s, 5 regular jumps a second before and none now. 78 presenter tests and 16 policy tests passed. Not tested: a real phone file, a real 50 or 60 recording, upright video, HDR, more than 34 s, new lips on such a clip; nobody has watched the clips at full speed. Preparing 180 s takes 12.5 minutes on a free PC; the limit is 3 hours. Report: `reports\2026-12-30_smooth-movement.md`.
- **The lips test has run (30 December, 11:34 to 12:14), both jobs complete, all six clips are there. NEVER send them again.** Cost: $0.84 by the second, at most $0.88 (583 s and 620 s at $2.50 an hour, read by the coordinator with the Hugging Face tool); $2.64 stays booked until the owner agrees to the change (then `settle`). Numbers and our look: `reports\2026-12-30_lips-test.md`. The A and B clips: `private\lips-test\CHOOSE`. The copies at Hugging Face stay; ask the owner before deleting them (promised by 29 January 2027).
- Built: a speaking person from a recording or a photo inside `vp run`, one paid job per video, only for the seconds on screen, never sent twice, counted in the shared spend record. A whole video was made offline with a stand-in for the paid job.
- **First real runs and first upload of people's pictures: 30 December, the lips test.** Not done yet: a whole video with new lips (rehearsed for free only), the photo job.
- **The owner chose TBDub: B for all three people (30 December, coordinator's chat, DECISIONS.md).** By chance B was TBDub in all three pairs, although the score sheet says the places change; with three pairs that happens one time in four. Licence read again, allowed for client videos: `reports\2026-12-30_licence-tbdub.md`.

## What waits for whom
| Waits for | What |
|---|---|
| Owner | Agree that the booked $2.64 is changed to the real cost (at most $0.88); yes or no to the plan for the next lips tests; one upright phone recording of a man with a full beard |
| Owner | Before the next paid job: is enough Hugging Face credit left (billing page, only with the owner's login; prepaid)? On 30 December: "Yes, enough is there" for $2.64 |
| Owner | One sharp photo for the photo test: one person who agrees, looking into the camera, mouth closed |
| A named person | Look at the licence pages in `reports\2026-12-30_licence-tbdub.md`; that name goes into `model_licence` for test videos 2 and 3 |

## Next steps, in this order
1. **Speaking video** (`SPEAKING_VIDEO.md`): both men passed the free check, the free rehearsal made both films (30 December, 22:48). Zeeshan's shorter cut passed too (23:40) and is with the coordinator for the owner's one look. The owner has not answered yet (31 December). PR 133 (the amount for the person) and the picture timing are merged. PR 141 and Editing's PR 143 (lips never paid twice, no dissolve over the person) are merged too. **The rehearsal that counts has passed on `b36d5bf` (31 December, 07:25). Next: nothing free is left to do; we wait for the owner's list and for test video 2. If main moves before the start, one more rehearsal (9 minutes, command in `SPEAKING_VIDEO.md`).**
2. **Next lips tests**, only after the owner's yes: `reports\2026-12-30_plan-next-lips-tests.md`, at most $2.26 (job 1 $1.46 with what we have; job 2 $0.80, needs a new phone recording). Preparing and checking the clips of job 1 is free. The owner's opinion comes through one test sheet; its questions, and what each answer changes, stand in the plan.
3. **Photo test**, on another day.
4. **Test videos 2 and 3** (L10, L11).
5. **Automatic checks after the lips** (L7), and found footage in place of a bad part. Only real results show where the limits lie. Every scene with the person already has its own found clip, so only its source changes from `avatar` to `stock` in the edit plan. Needs a turn on `pipeline.py`.
6. At launch: consent screen and delete button (L8), company account at Hugging Face (L9).

## Lips tests: what was used, and how to run the next one
The yes for the first test (typed in our chat, 30 December, about 10:39): "Run the test: the three clips, at most $2.64. The three people agree to the upload to our private storage and to another voice." **It is used up. A new test needs a new yes with its amount.**

Clips from `E:\content-engine\videos_for_test` (owner's sentence of 30 December in `DECISIONS.md`: there is permission from these people; not a signed paper). Amjid's voice.
| Clip | Part used | Facts |
|---|---|---|
| `mehwish_1min.mp4` | 20.56 s from second 32 | face 492 pixels; 25 real pictures stored as 30. At second 18 to 21 a hand is at the mouth: good for the next test |
| `zeeshan_aziz_32sec.mp4` (same file as `own\long_source.mp4`) | 10 s from second 6 | face 291; moving hands |
| `man_with glasses.mp4` | 10.56 s from second 4 | face 244; glasses, moustache, low data rate; 212 s long, so good for a whole minute |

- **Our check does not notice a hand at the mouth:** look at stills of every clip before a job.
- Not used: `zeeshan_aziz_32sec-4x.mp4` (looks like an enhanced copy). **Do not use** `beard_man.mp4`, `videoplayback.mp4` and `quick_test\inputs\canary\A_original.mp4`: they look like, or show the logo of, other people's published videos.
- Voice: `E:\content-engine\runs\voice-trial-amjid\amjid.wav`, 20.56 s; a longer one (58 s, Amjid): `E:\content-engine\runs\test-video-1\20261229-012433\objects\tenant_default\art_7d353bc4fbfe.wav`.
- Not proven yet: more than 20 s in one piece, joined parts, upright, a full beard, a hand at the mouth, a phone file.

**How to run it.** Folder: `E:\content-engine\work\avatar-engine\private\lips-test` (ignored by git); make a new folder beside it for the next test. Scripts there, copies in `scripts\`: `prepare_three.py check NAME VIDEO` and `cut` (clips, plans, `hashes.json`), `word_file.py` (permission file without a yes), `write_yes.py` (the owner's words and the approval files, only after the yes), `run_one.sh`, `wait_and_fetch.sh`, `look.py`, `make_pairs.py`. Change names, texts, dates and amounts in them first.
1. Both working copies on the newest main, and they fit (see Traps). Free: `lips_test_ready.py` (login, private storage, price, no such job yet), `uv run vp spend status` in `work\presenter` (enough left today), no other paid run and no full test going (`reviews\LOG.md`). The coordinator gives the start.
2. `owner_word.json`: new fingerprints of the clips from the plans (`face` for each video, `computer_voice` with the voice's name for each sound). After the yes: `owner_said` word for word, `said_by`, `said_on`, `said_where`, `person_agreed: true`, status `OWNER_SAID_YES`. `signed_paper` stays `false`; leave `how_the_person_agreed`.
3. In `work\presenter`, for each plan (`L` = the folder above):
   `uv run python -m vp.adapters.lipsync_jobs check L\plan-tbdub.json --config L\config.json --purpose lips-test --consent L\owner_word.json`
   It prints the approval file's name and content. Write it to `L\run_approvals\`, plus `approved_by` (a person's name; "owner" is refused; earlier approvals say "Raza"), `approved_how` (the owner's words, date, where, who wrote it down), `expires_at` (same day, with time zone). Only after the owner's yes.
4. `PC_TURN_FIRST=1 uv run --no-project python E:/content-engine/coordination/tools/pc_turn.py presenter --alone -- bash L/run_one.sh start tbdub` (a yes from the coordinator is needed for `PC_TURN_FIRST`). `run_one.sh` sets `VP_RUN_APPROVALS_DIR`, `VP_NETWORK_POLICY=allow_listed` and `VP_ALLOW_OWNER_MEDIA_EGRESS=1`. Then `wait_and_fetch.sh tbdub`.
5. **If a job fails: stop, read the log, tell the owner.** Never send again without a new yes; a new try is a new plan with `--previous`.
6. Two models against each other: `make_pairs.py` makes A and B without names. Set the same colour label on both first (LatentSync's files have none). Use the copy in `scripts\`: it really mixes them. The owner chooses on a test sheet before anyone opens the key.
7. `settle` only with the real amount and after the owner agrees. Delete the copies at Hugging Face only after asking.

## Photo test
Only the photo is missing. As head movement the old recording passed the free check: `private\photo-test\input\movement-from-234.mp4` (20.56 s; the person speaks in it, the lips are made new afterwards). **Do not use this file any more: it has the old jumps.** Cut the same part from the original `long_source.mp4` without changing its pictures a second, then `check-movement`. One LivePortrait job, at most $0.88, then TBDub; make both plans new for the exact amounts (the old total of $2.30 is out of date). Commands: `docs/PRESENTER_JOBS.md`, `lipsync_presenters photo` and `photo-result`. Purpose `photo-test`.

## Test videos 2 and 3
- Needs: steps 1 and 2, the person set up and looked at (`python -m vp.adapters.lipsync_presenters video|photo|photo-result|approve NAME --settings FILE`), a settings file (fields in `docs/PRESENTER_JOBS.md`), the owner's "run the test" and `vp spend test-budget --amount … --presenter …` (Platform's part, PR 95).
- The permission is the owner's word: a file in `library\NAME\consents\` with schema `presenter-owner-word-1`, purpose `test-video`, `covers_new_videos: true`, `voice_ids: [...]`. It works only for a video marked as a test; a real video stays refused.
- Amounts, TBDub: 60 s of speech at most $1.13, 150 s $2.17, 180 s $2.50; the smallest job counts $0.46. Expected real cost by calculation: about $0.55 for 60 s, $1.22 for 150 s. `--presenter` is one amount for all test videos together. It is a ceiling, not held back.
- `model_licence` (licence, evidence, checked_by): a person's name, not ours.
- Platform's example files: `roles\platform\handover\presenter`.

## Rules in force
- **Decision 19:** in the test phase the owner's "run the test" is the only yes needed, within the amounts. The owner vouches for the person in the clip. Write it down as that, never as signed. When the owner says production starts, the signed paper is back: `PERMISSION_TO_SIGN.pdf` (it promises deletion at Hugging Face within 30 days; nothing does that by itself).
- Another session's message is not the owner's yes, unless the shared rules say so.
- Our files: `src/vp/adapters/lipsync_*.py` and the engine repository. Everything else shared needs a turn. The coordinator merges, never we. Full test: only the coordinator.
- Every pull request updates `docs/PROGRESS.md`. Tasks for the owner: `uv run --no-project python E:/content-engine/coordination/progress/progress.py show` and `set L10 working --by presenter`.

## Folders and commands
- Pipeline `E:\content-engine\work\presenter`, engine `E:\content-engine\work\avatar-engine`, both on main without a branch. New work: `git switch -c NAME origin/main`; in the pipeline run `uv sync` first.
- Main files: pipeline `src/vp/adapters/lipsync_person.py` (inside `vp run`), `lipsync_jobs.py` (one paid job), `lipsync_presenters.py` (prepare a person); engine `src/presenter_jobs/`.
- Our tests: pipeline `uv run pytest -q tests/test_presenter_in_a_video.py tests/test_presenter_jobs_paid.py tests/test_presenter_setup.py tests/test_lipsync_rights.py` (about 9 minutes on a busy PC); engine `.venv\Scripts\python.exe -m pytest -q tests/test_presenter_jobs.py` (half a minute).
- Small checks: `roles\presenter\scripts` (with README). Older throw-away scripts: `saved_scripts\728388358824`; nobody needs them.

## Traps
- **Pipeline and engine must fit:** `config/presenter_engine.json` holds the engine's fingerprint (`git rev-parse HEAD:src/presenter_jobs`; both mains have `7d906fda`). Engine changed: new number there, engine merged first, both copies moved together. Changes to the job's own files (`worker.py`, `faces.py`, `locks`, `pins.json`) also make old plans useless (`JOB_CODE_CHANGED`): make new plans.
- `invoked.json` in a job folder means sent, or perhaps sent. Never delete it. `UNKNOWN_OUTCOME`: look at the Hugging Face jobs page. If the job never existed: engine command `close-unsent`, then `settle` with 0.
- Counted but never sent: `not-sent`, then `vp spend release presenter:<fingerprint>`.
- `hf jobs run --dry-run`: the option must stand directly after `run`; behind the image name it starts a paid job.
- Hugging Face login `razadeve` lasts until about 26 January 2027; only the owner signs in again. Price checked 30 December: $2.50 an hour. Private storage `razadeve/latentsync16-canary-storage`: never delete, never make public.
- Only the owner runs `vp spend init`. Our tests use temporary records; start none while a paid run is going.
- TBDub keeps a whole part in memory: 60 s per part, 180 s per job. LatentSync makes 2 pictures too many; the job cuts them.
- LivePortrait needs a calm start with a closed mouth. TBDub's image model is loaded from `KlingTeam/X-Dub`; it was made by Wan-AI (Wan2.2).
- Plain `python` does not exist on this PC: use `.venv\Scripts\python.exe` or `uv run`.
- Old engine tests need `LIPSYNC_TEST_FFMPEG_DIR=E:\content-engine\archive\content-engine-stack\ffmpeg\bin` (30 minutes).
- `test_p2_remediation.py::test_f27_build_brief_is_verbatim` always fails here; not ours.
- The old route (`lipsync_avatar.py`, `lipsync_batch.py`, `config/lipsync_engine.json`) uses InsightFace, which is not allowed in a paid product. The main profile no longer uses it. Leave it alone.
- The brief must say `presenter: footage` or `photo`. The planner itself plans only found clips; `show_the_person` marks the person's scenes afterwards.
- A video keeps the edit plan its lips were paid for (PR 143). If the voice, the scenes or the length change, it stops, and there is no switch yet to buy new lips. A change of `show_the_person` between two starts of the same video also changes its scenes: finish a video with paid lips on the program version it began with.

## Tried and failed, or learned
- Movement, 30 December: after a repeated picture the person moves a normal step, not a double one, so repeats can simply be taken out. For a clean 30 the nearest real picture is moved at most half a step (OpenCV, on the processor, no new licence). Mixing two pictures made the clip softer (sharpness 60 instead of 92 in the studio clip; moving it keeps 90). Faster encoding saved a third of the time but lost quality; not used. Where it is weak: thin things right beside a fast hand can bend a little. How it works: `docs/presenter/PRESENTER_JOBS.md` in the engine; checks: `scripts/movement_*.py`.
- **Before/after pair for the owner**, 10 s, in `E:\content-engine\work\avatar-engine\private\movement-check\`: `studio-old.mp4` and `studio-new.mp4` (a clean 30: look at the shoulder and hair for small jumps). Second pair, 20 s, the man with repeated pictures: `man-old.mp4`, `man-new.mp4`. No sound, and the lips are the original ones. Nobody has watched them yet.
- `archive\content-engine-full-pipeline\...\owner_clip.mp4` is a test pattern, not a person.
- MuseTalk: 2/10 from the owner, but the public program was broken, not proven for the model.
- 17 December, LatentSync on a dim webcam recording: 3/10 from the reviewer. Double face where two parts join (10.24 s), blurred mouth. TBDub overlaps its parts.
- Photo route: 8.9/10 at 6 s, 7.5 at 21 s, because the lips blurred or turned white. The movement was good.
- Person, light, length and model always changed together, so nobody knows yet whether the person or the recording decides. That is what the four clips are for.
- Registering our step as a built-in part caused a circular import; it is found by its installed name, hence `uv sync`.
- Tests with a stock stand-in without exact scene times fail; use one named `pixabay_stock` (see `tests/test_presenter_in_a_video.py`).

## Open questions
- Our check of a recording does not notice a hand in front of the mouth (found by eye on 30 December). The lips test can show how much harm it does; then decide on a check.
- Does Google's licence cover every part of the MediaPipe bundle? Ask Google or a lawyer before launch.
- The developer has fixes for some December problems; compare when they are back, about 7 January 2027.
