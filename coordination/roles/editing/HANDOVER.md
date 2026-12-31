# Handover: Editing lead

State: 31 December 2026, after the merge of 127 and 148 (main `4e30464`). **Test video 2 was stopped at the draft film by a false alarm of my pace check; the repair is pull request 153 (below). It is merged, so the video can go on.** New way of working: one round for each video; read `E:\content-engine\coordination\ROUND.md` first. After the video only the owner's three biggest complaints are repaired; E19, E22, E23 and E24 wait for the coordinator. A new agent can go on from this file alone. **$0 spent so far.** Merged: up to 126, 128 to 138, 140, 143, 144 and 147 (130 and 137 timing repairs, 132 split screens, 138 no picture over a speaking face, 140 a badly timed film stops before the lips, 143 lips are paid once, 144 a list without an opening text, 147 the director reads whole thoughts). 127 and 148 are merged too; no pull request of mine is open. **Now resting (31 Dec).** What comes next, in this order:
- **Pull request 153 (E25), MERGED 31 December, `d9a411c`, main `82c5eac` joined in: a caption or text that comes or goes is not a new picture.** Test video 2 (`job_74ace8079920`) measured 1.72 (needs 1.75) because three captions over still photos were counted. Rule in `src/vp/media/rhythm.py` (`_only_text`): leave out the part of the picture that changes most, as large as a text; a real new picture keeps at least 0.55 of its change outside it, a text at most 0.29, the line is 0.4; a moment where the edit has a new picture always counts. Limits unchanged. Draft, wide and upright final film (made from a copy) each 1.87 with the 17 planned changes, 15 films measured. 301 related tests passed on `4e30464`, 60 again after joining `82c5eac`; full suite not run. Scripts: `scripts/final_check.py` (final films of a stopped job from its saved draft), `scripts/cuts_seen.py`, `scripts/cuts_check.sh`. Working copy `work\editing`, branch `fix/captions-are-not-cuts`.
- **Owner asked on 1 Jan 2027 directly:** which editing techniques were really researched, and is there a list of everything that makes a film attractive (transitions, what else)? Answer and list: `plans/LIST_what_makes_a_film_attractive.md`. The owner added colour grading, frames and filters such as vintage; tried on real pictures: `reports/2027-01-01_colour_looks`. Offered, not answered yet: a one-minute sample film with the best ideas. Nothing from the list is ordered yet.
- **AFTER video 3, on branch `fix/a-wished-split-screen-counts` in `work\editing` (from main `dd8bfc2`; last commit `3981c90` with main `2a0d29e` and the `keep` line in `pipeline.py`; not pushed yet). The PC line is open again (coordinator, 1 Jan): both test groups run on `3981c90`; they may go in before video 3 if Script is not ready earlier.** Then: run the planner group and the film group, then push and open the pull request. Planner: `test_soft_look_on_every_picture test_director test_recipes_and_rhythm test_every_style_passes_its_own_check test_opening_fits_its_sentence test_unused_ideas test_pipeline_uses_new_editing test_long_films_are_planned test_quick_opening test_client_clips test_no_picture_over_a_speaking_face test_presenter_in_a_video` (never finished yet). Film: every test file that uses `build_render_plan` or `render_timeline`; on `876e7a8` all but 3 of that group passed; the 3 pass on `757c983` (exact colour conversion, tests unchanged). two findings of Platform's rehearsal, neither spoils video 3.
  1. *Split screens "no room":* there was room. A plan without them won by less than 1 % of the film. Now a lost wish has a price (`recipes._LOST_WISH`), and where two are too much one is kept (`director.ONE_SPLIT`). The rehearsal replayed (`work/tmp-editing/replay3.py`): one of two comes, 94.6 % of the film with its own words. Phrase 4 alone still gives none: it would take too much of the film away from its words.
  2. *Colour label:* the colours of a film came from its first picture. In one piece only the label was wrong. A film of more than 20 clips (`MOST_CLIPS_AT_ONCE`) is made in parts, and there the same red changed from part to part (Edge: 185 to 223 of 255). Now always bt709 (`renderer.FILM_COLOURS`), test `tests/test_one_colour_in_the_whole_film.py`.
