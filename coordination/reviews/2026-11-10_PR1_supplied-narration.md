# PR 1 — Feat/supplied narration  (branch `feat/supplied-narration`, commits 42e1621, 5adb406, b107583, 9006a76)

Date: 2026-11-10   Evaluator: main review session (before this evaluation system existed)
Verdict: **APPROVE WITH NOTES**
Owner sign-off needed: **yes.** It touches `src/vp/pipeline.py`, which is a risky file.

## Summary

The FFprobe fix for Linux is correct. The supplied-narration adapter is sound: inputs are bound by hash and snapshotted, there is no fallback to paid TTS, and it fails closed instead of automatically rewriting a recorded script. The CI failure (lint) was already present on `main`.

## Findings

1. [minor] A missing field in the spec raises a raw `KeyError` instead of a typed `PipelineFailure` (`snapshot()` in `src/vp/adapters/supplied_narration.py`).
2. [minor] There are no tests for a truncated WAV or for overlapping or out-of-range timings, although the code checks both.
3. [minor] The whole recording becomes a single segment (`seg_supplied`). Shot planning may be coarser than with generated scripts. Check this on a real run.
4. [minor] It adds 1 new lint warning (B008 in `cli.py`, the same pattern used elsewhere in that file).

## Claims check

| Claim | Status | Evidence |
|---|---|---|
| Supplied narration verifies hashes and WAV/timing structure, and snapshots inputs | VERIFIED | code in `supplied_narration.py`, `snapshot()` |
| No silent script or TTS fallback | VERIFIED | `pipeline._run` forces the supplied adapters, with `max_repairs` 0 |
| Focused tests pass | VERIFIED | 4/4 pass on Windows (junit) |
| FFprobe Linux fix | VERIFIED | `ffmpeg.py` uses `with_name("ffprobe")` and `-of json` |
| Offline QC failed on true peak (+0.9 dBFS) | UNVERIFIED | reported only; the renderer has no limiter after the loudness pass (consistent) |

## Tests

- New tests: `test_supplied_narration.py`, 4 of 4 pass.
- Full suite: not run in this review.
- Lint: 488 warnings on `main`, 489 on the branch.
- CI: Lint failed, already present on `main`.
