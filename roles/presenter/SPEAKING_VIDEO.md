# The first video with a speaking person: what is ready, what is missing

31 December 2026. One place for everything this video needs. It starts only after the normal test video 2 is good.

## What we need from the owner
| | What | Our proposal |
|---|---|---|
| 1 | **Which person speaks?** | Zeeshan (`zeeshan_aziz_32sec.mp4`): sharpest of the two men, natural hands, fits the man's voice (Amjid). Second choice: the man with glasses |
| 2 | **Watch the prepared clip once** (about 27 seconds, old lips, no sound) and say yes with a name | Ready since 23:40, path under "State" below |
| 3 | **A person's name for the licence check:** somebody opens the pages in `reports\2026-12-30_licence-tbdub.md` | Two minutes; the name goes into the settings file |
| 4 | **Is there enough credit at Hugging Face?** Only the owner can see the billing page | At least $1.00 |
| 5 | **The yes, typed in a lead's chat (the coordinator says which one).** It has to name the amount, the person, the upload and the other voice | "Run the test: the video with Zeeshan speaking, at most $2.10, of that at most $1.00 for the speaking person. He agrees to the upload to our private storage and to another voice." |

Number 5 comes last, on the day itself: it holds for 24 hours. The subject stays "the impact of AI on society", so it can be compared with videos 1 and 2, unless the owner names another one. Nothing can be published from it.

**The money:** in the free rehearsal that counts (main `b36d5bf`) the person was on screen six times, 22 of 65 seconds. The real engine calculated at most $0.75 for the lips; expected about half of that. The amount of $1.00 leaves room for up to about 48 seconds. The whole rehearsal booked $1.30 of the $2.10.

## Repairs that this video needed (not the owner's): all merged on 31 December, main `b36d5bf`
| Who | What | Pull request |
|---|---|---|
| Editing | A film whose lips are paid never pays them twice | 143 |
| Editing | No dissolve into the person (two faces over each other) | 143 |
| Presenter | The person does not cover the only picture of people or numbers | 141, 146 |
| Platform | The amount for the person in a yes from the chat; a stopped video takes a newer amount | 133 |

**The rehearsal that counts has passed (31 December, 07:25, main `b36d5bf`, new way of writing).** Log for `-Trial`: `reports\rehearsal_person_b36d5bf_zeeshan_new_way.log`; all four lines that the start script reads are in it. **It holds only while main is `b36d5bf`.** After any merge, once more: put `work\presenter` on the new main, then `uv run --no-project python E:/content-engine/coordination/tools/pc_turn.py presenter --alone -- bash E:/content-engine/coordination/roles/presenter/scripts/rehearsal_person.sh zeeshan new` (about 9 minutes).

**Platform has repaired the points about money: pipeline PR 133, merged on 31 December.** I read its code (30 December, 23:00) against our step and found no fault: the lips job is counted once although our step writes it twice, and what the person has used comes from `presenter_jobs`. The start scripts are repaired too (read on 31 December, not run): `start_new_after_yes.ps1` takes `-ProfileFile` and `-Presenter`; `run_first_video.ps1 -ContinueRun` lets the person's clip leave the PC only when the stopped job shows the same person and the amount names a part for them.

## What is ready
Folder `E:\content-engine\work\avatar-engine\private\speaking-video` (ignored by git):
- `sources\zeeshan-2.4-to-28.6.mp4`: the recording from second 2.4 to 28.6, 26.2 s. Before it a hand is at the mouth; just after it a finger touches the chin. (`zeeshan-from-2.4.mp4` is the longer first cut; it passed the free check at 22:07 with no problem and fills the upright picture.) `sources\glasses-first-60.mp4`: the second choice.
- `settings.json`: TBDub, licence facts; `checked_by` is empty on purpose, so nothing can start before a person's name is in it.
- `profile.yaml`: the settings of the video.
- `people\zeeshan\consents\owner_word.json`: `WAITING_FOR_THE_OWNER`. After the yes: the owner's words, name, date, place, `person_agreed: true`, status `OWNER_SAID_YES`.
- After the look: `uv run python -m vp.adapters.lipsync_presenters approve zeeshan --settings ...\settings.json --by "NAME" --seen FINGERPRINT` (fingerprint in `setup_zeeshan_2.log`).

Free rehearsal of the whole video with the real person: `scripts\rehearsal_person.py` (started by `rehearsal_person.sh`). Only the lips job is a stand-in that gives back the old lips.

## The start (after the owner's yes and the coordinator's go)
1. Name for the licence check into `settings.json`; the owner's look (`approve`); the owner's words into `owner_word.json`.
2. A new rehearsal on exactly the main of that day, done for `b36d5bf`, again if main has moved; its log `reports\rehearsal_person_<commit>_zeeshan.log` (`..._zeeshan_new_way.log` in the new way) must have the lines `CODE <full commit>`, `OWN SENTENCE 9:16`, `WRITING old` or `WRITING new`, and `1 passed in`. Platform's start script reads them. Test video 2 waits for the new way of writing, so this video is most likely made in it too: then `rehearsal_person.sh zeeshan new`.
3. Platform starts: `start_new_after_yes.ps1 -Name test-video-3 -ProfileFile <our profile.yaml> -Amount 2.10 -Presenter 1.00 -Trial <the log> ...`, in the new way of writing also `-NewScript`; rehearsal and start must use the same way. Its free checks also ask our `Person.check`.

