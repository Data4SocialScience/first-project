# Plan: speaking presenter

Presenter lead, 27 December 2026. **Version 2: brought in line with the owner's decisions 3, 12 and 13.** Sources and links: `RESEARCH_presenter.md`. State of the work: `roles/presenter/HANDOVER.md`.

## What I recommend
**Set up a presenter once. After that, each video only needs new lips, made in one GPU job.**

1. **Presenter set-up (once per person).** The client uploads a video of 1 to 3 minutes, or one photo. The system checks it. (The consent screen comes at launch; until then only people with recorded permission are used.) A photo is turned into a moving "base clip" of about 60 seconds. A person looks once and clicks OK. From then on both kinds are the same thing: an approved video of that person.
2. **New lips (every video).** We take the finished voice and render only the seconds in which the presenter is visible, all in one job, up to about 3 minutes.
3. **Automatic check, then hand-over to Editing.** A bad part is repaired once; if it is still bad, footage takes its place and the report says so.

**Models**

| Step | First choice | Fallback |
|---|---|---|
| Lips | **TBDub**, two-step version | LatentSync 1.6, which we know |
| Photo to moving person | LivePortrait, in our own private job | LongCat-Video-Avatar 1.6 |
| Finding the face | MediaPipe (built and compared) | YuNet |

**TBDub only becomes first choice if it wins a blind Urdu test against LatentSync.** If it loses, everything else in this plan still works with LatentSync.

## Why
- **It solves the InsightFace problem.** TBDub does not use it. For LatentSync and LivePortrait we replace it with MediaPipe.
- **2 to 3 minutes become possible.** Today every 45-second part is its own job with its own $1.80 approval, so 2.5 minutes needs $7.20 against a limit of $3.00 per video. One job for the whole video fits.
- **We stop paying for hidden seconds.** Today a mixed video gets lips for the whole voice track, also where footage covers the face (`pipeline.py`, about line 1756).
- **A photo costs almost the same as a video.** Services that build a talking photo anew each time cost $3 to $12 per minute.
- **Client photos stay in our private storage.** The public service is dropped.

**The December double face** appeared at 10.0 to 10.4 seconds, and the engine joins its pieces at 10.24. That is the likely cause, not proven. TBDub overlaps its pieces; the fallback gets an overlap too, with joins in pauses.

**Taken from others:** TBDub's lip step and face tracking, the MediaPipe swap from FasterLivePortrait, and "set up once, reuse" from commercial avatar products.

## How a video looks
- **Own video:** each appearance uses a different stretch of the recording, so movement does not repeat.
- **Photo:** best in appearances of 5 to 15 seconds. Alone for 3 minutes it repeats its movement, so I advise mixed videos.
- **Presenter only:** Editing changes the framing at sentence ends, which also hides joins.
- **Vertical:** needs a vertical or 4K recording for full quality. Otherwise the presenter goes in a panel, not an enlarged crop.

## How we will know that it works
- **Blind test:** the owner sees A and B without names, same person, same Urdu voice.
- **Never-seen test:** my own Test 3 is not approved. The one full video at the end ($1.00, arranged by the coordinator) is the first proof on new material. A wider test, with 3 people, 3 topics, Urdu and English, 16:9 and 9:16, needs a new decision before launch.
- **Automatic, on every video:** right length, one face in every frame, no jump at a join, mouth not blurrier than the source, and lip timing by SyncNet. SyncNet only warns until we have compared it with the owner's scores.
- **Free tests first:** the whole route runs offline with the existing simulator, including a crash halfway that must not cause a second payment.

## What I need, and what I give

| Area | I need | I give |
|---|---|---|
| Voice | Final WAV and start and end of every word (no zero lengths). Speed is fixed before lips are made | Nothing back; the sound is never changed |
| Script | Which scenes the presenter speaks. At least 4 seconds each | What the presenter can do (video or photo, formats) |
| **Editing** | **Exact presenter start and end times, after the voice and before lips are made** | One clip per appearance with 0.5 s extra on both sides, plus the position of the face, so captions and zooms avoid the mouth |
| Visuals | Footage for cut-aways, and a spare shot for each presenter scene | List of scenes that need the spare |
| Platform | Their two spend repairs (PR 56) merged first; my paid step uses them | Expected and highest cost before the job starts |
| App (later) | Upload and consent screens | The checks and plain reasons for refusal |

