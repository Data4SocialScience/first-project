# Presenter lead: plan

Read `E:\content-engine\coordination\roles\PLANNING_BRIEF.md` first. **Your area name is `presenter`.** You own the speaking person on screen, including the avatar engine. The Voice lead gives you the finished speech and the time of every word.

## Goal
A client can have a believable person on screen speak the finished voice track, in Urdu or English, in two ways:
1. **From the client's own earlier video:** the lips are matched to the new speech.
2. **From one still image:** the picture becomes a talking presenter.

It works for a whole video of 2 to 3 minutes, and for a mixed video where the presenter speaks, the picture cuts away to footage, and the presenter comes back.

## Learn from others
Look for the best existing lip-sync and talking-photo models, open and commercial, and for the best ways to run them reliably and cheaply. Compare quality, Urdu, speed, cost and licence. Today we use LatentSync for lips and LivePortrait for still images. Keep them or suggest better ones, with proof.

## Facts to save you time
- **Own video:** LatentSync 1.6 works in the engine on rented GPUs, in parts of at most 45 seconds. It has never been part of a finished video.
- **Still image:** one 20.7-second demo that reused an older face animation. A new photo is unreliable, and that step sends the photo to a public service we do not control. That is not acceptable for clients.
- One Urdu clip was made on 17 December (28.6 s). Problems seen: a ghosted double face where two parts join, a blurred mouth, and bad cuts in vertical video.
- Cost: about $0.61 to $0.84 per presenter-minute in good tests, $3.90 in December. The target is at most $1.00, later $0.60.
- Today's spending limits allow one paid presenter part per video, so 2 to 3 minutes is not possible yet.
- **InsightFace `buffalo_l`, used in the presenter step, is not allowed for commercial use.** This must be solved.
- The developer has fixes for some December problems, but they are not on this PC. Plan without them.

## Where to look
- Engine: `E:\content-engine\work\avatar-engine`. Start with `README.md` and `AGENTS.md`.
- Pipeline, your own copy: `E:\content-engine\work\presenter`. Start with `docs/LIPSYNC_INTEGRATION.md`, `docs/PORTRAIT_PRESENTER_TOP.md` and `src/vp/adapters/`.
- `E:\content-engine\coordination\DECISIONS.md`, `reviews\ENGINEERING_REVIEW_2026-12-24.md` and `reference\ADAPTER_REQUIREMENTS.md`.
- Older research and tests: `E:\content-engine\archive\documents` and `E:\content-engine\archive\avatar_screen` (20 GB, so look only for what you need). They are old, so check before you rely on them.
- The test topic for everyone: "guide parents to encourage their children to do homework".
- The owner's example videos, when they arrive: `E:\content-engine\coordination\reference\EXAMPLE_VIDEOS.md`. Do not wait for them.

## Must not break
Only people who have given recorded consent. Presenter pictures and videos are personal data: say where they go and who can see them. The label for AI-made content stays. A paid job is never sent twice.