- **NOW: main is frozen until test video 3 is made; then look at the film together with Visuals. Pull request 162 is MERGED (main `dd8bfc2`): branch `feat/soft-look` in `work\editing`, last commit `7d3e4f5`, main `5c3b056` joined in.** Text: `pr_text_soft_look.md`. All related tests passed (last group 318, on main `a398593`); not repeated after 160 and 161. Pictures and two draft films: `reports/2026-12-31_soft_look_video3`. The owner's answers: `feedback/2026-12-31_soft-look.md`; the coordinator's list is information, the way is mine.
  1. Subtitles: look `air`, smaller (Urdu 62 wide / 76 upright, English 58 / 74), both news styles `pop_word` in both shapes. Readability: `scripts/subtitle_contrast.py <out>` compares with main.
  2. All drawn texts on a soft card, light or dark by the picture around it (`framing._tone`, `GraphicSpec.tone`). See it: `scripts/text_board.py`, `scripts/text_stills.sh <job> <out>`.
  3. Upright cut with `keep` (agreed with Visuals, go given 31 Dec; their branch `feat/made-pictures` fills it, without it nothing changes): `framing._kept`, `best_view`, `_band` (blurred ground). Page: `scripts/upright_page.py`.
  4. The opening text stays in the upright film: the picture makes room (`framing._makes_room`).
  5. Still pictures move 18 to 30 % (`edit_adapters._photo_movement`), turned to the person (`framing._follows`).
  6. The AI editor is told what can happen (`recipes.possible_treatments`); split screens may last 1.5 shots (`WINDOWS_LAST`), three windows become two when there is no room; the first window has its own part (`WindowSlot.rect`). Replayed with the real wishes of video 2: four of six phrases have room, the wish for windows in phrase 4 stays.
  7. Approved by the coordinator: the edit check `pacing_max_shot` counts a split screen as two parts, before and after the others join; its limit is unchanged.
  8. AFTER video 3 (the coordinator said so, 31 Dec): one line in `pipeline.py` (shared) in the parameters of `edit_planning`: `"keep": {c["scene_id"]: c["keep"] for c in stock_clip_dicts if c.get("keep")}`. The planner then offers windows only where the main things fit (`recipes._may_stand_beside`); without it such a split screen is dropped afterwards by `framing._without_bad_splits`.
  9. Known: in the upright draft no split screen was left, because its first picture stands alone on the narrow screen first.
  Draft of a finished film with new wishes, free: `reports/sheet_style/restyle.py <job> <out> task15_news proxy 2=windows_2 keep.json`.
  Tests: `tests/test_soft_look_on_every_picture.py` and changed expectations in `test_split_screens_keep_people`, `test_news_caption_looks`.
