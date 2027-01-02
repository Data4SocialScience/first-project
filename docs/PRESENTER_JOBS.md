# Presenter: set up once, new lips per video

Status 2 Jan 2027: built, connected to `vp run` and tested offline. On a rented computer have run: the
lips job (three clips, 41 s of speech) and the photo job with both models. A paid whole video has not.
The proven route in `LIPSYNC_INTEGRATION.md` keeps working beside it (`avatar: lipsync_avatar`).

## Flow

1. **Set-up, once per person** (`vp.adapters.lipsync_presenters`)
   - Own video: `Presenter(library, id).set_up(engine, video, route="video")`.
   - Photo: `plan_photo(...)`, one paid job, then `set_up(engine, result, route="photo")`.
   - A person watches the base clip once: `approve(by=..., seen_sha256=...)`. Software never calls it.
     For private tests the coordinator's look is enough (`private_test=True`); it opens no other video.
2. **Per video:** `plan_video(...)` cuts all appearances and writes one plan per paid job (at most
   180 s of speech, each appearance at most 60 s, longer ones cut at a real pause). Each clip has up
   to 12 pictures extra on both sides, and the plan gives `face_area` for captions and zooms.
3. **Paid job** (`vp.adapters.lipsync_jobs`): `check`, `start`, `status`, `fetch`, `settle`,
   and `not-sent` after a stop just before sending.
4. Parts that a stopped job did not deliver: `plan_again(...)`, once, with a new approval.

## Prepare a person (free, on this PC)

```powershell
uv run python -m vp.adapters.lipsync_presenters video NAME --settings SETTINGS.json --video RECORDING.mp4
```

The check takes minutes, on a busy PC much longer (limit 3 hours). It takes out repeated pictures and
brings the recording to 25 pictures a second without jumps.

It prints problems, the clip to `watch` and its fingerprint (`seen`). The owner watches the clip and
says yes; then: `approve NAME --settings SETTINGS.json --by "THEIR NAME" --seen FINGERPRINT`.
For a private test: `--private-test` instead of a name.

From a photo: `photo NAME --photo P --movement M` checks both and plans one paid job for
`lipsync_jobs`. After it, `photo-result NAME --clip CLIP --photo P --movement M` prepares the person;
then the same look and `approve`. This is done once for a photo; after that every video names the person.

Two models can make the photo move (`photo_model` in the settings):

- `wan-animate-2`, the usual one since 2 January 2027 (the owner about its first film: "the overall look
  is far better than the old model"). Shoulders and hands move as well. It sees the whole recording, so
  `photo` cuts the recording to the framing of the photo first, at most 25.6 s in whole pieces of the model.
  `--words` says in Chinese what the photo shows; without it the words are "the same as in the picture".
  The face takes over the expression of the recording, so a friendly recording gives a friendly person.
  Its computer costs $2.75 an hour (`photo_hourly_usd`). The settings also need `photo_model_licence`.
- `liveportrait`: moves only the head. `photo-result` then takes only head and neck from the clip and
  clothes and shoulders from the photo, so they stand still. Where that does not fit (long hair over the
  coat), `still_body` says why and the clip stays as the job made it.

For a wide video take a photo with the whole shoulders and wall on both sides. A narrow portrait gets
blurred sides in a wide picture.

From every lips job, `fetch` keeps only the lower face; everything else is the person's own clip.

## Inside `vp run` (`avatar: presenter_person` in the profile)

The brief says who speaks: `presenter: footage` (or `photo`) and
`lipsync: {settings: SETTINGS.json, presenter: NAME}`.

1. Before the script is made: the person is set up and was looked at, the permissions cover their
   face and the voice in new videos, the licence check of the lips model is there, the engine is
   the pinned one. Before footage and voice: the owner's spend file names the presenter's amount.
2. After the shot plan, fixed rules mark the scenes with the person: the start of each thought and
   the last words. Never two in a row, never a medium shot or a number card.
   When that shot is the only picture of a sentence whose note names people or a number, the
   person takes another shot of the same thought, then also a medium one.
3. After the edit plan, one job makes the lips for exactly those seconds, plus half a second on both
   sides. The result is one track as long as the video, black where the person is hidden. Its record
   holds `face_area`, for a layout with the person on one side. A clip that is long enough only runs
   forwards, because a hand that gestures backwards looks wrong. The check
   on the finished file stops a video in which black would show. Split screen
   (`portrait_presenter_top`) needs the whole talk.
4. A scene with the person may step closer once; the head stays in the picture. In the vertical
   version the person fills the picture when their face is in the middle of the recording and the
   mouth is in the upper half; otherwise they stay small on a blurred ground. The set-up command
   says which (`fills_vertical`).
5. A job that was sent is never sent again; a resumed video only fetches its clips.
6. A video pays for its lips once. Before they are paid, the pipeline notes the edit plan they are
   made for (`checkpoints/JOB.lips.json`). Once they are sent, the video keeps that plan, also after
   a stop, with a newer planner, after another approved video, or when the owner asks for other
   pictures. Only a certain fault makes a new plan: another voice, other scenes, another length, or
   pictures away from their words. If that plan needs other seconds of the person, the video stops
   with what was paid and what new lips would cost. Buying them is the owner's decision; there is no
   switch for it yet.

`SETTINGS.json` has the fields of `CONFIG.json` below and also `library` (folder of the presenters),
`hourly_usd` and `model_licence: {licence, evidence, checked_by}`. Only a video marked as a test
runs without `checked_by`; the rights record then says that no person has checked the licence.

The lips model is TBDub: the owner chose it in a blind test on 30 Dec 2026, three clips of three.
`"model": "latentsync"` takes the other one, only when it is written there; then `model_licence` must
be about that model. Its files carry no colour label, so some players show the skin too pink.

Permissions lie in `library/NAME/consents/*.json`, in the engine's form with the purpose
`own-videos`, and also `covers_new_videos: true`, `commercial_use: true` and `voice_ids: [...]`.
Write these only after reading the signed paper. For a photo, the person in the photo and the person
whose head movement is used must both have signed.

In the test phase the owner's "run the test" is enough (owner's decision 19). It is recorded as the
owner's word (`presenter-owner-word-1`, `signed_paper: false`), never as a signature, for:

