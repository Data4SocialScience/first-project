# Voice lead: plan

Read `E:\content-engine\coordination\roles\PLANNING_BRIEF.md` first. **Your area name is `voice`.** You own the spoken word: the voice itself, pronunciation, feeling, speed, and the exact time of every word. Every video needs this, with or without a presenter.

## Goal
The voice sounds like a real, engaging person in Urdu and in English, suits the audience and the type of video, and gives exact word times, so that cuts, captions and lips can follow it. It works on any script without a person correcting it.

## Learn from others
Look for the best existing voices and methods, open and commercial: natural Urdu speech, words that mix Urdu and English, numbers, names and dates, emotion and emphasis, exact word timing, and automatic checks of speech quality. Compare quality, cost, speed and licence. Today we use ElevenLabs. Keep it or suggest something better, with proof.

## Facts to save you time
- The pipeline uses ElevenLabs `eleven_v3` with one fixed voice, and gets the word times from it.
- Five English videos have a voice. The reviewer could not listen to it, so nobody has judged the quality yet. There is no finished Urdu video.
- The Urdu speaking speed is unclear: `config/targets.yaml` uses 12 characters per second, measured on one 10-second sample, while earlier notes say about 16. A wrong value makes scripts too long or too short, and has stopped runs.
- In December, some captions had zero length. Captions and cuts use your word times.
- A client may bring an own recording instead (`docs/SUPPLIED_NARRATION.md`).
- When a client's own face speaks, it is not decided whose voice it is. Copying a real voice needs that person's recorded consent.

## Where to look
- Your working copy: `E:\content-engine\work\voice`. Start with `AGENTS.md`, `docs/PROVIDERS.md`, `docs/SUPPLIED_NARRATION.md`, `docs/PROGRESS.md` and `src/vp/providers/elevenlabs.py`.
- `E:\content-engine\coordination\DECISIONS.md` and `reviews\ENGINEERING_REVIEW_2026-12-24.md`.
- The videos: https://drive.google.com/drive/folders/1ENXP7IODctCkl1u6Tl2njramzZ4X9uP4 (you may download these to a temporary folder).
- The test topic for everyone: "guide parents to encourage their children to do homework". Test your ideas on other topics too.
- The owner's example videos, when they arrive: `E:\content-engine\coordination\reference\EXAMPLE_VIDEOS.md`. Do not wait for them.

You cannot hear audio, so say how quality will really be judged: what the owner should listen to, and what a machine can measure.

## Must not break
A paid voice call is never sent twice. No real person's voice is copied without recorded consent. The checks for silence and loudness stay.