- After video 3: the line of point 8, split screens in the upright film (point 9), the planned visual hook, different editing styles, E22, E23, E19.
- **127 (dark line around the letters) and 148 (short opening, E21, `942cba5`) are in main (`4e30464`) and in test video 2.** The owner answered the caption sheet on 31 Dec: the new text wanted in the film, 8 against 6, too heavy: neither; easier to read on 2 of 4 pictures and the same on 2; looks better on 3 of 4 (`test_material/caption_sheet/answers.txt`, checked against `key.txt`).
- **When test video 2 is made (E23): the style sheet for the owner.** Folder `reports/sheet_style`. One command, free, about 10 minutes: `uv run --no-project python E:/content-engine/coordination/tools/pc_turn.py editing -- bash E:/content-engine/coordination/roles/editing/reports/sheet_style/run.sh <job folder of test video 2>`. **First bring `work\editing` to the main that test video 2 was made with** (the command stops if 127 or 148 is missing). It makes the second film (`task16_news`), then `films/SHEET_style.html`, `films/key.json` (never to the owner before the answers) and `films/stills.jpg` (look at it first). Tried on test video 1: `test_material/style_trial`. The coordinator checks the sheet, then it goes to the owner before or together with the sheet about the film itself. What each answer leads to: `WHAT_THE_ANSWERS_MEAN.md`; do not change it after sending. Test video 2 itself stays in `task15_news`.
- E24 began as a lighter line around the letters. The owner's words: "white text on white background can only be read with strong and dark text boundary. although the size/weight of boundary can be reduced, because it does not look aesthetically. Or may be the dark black colour of text boundary can be converted to more greyish." It is look `air` on the sheet above. Today: 0.075 of the letter size, pure black (`_OUTLINE` in `src/vp/media/graphics.py`).
- **Then E22, the quick setting** (yes from the coordinator), as its own small pull request.
More about 148: branch `fix/opening-fits-its-sentence` in `work\editing-words` (committed). Rule: fewer pictures only when the plan is in nothing worse than today (own words, stillness at the start, seconds with the person). Works in styles with jump closers (`task16_news`); in `task15_news` (no jump closers, the default for news) the start stays as it is, because one picture would stand 5.7 s; only the end improves there. Compare films: `test_material/ends`, `scripts/ends_look.sh`, checks `scripts/ends_check.sh` (`work\editing` is used by the measurement and the long film: do not switch it). the opening gets three pictures even when its sentence is short, so sentence 2 waits up to 3 s for its picture: `reports/2026-12-31_opening-picture-late.md`. **20-minute film: DONE 31 Dec** (`test_material/long/1200/timeline_master.mp4`, 1,032 MB, main `b36d5bf`): rendered in 44 minutes with tests running beside it, checked in 10; all 16 checks passed (first change 3.3 s, voice to the end, longest picture 7.2 s); at most 1.9 GB for one program. Log `long/master.log`, stills `long/1200/look.jpg`. Not made again: the preview and the tall version at this length (an upright film may last 180 s at most, `brief.py`). the caption answers come word for word.

## Where we stand
All editing work is in main (now `4e30464`, with 127 and 148; the whole free rehearsal on it passed on 31 Dec 14:23, 96 % timing in both films): repairs, free pace and recipes, text on screen, drawn captions, client clips of any length, AI director, music library, captions off the mouth, long films in parts. My pull requests are 52, 54, 60, 62, 63, 70, 72, 75, 76, 79, 83, 85, 88, 93, 99, 111, 117, 120, 124, 130 and 132; all are merged. 127 and 148 are merged too.
- **AI director: on** in `config/profiles/openai_elevenlabs_pixabay.yaml` (`model: script` at `edit_planning`). It has never had a real AI answer. If its plan fails, the automatic edit is used and the check says so.
- **Music: off.** The code is ready, the tracks are missing.
- **Long films: 20 minutes in full size are made and pass every check (31 Dec, 44 minutes of rendering).**
- **Test video 1 is finished** (`E:\content-engine\runs\test-video-1\20261229-012433\outputs`, read only). Its editing faults are the work now.

