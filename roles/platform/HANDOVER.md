# Platform lead: handover

Last updated 31 December 2026, about 14:49 Pakistan time (UTC+5; the PC's clock). You need no
chat to go on from here. The version before this rewrite, with the older history, is
`roles/platform/reports/2026-12-28_handover-before-rewrite.md`.

## NOW, in short

- **TEST VIDEO 2 STOPPED on 31 Dec 14:47 at the check of the preview. NEVER START IT AGAIN; the same job goes on after the repairs.** Booked 46 cents (OpenRouter really charged 18.2; voice 13 booked), 154 left of the $2.00.
  1. **Why it stopped: a false alarm of the pace check** (`src\vp\media\rhythm.py`, Editing). Planned 1.88; measured 1.72, needs 1.75. The check saw 20 changes, 17 are real. The three others (51.2, 63.9, 66.4 s) are captions appearing or leaving over still photos: jump sizes 3.05, 3.23, 3.48, the limit for a weak change is 3.0, and a photo has almost no movement around it. Do not lower 1.75. Measure again: `roles\platform\pace_of_a_film.py <job folder>` with the Python of `work\platform`.
  2. **Visible fault: the opening text shows stars**, `**...**` (the writing model marked it bold; nothing takes that away; Script, `opening_text`). The saved script of this job holds the stars, so the repair must also clean the text where it is put on the picture (`_with_opening_text` in `src\vp\pipeline.py`).
  The rehearsal could not see either: its made-up clips are no still photos, and its made-up text has no stars. Preview and stills: `runs\test-video-2\preview_small.mp4`, `stills`. The job state is `qc_rejected` without a saved timeline, so `resume` takes it.
  Decided by the coordinator 31 Dec: it is made with the NEW way of writing (`VP_SCRIPT_STAGE=new`) and with Visuals' check of the people.** Order:
  The owner typed in this chat (14:26): "Run the test: second test video, at most $2.00." Good until 1 Jan 14:26 Pakistan time. Job folder `runs\test-video-2\20261231-142758`, progress `runs\test-video-2\start_status.txt`, terminal tab "Test video 2".
  Next: the coordinator decides who repairs. After the merge: new main in `work\platform`, then `run_first_video.ps1 -Video test-video-2 -ContinueRun <job folder>`. The owner's yes ends 1 Jan 14:26. When finished: look at the film, test sheet, one message to the coordinator (place, length, real cost, what I saw).
  The start script refuses while `first_video\HOLD_test-video-2.txt` exists; delete it only after the "go".
  **The whole rehearsal PASSED on the frozen main `4e30464` (31 Dec 14:23, 665 s;** 133 to 149 merged; log `first_video\rehearsal_video2.log`, films and `stills` in `runs\rehearsal-video2`): 96 % and 15 of 16 pictures in both cuts, the list shown in both, captions readable on white, two stops and two resumes, nothing paid twice, 58 cents booked, all wrong answers caught, real spend record untouched.
  **My judgment: the paid video can start.** Free start checks 14:27: only the owner's amount is missing; 202 cents free today (198 booked, 158 of them pretend entries `replay_*`: leave them).
  Known, no reason to wait: the opening text is left out in both cuts when the first pictures have a face in the middle (existing rule, `place_for` in `src\vp\framing.py`). Not tried by the rehearsal: PDFs as sources and the second search (149). If main moves, or the old way of writing is chosen, rehearse again.
  (3) Script's paid Urdu comparison is separate, on the owner's word. The rehearsal before it, on `5c3a8ce` (06:13): log `rehearsal_video2_5c3a8ce.log`, films `runs\rehearsal-video2-5c3a8ce`.
  The rehearsal fails when the planned two-word list is not in the edit plan or in neither cut (`list_problems` in `first_video\keep_plan.py`; in a film with a person it is only said).
  **Every command from here to the finished film, with the amount I propose (at most $1.50): `roles\platform\START_TEST_VIDEO_2.md`.** Looked at free of charge 31 Dec 05:10: only the new main and the owner's yes are missing.
  **Ready for step 5 (31 Dec 00:30):** answers in `first_video\new_way_answers.py`, started with `run_rehearsal.ps1 -NewScript` (whole) or `-NewScript -OnlyScript` (script part only, 2 minutes, through
  `pc_turn.py platform --`). The quick one passed on 133+134+135+136 together (local trial commit `d1eb34d` in `platform-length`, never push it): 12 questions, nothing paid twice after a stop in the middle.
  They hold a poor man in a village, a woman, three numbers of 100, sentences without anybody, and wrong answers on purpose (made-up quote, false claim, unproven "man"). The first whole one (00:28, without 137) went through
  script, pictures, voice, plan and preview, then the check "picture stands too long" stopped it (9.77 s): the fault of my made-up library, which gave two neighbours the same film. Repaired (`own_film` in
  `rehearsal_video1.py`). **The second one PASSED (31 Dec 01:07, 616 s) with 133 to 137 together**
  (local trial `89dd75e` in `platform-length`, never push it): 93 % and 17 of 18 pictures in both cuts, nothing paid twice, 53 cents booked. Films looked at in stills: people in view, captions and numbers right,
  section changes calm. Log `first_video\rehearsal_new_way_trial2.log`, films `runs\rehearsal-new-way-trial2`. **This trial is the same code as main `9be35b2`, file by file** (compared 31 Dec 03:14; main has moved on since). The start still needs a new one, on the main that is used then.
  Seen: white captions on white coats in the upright film are hard to read (pull request 127 repairs that, open since 30 Dec). Afterwards I moved the sentence with the two-word list (it stood too near the opening
  text, so the list was left out); quick rehearsal of that change PASSED 03:23, log `rehearsal_new_script2.log`; whether the list now shows is seen only in the next whole one. The short rehearsals through the line now run with normal priority: with the low one they got no processor time beside another session (31 Dec 03:07 to 03:21).
- **The owner's yes** of 30 Dec 10:39 (at most $1.10) ends 31 Dec 10:39: do NOT start on it. The coordinator asks the owner for a new one, typed in this chat, when the rehearsal is good.
- **Pipeline main is `4e30464`, frozen** (133 to 149 merged, 2,989 passed, 0 failed). `work\platform` and `work\platform-length` are on it, clean, with `pypdf`.
- **133 is merged:** the speaking person's part can come from a chat yes (section 6).
- 134 (Urdu model text) and 135 (notes who is meant) work only in the new way of writing. Visuals' check of the people (pull request 139) reads the notes: one more answer per picture, "could these be the people meant?".
  **My made-up answers for it are ready** (`_fit` in `first_video\picture_answers.py`): nobody fits the poor man, the best clip of the woman doctor is refused, one refusal and one missing answer in the later check; the rehearsal fails when a case never happens.
  First try, free (31 Dec 04:29, main + 139 + 142, local trial `95bbe50` in `platform-length`, never push it; log `first_video\rehearsal_people.log`): all cases came up, 18 of 18 shots got a picture, nothing paid twice, 27 cents booked.
  Its red end was my own check; repaired and proven in the whole rehearsal of 06:13.
  Told Visuals two small points of 139: words with a hyphen or digit are dropped from a search ("chest X-ray" becomes "chest"), and the report can leave out a shot with refused clips. Visuals repairs both on a small branch after 139 (`fix/things-keep-their-names`, not pushed yet on 31 Dec); 139 itself is in the coordinator's full run. Best to have the small branch in main before the last rehearsal, or that one has to be repeated: a start needs a rehearsal on exactly the main it uses.
- **The new way in the start scripts (31 Dec):** `start_new_after_yes.ps1 -NewScript` and `run_first_video.ps1 -NewScript` set `VP_SCRIPT_STAGE`; without it they set `old`. The rehearsal log must say the same way
  (`WRITING new`). **Danger, tried free:** a stopped job that began in the new way and is continued without the switch writes and pays its whole script again in the old way. So a continue reads the way from
  the job (`first_video\way_of_writing.py`: its steps, and `way_of_writing.txt`) and stops when that is unclear. Still never continue by hand. **In the program since 142 (31 Dec):**
  `vp resume` itself refuses the other way (`refuse_another_way` in `src\vp\scripting\adapters.py`). My start scripts keep their own guard as well.
- **Money in the new way:** a start needs $1.20 free (old way $1.10); expected about 70 cents, with all usual repeats 146 (table in the start sheet). All three models cost a cent a question. A dearer writer (Script's comparison) makes the check stop:
  count again then (`gpt-6.1-terra` about 8 cents a question held back, `gpt-6.2-sol` 15). Visuals' check of the people is counted (5 cents more). For the owner's next yes: at most $1.50.
- **Editing's second timing repair measured by me (31 Dec 00:32): good.** Pull request 137, `0f37627`: 87 to 92 % with all six wishes on the film of 30 Dec, 93 to 94 % on the new-way film, 17 of 18 pictures each time.
- **Picture timing is repaired in main** since 137. In the finished trial film: 93 % in both cuts, the changes between sections look calm.

## 0. TEST VIDEO 1 IS FINISHED (30 Dec, 03:06). DO NOT START IT AGAIN

Job `job_bb62dca1bbe0`, main `7158c76` (with 109, 110, 111). Files in
`E:\content-engine\runs\test-video-1\20261229-012433\outputs`: `..._master.mp4` (1920x1080),
`..._vertical.mp4` (1080x1920), `..._proxy.mp4` (preview), 58 s each, and the captions. It is a test and can
never be published. **The owner has not scored it yet.** Report: `reports\2026-12-30_video-1-finished.md`.

- **Money:** 61 cents booked for this job, 19 of them in the last run (clip step 6, voice 10, edit plan,
  last look and texts 1 each). OpenRouter really charged 6.2 cents in that run. All test videos together: 91 cents.
- **The owner's yes:** "Run the test", 30 Dec 02:38, $1.00, good until 31 Dec 02:38; $0.81 of it is unused. A
  minute later the owner allowed up to $2 "for this test". That was not needed and does not cover a new video.
- **Time:** 25 minutes: clips 663 s, voice 24, last look 102, preview 81, full size 288, upright 290.
- **109 and 110 are proved for real:** 17 of 18 shots "good", 1 "weak" (before: 3 of 18). 35 picture
  questions booked 7 cents (exact 6.54); before 109 it would have been 35.
- **Faults I saw in single pictures** (I cannot hear the voice): at about 14 s the list on screen covers the
  speaker's face, in both formats; upright, people are cut at the edge (about 27 s and 51 s); the first pictures stay
  5 to 6 s; the people and places are from all over the world, none clearly from Pakistan.

**To continue another stopped test video:** `first_video\start_after_yes.ps1` writes the owner's yes down
and calls `continue_once.ps1`; run folder, commits, merge file and booked cents are at its top and
must be changed for another job. It worked for real on 30 Dec. Always `-LookOnly` first.

**The trial:** `first_video/run_rehearsal_continue.ps1 -Run <folder>`, free, with a separate spend
record. `-WorkCopy` chooses the code (never `work\platform`), `-DoubtEvery 4` makes clips doubtful,
`-FitsOneIn 4` refuses three of four candidates for their setting, `-LogName` names the log. It takes the
whole PC by itself. If you end one
early during a render, also end its helper browsers (`chrome.exe` with the trial's `vp_render_...` folder). Each made-up picture answer costs 0.25 cents, the real average of 29 Dec.
Made-up answers: `first_video/picture_answers.py`. The made-up web pages of both rehearsals hold about 750
characters each since 30 Dec, because the script step drops pages below 400 (merged, #116); the new rehearsal (section 4) has run with them. Trap: `tests/conftest.py` switches the newer clip
selection off; the trial switches it on again. Passes before 29 Dec 02:08 say nothing about the clip step.

**The start checks** read `picture_model` from the profile (or a `model` on `stock_broll`) and prove
with OpenRouter's `/models/user` that our key may use it. If Visuals chooses another place, change
`picture_model()` in `first_video/preflight.py`; tests in `test_preflight_pictures.py`.

**The waiting line in the start scripts (30 Dec, done).** `run_first_video.ps1`, `continue_once.ps1`, `start_after_yes.ps1` and
both rehearsals wait by themselves until no session tests or renders, and keep the whole PC until they end
(`first_video\own_the_pc.ps1` and `.py`, on top of `tools\pc_turn.py --alone`). **Never start them through `pc_turn.py`: they would
wait for themselves.** They call each other; an inner one sees that the PC is ours and goes on. The PC is free again
when the script ends, also after a crash. Always start them with `powershell ... -File`; else they refuse. `-CheckOnly` and
`-LookOnly` do not wait. `start_after_yes.ps1` writes the yes down only after the PC is ours. Tried with stand-ins and a
separate line (`PC_TURN_DIR`), not yet with a paid run. A real video (`-Real`) would keep the PC also while it waits for the
owner's two approvals.

**Open:** a rhythm check on the preview can stop a run after the voice is paid, and `vp resume
--retry-edit` does not help then (it needs a preview that reached approval 2). No sign that it will.

## 1. Where things stand

- **Role:** spending, approvals, job records, clean code, later the server; also the whole $1.00
  per finished minute and its division between the areas (owner's decision 15).
- **Pipeline main is `50f9d55`** (138 to 143; before it `9be35b2` with 133 to 137, and `cc6e9bf` with 128 TBDub as standard for lips, 131 the listener names places to check by ear, 132 split screens keep people; 2,740 passed; before it `94527fb` with 126, 129, 130). Merged of mine: #142, #133, #49, #50, #56, #64, #68,
  #78, #87, #90, #95, #102 (yes from the chat), #104 (a test video really starts), #105 (length
  after cutting), #109 (exact cost of picture questions), #114 (cost table, M16), #115 (daily limit for one day, M17).
- Others' open pull requests: 127 (readable captions, waits for the owner's answers on its test sheet), 144 (Editing).
- **Test video 1 is finished** (section 0).
- Since 30 Dec another Claude account does the work. The sessions of the earlier one are gone, so
  session ids in older files no longer work.

## 2. Next steps, in this order

| | Step | Waits for |
| --- | --- | --- |
| 1 | The whole rehearsal: DONE on `4e30464`. Again only if main moves or the old way of writing is chosen (commands in `START_TEST_VIDEO_2.md`) | |
| 2 | **Start test video 2** (section 3) with `-NewScript -Trial <log of step 1>`. If main moves after step 1: step 1 again | step 1, a new "run the test" typed by the owner in this chat (the one of 30 Dec ends 31 Dec 10:39), then the coordinator's direct "go" |
| 2a | **The owner's test sheet for test video 2** goes out together with the film (owner's rule, 30 Dec). When the film is finished, through the line: `uv run --no-project python first_video\film_sheet.py <job folder> --title "Test video 2"`; it writes `<job folder>\test_sheet\test_sheet.html`. Go through it myself, send it to the **coordinator**, who checks it and gives it to the owner. Answers: save word for word as `answers.txt` beside it, then `film_sheet.py --answers ...` (table `reports\film_scores.csv`). What each answer leads to: `first_video\film_sheet_meaning.md`. The same questions for every test video. **State: ready.** Tried with video 1 on 30 Dec: all 8 pages, films and answers work, the table takes a finished sheet and refuses an unfinished or foreign one | step 2 |
| 3 | Owner on the repaired test video 1 (30 Dec 13:36, coordinator's log): list beside the face is good, otherwise almost the same, picture choice is the main fault. No number given yet | the owner and the coordinator |
| 4 | nothing else of mine is open | |

**Why video 2 waits.** The picture trial (Visuals, 25 cents approved) showed AI in only 4 of 18 shots; Visuals repairs the choice. And pictures stood beside their sentences:

| Time a picture is shown during its own sentence | |
| --- | --- |
| Video 1, old | 87 % (17 of 18 pictures at least half) |
| Video 1, made again on `e98c441` | 31 % (5 of 18) |
| New made-up film, made on `670056b` | 49 % (9 of 18) |
| The same film in the whole rehearsal with Editing's repair 130, 30 Dec 14:46 | **78 % (14 of 18), both cuts** |

The rehearsal passed (592 s; films in stills: no split screens, people in view, list beside the face, captions right). Log `rehearsal_timing_f34b812.log`, films and plan in
`runs\rehearsal-timing-f34b812`. But the share changes with the pace the editor model asks for:

| Pace asked for | as asked | all normal | calm to normal | quick to normal | all calm | all quick |
| --- | --- | --- | --- | --- | --- | --- |
| Rehearsal's film, `94527fb` and `cc6e9bf` | 78 % | 71 % | 67 % | 49 % | 72 % | 60 % |
| Rehearsal's film, `e98c441` | 57 % | 73 % | 65 % | 47 % | 72 % | 48 % |
| Video 1, `94527fb` | 98 % | 98 % | 98 % | 98 % | 98 % | 98 % |

**My mistake, corrected 30 Dec:** figures from `replan.py` before 15:30 (89 % and 44 % for the new film, 97 % and 30 % for video 1) were made without the editor's wishes and do not count.

**The alarm: the rehearsal fails below 75 % in either cut** (coordinator, 30 Dec). `LEAST_SHARE` in `first_video\keep_plan.py`; it may be raised, never lowered to
make a film pass; the goal is the old video 1. A missing cut or a sentence not found in the voice also counts against the film. It names each misplaced picture. On
`e98c441` the same film would have failed. First whole rehearsal with it: 30 Dec 14:46, passed with 78 %.
- `keep_plan.py <job folder> <new folder>` keeps and measures the plan of any job. `replan.py`, started in a work copy, plans kept films
  again with that code; only its line "with the wishes" counts. `plan_paces.py`, started the same way, shows the six paces above. Seconds each, free.

**Done today, nothing open:** trial near the day's limit passed on `59dc86e` at 11:40 (`reports\2026-12-30_paid-calls-side-by-side.md`; again only if `ahead.py`,
`picture_questions.py` or the booking changes: copy `first_video\trial_days_limit.py` into `tests\test_zz_platform_ahead.py` of a free work copy, run it through the line, delete it).
Searches and minutes of the picture trial (`reports\2026-12-30_picture-trial-time-and-searches.md`): a whole video takes about 40 minutes and about 50 cents.

Faster runs: my judgement (`reports\2026-12-30_faster-runs.md`) is accepted. Visuals does the clip step; Editing measures the films later.

The owner asked on 29 Dec for one finished video from the improved version. Newest state: the end
of `reviews/LOG.md`. Leads do not merge; the coordinator does. If the video stops, start nothing new.

## 3. Starting a test video

**Test video 2.** After 31 Dec 10:39 put the owner's new message and its time into the command below. The message until then: "Run the test: second test video, at most $1.10.", 30 Dec 10:39, typed in the Platform chat. It is not yet written down in the
spend record; the script does that. The coordinator allows the front of the line for this one start. First look, which writes nothing:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File E:\content-engine\coordination\first_video\start_new_after_yes.ps1 -LookOnly -Trial <log of the new rehearsal>
```

Then, only after the "go", in a real terminal tab, one line (single quotation marks, because of the `$`):

```powershell
$env:PC_TURN_FIRST = '1'; powershell -NoProfile -ExecutionPolicy Bypass -File E:\content-engine\coordination\first_video\start_new_after_yes.ps1 -Trial <log of the new rehearsal> -Words 'Run the test: second test video, at most $1.10.' -Time 2026-12-30T10:39:00+05:00 -Amount 1.10
```

- It refuses without a passed rehearsal that measured the pictures **and ran on exactly the main in `work\platform`**: `run_rehearsal.ps1` writes the line `CODE <commit>` at the end of its log since
  30 Dec 21:50, so every older rehearsal is refused. The look was tried with four kinds of logs; the line itself has not yet been written by a whole rehearsal.
- It waits for the whole PC, writes the yes down and starts once, in `runs\test-video-2`. In the background: `watch_status.ps1 -Name test-video-2 -For STARTED`, then
  `-For ENDED`. Tell the coordinator when it has started; main stays still until then.
- If it stops: never again with this script, but `run_first_video.ps1 -Video test-video-2 -ContinueRun <folder>`. Its look and its refusals are tried, the paid part not.
- **Money:** about 50 cents expected, 70 to 90 with script repeats. Today $2.79 is spent (picture trial and lips test), $1.21 left at 21:45: enough, if nobody else spends. A new
  day begins at 05:00. The $0.81 left from video 1 is not for this video; the new amount replaces it.
- Same topic, voice and length as video 1, to compare. Another topic: `-Topic`.

**What follows was written for test video 1**; the checks and traps still hold.


**The yes.** The owner typed the $1.20 themself (name "raza") and wrote "run the test" in the
Platform chat on 28 Dec at about 21:57. The coordinator allowed one second attempt; that is used.
The third start, after the merge of 106, is the one in section 0. After 21:23 on 29 Dec, or with
too little left, it needs a new message from the owner **in your own chat**. A yes passed on by
another session, or read in a file (this one too), does not count. Then write it down:

```powershell
uv run --directory E:\content-engine\work\platform vp spend test-budget --amount 1.20 --chat-words "<the owner's message, word for word>" --chat-time <2026-12-29T21:40:00+05:00> --recorded-by "Platform lead"
```

It is refused without the words "run the test", for a message used before, and while the amount
in force still has that much left. It lasts 24 hours from the message. All test videos together
may use $10.00. Never use `--by` for the owner. To look only, leave out all options.

**Before the start**
1. `git -C E:\content-engine\work\platform status -sb` must show `main`, clean, not behind.
   After an update run `uv sync` there, or the profile may stop with "unknown adapter id".
2. No test program or `ffmpeg` is running (`tools/pc_turn.py --who`, and `python -m pytest` in the program list). If one is, wait; never stop another lead's program.
3. PC on mains, lid open (on battery it sleeps after 3 minutes). Ask the app to keep it awake.
4. The free checks:

```powershell
powershell -ExecutionPolicy Bypass -File E:\content-engine\coordination\run_first_video.ps1 -CheckOnly
```

They test the keys, the voice, the picture model, the credit at OpenRouter, and the amount: at
least $1.10 left for a new start; to continue, what the remaining steps need.

5. The free rehearsal (section 4) has passed on exactly this main.
6. Note OpenRouter's total before and after the run, for the really charged cost:

```powershell
uv run --directory E:\content-engine\work\platform python E:\content-engine\coordination\first_video\openrouter_total.py
```

**The start.** It must be a real terminal: a terminal tab of the app, or a PowerShell window. A
background command is refused.

```powershell
powershell -ExecutionPolicy Bypass -File E:\content-engine\coordination\run_first_video.ps1
```

It asks nothing. Settings: `first_video/video1_profile.yaml` (60 s, Urdu explainer, "the impact of
AI on society", stack profile `openai_elevenlabs_pixabay`, found clips, no person, 9:16 as well,
test video). Each start makes a folder `E:\content-engine\runs\test-video-1\<date-time>`.

**Watching.** Run this in the background; it ends when the video's program ends. Start it about 50
seconds after the start, because before that there may be nothing to find:

```powershell
powershell -ExecutionPolicy Bypass -File E:\content-engine\coordination\first_video\watch_run.ps1
```

Tell the coordinator when the first paid call has gone through, and **at once** when it stops.

**If it stops, do not start again: a new start is a new job and pays from the beginning.** Find the
cause in the terminal text and `<folder>\vp-log.jsonl`. If the job can go on:
`run_first_video.ps1 -ContinueRun <folder>`, which runs the same free checks first. It cannot help after a rejected script (the saved rejection comes back) or for a job still
marked as running after a crash (`vp resume` refuses it).

**When it is finished,** tell the owner and the coordinator: the folder, the time of each step,
booked and really charged cost, every warning. Watch the video first. The files are in
`<folder>\outputs`: `_master.mp4`, `_vertical.mp4`, `_proxy.mp4`.

**What it books** (counted from the calls before 106):

| | ordinary | every repeat used |
| --- | --- | --- |
| Text | about 13 cents | about 40 |
| Voice, 2 parts, each may be made once more | about 29 | about 68 |
| **Together** | **about 42** | **about $1.08** |

**Is $0.90 enough with 106?** Worked out on 29 Dec from the two real runs and the author's figures:
script part 11 to 19 cents, 2 more for searches, voice 29, shots, edit plan and texts about 4: **46
to 54 cents for an ordinary run**. Two improvements of the script add at most 16, together about 70. Not
covered: also recording both voice parts again (39 more, about $1.09). The run then stops at the
amount; its mark and paid steps stay, so it can go on once the owner approves more.

## 4. The free rehearsal of a whole video

`first_video/rehearsal_video1.py`, new on 30 Dec: video 1's own profile through the real commands with made-up services and
a separate spend record. It stops twice on purpose and goes on as `-ContinueRun` does:
1. from the sentence to the look at the whole film, where OpenRouter has no credit (402). On the way one question gets
   "too many requests" (429) and one is refused (400); neither may end the run;
2. credit back, but only 12 cents allowed: it must stop before the voice is paid;
3. the owner allows more: to three finished films, captions and the cost table.

New for changes 120 to 123: the first script leaves out the country and the example, so the writer is asked once more; the picture
server says "too many requests" once; the clips are real ones of test video 1 (only read), so that the look for faces has faces.
Log lines `REAL CLIPS`, `SCRIPT names place and example`, `FRAMING`, `FACES`.

It fails if a finished text is asked again, a paid question gets a second answer, more is booked than allowed, the
picture costs are not the exact sum, a caption runs on after a sentence, or it could be published.

**State, 30 Dec: on main `670056b` it FAILED at 07:41** (`rehearsal_new_main.log`; the job is kept in `runs\rehearsal-new-main-failed`).
- **Cause, a fault in the pipeline:** the film length is rounded to a thousandth of a second, sometimes down (voice 60.600333 s, film
  60.600 s). The last caption then ends after the film and the edit check stops the job, after the voice is paid. When the last word reaches the
  end of the recording this hits about half of all lengths. Test video 1 was exactly 58.020 s and escaped.
- **Repair:** the length is rounded up in `effective_timeline_duration` (`pipeline.py`), by Editing: `feat/quicker-opening`, `6e532a9`.
  Never loosen the check in `render_adapters.py` for this.
- **PASSED at 08:13 with that one line on main** (`rehearsal_new_main_repaired.log`, films in `runs\rehearsal-new-main`): stops at 13 of 120, 3 of 12 and
  28 of 100 cents, three films of 60.6 s. Upright: main faces whole in every picture I looked at (every 2.5 s). Weak, not new: white
  captions without a plate are hard to read on white (told to the coordinator; Editing's area).
- **New since then:** the made-up edit plan asks for one list on the picture (log lines `TEXTS`), because a list covered a face in video 1.
- **Speaking person, passed at 09:32** on Editing's `6e532a9` (`run_rehearsal.ps1 -Test rehearsal_presenter.py`, log `rehearsal_presenter_editing.log`): voice end 20.000333 s,
  film 20.7 s, person on the picture to the end. Plain colours instead of a person; proves the program, not the look.
- **PASSED at 09:48 on main `e98c441`, unchanged** (before the 75 % alarm; does not count as permission to start) (`rehearsal_main_e98c441.log`, films in `runs\rehearsal-main-e98c441`): 13 of 120, 3 of 12, 28 of 100 cents; film 61.3 s, voice
  60.6 s; the list stands on the empty wall in both films, on no face. Small flaw: a man at the left edge of the upright meeting clip is partly cut for about 2 s.
- `PC_TURN_FIRST=1` in the environment goes to the front of the line: only with the coordinator's yes for that one run.

To run it on a new main:

```powershell
git -C E:\content-engine\work\platform-chat-yes fetch
```
```powershell
git -C E:\content-engine\work\platform-chat-yes switch --detach origin/main
```
```powershell
uv sync --directory E:\content-engine\work\platform-chat-yes --all-extras --locked
```
```powershell
powershell -ExecutionPolicy Bypass -File E:\content-engine\coordination\first_video\run_rehearsal.ps1 -LogName rehearsal_main_<commit>.log -KeepIn E:\content-engine\runs\rehearsal-main-<commit>
```

It keeps the films in `-KeepIn` and script, shots, word times, edit plan and both timelines in its folder `plan`, also when it fails.

Read the log: lines `TURN`, `OWN SENTENCE`, `UNKNOWN` (a question without a made-up answer), `FILM`, `PICTURES`, `CAPTIONS`, `VIDEOS`, `1 passed in`.
If a made-up reply no longer fits a changed prompt, correct the reply (`picture_answers.py`), not the pipeline.

## 5. What was tried on 28 Dec, and what failed

| Start | Folder | Result | Booked |
| --- | --- | --- | --- |
| 22:04 | `20261228-220349` | refused: background command, not a terminal; empty folder | $0.00 |
| 22:05 | `20261228-220504` | first call had no spend file; repaired in 104 | $0.00 |
| 23:01 | `20261228-230143` | script rejected: step three empty after a refused sentence was cut (structure 4 of 10) | $0.19 |
| 23:12 | `20261228-231228` | script rejected: no closing sentence. Script lead found that our own length cut had removed it | $0.11 |
| 29 Dec 01:24 | `20261229-012433` | script accepted; Ollama 402 at the clip search; can go on (section 0) | $0.18 |
| 29 Dec 03:05 | the same job, continued | clip choice: 15 of 18 shots without a fitting clip (section 0) | $0.24 more |
| 30 Dec 02:41 | the same job, continued with 109, 110, 111 | **finished**, 25 minutes | $0.19 more |

OpenRouter really charged about $0.08 for the $0.18 of the last run, and about $0.17 for the booked $0.30.

**Traps**
- My first watcher searched the program list for the run's name, found itself and never ended; the
  stop at 23:04 went unnoticed until the coordinator wrote. `watch_run.ps1` waits by number.
- OpenRouter's and Ollama's model lists answer 200 to a wrong key. The checks use OpenRouter
  `/key` and `/credits`, and for Ollama a model that does not exist (404 good key, 401 refused).
- A good key and a publicly listed model do not prove that the account may use it (stop at 01:27).
- The owner put in a new OpenRouter key on 28 Dec at about 23:30: a separate account with $5.00.
  Its total starts anew; do not compare it with the old one.
- The voice listener (131) only names places to check by ear; it never stops or changes a video and costs nothing. Voice switched it on 30 Dec (`E:\content-engine\models\listener`, 3.2 GB) and tried it in `work\platform` at 23:35 (Voice's report).
  A one-minute video takes about 2.5 to 4 minutes longer. Beside a heavy program it can give up after about 6 minutes; the film goes on and the report says so. `run_first_video.ps1` keeps the PC to itself
  and has no time limit, so nothing changes there. The list (at most five places) is in the report under `qc.voice` and on the approval 2 page.
  It then makes a one-minute video about 2.5 minutes longer (coordinator's figure); expect that in rehearsals too.
- Since 30 Dec every step has run once for real, with one video. A speaking person has not.

## 6. The next pieces of work

**The speaking person: four gaps, found by Presenter** (`roles\presenter\SPEAKING_VIDEO.md`), repaired 30 Dec, free.
1. **Yes from the chat with a part for the person** (branch above): `vp spend test-budget --amount 2.10 --presenter 1.00 --chat-words ... --chat-time ... --recorded-by ...`. Both
   figures must stand in the owner's words as money, and the words must name the person. Unchanged: $3.00 for one video, $10.00 for all, 24 hours, one use per message. At least $0.75 for the person.
2. **A stopped video with a person takes a newer amount** (same branch), when that names a part too; if its lips are paid already, also without one, and then no new lips.
   New and stricter: the shared record holds the part once for all test videos; before, two started videos could each have used it whole.
3. **Other settings:** `-ProfileFile` in `run_first_video.ps1` and `start_new_after_yes.ps1`; the second also takes `-Presenter 1.00`. Only settings with `test_run: true`.
4. **Continue** lets the clip leave the PC only when the job's own brief shows the person, `-ProfileFile` names the same one, and the spend file names a part. Otherwise it stops.
   Helper: `first_video\person_of.py`. Before a start the checks also run the presenter step's own free check (permission, look, licence name, engine):
   on 30 Dec 22:10 it refused Zeeshan rightly, not set up yet. Presenter has no objection to the four points (22:06). Six made-up stopped jobs and four looks tried 30 Dec 22:05, as expected; no real start and no real continue yet.
The start needs a rehearsal log with the lines `CODE <commit>`, `OWN SENTENCE 9:16` and `1 passed in`: Presenter's rehearsal writes them now (not run yet):
`roles\presenter\reports\rehearsal_person_<commit>_zeeshan.log`, films in `runs\rehearsal-person-<commit>-zeeshan`. Give the full path to `-Trial`; Presenter runs it again on the main of the start day.
It is built on exact lines of my `first_video\rehearsal_video1.py` and stops when they change: tell Presenter before changing that file. The start is `-Name test-video-3 -Amount 2.10 -Presenter 1.00`.
Not mine: a repaired edit must never pay the lips twice (Editing).

**Raising the daily limit for one day (M17): merged, #115.**
When the owner writes for example "you can use $7.50 today" in the chat:

```powershell
uv run --directory E:\content-engine\work\platform vp spend raise-day --to 7.50 --chat-words "<the message, word for word>" --chat-time <2026-12-30T21:40:00+05:00> --recorded-by "Platform lead"
```

The figure is the day's new limit in all, at most $10.00, and must stand in the owner's words. It counts for the
UTC day of the message (`--day` for the next one) and ends by itself. It is the table `day_raise` in the spend record, read by
`_cap_on` inside the locked step of `reserve` and `mark_submitted`. A kill switch that is on stays on. Only the
owner's own message counts, not one passed on by another session. The owner's $7.50 of 29 Dec ended on 30 Dec 05:00: do not enter it later.

**Table of cost and time (M16): merged, #114.**

```powershell
uv run --directory E:\content-engine\work\platform vp spend videos E:\content-engine\runs --out E:\content-engine\coordination\roles\platform\reports\costs_per_video.csv
```

Last made 30 Dec 06:39. One line per folder under `runs`; all jobs in it belong to that video; folders that
begin with `rehearsal` are left out. The really charged price is in the saved answers (`provider_calls\*.json`,
`usage.cost`). First line, test video 1: 91 cents booked, 36.8 charged by OpenRouter, 306 voice credits (price
unknown: the owner's plan is not known), 48 minutes of work, 30 cents in stopped runs, 24 in failed steps.
$1.19 in the record belongs to no video (first voice trial and test A). Missing for prices, needs figures from
the owner: monthly plans, PC or server time and storage in dollars.

**Later:** `plans/PLAN_cost.md` step 1 (one rate card with sources; the GPU price $0.0555 a second
is still written in `providers/http.py`) and steps 4 to 6 (step 4 has three conditions, see the
plan); Batch B (formatting, types, licences, CI, faster tests, machine paths) as its own changes;
perhaps let `scripts/vp_once.py` start a test video without a terminal. Files of other leads
(`lipsync_avatar.py`, `estimate.py`, `pipeline.py`): ask the coordinator first. `pipeline.py` is
with the Script lead now.

**Small fault, not mended:** the line "spent $0.15 of $1.20 cap" on the screen also counts refused calls (429, 400, 402), which cost
nothing; the record itself is right (12 cents). `_charged_minor` in `ledger/service.py`: a FAILED call counts at its estimate.

## 7. Folders and branches

| Folder in `E:\content-engine\work` | State |
| --- | --- |
| `platform` | `main` `4e30464`, clean. Real starts run from here. Never switch its branch or put files in it. |
| `platform-chat-yes` | my merged branch `fix/continue-in-the-same-way`. Free. |
| `platform-length` | no branch, main `4e30464`. For the rehearsals. |

New work: `git fetch`, then `git switch -c <name> origin/main` in one of the two free folders.
In `E:\content-engine\coordination` (not git): `run_first_video.ps1`, `first_video\`
(`preflight.py`, which now also checks that the look for faces can work; its 19 checks in `test_preflight_voice.py`, the profiles, the rehearsal, the
watcher) and `roles\platform\` are mine. Board, M14 is test video 1:

```powershell
uv run --no-project python progress/progress.py set M14 working --by platform --note "<one or two plain sentences>"
```

## 8. Rules for money, each with a test that fails without it

**The shared record** is `C:\ProgramData\content-engine\spend.db`, made by the owner on 28 Dec.
- **Never run `vp spend init` again**, never write to the record by hand.
- Its place (`fixed_record_path`) never reads the environment.
- Other Windows accounts can read but not write it, so they spend nothing. Changing that needs an
  administrator and is the owner's.
- Limits: $4.00 per UTC day for all sessions, $3.00 per video. After the daily limit is hit the
  kill switch stays on until a person turns it off.

**Reservations** (`src/vp/ledger/`)
- A reservation refused by the kill switch goes back to the day, but its entry stays `RESERVED`.
  `_count_again_if_given_back` counts it again later; without it a sent call becomes free.
- Only `shared.mark_submitted` writes `SUBMITTED`; if it cannot, nothing is sent. Only
  `shared.not_sent` leads back from it. `shared.update` refuses `RESERVED` and `SUBMITTED`.
- Money counts on the day it is sent. `RECONCILING` and `SETTLED` rows are never moved.
- `_charged_minor` counts an open reservation as spent.

**Test videos**
- The test mark is permanent and says nothing about money, so a test can never be published and its
  free work can finish after the amount has run out.
- Spending is refused in `reserve`, inside the locked transaction, nowhere else.
- Asking (`is_test_run`, `test_budget`) opens the record read-only and never makes a table.
- A new amount means "this much more": what was counted before is noted beside it.
- The person's figure is one figure for all test videos, counted by provider `huggingface_jobs`.
- A person is shown only if presenter route, both `lipsync` values and a stack profile with
  `presenter_person` agree. Only `openai_elevenlabs_pixabay` has that.
- A test video's spend file lasts as long as the owner's amount, not three hours.

**Other**
- The figures are in `config/targets.yaml`, how a brief may lower them in
  `src/vp/profiles/targets.py`. A change usually needs `docs/TARGETS.md` and `AGENTS.md` too.
- `ResolvedTargets` keeps the configured daily limit as a private attribute. Saving and rebuilding
  it loses that, and the shared limit falls to the job's lower one.
- A paid presenter job starts only from the attempt that recorded `SUBMITTED`
  (`adapters/lipsync_avatar.py` and `providers/http.py`, keep them in step). Its ledger row has no
  stage, so it shows as "unassigned".
- The voice is booked at $0.30 per 1,000 characters, only in `ledger/estimate.py`. The list price is
  said to be $0.08; the owner keeps the higher one until the real price is confirmed.
- New database columns need a migration (`src/vp/db/upgrade.py`).
- Tests never touch the real record; the test session fails if it changes.

## 9. Working here

- **Every test program, render and measurement goes through the waiting line** (`roles/RULES_FOR_LEADS.md`), in the background:
  `uv run --no-project python E:/content-engine/coordination/tools/pc_turn.py platform -- .venv/Scripts/python.exe -m pytest -q <files>`.
  Looking for `pytest.exe` alone misses programs started as `python -m pytest`; `pc_turn.py --who` shows who runs.
- `uv run ...` inside the work copy; plain `python` does not work in this account.
- `VP_FFMPEG` is set for the user `codex`.
- A full test run needs a turn from the coordinator: about 25 minutes, in parts side by side (the
  coordinator's scripts use six). Part lists need LF line ends.
- `tests/test_p2_remediation.py::test_f27_build_brief_is_verbatim` always fails here: it reads
  another Windows user's folder. Do not skip or loosen it.
- CI does not start (GitHub billing); red there proves nothing.
- `E:\content-engine\archive` is read only. Copy a database out before opening it.
- Keys are in `E:\content-engine\keys\keys.env`: never print, paste or commit them.
- **Update this file at once after every merge, finished test, repair or decision, before you report it, and correct old lines** (owner's rule, 30 Dec, `RULES_FOR_LEADS.md`). The same for my tasks in the progress list.
