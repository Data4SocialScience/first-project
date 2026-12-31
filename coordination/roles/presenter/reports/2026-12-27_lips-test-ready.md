# Presenter report: the lips test is ready, both routes are built

27 December 2026, Presenter lead. **Nothing was spent, uploaded or logged in. No model has run on a GPU.**

## Done
1. **Scores looked up.** They are in `plans/RESEARCH_presenter.md`. No published score covers Urdu, so your eyes decide. The test also asks about sharp teeth and a darker box around the face.
2. **The lips test is ready to start.** Both models run in a new job, without the non-commercial face finder. Highest possible cost: TBDub $1.00 + LatentSync $1.42 = **$2.42** of the $3.00.
3. **Both routes are built, free parts only:** presenter set-up with one look (video or photo), one job for all appearances of a video (up to 180 s), and the photo route in our own private job.
4. **Compared with the Editing and Voice plans:** no conflict. I added two things Editing asked for: half a second extra on both sides of each appearance, and the position of the face.

**Pull requests** (merge in this order)
- Platform's PR 56, the two spend repairs. My second pull request is built on it.
- Engine: https://github.com/Data4SocialScience/talking-avatar-engine/pull/5
- Pipeline: https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/61 (points at `main`)

## Proof
- Engine: all 274 tests pass, old ones included. After that run only two test packages were added to a list in `pyproject.toml`.
- Pipeline: 175 presenter, lipsync and spend tests pass, 12 are skipped by default. I ran 11 of those by hand: 5 pass, **6 fail, and the same 6 fail on unchanged main** (see Open).
- Set-up and planning also ran from the pipeline through the real engine on this PC: two appearances in one job, at most $0.80.
- "Never sent twice" is tested with a power cut before and after sending, a lost answer, and a changed file.
- The real commands refuse your Urdu test clip today, because no permission is recorded.
- LivePortrait made 12 pictures from its maker's sample photo on this PC, without the non-commercial face finder.
- The real code of TBDub and LatentSync ran through my job on this PC with a stand-in for the GPU model. Length and position were right.
- The old LatentSync route: no file of it is changed, and it keeps its own fixed version.

## Not tested
- **The GPU job itself.** The first paid run can still fail on something only that machine shows. Stopping early costs less, but the full $2.42 leaves only $0.58 for a second try.
- Quality, Urdu, speed and real cost. The numbers in the plan are estimates.
- The full pipeline test suite (25 minutes); it needs a turn.
- The new route is not connected to `pipeline.py`, so no video uses it yet.

## What I need from the owner

**1. Whose video.** The person in the 30-second Urdu clip you scored 8.5 (`long_source_30p72_25fps_768f.mp4`), and the person whose voice is on it (`long_audio_urdu_30p72_16k.wav`). I do not know who they are; the list on this PC says "pending". Please tell the coordinator the names. If the voice was made by a computer, say with which service.

**2. Written permission.** Since 28 December there is one paper for everything: `roles/presenter/PERMISSION_TO_SIGN.pdf`. Please use that one; the text below is the older version.

> I, [full name], allow [company name] to use the video and voice recordings of me named below to test and compare software that changes the lip movement to match other speech.
> Recordings: [file names and dates].
> The company may also make new videos from these recordings in which I appear to speak other texts, with [my voice / the computer voice named here], also for commercial use. **(Added on 28 December: needed for the test videos and for every later video. Leave it out if only the lips test is allowed.)**
> The recordings may be prepared on the company's computer and processed on rented computers of Hugging Face, in the company's private storage there. They will not be published or given to anyone else.
> The company deletes the copies at Hugging Face within [30] days after the test. I can withdraw this permission at any time by writing to [address]; the copies are then deleted.
> Date, place, signature.

For the photo test, replace the first sentence: "...to use my photo [and/or] the recording of my head movements to make and test a moving, speaking picture, **also for commercial videos**." This is not legal advice.

**3. Who records the 60 seconds** for the photo test: any adult who signs. Sitting, camera at eye level, even light, 1080p at 25 pictures per second. **Start with a closed mouth, looking into the camera, for 2 seconds.** Then 58 seconds of calm small head movements and normal blinking, without speaking, hands away from the face. One take. We also need one sharp photo of a person who signs; it may be the same person.

**4. Log in to Hugging Face: done on 28 December.** Everything that can be checked there for free is fine (details in the handover). What the step was: once, in this Windows account, with the account that owns our private storage (`razadeve`):

```powershell
& "E:\content-engine\work\avatar-engine\.venv\Scripts\hf.exe" auth login
```

It opens your browser or asks for a token from huggingface.co/settings/tokens. The token must be allowed to run Jobs and to read and write your storage. Never paste it in a chat. The account also needs at least $3.00 of credit.

## How the cost is counted
The test runs outside the normal video run, but not outside the count. My paid step first writes the **highest possible cost** into the shared spend record, and only then sends the job. If the record is missing, the stop switch is on, or too little is left today, nothing is sent. Each job also needs an approval file from you for exactly that job and amount. Afterwards someone reads the billing page and enters the real amount.

## Open
- **25 pictures per second:** agreed with Editing on 27 December. Editing made the change in https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/62 (not merged). It works for one presenter clip per video. The new route gives several, so Editing must extend the rule when PR 61 is connected.
- **`pipeline.py`:** I need a turn to connect the new route, after the lips test.
- **Six old tests of the proven route fail on main.** **Update: solved, the old route works. See `2026-12-27_old-route-check.md`.** They test pipeline and engine together, and are skipped unless two settings are given, so nobody saw it. Two stop because a test approval is no longer accepted without a stored approval package (since the approvals change). I have not found the cause of the other four, so **I cannot say whether the old route still works from start to finish through `vp run`**. It should be looked at before that route is used or connected.
- **Outside my task:** 42 old engine tests fail on this PC until `LIPSYNC_TEST_FFMPEG_DIR` points to our FFmpeg, because the code still names the previous Windows user.
