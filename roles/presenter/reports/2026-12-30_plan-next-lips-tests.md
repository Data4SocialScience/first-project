# Plan: what is not proven for TBDub yet

Written 30 December 2026. **Nothing here is sent or paid before the owner types "run the test" in the Presenter chat, with the amount.** Together at most **$2.26**; expected by calculation about $1.10.

| Not proven | How it is tested | Job |
|---|---|---|
| A whole minute with joined parts | The man with glasses speaks 78 s: the 58 s narration of test video 1 and the 20 s sample, both Amjid. The program itself cuts it into two parts at a pause, and the picture runs on over the cut | 1 |
| A hand at the mouth | The woman, 12 s around second 18, where her hand comes up to the mouth | 1 |
| Upright video, phone file, full beard | One new recording, 30 s used | 2 |
| Hand at the mouth, second person | In the same new recording | 2 |

## Job 1: with what we have
- About 90 s of speech. Time limit 31 minutes, **at most $1.46**, expected about $0.78.
- First free: prepare both clips, check them, look at stills. Needs no new recording. The people and the upload are the same as in the first test, but the owner must say yes again, because these are new pieces.

## Job 2: needs one recording from the owner
- 30 s of speech, upright. Time limit 15 minutes, **at most $0.80**, expected about $0.33.
- The recording: a man with a full beard, filmed upright with a normal phone, 60 to 90 s, original file from the phone (not sent through WhatsApp, that changes it). He looks into the camera, speaks calmly, and once lifts a hand to his mouth for two seconds. Good light, quiet background. He must agree to the upload and to another voice.
- An upright video cannot run in the same job as job 1, because one job has one picture shape.
- If there is no such person: any person upright from a phone; the beard stays unproven then.

## How it is judged
1. Free, by us: length, shift in time, colour and light at the edges, the joint picture by picture, stills at the hand and the beard.
2. The owner answers one test sheet (`coordination\tools\test_sheet`), about 6 minutes, sent through the coordinator. See below.
3. **If the hand spoils the lips,** our check of a recording gets a warning for it (free work). If the beard fails, we say so before a client sends a recording.

## The test sheet
One sheet when both jobs are there (or one after job 1, if the phone recording takes long). Each clip has its own questions. Only TBDub runs, so there is no A and B here. When two versions are compared again, `scripts\make_pairs.py` mixes them, never one model on the same letter every time.

| Question, for each clip | Answers | What we do with it (fixed before sending) |
|---|---|---|
| Is the outline of the lips clear? | Yes / Partly / No | "No": recordings with such small or soft faces are refused or warned about |
| Do the lips move like a real person's? | Yes / Sometimes robotic / No | Not "Yes" on two clips: no client video before a repair |
| Do lips or face flicker? | No / Once or twice / Often | "Often": stop, look for the cause before test video 2 |
| Do the teeth look real? | Yes / Too white / Blurred or strange | "Too white" on two clips: try to correct the brightness of the teeth, free |
| Do the lips fit the Urdu words? | Yes / Mostly / No | "No": measure the shift, and no whole video before it is solved |
| Only the long clip: does something jump or change in the middle? | No / Yes, about second … | "Yes" at the joint: cut parts only where footage covers it |
| Only the hand: does the mouth look right while the hand is near? | Yes / Partly / No | Not "Yes": the check of a recording warns about it |
| Only the beard: does the beard look real around the mouth? | Yes / Partly / No | "No": the client is told before recording |
| Only upright: does it look as good as the wide clips? | Yes / A little worse / Much worse | "Much worse": upright videos keep the person small until it is solved |
| Score, and would you publish it? | 1 to 10; Yes / After changes / No | Under 8: not used for clients |

## Order
Job 1 can go as soon as the engine repair (measured times, engine pull request 9) and the pipeline pull request are merged. Job 2 after the recording. One failure stops the plan; nothing is sent twice.
Later, not here: 180 s in one job, HDR, other languages, the photo job.