The recording runs 5 % slower in the prepared clip, on purpose: repeated pictures are taken out (8 % is the limit that is not noticed).

## State
- 30 December: the man with glasses has been checked too: problems none, fills the upright picture: yes.
- **Free rehearsal of the whole video, 30 December 22:35 to 22:48, main `cc6e9bf`: both films were made**, wide and upright, 61.3 s, all checks of the pipeline passed. The real engine checked the permission, cut the clip and calculated the cost; the lips are still the old ones. Looked at in stills every half second (wide) and every second (upright): whole face, captions below it, the list beside him, no black, colours unchanged. Four planned dissolves of 0.3 s into the person show two faces over each other for a moment, in both films; Editing has it as a task. The films do not go to the owner: lips and voice are not real. Not looked at: moving, at full speed.
- **The log says failed, not passed:** after the films were ready, my own last look used a wrong field name. Repaired and tested on the kept film plan, not yet in a whole run. So this log does not count for the start; the last rehearsal on the main of that day has to pass anyway.
- Pictures during their own sentence: 78 % (alarm below 75 %); Editing's second timing repair is on its way.
- Films: `runs\rehearsal-person-cc6e9bf-zeeshan`. Log: `reports\rehearsal_person_cc6e9bf_zeeshan.log`. It used the first, longer cut of Zeeshan.
- **Zeeshan's shorter cut passed the free check (30 December, 23:40):** no problems, 27.7 s, fills the upright picture; looked at in five stills a second, no hand near mouth or chin. This is the clip for the owner's look:
  `E:\content-engine\work\avatar-engine\private\speaking-video\people\zeeshan\base-0fe7c1dd27ad\base.mp4`
  Fingerprint for `approve`: `ca40a34e5a688deadbfe5a5eb1a5f3c04d9275cec9137076165092f1728bb986`. Sent to the coordinator; waits for the owner's yes with a name.
- **New way of writing (31 December, 00:40):** `rehearsal_person.sh` can rehearse it (second word `new`); parts tested, no whole run yet. Our step places the person by the shot plan, not by the script's `on_camera`, so Platform's made-up answers need no change.
- **The person leaves people and numbers visible (asked for by the coordinator, 31 December):** when the person's shot is the only picture of a sentence whose note names people or a number, the person takes another shot of the same thought. First and last appearance never move, the number of appearances never changes, without notes nothing changes. PR 141, merged. New test over all 4,096 arrangements of notes: always six appearances, so at least 12 seconds, and at most $0.92 of the $1.00 in the news style with shots up to 6 seconds. Tried on the plan of Platform's new-way trial: one of six appearances moves by one shot (farmer's son), 21.1 to 22.1 seconds on screen. Corrected: my first report said three sentences were covered; that came from a guessed division, in the real plan it was one.
- Before the rehearsal: put `work\presenter` on the main of that day.
- **The last rehearsal counts the appearances (asked for by the coordinator, 31 December):** the person may now stand in a medium shot, and the edit drops medium shots when the voice is much shorter than planned. `rehearsal_person.py` writes `APPEARANCES planned N in the edit M lost [...]` and stops before the lips when more than one is lost. Tried on the kept film plan: 6 of 6; one taken out goes on, two taken out stops. Not covered: the paid video itself has no such stop, and its real voice can have another length than the made-up one. Then the lips cost less, but the person is seen less often.
- **Rehearsal of 31 December, 06:04 (`reports\rehearsal_person_5c3a8ce_zeeshan_new_way.log`, films in `runs\rehearsal-person-5c3a8ce-zeeshan-new-way`):** ended without an error, 64.5 s. Appearances: 6 planned, 6 in the edit, 6 in both films, none lost; 20.3 s on screen, 24.4 s paid with the reserve, lips at most $0.71; booked $1.26 of $2.10. Pictures with their own words 91 %. Stills every half second (wide) and every second (upright), and every picture around the ten cuts of the person: face whole, captions below it, no fade over the face any more. Not watched moving.
- **Fault it found, ours:** the poor farmer's sentence had one picture, and the person stood in front of it. The rule went through the thoughts once from front to back; the free shot was blocked by the next appearance, which itself moved a moment later. Repaired: all places are chosen together, first with the fewest hidden sentences, then with the fewest moves. On the same shot plan the person now goes from scene 4 to scene 6, still six. Tests: this saved plan, and 4,000 plans against every possible choice. Keep both films of this rehearsal (coordinator).
- **This log cannot be used for the start:** the line `1 passed in` is missing, because `-q` stood there twice (the test itself passed: exit 0); and the count was not printed, because `vp` swallows the normal output (the check itself ran; the numbers above come from the kept plans). Both repaired in `rehearsal_person.sh` and `.py`.
- **Rehearsal of 31 December, 07:25, passed (`runs\rehearsal-person-b36d5bf-zeeshan-new-way`):** 6 appearances planned, 6 in the edit, 6 in both films; 22.1 of 64.5 s; lips at most $0.75; booked $1.30; pictures with their own words 91 %. Stills of both films and the pictures around the ten cuts of the person looked at: face whole, captions below it, no fade over it. The person no longer covers the farmer's picture (seconds 6.1 to 8.9). The clip shown there is a stand-in from the test library (a medical office), so whether a real farmer is found, only a paid video shows. His sentence begins at 3.2 s; until 6.1 s the third picture of the opening still stands there (Editing's timing). In the upright film the list "offices, factories" is left out, because every place would cover a face. Not watched moving.
