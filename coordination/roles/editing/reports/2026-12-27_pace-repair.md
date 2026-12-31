# Report: the pace check in PR 54 is repaired, 27 December 2026

**Every style we ship now makes videos that pass the check on the finished file.** $0 spent, no live run. Nothing is merged.

The repair is commit `5b84825` in https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/54. Main (`6a35346`) and the repair are merged into 52, 54, 60, 62 and 63.

## What was wrong
The coordinator was right. I had tested the check only with the range of `task16_news` (2 to 6 s). There were four causes:

| Cause | Repair |
|---|---|
| `task15_news`, the default news style, allowed only 3 to 4 s per shot. No three shots can then last 1.75 times as long as three others | now 2 to 6 s, like `task16_news`; still without zoom |
| The planner allowed pictures up to 10 s in `calm_documentary`, the check only 8 s | the planner takes its limits from the check and stops at 7.5 s; the style's shortest shot is 2.5 s instead of 3 |
| The planner worked out the pace a little differently from the check, for windows and for changes close together | both use the same calculation |
| In short videos the number of pictures left no room for quick and calm parts | the number is chosen with room, also for a voice up to 15% longer than planned |

**A style that can never pass is refused when it is loaded, before anything is paid.** The shortest shot may be at most 2.8 s and the longest must be at least 2.1 times as long.

**The limits of the check are unchanged.** I measured the four December videos again from the files: all four are still flagged, on the opening and on the pace.

## Proof
| Test | Result |
|---|---|
| New test: 5 styles, 30 to 180 s, voice up to 14% shorter or longer, with and without the zoom limit | passes; on `484f174` it fails |
| The coordinator's probe, `task15_news` and `calm_documentary` | 18 of 18 each (before: 2 and 12) |
| About 2,000 more made-up narrations of 30 to 60 s | lowest pace 1.89, limit 1.75 |
| Three real voices from the archive in all styles | 30 of 30 |
| Four films rendered in the two repaired styles and measured | all pass: first change 2.3 to 2.7 s, pace 1.99 to 2.51, longest picture 7.55 s |
| Related tests on the top branch (`4da051b`), which holds everything | 342 pass, none fail |

## Good to know
- **News videos will look different:** shots of 2 to 6 s instead of 3 to 4. This is the free pace the owner scored.
- When all sentences are equally long, a picture may start a little before or after its sentence. Otherwise the pace would be even.
- **A job that was paused before this change** still carries the old style values. It is not refused when it continues. A check before the voice belongs in `pipeline.py`; I put it on my list for that file.
- The note in `session_driver.py`, line 532, about the lengths of `task15_news` is out of date. It only explains, it changes nothing. Not my file.

## Not tested
- **The full suite**; the coordinator runs it.
- A live run with newly found footage. Two pictures that look alike can hide a cut from the meter.
- Films longer than 34 s: planned and calculated, not rendered.

## Open
`pipeline.py`, after PR 55: my list in `HANDOVER.md`, among it `or 1.0` after the voice length. The caption over the chart goes with the list box, later.
