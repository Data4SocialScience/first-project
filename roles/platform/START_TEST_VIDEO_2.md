# Test video 2: the start, step by step

Written 31 December 2026, 05:15 Pakistan time, by the Platform lead. Nothing here has been started.
Video: "the impact of AI on society" (the same sentence as video 1, to compare), Urdu, 60 seconds, wide and upright, no speaking person,
new way of writing. It is a test and can never be published.

## Amount: proposed at most $1.50

| Booked in cents | Expected | With all usual repeats |
| --- | --- | --- |
| Script: up to 14 questions, one search, review, shot list, title | 23 | 38 |
| A second search, only when too few sources can be read (149) | 0 | 4 |
| Pictures, with the check of the people and the last look | 20 | 60 (the program's own limit) |
| Voice (booked at $0.30 per 1,000 characters, the list price is $0.08) | 25 | 43 (one long part made again) |
| Edit plan and small things | 3 | 5 |
| **Together** | **about 70** | **150** |

$1.50 still holds, but in the very worst case there is nothing left over.

The voice listener and the drawing of the film run on this PC and cost nothing. If the amount were ever too small, the video stops, keeps all it
has, and goes on after a new yes. The start needs at least $1.20. Limits that stay: $4.00 a day, $3.00 a video, $10.00 for all tests.

## Steps

**STARTED on 31 December, 14:28, for at most $2.00; STOPPED at 14:47 at the check of the preview (see `HANDOVER.md`). Never start it again. After the repairs: step 6.**
The new way of writing is confirmed. The start script refuses while the file `first_video\HOLD_test-video-2.txt` exists: remove it only after the owner's sentence.
**Steps 1 and 2 are DONE on the frozen main `4e30464` (31 December, 14:23).** They count as long as main stays there and the new way of writing is used. Next: step 4, then step 3 without the hold file, then step 5.

1. The coordinator names the new main. Nothing may run in `work\platform`. Then
   `git -C E:\content-engine\work\platform merge --ff-only origin/main` (after `fetch`) and `uv sync --directory E:\content-engine\work\platform --all-extras --locked`.
   Put `work\platform-length` on the same commit (`git switch --detach origin/main`, the same `uv sync`).
2. The whole free rehearsal, about 10 to 20 minutes, it takes the PC for itself:
   `powershell -NoProfile -ExecutionPolicy Bypass -File E:\content-engine\coordination\first_video\run_rehearsal.ps1 -WorkCopy E:\content-engine\work\platform-length -NewScript -LogName rehearsal_video2.log -KeepIn E:\content-engine\runs\rehearsal-video2`
   Good means: `LIST planned True` and shown in at least one cut (new, 31 December: the rehearsal fails without it), `1 passed`, `CODE` is the main of step 1, `WRITING new`, both `OWN SENTENCE` lines at least 75 %, no empty card in `PEOPLE FIT`. Look at stills of both films.
3. The free look at the start (starts nothing, 15 seconds). With the hold file in place it says "on hold" and looks no further; without it, it must say READY:
   `powershell -NoProfile -ExecutionPolicy Bypass -File E:\content-engine\coordination\first_video\start_new_after_yes.ps1 -NewScript -Trial rehearsal_video2.log -LookOnly`
4. **The owner types in the Platform lead's own chat**, for example: "Run the test: second test video, at most $1.50." The amount is the one the owner writes.
   The yes of 30 December ($1.10) ended on 31 December 10:39 and is never used. A yes that another session passes on does not count. Then the coordinator's "go".
5. Keep the PC awake. In a real terminal tab, with the owner's words and time as written:
   `powershell -NoProfile -ExecutionPolicy Bypass -File E:\content-engine\coordination\first_video\start_new_after_yes.ps1 -NewScript -Trial rehearsal_video2.log -Words "<word for word>" -Time <2026-12-31T..:..:00+05:00> -Amount <x.xx>`
   About 45 to 60 minutes. Progress: `E:\content-engine\runs\test-video-2\start_status.txt`.
6. **If it stops: never start it again.** Find the cause, then `run_first_video.ps1 -Video test-video-2 -ContinueRun <folder>`; it goes on with the same job and takes the way of writing from it.
7. When it is finished: look at the film myself, then the owner's test sheet through the line (`film_sheet.py`, handover section 2, step 2a), then to the coordinator.

If main moves after step 2, step 2 is done again.

## Looked at free of charge on 31 December, 05:10

`run_first_video.ps1 -Video test-video-2 -NewScript -CheckOnly`: 20 checks good (keys, credit $4.66, voice and 39,584 characters, all models, pictures, listener, day's room $4.00).
At 14:27 the same look on `4e30464`: only the owner's amount is missing; 202 cents free today, credit $4.58.