### The order I proposed, only after the coordinator's word: test video 2, the owner's three complaints, then E23 (style sheet), E24 (lighter line around the letters), E22 (quick setting), E19 later
1. **Timing repair: pictures stay with their own words. DONE: pull request 130 is merged.** Working copy `work\editing-words`, branch `fix/pictures-stay-with-their-words` from main `e98c441`, commits `ff40423` and `f34b812`, pushed.
   - **Fault:** the owner found the remade video 1 (`video1_again/out`) worse than the old one, and was right. Its pictures stood with their own sentence 33 % of the time (old film 89 %); a new film on main 44 %. Causes: the search for change of pace, the sentences per picture (123), my quick opening (124). Full list: `reports/2026-12-30_video1_old_and_new.md`.
   - **Repair:** `recipes.py`: every second away from its sentence costs (`_AWAY_PRICE`, 9 rounds); plans are ranked fails > away > pace > quick opening; up to two more rounds while over about 12 % of the film is away (`_FEW_STRAYS`). `with_own_words` measures a finished timeline; the edit check `pictures_with_their_words` warns below 75 % and fails below 50 %.
   - **Results:** video 1 98 % (18 of 18). Platform's kept new film 89 % (17 of 18; `first_video/replan.py`). 115 made-up films in five styles: worst 91 % (main: 54 %). 96 harder ones: worst 86 % (three were below 75 % before the longer search). Logs: `reports/2026-12-30_own_words`, tools: `test_material/own_words`.
   - **Tests:** all files that touch the planner or the edit check: 504 passed, none failed (`f34b812`, 44 minutes). Not run: the full suite, a whole free rehearsal.
   - **Platform's whole rehearsal: 78 % (14 of 18) in both films,** not the 89 % reported before (that was planned without the director's wishes). `PC_TURN_FIRST=1` is no longer allowed.
   - **Film for the owner, seen on 30 Dec (told by the coordinator): the text beside the face instead of on it is the improvement; otherwise "almost the same", not worse; the choice of pictures is the weak point (Visuals).** The film: `test_material/video1_again/out_owner2/`, old beside repaired, no split screens, captions of the old film (`no_split.py`, `old_captions.py`, `for_owner.sh`). Weak spots told to the coordinator: at 0:14 to 0:17 the picture no longer changes with the list; the nurse stays 6 s and is badly cut in the upright film. `out_owner/` is NOT for the owner.
   **1b. Second timing repair. DONE: pull request 137 is merged (31 Dec, main `9be35b2`).** `work\editing-words`, branch `fix/change-of-pace-inside-sentences` from main `cc6e9bf`, six commits, last `0f37627`, pushed. 589 tests passed, none failed (every file that touches the planner, the edit check or a whole offline film); not run: the full suite, a whole free rehearsal (Platform has the commit). `PC_TURN_FIRST=1` is no longer allowed. **Next:** the merge, then item 5.
   - **Why 78 %:** a real film has a soft fade after every three pictures (each beat is a section), and two pictures beside a fade may last 7.5 s together. The lengths become even; good plans (97 %) miss the rule for change of pace (1.63, needed 1.75), and a passing one was only found late and by chance. My made-up films had only two sections.
   - **Repair:** `_leans` in `recipes.py`: make the slowest stretch slower and the fastest faster, at the lowest price that passes. No check changed. The real film with six kinds of wishes: 87 to 92 % by Platform's measure (before 49 to 78 %; about 93 % is the most, because its first sentence lasts 7 s with one picture).
   - **An old hidden fault, found by a test and repaired:** the last three tries of each round (`_NO_LIMITS_FROM`) drop the limit of 7.5 s for two pictures beside a soft fade. Their plans could win; in main 54 of 168 made-up plans broke the limit (such a fade is easily missed, and the finished-film check could then stop a paid film). Now such a plan counts only when no other passes (`LAST_RESORT`).
   - **A cut instead of a soft fade** where the words of its two pictures alone last longer than the limit (`_too_long_beside_a_fade`), only in the rounds after the first, when many pictures are still away. That settled the last conflict between the two rules. The rehearsal film as asked keeps all 5 fades, with two of six kinds of wishes 2 of 5.
   - **Learned:** a split screen binds pictures of different sentences together, so the second and third round go without. Split screens stay as frequent as in main (15 in 84 plans).
   - **Made-up films, 84 plans per style (no wish, normal, calm):** both news styles worst 91 % (main 76 %), none fails (main 3 each). Documentary: the seven films that can occur 91 % or more; the others have more pictures than the program orders for that length.
   - **Planning a 20-minute film: about 5 s of processor time** (main 11 s).
   - **A wish gives way:** `director.py` leaves the wished pace, then the wished treatments out when the share is below 90 % and rises by more than 3 points without them; a note says so.
   - **A film below 50 % is stopped but not lost:** its state is `qc_rejected`, `vp resume` runs from the pictures on, and finished paid steps come from the store. Shown with a whole offline film: stopped at 34 %, resumed, 100 %, finished; voice and pictures not bought again (`tests/test_a_stopped_film_goes_on.py`). Made again: the short model calls of the edit (director, last look). Exception, read in the code: a presenter in a wide film; the new edit moves the person's seconds, so the lips are made and paid again (`appearances_in`). **My task after 127, before the first video with a speaking person** (progress list: "Bad picture timing is noticed before the lips are paid"). Idea: the planner stops below `OWN_WORDS_LEAST` by `planned_share`, before the lips. The planner's version was raised to 1.5.0, so the old plan is not taken from the store.
   - **Tools:** `first_video/plan_paces.py`, `first_video/replan.py`, `test_material/own_words/wishes.py [part] [parts] [style]`. New test: `test_a_soft_fade_after_every_three_pictures...`. Text: `pr_text_pace.md`.
