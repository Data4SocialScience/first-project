# Report: English captions and faster drawing, 28 December 2026

- English captions looked at in 16:9 and 9:16; pictures in `proof/caption_looks_english_*.jpg`. One fault found and fixed: https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/75
- Faster drawing, **draft**: https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/76. Left to do: a test that every frame shows the planned picture, one long video, the full suite, and a look at why 16:9 gains nothing.

Stacked on https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/75.

Sheets are drawn up to three at a time, and the pictures go straight into the film instead of through one file each.

| Drawing only, old and new alternating on the busy PC | Old | New |
|---|---|---|
| 9:16, 42 s of Urdu | 51 and 84 s | 31 and 42 s |
| 16:9, 83 s of Urdu | 59 and 75 s | 75 and 67 s: **no gain** |

**The films are not identical, please decide.** The drawn pictures are the same (368 of 368 in the 9:16 test). But the old film showed 123 of 1254 frames one frame (0.03 s) too early or too late, by a rounding error. The new film shows the planned picture in every frame.

**Correction to #72:** drawn text adds next to nothing to the final render (61 and 67 s with, 64 and 64 s without). The tight time limit concerns every tall video on a busy PC, not only drawn text. The comment in the code is corrected; the limit itself is unchanged.

**Checked:** 34 related tests. **Not checked:** the full suite, a test for the new frame timing, a video longer than 83 s.

