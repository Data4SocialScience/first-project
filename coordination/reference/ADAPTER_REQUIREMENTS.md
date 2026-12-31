# Avatar adapter: what the pipeline requires

The content engine is the orchestrator, and the avatar engine (`talking-avatar-engine`) is a specialist service connected through an adapter. This file lists what the **pipeline side** requires. Check every integration pull request and milestone against it.

## 1. The boundary

- **Pipeline side:** `AvatarRequest` and `AvatarResult` in `src/vp/contracts/capabilities.py`, plus the adapter module.
- **Engine side:** `src/lipsync/pipeline_bridge.py` in the avatar repository (the avatar evaluator owns this).
- **The current gap.** As of 2026-11-10, `AvatarRequest` passes the whole `narration_ref` and a `duration_s`, with **no interval fields**. For multiple presenter scenes the adapter must pass the **exact narration slice**: start and end on the narration's own time base, and the audio segment's reference and SHA-256.
- **A contradiction to resolve:** `AvatarResult.audio_alignment_offset_s` defaults to `0.0`, while its comment says "measured, not assumed".

## 2. Requirements (each needs a test or real-run evidence)

1. **Narration is the single source of truth.**
   - The final mix uses the pipeline's narration.
   - Audio returned by the avatar is kept for reference only and never silently replaces the narration.
2. **Exact intervals.**
   - Each presenter scene gets its exact narration slice: no gaps, no duplicated words, no hidden offset.
   - Cut scenes at word pauses, from the word timings.
3. **The engine's limits are respected before any submission,** each with a clear typed error:
   - at most **45 s per scene** (1,125 frames at 25 fps), so longer stretches are split into several scenes;
   - presenter footage **1920×1080, 25 or 30 fps, constant frame rate**, with continuous timestamps and an explicit source interval at least as long as the speech;
   - narration slices as **PCM16 WAV, mono or stereo, at 16, 24, 44.1 or 48 kHz**, with a SHA-256 for every input.
4. **Frame rate.** The engine outputs **25 fps** and the pipeline timeline is **30 fps**.
   - The conversion must be explicit, and lip-sync must not drift.
   - Check with a real clip: compare mouth movement with the audio at the start, middle and end of the clip.
   - Converting 25 to 30 fps repeats a frame periodically, which can cause visible judder.
   - **An option for the owner to decide:** keep the final video at 25 fps when it contains avatar scenes. YouTube accepts 25 fps, and the conversion disappears. This is an editorial decision; flag it in the first integration review.
5. **Vertical (9:16).** **SUPERSEDED on 2026-11-27.** The owner requires native 9:16 as well, at equal quality: option (a), with 4K source, separate native 1920×1080 and 1080×1920 lip-sync, and no crop. The original text is kept below for history.
   The engine only produces **1920×1080 landscape**.
   - **The adapter must always request 16:9, and reject a 9:16 avatar request with a typed error.** `AvatarRequest.aspect_ratio` currently allows `"9:16"`, which suggests otherwise. Never accept a stretched or distorted result.
   - The pipeline reframes for vertical (the face kept in the safe area).
   - The vertical export must show the presenter correctly.
6. **One request per presenter scene.**
   - The same presenter asset and continuity group are used across scenes.
   - The result is placed at exactly the timeline interval requested.
7. **Version pin, enforced.**
   - The pipeline records the engine version it supports (a tag or commit).
   - **It refuses to run** with any other version, with a clear error.
   - Upgrading the pin is its own reviewed change.
8. **Results.**
   - The engine's statuses, mapped explicitly:
     - `SUCCESS`: a verified video. This is technical success only, not quality approval.
     - `REJECTED_INPUT`: refused before any spending.
     - `QUEUED`, `SUBMITTING`, `RUNNING`: in progress.
     - `FAILURE`: no valid video.
     - `CANCELLED`: confirmed by the provider.
     - `TRANSPORT_STATE_UNKNOWN`: **recover the same job, never resubmit.** Never treat it as success.
   - The pipeline falls back to B-roll on failure, visibly, and never silently.
   - Video reference and SHA-256, plus duration, size, frame rate and codec from a probe.
   - The engine's job ID and its durable record location.
   - The provider cost, or `UNKNOWN`.
9. **Recovery.** After an interruption, the same job is resumed or reconciled by its identity, never submitted a second time. Test this offline.
10. **Spending.**
    - Each real GPU job needs an owner run approval with a cap, and is recorded in the pipeline's ledger.
    - Report the cost per avatar-minute against `ACCEPTANCE.md` C6: at most $1.00 for scenes of 20 s or longer, shorter scenes reported separately, $0.60 as the long-term goal.
    - Each scene is its own GPU job with about 1.5–2.5 minutes of startup, so many short presenter scenes are expensive. Prefer fewer, longer presenter scenes. Engine-side batching is the real fix.
11. **Consent and rights.** Each presenter asset has a consent and rights reference in the request. Missing consent means a typed refusal before submission.
12. **No bypass.** The adapter must not get around either repository's approvals, spending controls, network policy or redaction.

## 3. Tests the pipeline side must have

- **Contract tests against a fake engine** that follows the engine's documented contract:
  - the request mapping, with hashes and intervals;
  - result import;
  - each failure state;
  - an unknown state that is not resubmitted.
- **A splitting test:** a 48 s narration becomes two or more scenes of at most 45 s each, cut at word pauses, with no gaps or overlaps.
- **A timeline placement test:** the clip lands at the exact interval, and the narration stays canonical.
- **Version pin tests:** a mismatched engine version is refused.
- **All offline:** no network and no GPU in tests.

## 4. Engine-side items (forward to the avatar evaluator; do not judge them)

- clip quality;
- identity and flicker;
- GPU runtime and recovery inside the engine;
- the Hugging Face job lifecycle;
- frozen model settings.

## Reference

- `parked/lipsync-integration` (GitHub) is an earlier single-scene adapter from 2026-10-17, based on old `main`. Use it to compare approaches; it was not merged.
- **The engine's side of this boundary** is described in the avatar kit's `E:\content-engine\archive\avatar_evaluator\CONTRACT_EXPECTATIONS.md`. Keep both files consistent.
- **If they diverge,** or the engine changes the boundary, write it in the shared inbox, `E:\content-engine\archive\documents\evaluation_inbox.md`.