2. **Split screens never cut the person away. DONE: pull request 132 is merged.** Working copy `work\editing-split`, branch `fix/split-screens-keep-people` from `94527fb`. `framing.py`: a split screen stays only when the main face is surely whole in every window, or the windows show nearly the whole clips; else the clips follow each other full screen at the same moments. On video 1 both splits go, wide and upright (`split1.py`). Also repaired there: a person at the very edge of a clip was lost (`best_view`), and the face finder could fail when several threads loaded it at once (`people.py`). 140 tests passed on the new main, 98 more before the move to it; not run: the full suite. `test_recipes_reach_the_timeline...` got a person in its clips, which have no picture; its demand is unchanged.
3. **Pull request 127, MERGED, approved by the owner's test sheet on 31 Dec: captions readable on white.** Branch `fix/captions-readable-on-white`, working copy `work\editing-captions`, commit `fee250f`. A firm dark line around the letters of `pop_word` and `box_word`; `calm_plate` unchanged. 42 tests passed; three neighbouring files passed at 21:50 (`test_news_caption_looks`, `test_people_stay_in_view`, `test_a_failed_render_cleans_up`). The upright video 1 with these captions: `video1_again/out_captions`. **The test sheet is with the owner; the meaning of the answers was written into its folder before sending:** `test_material/caption_sheet/captions_sheet.html` (4 pairs of pictures, one pair of 10-second films, blind; the key is in `key.txt`, never show it before the answers).
4. **Time measurement: DONE 31 Dec** (`video1_again/pack_result_2026-12-31.txt`). Seconds of work for each second of film, wide / tall: not packed 0.88 / 0.84; today (`medium`, 20) 1.92 / 1.78; `veryfast`, 19: 1.22 / 1.17 at the same file size and nearly the same likeness (0.991 against 0.992); graphics chip 0.99 / 0.96 but files twice as big. **Next, after test video 2, as its own small pull request (yes from the coordinator):** the quick setting, with one pair of films looked at closely (faces, captions, fast movement).