**Order: voice, then Editing's cut plan, then lips, then the final edit.** After lips are made, a cut can move by at most half a second without paying again.

My clips are 25 pictures per second; the pipeline makes 30. **Videos with a presenter are finished at 25**, which avoids small stutters. Editing agrees and offered to make the change in `edit_adapters.py`; the coordinator gives the turn.

## Steps

| # | Step | State | Paid? |
|---|---|---|---|
| 1 | Scores of TBDub against LatentSync looked up | done | No |
| 2 | Lips test ready: both models without InsightFace, in a new job beside the old route | built, tested offline | No |
| 3 | **Test 1: lips, Urdu.** The owner picks the winner without seeing the names | waits for permission, login, PR 56 and the coordinator's day | up to $3.00 |
| 4 | Presenter set-up with one look, for a video and for a photo; one job for many appearances | built, tested offline | No |
| 5 | **Test 2: photo** | waits for Test 1 and a person with permission | up to $4.00 |
| 6 | Connect it in `pipeline.py`: only the visible seconds, after Editing's cut plan | waits for a turn | No |
| 7 | Automatic checks after the lips, and footage in place of a bad part | after Test 1 | No |
| 8 | Consent check at upload, delete button, company account at Hugging Face | at launch (decision 13) | No |

## Cost
Estimates at $2.50 per GPU hour: LatentSync from our own earlier jobs (10.3 GPU seconds per second), TBDub from its makers' figure. About 8 minutes of start-up per job are included. Test 1 replaces them with real numbers.

| | TBDub | LatentSync, one job |
|---|---|---|
| Mixed video with 60 s of presenter | about $0.55 | about $0.80 |
| Presenter only, 2.5 minutes | about $0.85 | about $1.50 |
| **Per presenter-minute, long video** | **about $0.35** | **about $0.60** |
| Photo set-up, once per person | about $0.45 (LivePortrait) | same |

**Highest possible cost** is what the time limit allows and what is reserved: Test 1 is $1.00 + $1.42 = **$2.42**. **Paid tests: $7.00 at most** ($3.00 and $4.00), on days the coordinator gives. A test that reaches its amount stops.

## Consent and personal data
- **Where it goes:** this PC and our private Hugging Face storage. No public service. Today that storage is one personal account, so whoever has that login can see everything. Before launch it must be a company account with separate access per client.
- **The consent screen for clients comes at launch** (decision 13). Until then nothing is uploaded unless a recorded, signed permission covers exactly that file; the paid job refuses otherwise.
- **Deleting a presenter** removes the original, the base clip and the job copies, here and in the storage. GPU copies go 7 days after the video is finished.
- The AI label stays on every video with a presenter, and a paid job is never sent twice. The existing recovery is kept.

## What could go wrong

| Risk | What we do |
|---|---|
| TBDub is weak in Urdu (nobody has shown Urdu) | Test 1 decides; LatentSync stays ready |
| TBDub is new, with few users | Fixed version, own copy of code and weights |
| LatentSync gets worse without InsightFace, because it was built around it | Compare on the clip you scored 8.5, inside test 1 |
| Licence surprise | A list of every model with its licence; a lawyer reads it before launch. Open point: Google's MediaPipe download is a bundle and I confirmed the licence only for its main part |

## Rejected
- **A ready-made service** ($0.30 to $3 per minute): the client's face goes to another company, and we do not control changes. Good spare.
- **A new talking-photo video each time** (LongCat, InfiniteTalk, Kling): too expensive, and it redraws the person.
- **Only repairing today's route:** it would stay about twice as expensive, on a model nobody has updated since June 2025.

## What I am unsure about
- Whether TBDub handles Urdu sounds as well as LatentSync.
- Real speed on our GPU, so the cost table can be wrong by a factor of two. Even then it stays under $1.00.
- How natural a photo looks beyond about 15 seconds without a cut.

## Decided by the owner (27 December 2026)
1. Set up a presenter once, then reuse: **yes**, both routes now.
2. Test amounts: lips **$3.00**, photo **$4.00**. My Test 3 is **not** approved.
3. One look at set-up replaces the look per video: **yes**. Approval of script and final video stay.
4. Consent check: **at launch**. Until then only people with recorded permission.

**Still needed from the owner:** see `roles/presenter/reports/2026-12-27_lips-test-ready.md`.
