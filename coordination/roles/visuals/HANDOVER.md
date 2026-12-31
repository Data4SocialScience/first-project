# Handover: visuals

Last update: 31 December 2026, 07:07, by the Visuals lead. Rule of the owner: correct this file after every finished piece, before reporting it. A new agent can continue from this file alone.

## Where we stand
**Main is `4e30464`** (31 December, frozen for test video 2; since 145: 146, 147, 127 captions, 148 opening and last sentence get only as many pictures as they can hold, in `visual_story.py`, 149 more readable sources; nothing in our own files). Everything of ours up to 145 is in it; no pull request of ours is open.
**Open now:**
1. **Three rules out of the repair, merged with pull request 136:** branch `fix/no-double-or-empty-clips` in folder `work\visuals-next`, from main `cc6e9bf` (commit `5ed2a69`): 530 picture and booking tests passed, mypy clean, full suite not run. Free repeat of the paid trial: 109 searches instead of 147, AI in 4 of 18 as before, 17 of 18 pictures the same. (a) The library is counted: searches for the subject without 3 real clips are left out, the viewers' region is given up after 3 empty searches, photos stop after a rich search. (b) A second clip of the same filming counts as fitting but gives way: its shot looks among further clips and joins the question for new ideas when that is asked anyway, `settle.py` (same person, numbers at most 20 apart, 30 percent of the tags in common; looked at on 21 real pairs). (c) An empty picture is never chosen; a nearly black one only gives way to a brighter one that fits as well (`frames.py`, measured on 466 previews; real night skies, moon and fireworks are clearly brighter), and one sentence more in the comparison question. **The limit on drawings is out:** the owner saw AI "clearly" in the film with the drawings.
   - **Comparison:** `scripts\subject_trial\replay.py` with `ORDER=1` now repeats the paid trial exactly on main (43 clips, 68 answers), and `REAL=1` uses those answers for a changed program. Where the changed program shows the model a clip without a real answer, `EYE=1` takes the real answer for a shot with the same words, else my score in `by_eye.json`, else 4; `EYE=6` caps my scores at 6 (the careful count). **Found that way (23:32):** with the careful count the first version of rule (b) left a shot empty, and the film stopped with 5 shots without a picture; without the rule it was complete. So the rule only prefers another clip now. **In this comparison the rule changes no picture** (scenes 7 and 8 keep their two office clips; 8 more searches): the saved answers hold no new idea for scene 8, so only a real run can show the gain; tests prove the mechanism. `TRACE=scene_8` prints all checks of one shot.
   - **The whole repair (`55286d8`, folder `work\visuals-brands`; on GitHub under its own name since 31 December, no pull request) stays out:** the coordinator saw all 72 pictures of `proof_subject\repair_choice.html`; it does not make the film better, and the owner does not see the page. What the pictures should show is decided after the owner's answers to Script's sheet.