5. **Before the first paid video with a speaking person (coordinator, 30 Dec), after the timing repair:**
   - **No other picture ever lies over a speaking face: DONE, pull request 138 is merged.** Working copy `work\editing-split`, branch `fix/no-fade-over-a-speaking-face` on top of 137, one commit `310d76b`, pushed. Beside the person there is always a cut (`beside_a_face` in `recipes.py`, used in all three ways a plan is made). On the plan of `runs\rehearsal-person-cc6e9bf-zeeshan` only the harmless fade at 51 s is left (`$SP/person.py`). New test: `test_no_picture_over_a_speaking_face.py`. 604 tests passed, none failed; not run: the full suite, a new rehearsal with a person. Text: `pr_text_face.md`.
   - **Bad picture timing is noticed before the lips are paid: DONE, pull request 140 is merged.** `work\editing-split`, branch `fix/bad-timing-stops-before-the-lips`, commit `ce1daee`, pushed. The planner stops below 50 % by `planned_share`, before the lips; the edit check stays as the last line. Neighbouring tests: 605 passed, 0 failed (31 Dec, 03:41); full suite not run.
   - **A film pays for its lips once: DONE, pull request 143 is merged.** `work\editing-words`, branch `fix/lips-never-paid-twice`, main `9be35b2` merged in, last commit `9561c40`, pushed. Before the lips are paid the pipeline notes their edit plan (`checkpoints/JOB.lips.json`); once they are sent the film keeps this plan (`_plan_of_the_paid_lips`, `_fault_in_paid_plan` in `pipeline.py`), and `refuse_other_lips` in the Presenter's `lipsync_person.py` (the Presenter allowed it) refuses any other lips for the same film. Shown 31 Dec, 04:17 with whole offline films with a person (`tests/test_lips_are_paid_once.py`): stop after the payment, another approved film, new planner, other pictures, finished: lips bought once; with the old behaviour (`scripts/once.sh`, `oldlips.py`) twice. Neighbouring tests 924 passed, 12 skipped, 2 failed and corrected; full suite not run. **Later, decided by the coordinator on 31 Dec:** a way for the owner's yes to new lips, not before the first speaking-person video (in the progress list); until then such a film stays stopped. The turn on `pipeline.py` is over: ask again before touching it.
   - **E17, a list left out because of an opening text that is not there: DONE, pull request 144 is merged.** `work\editing`, branch `fix/list-without-an-opening-text`, commit `11501e9`, pushed. The planner reads from the script whether there is an opening text (planner 1.8.0). 230 neighbouring tests passed, 0 failed (31 Dec, 04:31); full suite not run. A text that is dropped later, in the edit, still keeps the list away.
   - **E20, the AI director read only the first sentence of each thought (found by Platform): DONE, pull request 147 is merged.** `work\editing`, branch `fix/director-reads-whole-thoughts` from main `5c3a8ce`, commit `db59bfd`, pushed. `_phrases`, `_read` and `_add_lists` in `director.py`, planner 1.9.0. 243 neighbouring tests passed, 0 failed (31 Dec); full suite not run, no real model asked.

