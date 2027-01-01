# Platform lead: handover

Last updated 31 December 2026, about 22:00 Pakistan time (UTC+5; the PC's clock). You need no
chat to go on from here. The version before this rewrite, with the older history, is
`roles/platform/reports/2026-12-28_handover-before-rewrite.md`.

## NOW, in short

- **GETTING READY FOR TEST VIDEO 3 (order of the coordinator, 31 Dec 17:20; all free).** **Pull request 156 is merged** (31 Dec, main `5172de4`; with 154 and 155). Free script rehearsal in the friend style passed (`first_video\rehearsal_friend.log`). Visuals knows the branch name:
  1. *Style of speaking:* `session_driver.py` writes `speaking_style` from the settings file into the brief. The brief knows the word only with Script's pull request 154: 154 is in main since 31 Dec 18:40. Settings of video 3: `first_video\video3_profile.yaml` (friend). Rehearsal with it: `run_rehearsal.ps1 -ProfileFile video3_profile.yaml -NewScript`; `new_way_answers.py` answers the listening question ("ear") by itself when the code asks it.
  2. *AI-made pictures:* `src/vp/ledger/made_pictures.py`: price list (another model is refused), 12 orders and 24 cents for a video (whole cents held; really below 18), refused by the spend record itself; `orders_left(...)` keeps back the money for voice, last look and texts; line "Made pictures" in the cost list (`vp spend videos`). Agreed with Visuals on 31 Dec: Visuals calls `orders_left` in `made_pictures.py` of their branch `feat/made-pictures` instead of their own count. The start check (`preflight.py`) adds 24 cents when the profile orders pictures.
  3. *Dropped ideas of the AI editor:* `src/vp/unused_ideas.py`; they stand in "warnings" of the report that a run prints, with the second in the film; also texts left out over faces, for each film shape.
  4. *A test video that waits at approval 1* (sentences still sound written, since 154). Before, the start session waited for a key, with the whole PC blocked. Branch `fix/test-video-waits-without-a-keyboard` (`7e2735f`, **pull request 159, merged**, main `1c08bcb`; 110 tests passed on it): it ends with exit 4 and names the sentences. Going on: `first_video\sentences_yes.ps1 -Run <job folder>` shows them; after the owner's own yes in this chat the same with `-Words` and `-Time` writes the yes down as the Platform lead's, with the owner's words as note, and goes on with the same job. Free rehearsal of it: `run_rehearsal.ps1 ... -NewScript -OnlyScript -Waiting`, log `rehearsal_waiting.log`: **passed** on `da962e6` (exit 4, 19 cents booked, nothing more while waiting, goes on after the yes without asking the script again); 41 and 222 tests passed. `run_first_video.ps1 -ContinueRun` now also ends with 4 when the job still waits, and with 1 when its state is not `delivered_dry_run` (`first_video\state_of_job.py`). `sentences_yes.ps1` was tried on a copy up to the real terminal; its part after `-Words` was not run as a whole.
  5. *The owner's topic* (31 Dec 22:46, word for word, nobody changes it) stands in `first_video\video3_topic.txt`. Rehearsal: `run_rehearsal.ps1 ... -TopicFile video3_topic.txt`; it checks that the brief holds exactly these words. Start: `start_new_after_yes.ps1 ... -TopicFile video3_topic.txt`; it refuses a rehearsal with another topic. Tried: the Urdu words reach Python unchanged through both PowerShell programs.
  - **Start command for video 3, only after the owner's own "run the test" in this chat, in a real terminal tab:** `powershell -NoProfile -ExecutionPolicy Bypass -File E:\content-engine\coordination\first_video\start_new_after_yes.ps1 -Name test-video-3 -NewScript -TopicFile video3_topic.txt -ProfileFile E:\content-engine\coordination\first_video\video3_profile.yaml -Trial <log of the whole rehearsal> -Words "..." -Time ... -Amount 2.00`; first the same with `-LookOnly`.
  6. **Final version for video 3: main `dd8bfc2`** (160 Script's promised number, 161 Visuals, 162 Editing's look). Frozen by the coordinator: nothing goes in unless the rehearsal finds something that stops or spoils the video. `work\platform` stands on it, `uv sync` done. Passed before on parts of it: script with the owner's topic (`rehearsal_topic.log`: the fifth way was asked for and told), pictures with a second try (`rehearsal_made_second_try.log`: 12 pictures).
  7. **Whole free rehearsal on `dd8bfc2`:** started 31 Dec 23:14 (clock of this PC), front of the line, log `first_video\rehearsal_whole_video3.log`, films kept in `E:\content-engine\runs\rehearsals\video3-dd8bfc2`. New in my answers: the made-up director takes a split screen where "can be" offers one; one picture order holds a town name, is refused and written again.
  8. **Amount and day (read in the code, 31 Dec 23:20):** until 05:00 only an amount from $1.54 to $1.96 works: more does not fit into the day ($4.54 of $6.50 spent), and up to $1.53 the record refuses it, because the amount of test video 2 is in force until 1 Jan 14:26 with $1.53 left (that yes covers video 2 only). After 05:00: $2.00 of the usual $4.00. Every call counts on the day on which it is sent; the owner's amount holds 24 hours from the message, over 05:00 too. If any session passes the day's limit, the stop switch goes on for all and does **not** go off at 05:00: the owner has to release it.
  9. **First whole rehearsal on `dd8bfc2` (31 Dec 23:24-23:34, `first_video/rehearsal_whole_video3.log`): FAILED at the preview check** (`longest_unchanged` 8.20 s, at most 8). Cause: my stand-in films, not the program. Pictures 10 and 11 were nearly the same film, so the cut at 38.12 s could not be seen. The check was right and is unchanged. Also: no made picture stood in the film, because the second stop allowed 12 cents only; and no split screens, because my made-up shot list gave every phrase its own section (the real video 2 had one section, "main"). Changed in the rehearsal only: clearly different films, one section, `-Straight` (one run to the end, as the paid video), prints `MADE PICTURES IN THE FILM` and `CAN BE`. Straight run started 23:38: `rehearsal_straight_video3.log`, films in `runs/rehearsals/video3-straight-dd8bfc2`. After it the run with the two stops again.
  10. **Correction to 9, a real fault (confirmed by Visuals 31 Dec 23:40):** made pictures already paid were lost when a video stopped during the picture search and went on: they were found again only by the exact words of the order. Not caused by my 12 cents. Repair by Visuals: `fix/paid-pictures-come-back` (`9c0c89b`, on `dd8bfc2`; not merged, the coordinator decides). I read it, no objection. The run with the two stops goes on that branch in `work/platform-made`: `rehearsal_stops_9c0c89b.log`; it now fails when no made picture stands in the film. If the branch is merged, main has a new number and the straight run must be done again on it, because `start_new_after_yes.ps1` accepts only a rehearsal of exactly the main in `work/platform`.
  11. **Decided by the coordinator (31 Dec, late evening):** `9c0c89b` goes into main before video 3, the one exception to the freeze. Order: Visuals' tests, my run with the two stops on `9c0c89b`, merge by the coordinator, then my straight run **on the new main itself** (so the start check stays as strict as it is and needs no change). The straight run on `dd8bfc2` that is going now only shows faults earlier; it is not the one for the start.
  12. **Straight run on `dd8bfc2` PASSED (31 Dec 23:41-23:53, `rehearsal_straight_video3.log`):** topic of the owner, 78 cents of 200 booked, preview and both films, 6 AI-made pictures in the film (1, 2, 3, 12, 15, 16), own sentence 92%, real spend record untouched. Films looked at in `runs/rehearsals/video3-straight-dd8bfc2`: text card, captions and list look like Editing's drafts. **Not seen:** split screens. The program offered them for phrases 4, 5 and 6, my answers wished two, and both came back as "there was no room"; no fault proven (Editing's draft has one). **Small finding, not a stopper:** a finished film takes its colour label from its first picture (video first: bt709; JPEG: bt470bg as in test video 2; PNG, so a title card too: "gbr"). A Chromium browser showed all labels with the same colours; other players and YouTube not tried. For Editing after video 3: write one normal label always. My made pictures are JPEG from now on, as the model of the profile sends them.
  13. **1 Jan 00:03: the repair has a new head, `30e754d`** (instead of `9c0c89b`; only the money record of the video now says what is paid). `work/platform-made` was put on it before my run with the two stops began. The log keeps its old name `rehearsal_stops_9c0c89b.log`; its last lines (`CODE ...`) say what really ran. Visuals' tests on `30e754d` wait behind my run.
  14. **Run with the two stops on `30e754d`, first try (1 Jan 00:09-00:18, `rehearsal_stops_9c0c89b.log`): stopped again at the preview check** (8.63 s). **This corrects the cause given in 9:** pictures 10 and 11 were the same file, byte for byte. My film collection (files of test video 1) holds one film twice (`4132ae97`) and gave it to two numbers. Not the program. Repaired: every film once; the 15 left were compared, all clearly different. **The repair of Visuals did what it should in this run:** after the first stop no picture was ordered again (13 orders before, 0 after, although the orders were worded anew), and pictures 1, 2 and 3 in the cut plan are AI-made. Second try started 1 Jan 00:21: `rehearsal_stops_30e754d.log`.
  15. **Style of video 3 is open again (coordinator, 1 Jan about 00:25):** the owner wants to hear text C of Script's reading sheet; by Script's key that is the teacher style with the new rules, not "friend". Script tells me the style and whether one more change goes into main. **Until then: no last straight run, and `speaking_style` in `video3_profile.yaml` stays as it is** (the run with the two stops reads that file; change it only when no rehearsal is running or waiting).
  16. **Decided (Script and coordinator, 1 Jan 00:26): `speaking_style: teacher`.** Changed in `video3_profile.yaml` while my run with the two stops was still waiting, so that run already uses it. **Script brings one more change into main** (one thread through the whole script; a new question to the models). The last straight run waits for that merge. Script sends the exact lines for `new_way_answers.py` with the pull request; then first the short script rehearsal (`-OnlyScript`), then the straight run.
  17. **The clock no longer decides (the owner, told by the coordinator, 1 Jan 00:29):** video 3 starts as soon as the checks have passed and the owner has typed the start sentence in MY chat; the coordinator's message is no start and no amount. Two start sentences: `Run the test: third test video, at most $2.00.` only when the day's limit was raised in the record; without the raise `... at most $1.90.` (needs $1.90 left of the day, $1.96 at 00:30). **Free start checks tried on `dd8bfc2` at 00:30: all OK** (OpenRouter $4.10 left). **Fewer runs:** after both merges ONE last run, with the two stops, instead of straight run + script rehearsal: it goes through all of the script, both films and the stops, and shows a fault in the script in its first minute. Start command: `-Trial` = the log of that run. My run with the two stops on `30e754d` began at 00:30.
  18. **`new_way_answers.py` is ready for Script's change (1 Jan 00:35):** Script's three additions, and from me: with the new version the first text holds a sentence that does not belong (`JUMP`, the moon); the question "thread" marks it, the writer must write the script once more (`write_again`), and the check of the final text fails if the old text were kept. With today's main nothing changes. Only loaded and compared so far, not run through the program. When Script's branch is pushed: put it into `work/platform-made` and run `-OnlyScript` (2 minutes), also before the merge.
  19. **Run with the two stops on `30e754d` PASSED (1 Jan 00:30-00:53, 22 minutes because the PC was slow, `rehearsal_stops_30e754d.log`):** teacher style, owner's topic; no made picture ordered again after a stop; both films finished, AI-made pictures 1, 2, 3 stand in them; 83 cents booked; real spend record untouched. Pull request 164 may be merged from my side once Visuals' tests have passed. **Script's pull request 165 (`feat/one-thread`, `f2001b6`)** put together with it in `work/platform-made` (local merge `a352d97`, never pushed, no conflict); short script rehearsal on it: `rehearsal_script_both.log`.
  20. **Short script rehearsal with both changes PASSED (1 Jan 00:56, `rehearsal_script_both.log`, tree of `30e754d` + `f2001b6`):** the sentence that does not belong was marked, the script written once more without it, the end looked at again, nothing marked; a credit stop in the middle repeated nothing that was finished. 164 is in main (`26bb7f9`). **Next: 165 merged by the coordinator -> put `work/platform` and `work/platform-length` on the new main, `uv sync`, last whole run with the two stops (log `rehearsal_final_video3.log`), then the start checks with that log.**
  21. **Final version for video 3: main `2a0d29e`** (164 and 165 in it, engine `c95296f`). `work/platform` and `work/platform-length` stand on it. Last whole free run (with the two stops) started 1 Jan about 01:10: `rehearsal_final_video3.log`, films in `runs/rehearsals/video3-final-2a0d29e`. When passed: start checks with `-Trial rehearsal_final_video3.log -LookOnly`, then the start sentence to the coordinator.
  22. **READY (1 Jan 01:22). Last whole free run on `2a0d29e` PASSED (`rehearsal_final_video3.log`, 18 minutes, 86 cents booked with two stops, both films) and the free start checks passed** (day: $1.96 left, no raise written down yet; OpenRouter $14.10). Missing: only the owner's own sentence in MY chat: `Run the test: third test video, at most $1.90.` as the record stands now; `... at most $2.00.` only when the raise is in the record. Then in a real terminal tab the start command below with `-Trial rehearsal_final_video3.log -Words "..." -Time ... -Amount 1.90` (or 2.00). Not shown by any run: split screens, real quality of the Urdu text and of the AI-made pictures, colours in other players than Chromium.
  23. **TEST VIDEO 3 STARTED on 1 Jan 02:07 (terminal tab "test video 3").** The owner typed in the Platform chat at 02:06:40: "Run the test: third test video, at most $1.90." **Never start it again.** Status: `runs/test-video-3/start_status.txt`. If it stops: find the cause, then `run_first_video.ps1 -Video test-video-3 -ContinueRun <job folder>` with the same settings; with exit 4 it waits for the owner's yes to marked sentences: `sentences_yes.ps1`.
  26. **NEWEST, READ FIRST: the owner decided (to the coordinator, 1 Jan about 02:40): "i want video three with script repair.. and with best research..".** The run `20270101-020745` (17 cents) stays STOPPED for good: never `sentences_yes.ps1`, never `-ContinueRun`, delete nothing. Video 3 starts anew with the same topic, after Script's 166 and the better research are in `main`, a new rehearsal on the version the coordinator names has passed, and the OWNER has typed a NEW start sentence in the Platform chat. $1.73 of the old amount still shows as allowed in the spend record until 2 Jan 02:06: that is not a permission for the new run. `main` is no longer frozen at `2a0d29e`; 167 may go in once the whole test set has passed. Points 23 and 24 are history.
      The owner on the order (to the coordinator): video 3 starts only when the script is ready AND all six leads have finished what they are doing. So: no rehearsal before the coordinator names the final version. The owner's goal for all: the finished video must grasp the audience's attention; that is the first question when the films are checked. After 167 is merged the COORDINATOR writes the owner's sprint message down, not Platform.
  27. **State 1 Jan 03:50:**
      - **OPEN, NOT BUILT (1 Jan, after 07:10): "the coordinator approves paid runs, up to $5.00 per sprint".** The coordinator passed this rule of the owner on and asked for it in the program. Platform has built nothing: the rule loosens the guard on money and gives the power to the session that passed it on, so the owner has to confirm it in the Platform chat first. Until then the program is unchanged: $4.00 (branch of 167), and every paid run needs the owner's own sentence with an amount in the Platform chat. Newest joined version, as the coordinator says: `7b23329` (holds `d252f91` and Script's `8c86eac`).
      - **167 has one commit more, `d252f91` (1 Jan 06:55), tests only.** GitHub's full run on `24a0775` had one failure: a test's "in one hour" was worked out at collection and was past after a run of 1 h 38. Repaired in three test files (one more had the same fault and had not failed yet); all 72 tests pass at normal time and with the clock 3 hours late, the old ones fail late. The coordinator joins it with Script's `c4bd574` and starts the full test once. The program itself is unchanged by it.
      - **167 is finished from Platform's side: all six files passed undisturbed (04:28 to 04:50).** Before: the whole test run was stopped at 03:30:08 on the coordinator's word. ALL its failures (long films F, last_look FFF, voice_ends_early E, openverse_stock FFF, editing_repairs EEEE, pictures_at_once FF) came after that second, in tests that start another program; the first began at 03:30:10. My earlier "one failure, 200-second limit" was wrong.
      - **Newest version: branch `coordinator/video-3-joined`, `24a0775`** (167, 169, 170, 171, 172 together; only 170 may still change; GitHub runs the tests again since 05:00 and covers 167's missing test files). Free rehearsals on it run since 05:10 in `platform-length`: script, waiting, ready script (mine), ready script (Script's real file `runs/best-research-1/ready_script.json`, test material only, log `first_video/rehearsal_ready_real.log`). The stand-in answers were fitted to it: a preview of its own for each clip (clips that look alike now count as one film), a second listening step, the title judged with the script.
      - Results on `24a0775` (05:06 to 05:13): script PASSED, waiting for a person PASSED, ready script (mine) PASSED. Script's real text of the first paid run: the job rightly WAITED at approval 1 (exit 4, 2 cents), because six sentences still carry "sounds written" marks. So a ready script with marked sentences stops the real start too, until the owner's yes (`first_video/sentences_yes.ps1`). The rehearsal now gives that yes and goes on; log `first_video/rehearsal_ready_real.log` (05:15 to 05:25): waited, went on after the yes, no text asked again, both stops fine. It ended red only because my check wanted five people who stand in my own made-up text alone; now it asks only for people who are in the script (`people_problems`, prints `NOT IN THIS SCRIPT`). **The WHOLE film PASSED on `24a0775` with Script's real text** (05:26 to 05:42, log `first_video/rehearsal_joined_whole.log`, films in `runs/rehearsals/joined-24a0775`): waited, went on after the yes, two planned stops, 62 made-up cents, both films 62.1 s, 91 % of the time on the own sentence, nothing paid twice, colours bt709. Looked at both: text readable, no broken cut. Weak for attention, all known or from my stand-in answers: only 15 pictures in 62 s (six stand 5 to 6 s; my answers give three shots per part, the real shot list decides itself), and one split screen was made a single picture because it cut off too much.
      - Rehearsal of the new research steps: both short script runs PASSED on `d470a16` (04:55, 04:57; 33 made-up cents; logs `first_video/rehearsal_research.log`, `rehearsal_research-Waiting.log`). With a ready script, up to the pictures: first refused, rightly (my file had the wishes from the wrong copy of the order), repaired, and PASSED at 05:05 on `d470a16` (one script saved, no text or search asked, both stops went on well; the log is overwritten by the run on the joined version). The wishes in a ready file must be those of the job's `brief.yaml`: explainer, teacher, Pakistan, ur, 60, presenter off, the topic letter by letter.
      - A script that is ready (`VP_READY_SCRIPT`): `run_first_video.ps1`, `start_new_after_yes.ps1` and `run_rehearsal.ps1` take `-ReadyScript <file>`. The start copies it into the run folder, a continue takes it from there, and the start is refused unless `-Trial` ran with exactly this file. The short script rehearsal leaves a made-up one in `runs/rehearsals/ready_script_rehearsal.json`; next: a rehearsal with it. When Script's real file is there: the last rehearsal with THAT file on the final `main`.
      - The new start needs `-Name test-video-3b`: `test-video-3` was started once.
  24. **TEST VIDEO 3 WAITS FOR THE OWNER (1 Jan 02:10, exit 4, job `job_6cc18a9d9cc6`, folder `runs/test-video-3/20270101-020745`):** five sentences still sound written. 17 cents of $1.90 used; nothing is paid while it waits. After the owner's own yes in the Platform chat, in a real terminal tab: `first_video/sentences_yes.ps1 -Run E:/content-engine/runs/test-video-3/20270101-020745 -Words "<their message>" -Time <...>`.
      Found by Script, checked by me in `provider_calls/2f8a5817*`: the second fact check refused sentence s03 ("سی وی لکھ سکتے ہیں": the source has a CV being proofread, not written); the approval page does not show it, and better spoken versions of the five sentences were lost with it. Fault in Script's part, Script repairs it. The owner was told BEFORE their yes; a yes counts only if it came after that.
  25. **$4 per sprint (the owner to the coordinator, 1 Jan 02:05):** done, pull request 167 (branch `feat/limit-per-sprint`, `work/platform-chat-yes`); the coordinator merges, not before test video 3 is finished. Merging changes nothing yet: the rule begins when somebody writes the owner's message down with `vp spend new-sprint` (the message is valid for 24 hours, until 2 Jan 02:05; later the owner must say it again). Tried on a copy of the real record: sprint 1 holds $0.17 (video 3 so far). `first_video/preflight.py` names the sprint already.
  - **Still to do before video 3:** the coordinator says when the last branch is in (still out: Script's `dd4883f`, Editing's look; then main stays still). Then: `work\platform` to the newest main (it still stands on `36c4f71`); the whole free rehearsal with `-NewScript -ProfileFile video3_profile.yaml` on exactly that main (the answers in `picture_answers.py` now fit Visuals' `bc09d64`: `wrong_use`, `words_visible`, `keep_from`/`keep_to`, pictures that change places; tried against the real questions as functions. First run: `-OnlyPictures` in `work\platform-made`, a local trial merge `4a42d8b` of `7e2735f`, `bc09d64` and main `c19bd10`, never pushed; log `rehearsal_made.log`. First run failed before any question: the main profile refuses the made pictures as a fixture (`validate_profile`), so with Visuals' branch no video could start. Proposed repair: `roles\platform\made_pictures_profile.patch`, taken over by Visuals in pull request 158, `1069f23`; on 158 joined with main `1c08bcb` (`04b6697`) the run failed once through equal texts in my answers (repaired) and then **passed**: 8 orders, 7 pictures, 10 cents, nothing paid twice. With $1.20 no second try of a picture is possible, the voice's part is kept back (82 cents), so the rehearsal now begins with $2.00; that run goes to `rehearsal_made_second_try.log`. Not seen in any run yet: pictures that change places, which comes only after the voice); start sheet; the owner's "run the test". The start check wants 144 cents free with made pictures (120 + 24), so the owner should name $2.00.
- **TEST VIDEO 2 IS FINISHED (31 Dec 16:54). DO NOT START OR CONTINUE IT AGAIN.** Main `36c4f71` (with 152 stars and 153 pace check). Job `job_74ace8079920`, state `delivered_dry_run`, folder `runs\test-video-2\20261231-142758`, films in `outputs`: `..._master.mp4` (1920x1080), `..._vertical.mp4` (1080x1920), 66.9 s, and the captions. A test, never publishable. **The owner has not scored it yet.**
  - **Money: 47 cents booked of the $2.00** (46 until the stop, 1 for title and text). OpenRouter really charged 18.2 cents (used 0.4164 to 0.5988); voice 13 booked, 361 credits. By step, booked/charged: research 3/2.18, script calls 11/0.72 ("Other" in the table), review 1/0.03, shot list 1/0.16, clips 14/13.24, voice 13/unknown, edit plan 1/0.04, last look 2/1.85, title 1/0.02, films and checks 0.
  - **Checks:** all passed; pace 1.87 (needs 1.75), 17 changes, longest picture 5.73 s, first change 3.27 s of 3.5 allowed. Voice listened to by the program, nothing marked.
  - **Marked weak by the last look:** shots 6 (phone close-up at "patients talk to a doctor"), 9 (laptop with English notes), 13 (German "DATENSCHUTZ"), 14 (login screen), 15 (privacy page, gavel). AI itself is seen in only 2 of 18 shots. Texts left out over faces: the list of skills in both cuts, the opening text in the upright one.
  - **Seen by me** (I cannot hear the voice): stars gone; captions readable; the list at 20 s ("AI / those starting new businesses") makes little sense; two cartoons; at "harvesting" the picture is a video-call cartoon; upright, a man at the whiteboard and an almost empty white table are cut badly.
  - **Test sheet** for the owner: `test_sheet\test_sheet.html` in the job folder, made with `film_sheet.py`; check it, then to the coordinator.
  - How it went on: `first_video\continue_after_trial.ps1` (needs a passed `continue_a_copy.py` on exactly the same main). For another stopped job use both again.
  - The picture step's key holds `C:\ProgramData\content-engine\shown-clips.jsonl` and the library keys: while a job is stopped, no other video may finish and no library key may change, or its pictures are chosen and paid again.
- **The owner's yes** of 31 Dec 14:26 ($2.00) was for test video 2 only, which is finished. Every new paid video needs a new one, typed in this chat.
- **Pipeline main is `36c4f71`** (133 to 153 merged). `work\platform` and `work\platform-length` are on it, clean, with `pypdf`.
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