- a private test outside `vp run`: purpose `lips-test` or `photo-test`;
- a video marked as a test: purpose `test-video`, also with `covers_new_videos: true` and
  `voice_ids: [...]`. The mark in the shared spend record decides, and such a video can never be
  published. The rights record says `owner_word`, not cleared.

For the same tests, material that the owner gave needs no question to the person (owner's decision,
31 Dec 2026). The record is `presenter-test-material-1` with `status: "GIVEN_BY_OWNER"`,
`person_agreed: "NOT_ASKED"`, `signed_paper: false`, `shows_a_child: false`, `material` and the
owner's words. A record that claims an agreement nobody gave is refused.

Every real video is refused before the script, and again in the final rights check. The same happens
when the spend record is missing or cannot be read.

The spend file `run_approvals/JOB.json` needs `presenter_max_minor`: the cents of the whole amount
(`max_budget_minor`) that the presenter may use. Without it no presenter is made. The highest cost
counts under the video's own ledger entry until someone settles it: `vp ledger settle JOB ENTRY ...`.

For a test video this part comes from the owner's amount: typed in a terminal, or written down from
their message in the chat. Then both figures must stand in their words, and the part must be at
least $0.75, the smallest job:

```powershell
uv run vp spend test-budget --amount 2.10 --presenter 1.00 --chat-words "<the message, word for word>" --chat-time <2026-12-31T10:00:00+05:00> --recorded-by "Platform lead"
```

The shared spend record counts the part once for all test videos together, in the same locked step
as the whole amount. A stopped video goes on with a newer amount when that names a part for the
person too: what it has counted for them stays counted, and the rest of the new part comes on top.
When its lips are paid already, a newer amount without a part is enough, and no new lips are paid.

## Before a paid job starts, all of this must be true

- The engine is the pinned, unchanged version (`config/presenter_engine.json`).
- `VP_NETWORK_POLICY=allow_listed` and `VP_ALLOW_OWNER_MEDIA_EGRESS=1`.
- A confirmed consent record covers every face and voice file, for this purpose and account.
- Outside `vp run`: `run_approvals/presenter_<first 24 signs of the plan>.json` is written by the owner for exactly
  this plan and its highest cost. `check` prints what it must contain. It needs `expires_at`.
  A private test (`lips-test`, `photo-test`) needs no name: `approved_by: "the owner, in the chat"` and
  `chat_yes: {words, said_at, recorded_by, amount_minor}`. The words hold "run the test" and one
  amount, count for 24 hours, and cover all jobs of that sentence together.
- The shared spend record exists, the kill switch is off, and today has enough left.

## Money

The highest possible cost is counted in the shared spend record (`vp spend status`) before the job is sent, although the job
runs outside `vp run`. It keeps counting until someone reads the billing page:

```powershell
uv run python -m vp.adapters.lipsync_jobs settle PLAN.json --config CONFIG.json --charged-cents 44 --by "NAME" --evidence "billing page: $0.44"
```

A job that was sent is never sent again. After a crash or a lost answer, `start` only looks for it.
If it cannot be found, it stops with `UNKNOWN_OUTCOME`: look at the Hugging Face jobs page. When the
job certainly never existed, the engine command `close-unsent` records who saw that, then `settle`.
A job that was counted but not sent can start again, and then counts on that day, or be given back:
`vp spend release presenter:<plan fingerprint> --by NAME --reason WHY`.

If `vp spend release` says the job is SUBMITTED although the program stopped before sending, run

```powershell
uv run python -m vp.adapters.lipsync_jobs not-sent PLAN.json --config CONFIG.json
```

It is free. It refuses when the engine's mark exists, when the job is on the Hugging Face jobs page,
or when it cannot look there. Otherwise it closes the way for this upload, corrects the spend record,
and prints the `vp spend release` command. A later `start` prepares and counts the job again.

`CONFIG.json` (keep it out of git): `{"engine": FOLDER, "python": ITS_PYTHON, "account": NAME, "bucket": NAME, "state": FOLDER}`
