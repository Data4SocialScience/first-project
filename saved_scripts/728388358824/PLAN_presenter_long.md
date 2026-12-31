# Plan: speaking presenter

Presenter lead, 26 December 2026. Version 1, for the owner. Sources and links: `RESEARCH_presenter.md`.

## What I recommend
**Set up a presenter once. After that, each video only needs new lips, made in one GPU job.**

1. **Presenter set-up (once per person).** The client uploads a video of 1 to 5 minutes, or one photo, and gives consent. The system checks it. A photo is turned into a moving "base clip" of about 60 seconds. A person looks once and clicks OK. From then on both kinds are the same thing: an approved video of that person.
2. **New lips (every video).** We take the finished voice and render only the seconds in which the presenter is visible, all in one job, up to about 3 minutes.
3. **Automatic check, then hand-over to Editing.** A bad part is repaired once; if it is still bad, footage takes its place and the report says so.

**Models**

| Step | First choice | Fallback |
|---|---|---|
| Lips | **TBDub**, two-step version | LatentSync 1.6, which we know |
| Photo to moving person | LivePortrait, in our own private job | LongCat-Video-Avatar 1.6 |
| Finding the face | MediaPipe | YuNet |

**TBDub only becomes first choice if it wins a blind Urdu test against LatentSync.** If it loses, everything else in this plan still works with LatentSync.

## Why
- **It solves the InsightFace problem.** TBDub does not use it. For LatentSync and LivePortrait we replace it with MediaPipe.
- **2 to 3 minutes become possible.** Today every 45-second part is its own job with its own $1.80 approval, so 2.5 minutes needs $7.20 against a limit of $3.00 per video. One job for the whole video fits.
- **We stop paying for hidden seconds.** Today a mixed video gets lips for the whole voice track, also where footage covers the face (`pipeline.py`, about line 1756).
- **A photo costs almost the same as a video.** Services that build a talking photo anew each time cost $3 to $12 per minute.
- **Client photos stay in our private storage.** The public service is dropped.

**About the December problems.** The ghosted face appeared at 10.0 to 10.4 seconds. The engine joins its pieces at exactly 10.24 seconds, and each piece starts with no memory of the one before. That is my likely cause, not proven, because the clip is not on this PC. TBDub overlaps its pieces. The fallback gets an overlap too, with every join placed in a pause.

**Taken from others:** TBDub's lip step and face tracking, the MediaPipe swap from FasterLivePortrait, and "set up once, reuse" from commercial avatar products.

## How a video looks
- **Own video:** each appearance uses a different stretch of the client's recording, so movement does not repeat. Never played backwards while visible.
- **Photo:** short appearances of 5 to 15 seconds look best. A photo presenter alone for 3 minutes repeats its movement, so I advise mixed videos for photos.
- **Presenter only:** Editing changes the framing (closer, wider) at sentence ends. That keeps it lively and hides joins.
- **Vertical:** a vertical or 4K recording gives full quality. From a normal landscape recording the presenter goes in a panel, not an enlarged crop.

## How we will know that it works
- **Blind test:** the owner sees A and B without names, same person, same Urdu voice.
- **Never-seen test:** 3 people, 3 new topics, Urdu and English, 16:9 and 9:16, both routes. No settings changed between them. Goal: owner score 8/10 or more on each, and no visible join.
- **Automatic, on every video:** right length, one face in every frame, no jump at a join, mouth not blurrier than the source, and lip timing by SyncNet. SyncNet only warns until we have compared it with the owner's scores.
- **Free tests first:** the whole route runs offline with the existing simulator, including a crash halfway that must not cause a second payment.

## What I need, and what I give

| Area | I need | I give |
|---|---|---|
| Voice | Final WAV and start and end of every word (no zero lengths). Speed is fixed before lips are made | Nothing back; the sound is never changed |
| Script | Which scenes the presenter speaks. At least 4 seconds each | What the presenter can do (video or photo, formats) |
| **Editing** | **Exact presenter start and end times, after the voice and before lips are made** | One clip per appearance with 0.5 s extra on both sides, plus the position of the face, so captions and zooms avoid the mouth |
| Visuals | Footage for cut-aways, and a spare shot for each presenter scene | List of scenes that need the spare |
| Platform | One spending reservation per video, sized by length | Expected and highest cost before the job starts |
| App (later) | Upload and consent screens | The checks and plain reasons for refusal |

**Order: voice, then Editing's cut plan, then lips, then the final edit.** After lips are made, a cut can move by at most half a second without paying again.

My clips are 25 pictures per second; the pipeline makes 30. I suggest that **videos with a presenter are finished at 25**, which avoids small stutters. Editing must agree.

## Steps