2. **Proposal for the owner's three points** (AI in most shots, people who fit the sentence, other sources): `reports\2026-12-30_proposal-pictures-that-fit.md`, answered by the coordinator (30 December, 22:15):
   - **Our own drawings: the test sheet is approved by the coordinator (31 December); do not change it. The owner gets it right after the caption sheet; the answers come to us word for word, then read them with `MEANING.md` and `key.json`.** `reports\drawing_samples\`: `drawings-test.html` (4 pages, 5 minutes: the farmer's phone as a film of 4.5 seconds, 93 and 68 of 100 phones; each wide and upright; clip alone against clip with drawing), `key.json` (which of A and B is the drawing; not for the owner), `MEANING.md` (what each answer means, written before sending). Made by `samples.py versions` (PC line), then `make.py`. Sample 3 is dropped (coordinator: the family contradicts the words). Nothing of it is in the program; Editing is asked only after the owner's answers.
   - **Check whether the people fit: merged with pull request 139 (31 December); test video 2 uses it.** Folder `work\visuals-people`. Rule in `src/vp/visuals/people.py`: only sex, country and way of life may turn a clip away; one answer more (`people_fit`: yes, no, nobody) in the comparison and in the check, asked only for shots with a note, all other questions word for word as before; the named country is searched first with person and place; when nobody fits, the step "no person" looks for a thing or the place, and last comes the card of the program. A shot whose clip failed only by its people does not count for the limit of doubtful shots, so no film stops for it. Tests in `tests/test_people_fit_the_words.py`. Look at every picture of test video 2 for this. **Two small repairs after Platform's rehearsal: merged with pull request 145**: a thing is searched by its whole name ("chest x-ray", "3d printer" were cut to "chest", "printer"), and the report still names a shot whose people were turned away when a picture of the subject took its place. How well the real model sees country, sex and poverty is not measured: that is the small paid check below.
   - **Test with made pictures: only when the owner types it in the Visuals chat, at most $1.50, not before 05:00.** Written in `scripts\made_pictures\`, the free rehearsal passed at 23:43 with and without the people check; the second one (second try, stop at the limit, no start without approval) at 23:44. **Ready. Start only when three things are true: the owner has typed the sentence here, it is after 05:00, and the coordinator says go (Script's Urdu comparison is the first paid run; one paid run at a time).** Then: write `coordination\approvals\<id>.json` (like `picture-trial-20261230.json`, purpose with the words "made pictures", at most 150 cents, the owner's words), then `made.py real <id>` through the PC line: `orders.py` (ten orders, stops at any name), `made.py` (`rehearse`, `real <approval id>`, `sheet <run folder>`). The coordinator told the owner this sentence: "Run the test: 10 AI-made pictures, at most $1.50." It allows only the pictures. Then ask the owner here in one line whether the people check (at most $0.10: does the model see country, sex and poverty? 24 known pictures, asked with exactly the question built into `vp/visuals/people.py`; rehearsed again free on 31 December, 00:33; the program reads its code from `work\visuals-people`) may run too; only after that yes start with `PEOPLE=1`. $1.50 is the hard limit for both together. The Indian mango farmer is a reported case: never a made picture of him.
   - No message to Storyblocks; the owner deals with the libraries.
   - **Script's note** (pull request 135): `picture_notes` on every scene, a list in the order of its sentences with who, people, country, place, life, does, topic_here, things, numbers. Code there holds people, country and life to the words. Script's 38 saved searches are in `roles\script\tools\side_by_side\who.json`: use them, do not repeat them.
3. The owner's word on visible names (`VP_NAMES_IN_USE`), on Coverr ("run the test") and the score of video 1.

**Test video 1 is finished (30 December, 03:06), made with `7158c76`: 17 of 18 shots marked fitting, 1 weak (scene_17);** the first search on 28 December had fitted 3 of 18. The owner misses pictures of artificial intelligence in it, and said of the remade video 1: "the choices of picture is almost the same. There is some improvement, but not very good." **The choice of pictures is now the most important fault of the project (coordinator).** Know this: all remade versions of video 1 (Editing's `video1_again`) use exactly the 18 clips of the first one, checked on 30 December. No repair of the picture choice (113, 118, 119, or the one in work) was in the film the owner judged. Files: `runs\test-video-1\20261229-012433\outputs`.

| In main | Pull request |
|---|---|
| Picture checker and its test (Test A) | 51 |
| Coverr as a second clip library, **switched off** | 53 |
| One place, light and mood for the whole video, three picture ideas per shot; the system settles its own doubts and stops before the voice when more than a quarter of the shots stay doubtful | 84 |
| Last look after the cut, photos after every clip idea, no library clip from the client's last twelve videos, Coverr connected (licence, credit, cache) | 96 |
| Every picture question through OpenRouter; exact costs added up | 108, 109 |
| Fitting clips by idea, no invented country, previews once | 110 |
| A single open shot is searched fully; what a refused question means | 113 |
| The film shows its subject | 118 |
| No company sign and no advertising as the subject of a shot | 119 |
| Poor searches left out, no empty picture, no second clip of the same filming when another fits | 136 |
| No picture shows other people than the words mean; the named country is searched first | 139, 145 |
| A busy picture server is asked again after a pause | 122 |
| Paid calls are booked one at a time, so several can be on their way | 125 |
| Pictures are loaded and asked four at once | 129 |

## Why only 3 of 18 fitted, and what 110 changes
- The picture editor invented "Pakistan, cool dry season", though the script names no country: 398 of 518 candidates failed the setting. Now a country, season or weather only when the words name it.
- The site's favourites and the plain subject ("woman") filled the short list. Now `idea_hits` in `pixabay.py` picks by the idea: ten clips per shot, three shots per question.
- Previews were loaded 957 times for 350 pictures (most of the 18 minutes). Now once each.
- Free evidence, counted again on 30 December: the saved answers without the setting fault give 9 instead of 4 of 18 shots with a clip that passes the comparison. The new short lists look better by eye. Scenes 4 and 17 looked weakest.

## What the real run of 30 December showed
- 35 picture questions, 7 cents booked (one of them for the last look). After the first round 9 of 18 shots fitted; "next clip" added 5 and "new idea" 4. So the later steps matter as much as the first search.
- The check turned down four clips for a large Apple, HP or Samsung logo and the look at the whole film marked two shots. Both work.
- The last look exchanged nothing for the better: it turned down scene_17 and the clip found instead is only weak.
- **Fault: the opening shot (scene_1, clip 40811) shows a bank's logo on flags and its advertising.** The clip was seen three times: in the comparison (score 7, just enough), in the check and in the last look. Each time "brand" was false. Why: (1) the question to describe the clip asks only for "large readable text or brand names", so the logo, a sign without a readable name on a blurred flag, was never named; the posters came back as "small, mostly unreadable"; (2) "brand" counts only a "large, readable" name or logo that "catches the eye". Known names were caught, an unknown one was not. **Repaired in 119** (see "Brands").
- "Fits" is generous for general words: many shots are offices, hardly any shows artificial intelligence. 118 was the first answer to this; the paid trial showed that it is not enough (see below).

**Still true for the next video**
- Openverse allows only 10 searches a day without a key; `OPENVERSE_CLIENT_ID` and `OPENVERSE_CLIENT_SECRET` in `keys.env` would lift it. Signing up is the owner's step.
- The look at the whole film can turn down up to a third of the fitting shots.

**One open shot and refusals (113, merged on 30 December):**
- A single shot without a good clip after the first round of `compare_shots` was not searched further (shown with `scripts\one_open_shot.py`). Now it gets the next clips and photos like several shots do. When the shared answer about those clips is lost, the shot asks alone.
- `directed_vision_text` in `pixabay.py` decides what a refusal means. 429: asked again after 5, 15 and 40 seconds, one minute in all per search step. 402 (no credit), 401 and 404 (key, model): stop at once with the reason; before, a refused group question was only noted. Any other refusal: no answer, never "fits"; the final message then names how many were refused.
- 402 also stops the last look after the paid voice (as our own spending limits do); after new credit the job goes on. 401 and 404 there leave the pictures as they are, with a warning.

**The film shows its subject (owner, 30 December: "pictures of artificial intelligence are totally missing"). 118, merged on 30 December.** Cause: `_DIRECT` in `direct.py` said to leave the symbols of artificial intelligence out and asked for nothing in their place.
- `visuals/subject.py` holds the rule and all its questions. The program, not the model: one of the first two shots, never more than two in a row without the subject (`gaps`). A client's own picture and a quoted number neither fill nor make a gap.
- The editor (`direct`) gets the topic, says what the subject looks like at work with six searches and two symbols, and marks the shots that show it. Where it marked too few, one of these searches runs beside the shot's own.
- The comparison answers two wishes, `shows_subject` and `suits_viewers`, and `drawn`. They only order clips that already fit within one point (`wishes_met`, `select_good`). Nothing can fail on them. No pass mark changed.
- The check answers `subject_visible`; `decide` never uses it.
- `show_subject` in `settle.py` looks at the finished choice: for each gap up to two looks with real pictures, then a symbol (drawn clips count as symbols, whatever the library calls them; at most one shot in six). A picture is exchanged only for one that fits its own words (7 or more, at most one point below the old one, "fits" in the check, subject seen). **Words first:** in the proof the three shots about village women keep their pictures and the gap stays.
- A run that stops for doubtful pictures asks nothing about the subject. The last look checks the rule again only when a person or a client's clip hides planned shots.
- Report: metric `subject_shown` (shots, symbols, gaps) in the stock result and in `last_look`; a gap is a warning in the log, never a stop.
- Viewers' region: each shot with people gets one more search ("local"), only clips with every word in the tags. "pakistan market" and "pakistan farmer" found real ones.
- Time: previews no longer wait for the search limit (`cdn.pixabay.com` named no limit in 1,186 answers). **Corrected on 30 December: this saves nothing in video 1.** The limit was never reached there (at most 88 calls in a minute); the 220 seconds that we took for waiting were work on the PC with the big clips. The new steps add at most 20 questions in a film of 18 shots (made-up worst case; 13 in the proof), about 1.5 to 3 minutes and 3 to 7 cents.
- **Free proof (64 Pixabay searches, my own eyes in place of the model):** pictures in `proof_subject\`: `ai.jpg` (old and new), `bees.jpg`, `prices.jpg`. Subject seen in 9 of 18 shots, before 1 of 18; honey 7 of 8; prices 5 of 8. Scripts and all scores: `scripts\subject_proof` (`prove.py ai`; no more searches allowed, `MOST=64`).
- A library that is down ends only this extra look, not the run (`_show_subject`); limits, refusals and a wrong key still stop.
- 112 to 123 were merged together on 30 December (main `670056b`, 2,574 tests passed).
- **A busy picture server (122, merged):** after "too many requests" from Pixabay's picture server the step pauses and asks again (5, 15, 40 seconds, one minute in all); before, the clip was dropped at once. Test with a client's own pictures: `tests/test_client_pictures_and_busy_library.py`.
- **In work: the clip step faster**, in three small pull requests. Plan with the coordinator's yes and conditions: `PLAN_faster-clips.md`.
  1. The lock and the exact costs: `src/vp/ledger/booking.py`, tests with real threads in `tests/test_several_calls_at_once.py`. **Pull request 125, merged on 30 December (main `e98c441`, 2,625 tests passed).** Platform read it: right; its one correction is in. On the new main 217 and 1,038 tests passed, none failed; without the lock 8 of the new tests fail, as they must. mypy: no issues.
  2. Loading and asking at the same time: branch `feat/load-and-ask-at-once`, folder `work\visuals-next`, **pull request 129, merged on 30 December** (main `94527fb`). `src/vp/visuals/ahead.py`: threads only fetch searches, previews and answers ahead; then the same code as before goes through the shots one after the other and finds them ready. What is missing it does itself, so trouble makes it slower and changes no choice. Setting `VP_PICTURES_AT_ONCE` (4 if not set, 1 = one at a time; files one and a half times as many). Questions go ahead only as far as the money reaches at a whole cent each, counted for the pictures, the run, the day and the owner's amount for test videos (`affordable`). Measured (free replay of video 1, real delays, alone on the PC): 633 seconds with one at a time, 456 with four; same clips, questions, files and cost (`scripts\replay_video1\real_1.json`, `real_4.json`).
     Free replay of video 1: `scripts\replay_video1\replay.py` and `compare.py` (saved answers, real delays, network blocked, own temporary records). First with speed 10 to compare the choice, then with speed 1 through `pc_turn.py --alone` to measure the time.
     Tests: 1,424 picture and money tests passed on `f1483bb`; after it came only `59dc86e` (a search waits on when another thread takes the last of the 100 places a minute; found by Platform), on which the 190 nearest tests passed and mypy has no issues. The wide set was not repeated on `59dc86e`. One stop (Ctrl+C) with four under way: all four finish, nothing new begins (60 of 60). After a second stop the program does not wait for running ones. Platform read the booking (its two changes are in) and its own trial near the day's limit passed on `59dc86e`. **A later change in `ahead.py`, `picture_questions.py` or the booking: send Platform the commit, it repeats the trial.**
     Platform's time table of the paid trial: `roles\platform\reports\2026-12-30_picture-trial-time-and-searches.md` (64 % of the time was waiting for the picture model, searches only 7 %; four later rounds took 500 s and changed no picture).
  3. Preparing the clips ahead, 2 at once, not begun.
  Measured with `scripts\clip_kinds.py` and `scripts\side_by_side.py` (both read a copy of `jobs.db`).
- Script leaves the list `subject_looks` out. It only makes the picture suggestions and the scenes of the shot plan show the subject (123, merged); names and form of the fields stay.
- `look_at_x` (where the thing stands in the picture, for the upright cut): Editing passes the decision to the coordinator. **Build nothing for it until then.** Our answer was: possible before the upright version is made, a little dearer, needs lines in `pipeline.py`.
- Editing's free face finder is in main (120): `vp/media/people.py` with `check_ready()`, `faces_in(picture)`, `faces_shown(media, start_s, length_s)`. It only says where a face may be (`Face.maybe` = unsure); no face found proves nothing, and a drawn figure can look like a sure face. On `FaceFinderError` go on without it and say so. Run `uv sync` once in a folder that is older than `670056b`. Useful for our step "is a text or a face covered?".
- **Paid trial DONE on 30 December (owner's yes 10:38, `approvals\picture-trial-20261230.json`, now closed). Do not start it again.** It stopped at the limit of 150 searches: AI complete (147 searches, 68 questions, 14.93 cents, 22.5 minutes), honey only begun, prices not. 15 cents booked, 14.99 exact. My rehearsal had promised 93 searches for all three: wrong, because made-up answers are content sooner.
  - **Result: not good enough.** The model sees AI in 4 of 18 shots (1, 3, 14, 17), all graphics or symbols; ten shots in a row without (4 to 13); no fitting picture for 10, 12, 14 (10 and 12 go against the words). With the generous eye of the free proof it would be about 8, so 9 and 4 are not the same measure.
  - **Likely cause:** the editor asks for things nobody can see ("a finance team uses AI software") and searches "ai finance", "ai hiring"; the library then brings plain offices, and the strict check rightly says that no AI is visible. In the free proof I chose robot, server room, program code, chat on a phone.
  - Page with all 18 pictures: `proof_subject\trial_result.html` (made by `result_page.py`). Everything in `runs\picture-trial-20261230` (`log.txt`, `report.json`).
- **In work since the trial (coordinator's order, 30 December): AI plainly visible in at least 8 of 18 shots, never more than three in a row without, at most about 90 searches, general for any topic.** Branch `feat/subject-a-camera-can-see`, folder `work\visuals-brands`, from main `e98c441`. **Tests:** first run 28 of 187 failed, second 2, third 1. Real faults of the repair found by them and corrected: a shot whose first ten clips were all drawings was not searched further (together and alone); a finished film got one more exchange than its gap needed (`only_gaps` in `settle.py`); a shot could not take a clip beside its own old one. The other failures were stand-ins for the model that knew old words or contradicted themselves; no expectation was changed. **Fourth run on the old main: all 268 picture tests passed** (`47c3b1b`). **Joined with main `94527fb`:** questions asked ahead must carry the list of things word for word (else paid twice); the search ahead skipped nothing and would have brought back the region and photo searches, corrected (`search_ahead`), with a test that one and four at once search and ask exactly the same. **Commit `55286d8`: 325 picture and booking tests passed on it, mypy no issues; the replay chooses the same clips as before, with one and with four at once.** On GitHub since 31 December under its own name, no pull request. The rehearsal of `small.py` has not been repeated on the new main; do it before a paid question.
  - **Free replay with every clip judged (30 December): `proof_subject\repair_choice.html`** (video 1, paid trial, repair, repair with names allowed, 18 shots in film order; made by `scripts\subject_trial\repair_page.py`). AI plainly (chat, robot, AI graphic): video 1 0, trial 4, repair 3, with names 4 of 18; longest row without: 18, 10, 9, 7. With program code, servers and a factory machine: 1, 5, 7, 8; longest row 11, 5, 3, 3. 58 searches instead of 147. **My judgment: the repair alone does not answer the owner's complaint.** It spreads the subject better and wastes less, but the script gives it nothing to show and the library has few clips. Next: the coordinator decides after Script's comparison.
  - **HOLD (coordinator, 30 December): no pull request for this branch and no paid question until the owner has seen the Script lead's proposal for the too general search words.** It may change where the repair belongs. Free work may go on. Script makes a free side-by-side test and got our facts on 30 December: `reports\2026-12-30_facts-for-script.md` (counts of all 214 saved searches, clips that show AI, each preview looked at). Only 3 filmed clips of somebody using an AI chat, all with a product name; about 6 usable robots. All search words: `first_video\search_log.html`.
  - Causes found in the saved answers (`scripts\subject_trial\trial_data.json`): searches like "ai finance" have not one matching clip, Pixabay then fills the page with strangers; the ChatGPT phone clip was good for six shots and fell only over the name; the comparison and the check used different measures; 35 region searches brought nothing.
  - Built: the editor names eight **things** a camera films, each with its search; a shot points to one by number. The program counts in the library whether it has them (3 clips with every word in the tags) and asks once for others. Comparison and check get the same list. No next search when 20 clear clips are there; region search ends after three without a clip. No two clips of one filming, drawings only when nothing filmed fits and in one shot of six at most. If fewer than 44 % of the shots show the subject, more places are tried (`more_places`). Of weak clips the one that belongs to the words wins.
  - **Names switch:** `VP_NAMES_IN_USE=ok` allows a maker's mark on a device in use and a program's name on its screen. Not set = as before. The owner decides; the coordinator asks.
  - The replay runs `scripts\subject_trial\replay.py`: editor's answer by hand in `editor.json`, scores that the real model never gave by my own eye in `by_hand.py`. **Not proven: what the real editor model answers.**
  - Smallest paid question: `scripts\subject_trial\small.py` (six questions, at most 6 cents, at most 24 free searches). Only after the owner's own yes. The free rehearsal went through on 30 December (made-up answers: 6 questions, 1 cent booked, 24 searches); repeat it when the code of the repair changes.
- **How the trial was made:** `scripts\subject_trial\trial.py` on `670056b` (folder `work\visuals`), three topics, real model, limits of 25 cents and 150 searches; page before it: `proof_subject\picture_trial.html`. The yes is used up. A new paid trial needs a new yes of the owner with an amount, and no other paid run may be going.
- **Not proven: how `gpt-6-luna` answers the questions of the repair.** That is `small.py`, on hold.

**Brands (119, merged).** The description names every sign, logo, flag and advertisement (`signs`), and "brand" also counts blurred or unknown ones. The line: a sign, logo or name that catches the eye and all advertising are a fault, also when the clip shows the subject; the small name of a program on a screen in use, a tiny mark and plain shop prices are not. `tests/test_no_brand_as_the_subject.py` tests both rules together.

A stop here costs only the picture questions, not the voice. A second run without a change gets the same saved answers for the same questions, so do not just start it again.
- **If it stops again:** run `scripts\saved_calls.py` (inside the run folder), `saved_answers.py`, `candidate_sheet.py`, `which_fault.py` in this order. Change the paths at the top of the first three: they point to a temporary folder that may be gone. The answers of 29 December are kept in `scripts\video1_first_search_answers.json`. Then see which fault (`E` another thing, `s` setting, `m` mood, `A` against the words) turns the clips down.

## Next steps, in this order
1. **Resting until one of two things comes:** test video 2 is made (look at every picture, also whether the people fit the words), or the owner has typed the sentence for the made pictures here and the coordinator says go. Look at every picture of test video 2 for this. After that step 3 of the faster clips (prepare the likely clips ahead).
2. **Switch Coverr on.** First one real free request: `coverr_check.py`, after the owner's "run the test". If the clips look right, set `ENABLED = True` in `providers/coverr.py`. Until then `VP_COVERR=on` switches it on for one run.
3. **Look at the pictures of every test video** and repair what is wrong. In the report: `stock_selection`, `last_look`, and the warnings. Watch how often the run stops; the limit of a quarter was never measured.
4. **The client's own clips by meaning** (rest of P5). Today only the first five unused files are compared for each shot, one still picture per file, always from the first second. No test video has client clips, so this comes later.
5. **Is a text or a face covered?** Two questions about the rendered preview, promised to Editing. They need their own small test with good and bad examples first.
6. **P8:** topics it has never seen, judged by a person. Not approved. **P9:** remove the old picture code. First give the coordinator a list of the old tests and what replaces each.

## What waits for whom
- **Coordinator:** says when test video 2 is ready and when the picture test may start; decides after the owner's answers what the pictures should show. **Owner:** the score of video 1; visible names yes or no; "run the test" for step 2; if wanted, a free Openverse key.
- `pipeline.py` is free; ask the coordinator before changing it. `TURNS_AND_BUDGET.md` says who has which shared file. Our turn on the lock in `http.py` and on `added_up.py` ended with 125.

## How the picture questions are paid
- Model `openai/gpt-6-luna`, named in `visuals/picture_questions.py` and in the profile (`stock_broll.model`). Price in `ledger/estimate.py`.
- The exact costs are added up and rounded up once (109). Several shots are compared in one question (`compare_shots` in `pixabay.py`) and eight clips are checked together.
- At most 60 cents per video, 12 of them only for the last look (coordinator, 29 December). After that a question has no answer, which counts as "not checked". Too many of those stop the run before the voice. 18 shots needed 7 cents in the real run.
- `picture_trial.py` was written for Ollama and is **out of use**: it stops at once, except as a rehearsal.

New work: in `E:\content-engine\work\visuals`, `git fetch`, then `git switch -c feat/<name> origin/main`, then `uv sync`.

## Where the code is
| File | What |
|---|---|
| `src/vp/visuals/direct.py` | The questions: world, ideas, new ideas, comparison, pictures from another film |
| `src/vp/visuals/judge.py` | The checker of Test A. It describes the picture first, without the words |
| `src/vp/visuals/settle.py` | What happens with a doubtful picture, step by step |
| `src/vp/visuals/subject.py` | The rule that the film shows its subject, and its questions |
| `src/vp/ledger/booking.py` | One booking at a time |
| `src/vp/visuals/picture_questions.py` | The one paid way to the picture model: price, limit, lost answers |
| `src/vp/visuals/last_look.py`, `shown.py` | Words heard over each picture; clips of earlier videos |
| `src/vp/providers/pixabay.py` | The picture step: `_execute_visual_scenes`, `_settle_pictures`, `_last_look` |
| `src/vp/providers/openverse.py`, `coverr.py` | Photos; second clip library |
| `src/vp/pipeline.py` | `_last_look`, `_with_library_credit`, `shown.remember` |

Every test program goes through the PC line: `uv run --no-project python E:/content-engine/coordination/tools/pc_turn.py visuals -- <program>`, in the background. Tests of this area (Python of `work\visuals\.venv`, `PYTHONPATH` = `src` of the folder tested): `python -m pytest tests/test_picture_direction.py tests/test_picture_questions.py tests/test_last_look.py tests/test_coverr.py tests/test_visual_judge.py tests/test_openverse_stock.py tests/test_stock_ladder.py tests/test_film_shows_its_subject.py tests/test_no_brand_as_the_subject.py tests/test_client_pictures_and_busy_library.py tests/test_several_calls_at_once.py`; with 129 also `tests/test_pictures_at_once.py`

Scripts in `roles\visuals`: `coverr_check.py` (first real Coverr request); `picture_trial.py` (out of use); `scripts\with_key.py` (starts `visual_eval.py` with the OpenRouter key and never prints it); `scripts\photo_movement.py` (draws the four photo movements); `scripts\cuts.py`, `drift.py`, `sheet.py`, `shots.py` (small helpers from measuring the old videos; paths inside may be old).

## Tried, and what came out
- **Test A (28 December, $1.10 booked): no model may approve pictures alone,** and Luna with Haiku together does not pass either. The best rounds let 4 of 40 bad items through; 2 were allowed. Models reject what is clearly wrong and miss light and mood. Report: `reports\2026-12-28_test-a-result.md`. **Do not run `trial` or `run` again;** the approval was for one run. Free: `uv run python scripts/visual_eval.py report --work E:\content-engine\coordination\roles\visuals\test-a`.
- **Asking "is the search word in the picture?"** was the old fault: only 20 of the owner's 35 shots fitted. The words are the question, never the search.
- **The first Coverr request** was refused, because free calls also need an approval file. It was not worked around.
- **The rendered preview for the last look** was rejected: captions in the picture tell the checker the words. So the last look reads the edit and the clip files.
- **A big group of tests** (65 files) is nearly the full test and takes an hour on a busy PC. Run only the files above.

## Traps
- `VP_PICTURE_DIRECTION` is off in all tests except `test_picture_direction.py` and `test_last_look.py`. A new test must switch it on.
- The adapter version in `pixabay.py` stays "0.2.0"; a test pins it.
- `VP_M1_PROVIDER` decides who judges pictures: `openrouter` Luna, `openai` gpt-4o. Anything else, also `gemini` or nothing, still goes to Ollama; no video may run like that.
- The clips of earlier videos are in `shown-clips.jsonl`, beside the spend record in `C:\ProgramData\content-engine`. Only finished videos count, so make the test videos one after the other.
- `gpt-4o` is switched off on 14 January 2027.
- The PC has no plain `python`; use `uv run`. GitHub checks are red because of billing and mean nothing. `docs/PROGRESS.md` often conflicts: keep all lines.
- Two tests in `test_picture_questions.py` take a minute each: they wait for the real request limit. That is not a hang.
- mypy finds three old errors in `openverse.py`.

## Rules that are easy to break
- **Never put a Coverr clip into a test of a model.** Its licence forbids it.
- Never run `vp spend init`; only the owner does. Never print or commit keys. No paid call without the owner's word and an amount.
- **Decision 17:** messages to Pixabay, Pexels and Storyblocks are the owner's own matter. Do not ask about them, list them as open, or send them.
- No AI-made pictures now. Real photos only when no clip fits.
- Never change the owner's 35 answers (`tests/visual_eval/owner_labels.json`). They cannot prove a changed checker; that needs new shots.
- `E:\content-engine\archive` is read only. Leads never merge.

## Agreed with others
- **Editing:** a replaced shot keeps its start and end. Not built: whether a picture is known to show a named person or place (never from an AI's guess, a search word or tags), and step 5 above. `plans\PLAN_ai-director.md`, sections 4, 7 and 9.
- **Presenter:** cut-away shots, one spare per presenter scene; not built.
- **Script** gives meaning; we write the search words. **Voice** gives start and end of every word.

## Read, in this order
`roles\RULES_FOR_LEADS.md`, `roles\TURNS_AND_BUDGET.md`, `plans\PLAN_visuals.md`, `reports\2026-12-28_doubtful-pictures.md`, `reports\2026-12-28_last-look-and-libraries.md`; `reference\ACCEPTANCE.md`, part A, for what must never be weakened.

## Progress list for the owner
`uv run --no-project python E:/content-engine/coordination/progress/progress.py show visuals`. Change only our tasks; "done" means merged. Update this handover after every run and every finished piece.
