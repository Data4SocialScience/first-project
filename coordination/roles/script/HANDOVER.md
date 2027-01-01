# Handover: Script lead

Updated 1 January 2027 (Pakistan). It stands alone: a new agent needs no chat. Read `roles\RULES_FOR_LEADS.md` and `roles\TURNS_AND_BUDGET.md` first. Older versions are in `old\`. The earlier Claude account is used up; session ids in older files do not work.

## Where it stands
- **NOW, 1 January, 03:20: video 3 is made anew, with my repair and "with best research" (owner, through the coordinator). PR 166 is MERGED (main `440db5a`).** The research is built on branch `feat/best-research` in `work\script`; draft [PR 169](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/169).
  - What it does: `src/vp/scripting/research.py` and "The new way" in `docs/M1_BRIEF_RESEARCH_SCRIPT.md`. Short searches, 12 pages, a look at what is missing, a second search with 8 pages, and the script must use what was found.
  - **The owner's goal for all leads, "final video should grasp audience attention", is built in** (`_ATTENTION`, `OPENINGS`, `DULL` in `prompts.py`; `first_look` in `thread.py`): a first line of at most 15 words that begins in the middle, something new in every sentence, and the second reader names up to three places where a viewer would swipe away, for the one rewrite, without a further call. From Voice: a short sentence announces each of the five ways, at most 18 words a sentence, a full stop for ؛ (by code), اِن and اُن with their mark. Left to Voice: how it reads تھمب نیل and آنلائن.
  - **State after the outside review.** PR 169: the coordinator read it, no fault. Both groups of older tests passed on `a9862e9`; it is out of draft, ready to merge.
  - **PR 170** (draft, branch `feat/ready-script`, on top of 169, folder `work\script-note`, uses the `.venv` of `work\script` with `PYTHONPATH=src;.`) holds two things. (1) `VP_READY_SCRIPT=<file>`: video 3 can use exactly the text of the paid check, nothing paid twice. (2) What was right in the outside review; our answer point by point: `reports\2027-01-01_outside-review_answer.md`. Script tests, tests of the source check and types pass; the wider tests wait in the line. After that: write the number 170 in `docs/PROGRESS.md` and take it out of draft.
  - **Paid check `best-research-1`** (`tools\best_research\check.py`, at most $0.60, needs the owner's own sentence): now runs from `work\script-note` and writes `E:\content-engine\runs\best-research-1\ready_script.json`. The free rehearsal passes and the order of video 3 accepts the file. Start it only after both groups of tests.
  - **The paid check has run (`runs\best-research-1`, 34 cents; its yes is used up, never start it again).** The way works, the text is NOT good enough for video 3: a sum of 2016 told as today's, no real person, an opening about YouTube only. Causes repaired on PR 170 (`c4bd574`), tests in `tests/test_first_real_run.py`, replayed free with the saved replies. Do NOT hand its `ready_script.json` to video 3.
  - **The second text has run (`runs\best-script-2`, 20 cents; its yes is used up, never start it again).** Better, but NOT for video 3: a man of an article of 2016 teaches "over Skype" as if today, and the voice never says that five ways are coming. Three sentences are marked for a person. Repaired on PR 170 (`8c86eac`), all script tests pass, replay refuses exactly the wrong sentence.
  - **The third text has run (`runs\best-script-3`, 14 cents; its yes is used up, never start it again).** No false fact, but eight sentences still sound written and the third way is not named: NOT for video 3. Causes (my too strict rule, the cut) repaired on PR 170 (`6e61f7f`), all script tests pass.
  - **No more paid writing. The text is corrected by hand: `tools\best_research\hand_text.json` (64 s, ten lines, every fact from a saved note).** Next: `check.py --hand --paid` (run `best-script-hand`, at most $0.15, about 5 cents): only the real fact check, listener, thread reader and picture notes; a refused sentence ends it. Needs the owner's yes to the text and the money. Rehearsed free. Then `runs\best-script-hand\ready_script.json` is the file for video 3; tell Platform the path.
  - Open: one sentence that nobody touched can still cost the whole polish (`_read_aloud` in `stage.py`).
  - **For Platform, before video 3:** set `VP_READY_SCRIPT` to that file beside `VP_SCRIPT_STAGE=new`, and rehearse once.
  - Known clash, for the coordinator: a strong opening may begin with a real person, and a real person never gets an AI-made picture (Visuals), while the owner wants AI-made pictures in the opening of video 3.
  - Tests: the new ones pass (25). The older script and pipeline tests wait in the PC's line; the pull request stays a draft until they pass. The full suite is the coordinator's.
  - Free trial with real pages: `tools\best_research\pages.py`. **Paid check, ready and rehearsed, NOT started: `tools\best_research\check.py` (`--check`, `--rehearse`, `--paid`), run `best-research-1`, at most $0.60**, one real research and script for the topic of video 3. It needs the owner's own sentence in this chat and then `approvals\best-research-1.json` written by me.
  - Platform's rehearsal (`first_video\new_way_answers.py`) still passes the older path, because its plan names no `searches`. To rehearse the new steps it needs `searches` in the plan, `pages` with kinds in the answer to "Read the saved pages", and an answer to "You are the editor of a short video".
  - The owner asked for a prompt for an outside agent that reviews research and script and proposes a knowledge base: `prompts\2027-01-01_outside-review.md`. Its advice is optional for us.
- **NOW, 1 January, 02:30: the script of test video 3 is read** (`reports\2027-01-01_script-of-test-video-3.md`). It keeps its three points. Two things are weak: no person in it, and all facts from one page; both wait until the owner has seen the video.
  - **A fault of mine, repaired on branch `fix/refused-in-second-check` (`2e192c4`, from main `2a0d29e`), [PR 166](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/166), waits for the coordinator:** a sentence that only the second fact check refused was kept without a word, and all better sentences were thrown away with it. Now it is repaired, or a person sees it at approval 1. Never more paid questions than before. Tests on that state: all 417 in 19 files passed, full suite not run.
  - Platform and the coordinator know since 02:15 that the owner must see sentence 3 (سی وی) before a yes. The owner decides in Platform's chat: go on as it is, or no and a new script after PR 166 is in main (needs the owner's own words again).
  - `tools\replay_video3.py` runs the saved replies of video 3 through any version of the code, free (`PYTHONPATH=src`).
- **NOW, 1 January: the owner has answered the reading sheet** (`reports\sheet_ear-sample\answers.txt`, word for word). Chosen for the next video: C = `teacher_cheap`, "Yes, as it is". So test video 3 gets `speaking_style: teacher` (Platform changes the settings file). A = `friend_cheap` "Partly", B = `friend_better` "Yes", both "After small corrections": they jump between topics. By the rule written before, the friend text of today's model would also count as good and be used; the owner's direct choice goes first. The teacher sounded more like a friend than text A, so the friend instruction was rewritten, as that rule says.
  - Repair on branch `feat/one-thread` (from main `dd8bfc2`): question and answer first, `scripting/thread.py` lets the checking model read the whole script, one rewrite, then a person at approval 1; "اے آئی" for "مصنوعی ذہانت". **Must be in main before video 3.** Pull request 165 is ready since 01:05 (`4fd6fea`, main `26bb7f9` merged in): 686 tests in two groups passed, full suite not run; MERGED on 1 January (main `2a0d29e`), Platform's short script rehearsal passed at 00:57. **Next: read the script of test video 3** (at the stop before the voice, or in the finished video): really five different ways, no promise of income, one thread to the end? Then compare with text C (`tools\ear\like_sample.py`, name `teacher_cheap`). At most 3 more paid questions per script, about 1 cent each.
  - The rehearsal (`first_video\new_way_answers.py`, Platform's; finished file for it: `reports\2027-01-01_new_way_answers_with_thread.py`) needs an answer for the question that begins "You watch a video once, on a phone" (`{"items": []}`), `"thread"` in `CALLS` before the first check and before `pictures`, and "اے آئی" in `TITLE` and `OPENING`.
  - Prepared, not started, needs the owner's own sentence: `tools\ear\thread_check.py`, at most $0.10: does the new judge mark A and B and leave C alone?
  - For later: our listener marked three sentences of C, which the owner takes "as it is". It may be too strict for the teacher.
- **NOW, 31 December: task S11, a text for the ear and a friendly conversation as a style. The coordinator said yes to the plan (`reports\2026-12-31_plan_text-for-the-ear.md`), BUILT on branch `feat/text-for-the-ear` in `work\script` (main `36c4f71` is in it), pull request 154, MERGED on 31 December (main `23b767b`).** Tests on the merged state `dd404d6`, 31 December: 303 + 182 + 91 passed, not the full suite. GitHub's own checks do not start (payment or spending limit). The owner's words: `..\..\feedback\2026-12-31_test-video-2.md`.
  - Cause, from the saved run: the writer gets only English notes, so the source's spoken words (میتھس) and the name "AI policy" were lost; nine abstract notes in eight sentences, 24.1 words per sentence (the owner's chosen sentences: 12.0); the instruction "never repeat"; the planner's tone "balanced and informative"; the count was information only.
  - Built: `speaking_style` in the brief (`teacher` without it, or `friend`); notes with the page's own short words (`said`); `src/vp/scripting/ear.py` marks written sentences (limits there, Urdu only), the checking model marks more, one rewriting, fact check again. What stays marked waits at approval 1 for a person, also in a test video; `vp approve JOB approval1 --by NAME`, then resume: nothing is paid twice. Friend model texts: `FRIEND_TEXTS` in `examples.py`; the owner read the first half of the first one on 31 December ("the sample by the script is good") and wants whole sentences: "اور میری جاب کا کیا ہوگا؟" instead of "اور میری جاب؟"; it stands in the text and in the rule. Step 1 of the sample is answered.
  - Files of others touched: `brief.py`, `pipeline.py` (agreed), small lines in `cli.py` (shows the marks) and `text_adapters.py` (carries the field). Still missing: `session_driver.py` (Platform) must pass `speaking_style` from the settings file to the brief, or the next video cannot choose it. The free rehearsal (`first_video\new_way_answers.py`) needs an answer for the new question that begins "You listen to a video in Urdu" (`{"items": []}`) and `"ear"` in `CALLS` between the last check and `read_aloud`.
  - Sample, ready to start: `tools\ear\sample.py` (`--check`, `--rehearse`, `--paid`), three texts from the saved pages of video 2, at most $0.70, run `ear-sample-2`; the approval record is written by the Script lead after the owner's own words in this chat. Rehearsed free on 31 December with the saved pages and stand-in answers: all three texts made, 29 cents would be booked. Then the blind sheet (`tools\ear\sheet.py`, tried with the rehearsal's texts; the meaning of the answers is fixed in `reports\sheet_ear-sample\WHAT_THE_ANSWERS_MEAN.md`), then the voice of the chosen text, at most $0.30 (not prepared yet).
  - How we see that the video sounds like the sample: `reports\2026-12-31_video-like-the-sample.md`, `tools\ear\like_sample.py`. Which saved texts are marked: `tools\ear\limits.py`.
  - **First paid sample, 31 December, 19:07 (`runs\ear-sample-1`, owner's yes "Start the script sample with three texts, at most $0.70."): NO TEXT, 2 cents.** All three stopped after the notes: "The sources hold too few facts that we can prove." The model's reply was not saved (my mistake). Likely, not proven: my new planner asked only for single real cases, and the saved pages were found for the broader questions of video 2; one shared reply stopped all three. That yes and its record are used up; never start `ear-sample-1` again. Repaired on branch `fix/notes-beyond-the-questions`: the first question is broad, the notes may go beyond the questions, too few notes are asked for once more, and quotes stay word for word. The same branch repairs a fault of PR 154 that Visuals found: a job with an older saved script ended with KeyError('speaking_style') when it went on. **Pull request 157** (`ae20ded`, main `5172de4` merged in), 516 tests in two groups passed, full suite not run; MERGED on 31 December. Platform's two points (style in the driver, stand-in answer) are done in PR 156. `sample.py` is now `ear-sample-2`, at most $0.68 (together $0.70): video 2's own questions, every reply in `replies.jsonl`, and the first text that fails ends the run (about 2 cents), so that the cause is read before more is paid; both cases rehearsed free. No paid video starts before the repair is in main (coordinator, `ROUND.md`). **Second paid sample, 31 December, 22:00 (`runs\ear-sample-2`, owner's yes "Start the script sample again, at most $0.68."): three texts, 40 cents booked, no sentence refused at the end. That yes is used up.** The first reading of the pages gave enough notes, with video 2's broader questions; the changed planner itself is not tried yet. Blind sheet built and opened: `reports\sheet_ear-sample\SHEET_ear-sample.html` (`key.json` stays with us, `WHAT_THE_ANSWERS_MEAN.md` was fixed before). **Next: the coordinator gives the sheet to the owner; the answers go unchanged into `answers.txt` there.** Never run `sheet.py` again for it: the letters would change.
  - Seen by me in all three, not told on the sheet: (1) "مصنوعی ذہانت" stands 7 or 8 times where people say "اے آئی"; the planner chose the long name and my rule makes it come back; (2) no real ending, because no instruction asks for one; (3) each text still has 1 to 4 marked sentences, so each would wait at approval 1. Words per sentence: friend 11.4 and 10.2, teacher 16.8 (video 2: 24.1). Repair these after the owner's answers, together with their words.
- **Topic of test video 3 (owner, 31 December): آنلائن پیسے کمانے کے پانچ طریقے.** The first request that promises a number of things. Branch `feat/a-promised-number` (`dd4883f`, from main `c19bd10`): the number is read from the request (`src/vp/scripting/promise.py`), each sentence has a `point`, a missing thing is asked for once, shortening takes other sentences first, the title says the number as a word. Fewer in the sources: title and opening say the true number and the job waits at approval 1. In the same branch, for every script: an ending to the viewer, the short name of the subject (اے آئی), earnings are never a promise to the viewer. **MERGED on 31 December (pull request 160), 590 tests in two groups passed, full suite not run.** Video 3 may start from this side; expect a stop at approval 1, where a person reads: really five different ways, nothing that sounds like a promise of income? Not proven: how the real models handle it.
- **Asked from the owner, nothing waits for it:** two Urdu recordings, 1 to 2 minutes, somebody freely explains an everyday thing to a friend (`..\..\ROUND.md`).
- Everything of Script is merged, PR 165 too (1 January). Start new work from the newest `origin/main`.
- **With #106 the script of test video 1 passed** (`job_bb62dca1bbe0`, `E:\content-engine\runs\test-video-1\20261229-012433`). The video itself was finished on 30 December, 03:06, after the repairs of the clip search (PR 109 and 110).
- **My judgment of that script: enough to test the system, not enough for a client, about 5 to 6 out of 10.** Full reasons: `reports\2026-12-30_script-of-test-video-1.md`. In short: only 1 of its 4 "sources" has real text (one is a page that says "Making sure you're not a bot!"), it leaves out that the findings are about Pakistan, it has no example, and the Urdu sounds translated.
- **Proven with the real writer:** one refused sentence is replaced and the rest stays. **Not proven in a real run:** improving after the editor's no; it was not needed.
- Script's own paid tests have spent nothing. The script part of that video booked 17 cents.
- **Merged on 31 December (PR 134 and 135), everything only in the new way of writing, switched off:**
  1. **Model text for the Urdu:** branch `feat/urdu-model-text`, folder `work\script`, commit `bf5ce7f`. `src/vp/scripting/examples.py` holds the ten pairs the owner approved (the tenth in the owner's own words) and the text the owner preferred with its notes, a second text for topics too close to it (no Urdu speaker has judged that one), and the guard: five words in a row from the model text are a copy (0 false alarms in 670 saved Urdu sentences; with four words 5). Two rules from the owner's remarks and the voice of a good teacher in `prompts.py`.
  2. **The note who is meant:** branch `feat/who-the-sentence-means`, commit `53984eb`, folder `work\script-note` (built on 1, uses the `.venv` of `work\script` with `PYTHONPATH=src;.`). `src/vp/scripting/pictures.py` makes it after the finished script; `picture_notes` in `visual_story.py` finds the notes of a shot; the shot planner in `ollama.py` puts them into every scene. **One place for both ways:** `complete_visual_beats` runs only when the model's own shot plan cannot be used, so the notes are added at the end of the planner. Visuals reads it first, then the coordinator. I have the turn on `visual_story.py` and `contracts/capabilities.py`.
- **The owner answered the AI sheet on 30 December. What follows from it: `reports\2026-12-30_plan_after-the-ai-sheet.md`.** The coordinator said yes. Visuals agreed to the note per sentence (fields and way in part 2 of the plan). Before a larger number of free searches: a word to the coordinator.
- **Paid calls for one script:** the coordinator allowed one more, for the picture note. The test's limit is 13; it offers one opening only. With a choice between three openings the real worst case is 14, as `docs/M1_BRIEF_RESEARCH_SCRIPT.md` says.
- **The owner answered the pairs sheet on 30 December** (`reports\sheet_urdu-pairs\answers.txt`, stays unchanged). I read it with the key: the spoken sentence 10 of 10, same meaning 10 of 10. The good teacher is the first of several styles (owner, 31 December, see above); English words whenever people really say them.
- **MERGED, 31 December (PR 149): too few readable sources for the AI topic.** Branch `fix/enough-readable-sources` in `work\script`, on main `b36d5bf`. Cause: the search named only 5 pages (it seems the model searched once instead of three times), and 2 of them were PDFs the program could not read. Repair: `src/vp/providers/pdf_text.py` (package `pypdf`), and `skipped_queries`: the left out questions are asked once more, only when the run would stop. Proof, free, with real pages (`tools\enough_sources\replay.py 0 22`, add `old` for the way before; in parts of 5): 22 single searches on this topic, before 12 went on, now 22; the five pages of today give 3 independent sources. Tests: 13 new ones and all files that touch the page search passed, the three full-film tests too.  The second questions cost at most 3 cents in a 60 second video (4 if the model did not search at all), once. Not proven: the second question with the real provider, a script written from a PDF. After the merge every working copy needs `uv sync` once.
- **MISTAKE of Script, 31 December, 12:58 to 13:29: 79 invented calls (158 cents) stand in the real spend record** (`job_id` `replay_0` to `replay_21`, all of day 2026-12-31). My playback tool used stand-in replies, but not a spend record of its own. No request left the PC: OpenRouter charged 8 cents in all today, the comparison. The record shows $1.98 spent and $2.02 left; right is $0.40 and $3.60. It touches only the day limit, not the amount for test videos, and ends by itself on 1 January, 05:00 Pakistan time. The coordinator knows it (31 December): **do not delete or change the entries, only the owner's word allows that, the coordinator takes care of it.** It also stopped four parts of the coordinator's full test for 127 and 148. The tool now has its own record (checked: the real file stays untouched). Rule for me: every stand-in run gets its own spend record first.
- **OWNER'S DECISION, 31 December (typed in this chat): the teacher is one style of several, not the final one.** In the owner's words: "there would be multiple styles. If you have made the other styles as well, don't switch them off. We have to like friendly conversation as well ... at the end we will provide the user with multiple options to customize the tone. ... don't just focus on the teacher, and this is not my final decision." State now: the kinds explainer, news and marketing exist in both ways of writing. In the new way the voice of a good teacher is the only one for Urdu, for all three kinds (`LANGUAGE["ur"]` in `prompts.py`); on 30 December it replaced the sentence "the way an educated person talks to a friend" (before commit `bf5ce7f`). The client cannot choose a tone yet. To build (task S11, see the top): the tone as a choice of its own, beside the kind; first teacher and friendly conversation, the news reader next; the owner hears them side by side. With S7 (remove the old code) the guides in `config\style_guides` must not be lost.
- **State 31 December, 12:20: the paid Urdu comparison is DONE, 40 cents of 100.** Result (the answers are in, it may be shown): `reports\2026-12-31_urdu-comparison_result.md`. Run folder `E:\content-engine\runs\urdu-comparison-20261230`. Never start it again: the approval was for one run. AI topic: no new script (only one readable source). Solar: new text 48 of 60 seconds, so point 3 of the fixed rules is not met and the new way cannot pass this time. No refused sentence in the new scripts.
- **The sheet is built and tried: `reports\sheet_urdu-comparison\SHEET_urdu-comparison.html`.** The owner paused everything on 31 December and then typed in this chat: "Go on and build the sheet when the comparison ends". **Answered by the owner on 31 December (`answers.txt`, stays unchanged):** the new text in 2 of 2 topics, usable after small corrections; nobody says "barqi ro", "dhati rabtay" is not understandable. The length rule was missed (48 of 60 seconds); the coordinator decided that test video 2 uses the new way. Never run `sheet.py` again (it mixes anew).
- **How the paid comparison was prepared and started:** `reports\2026-12-30_paid-comparison_ready.md` and `tools\urdu_comparison\`. Visuals' ten pictures were planned after it.
- **After the run:** `tools\urdu_comparison\sheet.py RUN_FOLDER reports\sheet_urdu-comparison`, then `make_sheet.py`; key and `WHAT_THE_ANSWERS_MEAN.md` stay with us; to the coordinator for checking. Then read the picture notes in `scripts.json`, `people` and `life` first.

## Next steps, in order
Steps 1, 2 and 2b are merged. Start nothing new before the coordinator agrees.

1. **Merged ([PR 116](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/116)): only real pages count as sources.** The rule is `has_real_text` in `src/vp/source_gate.py`, the reading is `_research_with_selected_provider` in `src/vp/providers/ollama.py`, the tests are `tests/test_only_real_pages_count.py`.
   - **Cause found:** the paid search of video 1 returned 22 pages, the program tried only the first 8. Now it reads on, free, up to 20, until 4 pages have real text from two publishers. A page needs 400 characters of whole sentences.
   - The stop before the writing was already there (`sourced_material_failure`), it only counted the empty pages too.
   - The client now also reads why a run stops (`why_too_little` in `src/vp/source_gate.py`, shown by the stop in `src/vp/pipeline.py`). The coordinator allowed only that place in `pipeline.py`.
   - Measured on real pages, free: 3 saved searches of video 1 and 8 other topics (3 of them in Urdu, found with another search engine). None would stop. Inflation in Urdu was the closest, with exactly two usable sources. Too few topics to promise a rate.
   - Platform has been told on 30 December that its made-up pages need 400 characters of real sentences.

```powershell
.venv\Scripts\python.exe -m pytest -q tests/test_only_real_pages_count.py tests/test_m1_provider.py tests/test_openrouter_text.py tests/test_m1_fail_early.py tests/test_m1_research.py tests/test_fact_check_reads_sources.py tests/test_r13_a4_keep_unverified_sources.py tests/test_real_scripts_eval.py tests/test_script_part_with_the_real_steps.py tests/test_script_improves_itself.py tests/test_script_stage_connected.py
```

   - Not covered: the old way through ollama.com (not used by the main profile), and whether a real page also fits the topic.
2. **Merged: country, ending, example.** [PR 121](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/121), branch `feat/country-ending-example`, `c2708d9`, 331 of 331 related tests passed. Code: `src/vp/script_keep.py` and `OllamaCloudScript` in `src/vp/providers/ollama.py`; tests: `tests/test_country_ending_example.py`.
   - **Causes in video 1:** our own instruction told the writer not to name Pakistan (the plan had it three times), and the length cut took "what should be done" out of both drafts.
   - Now the plan has `place` and `example`. If the first draft lacks one, the writer gets one correction. The length cut takes repetition first and the ending last.
   - The fact check refuses the first finding that lacks its country, only in the rounds where the writer can still add it (`repair_attempt` 0). Later rounds would only cut sentences and could stop the run.
   - **Not proven: whether the real writer follows the new instructions.** That needs a paid run. It is not in the new stage (`src/vp/scripting/`).
2b. **Merged: the video carries its own subject.** [PR 123](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/123), branch `feat/words-and-plan-tell-the-subject`, `3a34a63`, related tests passed, built on Visuals' PR 118 (`d756c79`) and PR 121; tests: `tests/test_plan_carries_the_subject.py`. **Not proven: whether the real model follows the new rules.**
   - Cause: the writer's picture suggestions (`visuals`, 30 entries in video 1) held only people and places, and the shot planner preferred them and avoided "the idea itself".
   - Agreed with Visuals: they decide which shots show the subject and check the whole film; we do the words, the picture suggestions and the shot plan, which is their fallback. No list `subject_looks`: PR 118 has its own.
   - Before and now, free, with the model played by hand: `reports\2026-12-30_subject-in-the-shot-plan.md`.
3. **Paid script test: on hold.** It starts only when the owner writes "run the test" in the Script chat **and** the coordinator confirms that no other paid run is going. See the next part.
4. The planted false sentences (S5) and the larger comparison of writers and checkers, `tests/script_eval/real_scripts.py`.
5. Then S6 (switch the new script stage on, only if the written rules are met) and S7 (remove the old script code).

**Spoken Urdu (progress list S10, done): merged, [PR 126](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/126), 30 December.** Only in the new way of writing (`src/vp/scripting/`), so it is switched off. **Not proven: that the real writer sounds more spoken with it.**
   - The writer gets `show_points` (bare notes, at most 15 words); only the checker gets `show_cards` (with the quotes). Whether the reading model really writes bare notes and does not copy the page, only a paid run shows; the saved cards hold both, so it can be compared.
   - The count: `src/vp/scripting/spoken.py`, saved in every new script as `spoken_counts`. For any saved script, free: `python -m tests.script_eval.real_scripts --count <file>`. The script of video 1: 19 words per sentence, 21 without a pause, 1 of 8 sentences speaks to the viewer.
   - The count of rare words uses a short list by an AI model, not a collection of spoken Urdu: we have none that we may use.
   - **Ten pairs for the owner: the second test sheet, answered on 30 December (10 of 10 for the spoken sentence); four pairs (1, 6, 8, 9) were changed after the owner's remarks on the AI sheet.** `reports\sheet_urdu-pairs\SHEET_urdu-pairs.html`, 11 pages, 22 clicks. `key.json` and `WHAT_THE_ANSWERS_MEAN.md` lie beside it.
   - The approved pairs, the good teacher and the rule for English words are in `src/vp/scripting/examples.py` and `LANGUAGE["ur"]` in `prompts.py` (branch `feat/urdu-model-text`).
   - The older page `reports\2026-12-30_ten-urdu-pairs.html` shows which sentence is which: not for the owner. `tools\urdu_pairs\make.py` reads the sentences from it and mixes A and B anew each time, so never run it again after the sheet has gone out.
   - **Paid comparison, done on 31 December:** `real_scripts.py --spoken-urdu`, pass rules in `tests/script_eval/README.md`, result in `reports\2026-12-31_urdu-comparison_result.md`.
   - Judgment behind it: `reports\2026-12-30_spoken-urdu.md`.

**Too general search words: proposal and free side-by-side test (progress list S9).** Proposal: `reports\2026-12-30_pictures-start-in-the-script.html`. Nothing is built, nothing paid.
   - View: find out what can be shown before the script is written (cases from the sources, counted in the free library), write around them, hand each case on with its sentence. It belongs in the new way of writing.
   - Cause found: the script never says what AI does, because its one real page (`art_f79fe590b884.bin`) names no use of AI.
   - **Topic 1 (AI in Urdu), answered by the owner on 30 December:** `reports\sheet_ai-urdu\answers.txt` (do not change), `key.json`, `WHAT_THE_ANSWERS_MEAN.md`. New way against today's: Urdu 6 of 6; rather watched 3 to 0, three times "neither is good"; pictures fit ("Yes") 2 to 3; AI visible without sound "a little" against "clearly"; AI must be seen "in most shots".
   - **What follows by the rules written before:** my text (`tools\side_by_side\script.py`) becomes the model for the writer. "Cases first" is not built as it is. Topics 2 and 3 are not needed now.
   - The owner on words: "نابرابریوں" is hardly used; "عورتوں کو نیچے کرنے لگا" is not natural. On pictures: the people do not fit the people in the sentence; at the end "home is there, but not the AI".
   - **Search people by country and place, not by activity** (counted free, `tools\side_by_side\who_is_there.py`): "farmer phone", "poor family", "indian student" 0; "india village" 33, "pakistan village" 14 (mostly landscape), "nigeria" 28. Fitting clips that I had missed: 139178, 139232, 243239, 47023, 243610.
   - My own count: AI seen without sound in 4 of 18 shots in both ways (today three drawn and one artificial robot face; new way 3 filmed, 1 drawn). Without a readable "ChatGPT" only 2 in the new way. Longest stretch without AI: today 10, new 8. (First I counted 5; Visuals is right that clip 88223 looks like a factory.) So the new way brings no more visible AI; its gain is that most sentences name something to see.
   - The first version, `reports\2026-12-30_side-by-side_ai-urdu.html`, shows which side is which; the sheet has replaced it.
   - Facts from Visuals (searches, counts, clips that show AI): `roles\visuals\reports\2026-12-30_facts-for-script.md`. In 214 searches only 3 filmed clips of an AI chat and about 6 usable robots.
   - Limits of the test: my own script and my own choice of pictures, not the real models; no fact check yet.
   - Learned for the program: exact names work ("robot", "chatbot"), two-word wishes often find nothing; "exam" brings medical examinations; the page reader cannot open pages of pmc.ncbi.nlm.nih.gov, which hold the best case from Pakistan.
   - Real footage of AI is rare: "artificial intelligence" gives 62 films and 839 with animations. The program searches `video_type=film`; without that setting the numbers are wrong (I did that first).
   - Trap: `runs\*` also holds rehearsals with made-up library answers. Count only in `picture-trial-20261230` and `test-video-1\20261229-012433`.
   - Scripts and saved searches: `tools\side_by_side\` (`script.py` text, `shots.py` search words, `search_film.py`, `extra.py`, `page.py`, `sheet.py` for the test sheet; it mixes A and B anew each time; run them in that order in a folder of their own, they load the preview pictures again).
   - **Next:** the plan named at the top. Paid proof at most $1.00, only after "run the test". Visuals holds its branch `feat/subject-a-camera-can-see`.

Waits for others: see the top.

## The paid script test
**Limits:** scripts only, no voice, no pictures, at most $1.00 in all, about 15 to 35 cents a run (estimate). Not while a full test or another paid run is going (`reviews\LOG.md`).

**The yes:** the owner writes "run the test" in the Script chat. A yes from another chat is not enough; the app blocked that on 28 December. If the app blocks again, tell the owner; do not go another way.

**Runs, one after the other. Stop when the answer is clear:** (1) and (2) `the impact of AI on society` in Urdu, a third time only if unclear; then at most two others in Urdu: `how solar panels make electricity`, `why cities flood in heavy rain`.

**Pass rules**, written before the first run and not to be changed: `tests/script_eval/README.md`, part "The script part of a real video".

**Start of one run:**
1. In `E:\content-engine\work\script`, on the newest `origin/main`: `uv sync --frozen --inexact`.
2. Write `coordination\approvals\<run id>.json`. `max_budget_minor` is what is left of the 100 cents:

```json
{
  "provider": "openai_elevenlabs_pixabay",
  "max_budget_minor": 100,
  "currency": "USD",
  "purpose": "Script test, scripts only: the impact of AI on society, ur",
  "approved_by": "Raza",
  "approved_how": "The owner's exact words, the date, and in which chat",
  "text_provider": "openrouter",
  "text_model": "openai/gpt-6-luna",
  "expires_at": "<a few hours ahead, UTC, like 2026-12-31T06:00:00+00:00>"
}
```

3. In Git Bash (never used yet; it does what the free rehearsal does, with the real key):

```bash
bash /e/content-engine/coordination/roles/script/tools/start_script_run.sh script-part-1 ur "the impact of AI on society"
```

4. Results in `E:\content-engine\runs\script-test\<run id>`: `script.md` (for a reader), `story.md` (every version, what was refused, what the editor said), `log.json` (result, booked cents). `waiting_approval` means that it passed.

## What stopped the first two starts of video 1 (repaired by #106)
Runs `E:\content-engine\runs\test-video-1\20261228-230143` and `20261228-231228`.
- Run 1: one sentence was still refused ("the first step is training"). The writer rewrote the whole script, and our length cut removed good parts.
- Run 2: the writer did write a closing sentence (its raw reply in `art_2aacf17088b8.bin`, 1,061 characters). Our length cut to 818 removed it. Older notes that say the writer left it out are wrong.
- Both times the run ended at the editor's no, and nobody used the reasons.

What #106 changed is in its description on GitHub. The code: `src/vp/script_repair.py`; `_checked`, `_lengthen_after_cutting` and `_improve_after_no` in `src/vp/pipeline.py`; the length cut in `src/vp/providers/ollama.py`.

## Folders and tools
| What | Where |
|---|---|
| Working copy of Script, only for Script | `E:\content-engine\work\script` |
| Plan | `coordination\plans\PLAN_script.md` |
| Show all versions of a saved run | `roles\script\tools\show_run.py <run folder>\objects\tenant_default` |
| Show the shot plan with and without the subject, free | `roles\script\tools\show_subject_in_plan.py <folder of the code>` |
| Put both stopped runs through the new code, free | `roles\script\tools\replay_stopped_runs.py` |
| My other temporary scripts, not needed | `coordination\saved_scripts\543436173227` |
| Progress list, my tasks from S1 on | `uv run --no-project python E:/content-engine/coordination/progress/progress.py show script` |

Run both Python tools with `E:\content-engine\work\script\.venv\Scripts\python.exe` and `PYTHONUTF8=1`.

Free tests for #106, about 20 seconds, in the working copy:

```powershell
.venv\Scripts\python.exe -m pytest -q tests/test_script_improves_itself.py tests/test_script_part_with_the_real_steps.py
```

## Where things are in the code
| What | Where |
|---|---|
| Free checks, quote check, number check | `src/vp/source_gate.py` |
| Writer, fact check, editor in use today (also through OpenRouter, despite the names) | `src/vp/providers/ollama.py`: `OllamaCloudScript`, `OllamaCloudEvidenceReview`, `OllamaCloudScriptReview` |
| OpenRouter route and prices | `src/vp/providers/openrouter.py`, `src/vp/ledger/estimate.py` |
| Model for all text steps, one line | `text_model` in `config/profiles/openai_elevenlabs_pixabay.yaml` (now `openai/gpt-6-luna`, not compared with others) |
| New script stage, connected but off (`VP_SCRIPT_STAGE=new` turns it on) | `src/vp/scripting/` |
| Style guides | `config/style_guides/script_*.md` |
| Paid tests and their rules | `tests/script_eval/` |

## Traps
- **The new script stage stays off** until the written rules are met and the coordinator and owner agree. After an editor's no it still stops; the improving is only in today's way of writing.
- "4 sources verified" in a run only means that something was downloaded. Open the saved pages before you trust it.
- `openai/gpt-6-luna` writes, checks and edits today, so it judges its own work. Its editor's 7 to 9 points are not proof of quality.
- Never weaken a check or change a pass rule after a run. Never loosen or delete an old test to get a pass; about 130 describe the old script stage.
- The fact check must see every page, also useless ones: a page that speaks against a sentence must not be hidden. Only the writer gets fewer.
- After a merge from main run `uv sync --frozen --inexact`. Without it a new step is missing (`unknown adapter id: presenter_person`).
- `docs/PROGRESS.md` conflicts at almost every merge; keep both sides.
- Never run `vp spend init`; only the owner does. Never run a full suite; the coordinator does.
- Never use `git stash` (I did once, by mistake, without loss).
- The model decides on names, promises in unusual words and numbers written as words. Nobody has measured how well it does that.
- `gpt-4o` and `gpt-4o-mini` stop on 14 January 2027.
- A Claude model does not choose the writer or the checker; the test and the owner decide.
- No Google Search tool of Gemini for research (its terms forbid storing results). UrduFactCheck is GPL-3.0: learn from it, copy nothing.
- `test_f27_build_brief_is_verbatim` fails on this PC for a reason that has nothing to do with scripts.

## Tried and failed, or rejected
- **Giving the draft back when a repair is too long, worse or unusable, and trusting the next fact check to cut the refused sentence:** a second check can answer differently. Refused sentences are now remembered for the whole run (`never` in `pipeline.py`, `without_refused` in `script_repair.py`).
- **Paid start of `real_scripts.py` (28 December):** blocked by the app's auto mode; nothing was sent. Its approval `script-test-20261228.json` has expired.
- **Letting the writer repair the whole script for one sentence:** it loses good parts. Now only the refused part changes.
- **Cutting a too long script from the end:** it takes the last steps and the closing sentence.
- **Searching for a refused sentence without the topic:** the Urdu word for training brought pages about raising children.
- **A check without a model that a closing sentence is there:** not built; code cannot tell whether a sentence closes a script. The cut keeps the last sentence, and the editor is told to reject a script without an answer.