**No other change in the look without the owner's opinion.** Ask for it with a test sheet where every point can be answered (owner's rule, `coordination\tools\test_sheet\`).

### Known weak points and ideas
- On upright close-ups there is often no free place, and the text is left out. The note stands only in the timeline of the upright film and in the log, because the edit check reads only the wide film.
- Shots without a face still show the middle in the upright film. Idea of Visuals: `visual_intent["look_at_x"]`; the coordinator says wait (small paid test first).
- Since 123 each picture has its own sentence, shared out without its length (7 s with one picture). Idea: share by length (`complete_visual_beats`, Script's file).
- A plan at exactly 1.75 (lowest pace) was measured as 1.74 in a presenter film; the planner keeps 2 % distance (`SAFE_PACE_RANGE`).
- Films with more than 20 clips are made in parts; test video 1 has 18.
- **Waiting line for heavy programs (since 30 Dec):** every test, render and measurement starts with `uv run --no-project python E:/content-engine/coordination/tools/pc_turn.py editing -- <program>`; `--alone` for the 20-minute film.

## Next steps, in this order
1. **Faults in the owner's test videos** (cut, captions, sound) come before everything else. Look at the film itself, not only at the checks.
2. The 20-minute film in full size (E13): DONE, see the top.
3. **Music (E11).** Waits for the owner's yes to a download, see below.
4. **Paid test of the director (E10), up to $1.00.** Not started. Read decision 19 in `roles/TURNS_AND_BUDGET.md` first: the owner's "run the test" in the lead's chat is the yes. One brief, with and without the director, the owner compares blind.
5. Later: names, key words and numbers on screen chosen by the director (E7; needs marks from Script and Visuals); captions off the chart numbers in a split picture.

## What waits for whom
| What | Waits for |
|---|---|
| Download of 10 music tracks | the owner: a clear yes in the lead's chat (asked several times, no answer yet) |
| Which tracks are good | the owner's ear |

## Folders
| Where | What |
|---|---|
| `work\editing-words`, `work\editing-split`, `work\editing-captions` | working copies of the three open pieces, see above |
| `work\editing-faces` | stands on the older main `e98c441`; used for measuring main before 130 |
| `E:\content-engine\work\editing` | working copy; on the merged branch of pull request 124, clean. Start new work with `git fetch`, then `git switch -c <name> origin/main`, then `uv sync` |
| `coordination\roles\editing\test_material` | test scripts (`long`), 49 stock clips (`clips`, 783 MB), two real Urdu voices (`clips\art_*.wav`) with their word times (`arch\cp`). Never commit the media |
| `coordination\roles\editing\blind_test`, `proof`, `reports` | blind test, pictures, reports |
| `coordination\saved_scripts\917834797440` | my other old test scripts; not needed for the next steps |
| `docs\EDITING.md` in the working copy | how recipes, measurements, text and films in parts work. Read it first |
| `coordination\plans\PLAN_editing.md`, `PLAN_ai-director.md` | the plans |

## Commands
Run from `E:\content-engine\work\editing` in Git Bash.
```
T=E:/content-engine/coordination/roles/editing/test_material
# 20 minutes, full size; results land in $T/long/1200. Run it in the background and write to a log.
# voice.wav and timeline.json are already there (30 Dec). Keep "plan" anyway if main has changed since: it takes 1 minute.
PYTHONIOENCODING=utf-8 uv run python -u $T/long/film.py $T 1200 plan timeline_master > $T/long/master.log 2>&1
# the preview, then the tall version
... film.py $T 1200 timeline_proxy        ... film.py $T 1200 portrait portrait_master
# why a check on pace or still moments failed
uv run python $T/long/why.py $T/long/1200 timeline_master.mp4
# one go against parts, every picture compared (100 s of film)
uv run python -u $T/long/twice.py $T 100
# tests of a change, without the PC falling asleep
uv run python $T/long/run_awake.py tests/test_golden_edit.py ...
# progress list
uv run --no-project python E:/content-engine/coordination/progress/progress.py show editing
```
`film.py` stops its own programs when less than 1.2 GB of memory is free. For another length change 1200; 100 is good for a quick look.

## Music: what to do after the owner's yes
Source: `archive.org/details/freepd` (FreePD.com itself is closed). All CC0, about 52 MB, into `E:\content-engine\music`.
- serious: Driving Concern, Beginning of Conflict (folder scoring), Stereotype News (upbeat)
- calm and neutral: Meditating Beat (electronic), River Meditation, Infinite Wonder (misc)
- upbeat: Inspiration, City Sunshine, Advertime, Inventing Flight (upbeat)

Check the licence of each file again, write `tracks.json` (`file, title, author, licence, source, sha256, moods`; only `CC0-1.0` is accepted, see `src/vp/adapters/builtins/music_library.py`), set `VP_MUSIC_DIR`, and in the profile take `music` out of `not_used` and use the adapter `music_library` (the profile files are Visuals' turn). Make short samples with a real voice; the owner chooses by ear. Nobody has listened to any track yet.

## The code
| File | What to know |
|---|---|
| `src/vp/recipes.py` | length and treatment per shot. No chance: the same input gives the same edit. A cut is searched within 12 s of its sentence |
| `src/vp/director.py` | the AI director: one call, fixed menu, quotes are checked, the plan must pass the pace check |
| `src/vp/client_clips.py` | where a client's clip sits. Planner, compiler and check must all use it |
| `src/vp/media/rhythm.py` | measures the finished file. After a change measure the four December videos again; they must stay flagged |
| `src/vp/media/graphics.py`, `captions.py` | drawn text (Chrome or Edge) and plain captions |
| `src/vp/media/renderer.py` | the FFmpeg graph; more than 20 clips are made in parts of 6, two at a time |
| `src/vp/adapters/builtins/edit_adapters.py`, `render_adapters.py` | planner, compiler, render, checks. Shared files: look at the turns table first |

## Traps
- **Look at the rendered film and run the full technical check on it.** Twice every check passed and the film was wrong: 1 s of voice; our cut over a client's clip.
- After each change to the graph run `tests/test_long_films_are_made_in_parts.py`. It found clips one picture too early, which no other check sees.
- Planner and final check must see the same earlier videos (`_recent_changes`), or a paid video fails at the end.
- Test a change in pace over all styles (`tests/test_every_style_passes_its_own_check.py`).
- `no_close_reuse` and `unique_pixabay_ids` stay. A jump closer is one clip with a zoom, never the same clip twice. A 16:9 person is never cropped to vertical.
- **Mouth and captions belong together:** whoever makes `JUMP_SCALES` larger or lets captions start above 60% of the height must also change `CAPTIONS_FROM` in `lipsync_person.py` (Presenter).
- Presenter clips need the mark `narration_aligned`, or the film falls back from 25 to 30 pictures per second.
- The first 8 seconds stay free of lists: Script's opening text comes there.
- Never animate Urdu by letters. A new font file needs the owner's OK. Do not simplify `_run_browser`: the browser sometimes stays open, and Windows locks its files.
- Drawing text takes 4 to 5 GB for a moment, whatever the film's length. `SHEETS_AT_ONCE = 1` needs about 2 GB and takes half as long again.
- **Clean-up after a failed render** (in main since 111): `_render_folder` in `render_adapters.py` deletes everything it can and tries files that are still in use for 5 more seconds. **It cannot help when the whole program is killed**: then the folder `vp_render_*` stays in the Windows temp folder. Nine such old folders (1.6 GB, 26 to 28 Dec) lie there. Never delete a new one: it may be another lead's running render.
- A film in which every clip fades into the next cannot be made in parts.
- The final render may take 5400 s at most. By measurement 20 minutes of film need about 40 minutes, plus the text.
- `test_p2_remediation.py::test_f27_build_brief_is_verbatim` always fails on this account (a file of another user). GitHub checks do not start (billing); red says nothing.
- No GSAP, no ElevenLabs music library, nothing from Epidemic Sound's free plan in public.

## Tried and failed
- One FFmpeg for all clips: 41 clips over 5 GB, 286 clips over 6 GB and still rising.
- Parts of 12 clips: slower than 6 (14 against 16 pictures per second). Three parts at once: slower than two.
- Full-size 20-minute film, 28 December: stopped by my own memory guard several times while other tests used the PC, then by the 5400 s limit because the PC was in standby. The code now asks Windows to stay awake; on battery that holds only for minutes. **Times measured on 28 December between 16:05 and 19:00 are worthless.**
- Two stock clips, 166285 and 8449, stand still for a moment and fail the check. The real clip search refuses such clips; `film.py` leaves them out.

## Rules that count most
`roles/RULES_FOR_LEADS.md`, `roles/TURNS_AND_BUDGET.md`, `roles/advisor/DECISIONS_FROM_OWNER.md`. In short: leads do not merge; one writer per shared file; money, publishing, deleting and downloads only with the owner's own yes; run only the tests of your change; never touch `C:\ProgramData\content-engine\spend.db`; `archive` is read only. Talk to the owner in short, simple English. Bring this file up to date after every finished piece.