| # | Step | Main files | Paid? |
|---|---|---|---|
| 1 | Replace InsightFace with MediaPipe; new private GPU image with TBDub next to the old one, every version fixed | engine: new folder beside `production_canary/runtime`, `hf_worker.py`, `contract.py` | No |
| 2 | **Test 1: lips, Urdu.** The owner picks the winner | - | up to $3.00 |
| 3 | One job for many appearances, up to 3 minutes; joins in pauses with overlap | engine: `contract.py`, `media.py`, `hf_jobs.py`, `supervisor.py`; pipeline: `lipsync_batch.py`, `lipsync_avatar.py`, `lipsync_inputs.py` | No |
| 4 | Presenter set-up: upload check, consent gate, approval once, delete button | engine: `input_review.py`; pipeline: `presenter_review.py`, `lipsync_preparation.py`, `lipsync_rights.py` | No |
| 5 | Photo route in our own job. **Test 2** | engine: `run_static_photo.py`; pipeline: `lipsync_photo.py` | up to $4.00 |
| 6 | Render only visible seconds and hand over to Editing | `contracts/capabilities.py`, small part of `pipeline.py` | No |
| 7 | Automatic checks and fallback to footage | new file in the pipeline | No |
| 8 | **Test 3:** one presenter-only and one mixed video, homework topic | - | up to $3.00 |

- Steps 1 and 2 come first, because they decide the model. Steps 3 and 4 do not depend on the winner.
- `pipeline.py` is shared: step 6 waits its turn and is kept small.
- Today's static photo code moves only the lips on a frozen picture. Step 5 replaces it.

## Cost
Estimates from the published speeds and our own earlier jobs, at $2.50 per GPU hour. Test 1 replaces them with real numbers.

| | TBDub | LatentSync, one job |
|---|---|---|
| Mixed video with 60 s of presenter | about $0.35 | about $0.55 |
| Presenter only, 2.5 minutes | about $0.65 | about $1.20 |
| **Per presenter-minute, long video** | **about $0.25** | **about $0.50** |
| Photo set-up, once per person | $0.30 (LivePortrait) to about $2 (LongCat) | same |

**Paid tests: $10.00 at most in total** ($3.00, $4.00 and $3.00), on separate days because of the $4.00 daily limit. Nothing starts before #49 is merged, the spend record is started and you have approved each amount in writing. A test that reaches its amount stops.

## Consent and personal data
- **Where it goes:** this PC and our private Hugging Face storage. No public service. Today that storage is one personal account, so whoever has that login can see everything. Before launch it must be a company account with separate access per client.
- **Consent is checked before any upload, from step 4 on.** You postponed this to launch. I advise doing it now, because the code is open anyway.
- **Deleting a presenter** removes the original, the base clip and the job copies, here and in the storage. GPU copies go 7 days after the video is finished.
- The AI label stays on every video with a presenter, and a paid job is never sent twice. The existing recovery is kept.

## What could go wrong

| Risk | What we do |
|---|---|
| TBDub is weak in Urdu (nobody has shown Urdu) | Test 1 decides; LatentSync stays ready |
| TBDub is new, with few users | Fixed version, own copy of code and weights |
| LatentSync gets worse without InsightFace, because it was built around it | Compare on the clip you scored 8.5, inside test 1 |
| Poor client recordings | Refuse with a plain reason and a tip; it can never be sharper than the recording |
| Licence surprise | A list of every model with its licence; a lawyer reads it before launch. Open point: Google's MediaPipe download is a bundle and I confirmed the licence only for its main part |
| GPU provider is down | The job waits or footage takes over. A second provider comes later |

## Rejected
- **A ready-made service** ($0.30 to $3 per minute): the client's face goes to another company, and we do not control changes. Good spare.
- **A new talking-photo video each time** (LongCat, InfiniteTalk, Kling): too expensive, and it redraws the person.
- **Buying an InsightFace licence:** no public price, and there is a free legal replacement.
- **MuseTalk, Wav2Lip, FlashHead:** low face resolution, or licence problems.
- **Only repairing today's route:** it would stay about twice as expensive, on a model nobody has updated since June 2025.

## What I am unsure about
- Whether TBDub handles Urdu sounds as well as LatentSync.
- Real speed on our GPU, so the cost table can be wrong by a factor of two. Even then it stays under $1.00.
- How natural a photo looks beyond about 15 seconds without a cut.

## Decisions for the owner
1. **Is "set up a presenter once, then reuse" right for your clients?** I recommend yes.
2. **Approve the test amounts,** $3.00 first? The other two can wait for its result.
3. **Who may be used in the tests?** I need a written yes from the person in the earlier Urdu test video; the consent list on this PC still says "pending". For test 2 we also need a person who records 60 seconds of calm head movement, with a yes for commercial use.
4. **May one look at set-up replace the look per video at the presenter's recording?** Your two approvals of script and final video stay as they are.
5. **Consent check now instead of at launch?** I recommend now.
