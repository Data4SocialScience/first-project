# Handover: Presenter lead

Last updated 1 January 2027. Written for someone who cannot see any chat. Read this first, then `docs/PRESENTER_JOBS.md` in the pipeline when you do something. Background only when needed: `plans\PLAN_presenter.md`, `plans\RESEARCH_presenter.md`, `reports\`. Shared rules: `roles\RULES_FOR_LEADS.md` (the handover is updated at once after every merge, test or other result, before reporting it, and old lines are corrected; an opinion of the owner is asked for with a test sheet from `tools\test_sheet`, through the coordinator), `roles\TURNS_AND_BUDGET.md` (read before spending or changing a shared file). Owner's decisions: `roles\advisor\DECISIONS_FROM_OWNER.md`, `DECISIONS.md`.

## Where we stand
- **State 1 January 2027, 02:55. Mains: pipeline `dd8bfc2` (frozen until test video 3 is made, start planned after 05:00), engine `c95296f`.** Open, to be merged after video 3, engine first: engine PR 11 (`feat/still-body`, `4bfbc63`), pipeline PR 163 (`feat/presenter-still-body`, `ce215f8`). On top of them, drafts, not to be merged before the paid test of the new model: engine PR 12 (`feat/wan-animate-2`, `0d4d69f`), pipeline PR 168 (`feat/presenter-wan-animate`, `2d9d018`, only the new fingerprint). **Finished point, 1 January, 02:56 Pacific clock of this PC: nothing new begins until video 3 is made** (owner's rule). One re-check of the last small change (engine `0d4d69f`) was taken out of the PC line for video 3 and has NOT run: after the video run `scripts\photo_test_3\recheck.sh`; start nothing paid before it has passed. Our two working copies stand on these last two; both prepared photo tests start from there. TBDub is the standard.
- **The photo test has run (31 December), both jobs complete. NEVER send them again.** Film with sound: `private\photo-test\WATCH\photo-man-speaks-urdu.mp4`. Real cost $0.43 by the second, at most $0.51; $1.34 stays booked until the owner agrees to the change (`settle`). Lips sharp to the end; flaws: a very faint rectangle on the plain wall around the head, a small step on the shoulder, teeth change. Report: `reports\2026-12-31_photo-test.md`. Owner (22:01): good, lips "very great", movement stays; but the face is expressionless, the mouth dark, the upper shoulder moves and changes colour.
- **Causes of the owner's points: `reports\2026-12-31_photo-why-robotic.md`. LivePortrait stays for now**, challenger if it stays stiff: Wan-Animate-2. A photo with a light smile and visible teeth helps the face and the teeth.
- **The repair is in the program (PR 11 and 163, `keep.py`), no hand work:** clothes and shoulders come from the photo, only the lower face from the lips job (the faint box on the wall is gone). Refused with a reason, then the old clip stays: long hair, hand beside the face, no clothes to see. Film: `private\photo-test\WATCH\photo-man-repaired-by-program.mp4`; looked at in stills, not watched moving. Colour fault found on the way: FFmpeg 9 changes the pictures when `-colorspace` is given while writing; use the filter `setparams`. It also touched recordings with a colour name (Mehwish's, not Zeeshan's); a new set-up is right after the merge.
- **Second photo test (smiling man, upright film) is prepared free, nothing sent:** `private\photo-test-2`, scripts in `scripts\photo_test_2`. Plans `b29bd3349a94` (moving, 67 cents) and, for a stand-in, lips (67 cents); together at most $1.34, expected about $0.50. With $1.33 the start is refused (rehearsed). Sentence: **"Run the test: the smiling photo, at most $1.34"**. Way: `ready.py`, `after_yes.py first --words ... --said-at ... --amount 134`, `job.sh check first`, `job.sh start first`, `job.sh wait first`, look, `after_yes.py second` (in the waiting line, some minutes), the same with `second`. After video 3.
- **Test of a new photo model, Wan-Animate-2, is prepared free, nothing sent** (owner, 1 January: "Yes, prepare it"): the whole body moves, not only the head; free for commercial use. One job, 9.6 seconds of the same smiling man with Zeeshan's movement, `private\photo-test-3`, plan `bfbae4dd33ca`, at most $1.61, expected about $0.93 (calculated, never run on a rented card). Sentence: **"Run the test: the new model, at most $1.61"**. Way: `ready.py`, `after_yes.py --words ... --said-at ... --amount 161`, `job.sh check`, `job.sh start`, `job.sh wait`, `watch.py` (adds the recording's voice), look. No lips job: the mouth follows the recording. A second film with Amjid's voice would need 20 s and TBDub. Report: `reports\2027-01-01_wan-animate-2.md`.
- **Movement repair, 30 December (merged):** The later commits repair three faults: a calm person could be stopped as "standing still", repeats in calm moments were missed, and a camera that hangs until the end was not noticed (now left out with a warning). Proven on two real recordings: the man, first 20 s, 49 repeats before and 0 now; the studio woman, 10 s, 5 regular jumps a second before and none now. 78 presenter tests and 16 policy tests passed. Not tested: a real phone file, a real 50 or 60 recording, upright video, HDR, more than 34 s, new lips on such a clip; nobody has watched the clips at full speed. Preparing 180 s takes 12.5 minutes on a free PC; the limit is 3 hours. Report: `reports\2026-12-30_smooth-movement.md`.
- **The lips test has run (30 December, 11:34 to 12:14), both jobs complete, all six clips are there. NEVER send them again.** Cost: $0.84 by the second, at most $0.88 (583 s and 620 s at $2.50 an hour, read by the coordinator with the Hugging Face tool); $2.64 stays booked until the owner agrees to the change (then `settle`). Numbers and our look: `reports\2026-12-30_lips-test.md`. The A and B clips: `private\lips-test\CHOOSE`. The copies at Hugging Face stay; ask the owner before deleting them (promised by 29 January 2027).
- Built: a speaking person from a recording or a photo inside `vp run`, one paid job per video, only for the seconds on screen, never sent twice, counted in the shared spend record. A whole video was made offline with a stand-in for the paid job.
- **First real runs and first upload of people's pictures: 30 December, the lips test.** The photo test followed on 31 December. Not done yet: a whole video with new lips (rehearsed for free only).
- **The owner chose TBDub: B for all three people (30 December, coordinator's chat, DECISIONS.md).** By chance B was TBDub in all three pairs, although the score sheet says the places change; with three pairs that happens one time in four. Licence read again, allowed for client videos: `reports\2026-12-30_licence-tbdub.md`.

## Holding the attention (owner's goal for all, 1 January 2027)
For a speaking person this means: a living face with a light smile, shoulders and hands that move, eyes to the camera, lips that fit. The new model is tested for this reason. Judge every film by it, not only by the absence of faults.

## What waits for whom
| Waits for | What |
|---|---|
| Owner | Agree that the booked $2.64 (lips test) and $1.34 (photo test) are changed to the real costs (at most $0.88 and $0.51); yes or no to the plan for the next lips tests; one upright phone recording of a man with a full beard |

Not asked any more while we test (owner, 31 December): agreements, licences, names, credit. If Hugging Face refuses for lack of credit, tell the owner then.

## Next steps, in this order
1. **Photo test:** after video 3 merge PR 11, then 163 (the coordinator); then the new model ($1.61) and the smiling photo with LivePortrait ($1.34), each with the owner's own sentence (above). Money: the coordinator approves up to $5.00 per sprint, all leads together (`RULES_FOR_LEADS.md`, owner, 1 January 07:10). This session told the coordinator that it cannot start a paid run on another session's message; for runs started here the owner still types one sentence with the amount in this chat. First tell the coordinator what for, expected and highest cost. Then the owner compares.
2. **Speaking video** (`SPEAKING_VIDEO.md`): Zeeshan is set up, his record is written. The look is written down (31 December, 18:51). Next: one rehearsal on the main of that day, then the owner's sentence.
3. **Next lips tests**, only after the owner's yes: `reports\2026-12-30_plan-next-lips-tests.md`, at most $2.26 (job 1 $1.46 with what we have; job 2 $0.80, needs a new phone recording). Preparing and checking the clips of job 1 is free. The owner's opinion comes through one test sheet; its questions, and what each answer changes, stand in the plan.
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
Everything lies in `E:\content-engine\work\avatar-engine\private\photo-test` (ignored by git); copies of the scripts in `scripts\photo_test`.
- **Photo:** `videos_for_test\pics_for_test\pexels-kooldark-29995581.jpg`, an adult man in a blue suit. Never use three others from that folder: `pexels-hashtag-melvin-1163687-29037349.jpg` (looks like a child), `pexels-david-iloba-28486424-13240267.jpg` and `pexels-salvatore-gebbia-71366282-8411508.jpg` (age not certain).
- **Movement:** 20.56 s of Zeeshan's prepared clip from picture 56, where his head is straight. **Everything is measured against the first picture:** a start with a tilted head (picture 128, 8 degrees) made the man lean all the time. **Voice:** Amjid, `runs\voice-trial-amjid\amjid.wav`, 20.56 s, already paid.
- **Price:** two jobs, first LivePortrait, then TBDub on its result; each expected about $0.32, at most $0.67. Together about $0.65, at most $1.34. The result is 20.6 s long, wide.
- **Free checks passed on 31 December, 17:06:** photo and movement without a problem; seven real pictures made on this PC (`preview_7_pictures.mp4`): whole face, eyes natural, background intact. Both jobs would open for $1.34 and the second is refused at $1.33. Known and left: a step of a few pixels on the outline of the shoulder, where the moved part meets the still photo; teeth a little dark before the new lips.
- **Proven on 31 December:** the whole way with one photo, 20.6 s. Real times: moving 4 min, lips 6 min. Not proven: a longer clip, another photo, upright, a photo with a busy wall.

**How it was run, and how to run another photo** (new folder, new names in the scripts, new sentence of the owner; the plans of this one are used up). In `work\avatar-engine`, `PY` = `.venv\Scripts\python.exe`, `P` = `private/photo-test`:
1. After the merge, once: `bash P/after_merge.sh` through the waiting line (free: both copies on their mains, pin, Zeeshan's look as "coordinator, for a private test", rehearsal of the start, login, price, no such job yet). It must end with `READY`.
2. `PY P/after_yes.py first --words "THE OWNER'S MESSAGE" --said-at 2026-12-31T20:00:00+05:00 --amount 134` writes the record and the approval, with the owner's words exactly as typed.
3. No other paid run may be going (`pc_turn.py --who`, `ROUND.md`). Through the waiting line: `bash P/job.sh check first`, `bash P/job.sh start first`, then `bash P/job.sh wait first`. **Both jobs or none (coordinator):** the first starts only when $1.34 is left today; `MONEY_ONLY=1 bash P/job.sh start first` only looks. Nobody else may spend between the two jobs.
4. **Look before paying for the second:** `PY P/look_moved.py P/state/FINGERPRINT/results/photo.mp4 FOLDER` (numbers and two sheets of pictures): whole face, natural eyes, no dark line, no lean. Clearly bad: stop and tell the coordinator what is wrong.
5. `PY P/after_yes.py second`, then `job.sh check|start|wait second`. The film is `P/state/FINGERPRINT/results/photo-amjid.mp4`.
6. A failed job: stop, read the log, tell the owner. Never send again; `invoked.json` stays.

If `worker.py`, `faces.py`, locks or pins of the engine change, the plan is void: run `run_free.sh` again (12 minutes, waiting line; it needs the folders named in it for the preview).

## Test videos 2 and 3
- Needs: steps 1 and 2, the person set up and looked at (`python -m vp.adapters.lipsync_presenters video|photo|photo-result|approve NAME --settings FILE`), a settings file (fields in `docs/PRESENTER_JOBS.md`), the owner's "run the test" and `vp spend test-budget --amount … --presenter …` (Platform's part, PR 95).
- The record is a file in `library\NAME\consents\` with schema `presenter-test-material-1` (given by the owner, person not asked, no child), purpose `test-video`, `covers_new_videos: true`, `voice_ids: [...]`. Example: Zeeshan's. It works only for a video marked as a test; a real video stays refused. Never write that a person agreed when nobody said so.
- Amounts, TBDub: 60 s of speech at most $1.13, 150 s $2.17, 180 s $2.50; the smallest job counts $0.46. Expected real cost by calculation: about $0.55 for 60 s, $1.22 for 150 s. `--presenter` is one amount for all test videos together. It is a ceiling, not held back.
- `model_licence` (licence, evidence): for a test `checked_by` stays empty; for a real video it is a person's name, not ours.
- Platform's example files: `roles\platform\handover\presenter`.

## Rules in force
- **Decision 19:** in the test phase the owner's "run the test" with an amount is the only yes needed. Since 31 December nobody asks about agreements, licences, names or credit; the record says "given by the owner, not asked". Nobody signs with a name for a private test. A test is never published. When the owner says production starts, the signed paper is back: `PERMISSION_TO_SIGN.pdf` (it promises deletion at Hugging Face within 30 days; nothing does that by itself).
- Another session's message is not the owner's yes, unless the shared rules say so.
- Our files: `src/vp/adapters/lipsync_*.py` and the engine repository. Everything else shared needs a turn. The coordinator merges, never we. Full test: only the coordinator.
- Every pull request updates `docs/PROGRESS.md`. Tasks for the owner: `uv run --no-project python E:/content-engine/coordination/progress/progress.py show` and `set L10 working --by presenter`.

## Folders and commands
- Pipeline `E:\content-engine\work\presenter`, engine `E:\content-engine\work\avatar-engine`, both on main without a branch. New work: `git switch -c NAME origin/main`; in the pipeline run `uv sync` first.
- Main files: pipeline `src/vp/adapters/lipsync_person.py` (inside `vp run`), `lipsync_jobs.py` (one paid job), `lipsync_presenters.py` (prepare a person); engine `src/presenter_jobs/`.
- Our tests: pipeline `uv run pytest -q tests/test_presenter_in_a_video.py tests/test_presenter_jobs_paid.py tests/test_presenter_setup.py tests/test_lipsync_rights.py` (about 9 minutes on a busy PC); engine `.venv\Scripts\python.exe -m pytest -q tests/test_presenter_jobs.py` (half a minute).
- Small checks: `roles\presenter\scripts` (with README). Older throw-away scripts: `saved_scripts\728388358824`; nobody needs them.

## Traps
- **Pipeline and engine must fit:** `config/presenter_engine.json` holds the engine's fingerprint (`git rev-parse HEAD:src/presenter_jobs`; since 31 December both have `2604c6fb`). Engine changed: new number there, engine merged first, both copies moved together. Changes to the job's own files (`worker.py`, `faces.py`, `locks`, `pins.json`) also make old plans useless (`JOB_CODE_CHANGED`): make new plans.
- `invoked.json` in a job folder means sent, or perhaps sent. Never delete it. `UNKNOWN_OUTCOME`: look at the Hugging Face jobs page. If the job never existed: engine command `close-unsent`, then `settle` with 0.
- Counted but never sent: `not-sent`, then `vp spend release presenter:<fingerprint>`.
- `hf jobs run --dry-run`: the option must stand directly after `run`; behind the image name it starts a paid job.
- Hugging Face login `razadeve` lasts until about 26 January 2027; only the owner signs in again. Price checked 1 January: a100-large $2.50, rtx-pro-6000 $2.75 an hour. Private storage `razadeve/latentsync16-canary-storage`: never delete, never make public.
- Only the owner runs `vp spend init`. Our tests use temporary records; start none while a paid run is going.
- TBDub keeps a whole part in memory: 60 s per part, 180 s per job. LatentSync makes 2 pictures too many; the job cuts them.
- LivePortrait needs a **movement** that starts calm, with a closed mouth and a straight head. The **photo** is better with a light smile and visible teeth: it can only show teeth it has seen, and TBDub takes them from its clip. (Our photo check still warns against an open mouth.) TBDub's image model is loaded from `KlingTeam/X-Dub`; it was made by Wan-AI (Wan2.2).
- Plain `python` does not exist on this PC: use `.venv\Scripts\python.exe` or `uv run`.
- Old engine tests need `LIPSYNC_TEST_FFMPEG_DIR=E:\content-engine\archive\content-engine-stack\ffmpeg\bin` (30 minutes).
- `test_p2_remediation.py::test_f27_build_brief_is_verbatim` always fails here; not ours.
- The old route (`lipsync_avatar.py`, `lipsync_batch.py`, `config/lipsync_engine.json`) uses InsightFace, which is not allowed in a paid product. The main profile no longer uses it. Leave it alone.
- The brief must say `presenter: footage` or `photo`. The planner itself plans only found clips; `show_the_person` marks the person's scenes afterwards.
- A video keeps the edit plan its lips were paid for (PR 143). If the voice, the scenes or the length change, it stops, and there is no switch yet to buy new lips. A change of `show_the_person` between two starts of the same video also changes its scenes: finish a video with paid lips on the program version it began with.

## Tried and failed, or learned
- Wan-Animate-2 (1 January): transformers 5 leaves the word table of its text part empty without an error (joined by hand in `wan_animate.py`); its compiling step needs a C compiler, so this engine has its own image; its files `worker.py` and `faces.py` are untouched, so plans of the other engines stay valid.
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
