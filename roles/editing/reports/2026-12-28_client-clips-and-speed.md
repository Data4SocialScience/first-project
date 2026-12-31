# Report: client clips of any length, faster captions, 28 December 2026

**Client clips: merged,** https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/79. **Faster captions: ready for the check,** https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/76. $0 spent, no live run.
Picture of the repaired client clip: `roles/editing/proof/client_clip_10s_after_fix.jpg`.

## Client clips of any length (79)
A client's own clip may be any length (owner's decision, 28 December). Its seconds do not count in the rhythm check; our own cuts around it stay strictly checked. Built as in `plans/PROPOSAL_long-client-clips.md`.

**How it works**
- The check leaves the client's seconds out, as if they were cut from the film. The picture before and after is judged by itself. After a clip at the start, our own first change must come within 3.5 s.
- The planner knows the clips and cuts around them. Planner, compiler and check use the same code (`vp/client_clips.py`), so they cannot disagree.
- Only clips marked as the client's that fill the picture are left out. A small window beside our picture counts as before.
- The comparison with the client's last three videos leaves the client's seconds out too, so two videos with the same client intro are not "alike".
- If client clips fill more than half of the video, approval 2 shows a note. It stops nothing.
- `pipeline.py`: one line, the real length of the clips for the planner.

**An older fault, found by looking at the finished film and repaired here:** our next cut covered the rest of a client's clip. Of a 10 s clip the client would have seen 1.5 s. It was already so in December. The old check only looked at the track, not at the picture. Client clips now always lie on top; a test on real pixels holds that and fails with the old order.

**Proof**

| Test | Result |
|---|---|
| 60 made-up videos in each of the 5 styles, 16 cases (4,800 in all): clips of 3, 6, 10 and 20 s at the start, in the middle and at the very end; two apart; two directly after each other; two close together; more than half of the video | none is stopped |
| A picture of ours that stays 9 s, before or after a client clip | stopped |
| The four December videos | still flagged |
| Two rendered films with a 10 s client clip (at 12 s and at the very start), measured from the file | pass; the clip is seen for its full 10 s |
| Related tests | 534 pass, 84 of them new; 6 skipped (they need the presenter package); 1 fails only on this account (it reads a file in another user's home folder) |

**Not checked:** the full suite, a live run, a real client's clip.

**Different from my proposal:** no footage is saved. The number of our pictures is fixed before the cut, so under a 20 s clip 3 to 4 of 15 news pictures stay unseen. They cost no money. Asking for fewer pictures would need a change in the shot plan.

## Faster captions (76)
Captions in 9:16 are drawn in less than half the time.

- Up to three sheets are drawn side by side, and the film is written while the later sheets are still being drawn.
- The pictures go straight into the film instead of through one file each.

| Drawing only, old and new alternating on the shared PC (old, new, new, old) | Old | New |
|---|---|---|
| 9:16, 165 s of Urdu, 573 words | 266 and 291 s | 132 and 105 s |
| 16:9, 83 s of Urdu | 95 and 39 s | 36 and 30 s |

**Highest memory use, 165 s in 9:16:** 3.2 GB for everything together, most of it the three browsers (old: 1.2 GB). Our own program needs at most 0.5 GB, and the length of the video does not change that: only the sheet in use and the next one are in memory.

**The pictures are the same:** 1,383 of 1,383 in the 165 s film. **The timing is now right in every frame.** The old film showed about one frame in ten 0.03 s too early or too late; the coordinator has accepted the new timing.

**Tests**
- Every frame shows the planned picture, also when a picture returns after its sheet was used. Fails with the old code.
- An error while drawing stops at once and is not hidden.
- Related tests: 191 pass. mypy clean, no new lint errors.

**Time limits for long videos.** The step that writes the caption film now includes the drawing, and had a fixed limit of 900 s. Measured with 1200 s of video, 4,179 words: 718 s in 9:16 and 513 s in 16:9; memory as above. The limit is now 4 s per second of film, never below 900 s. The three checks that read the whole finished file grow too. A stuck program is still stopped, with a test.

| Other limits, 1200 s of video | Measured | Limit |
|---|---|---|
| Reading one sheet | 3 to 5 s, whatever the length | 120 s: enough |
| Black, freeze and silence scan | 161 s | was 300 s, now 1200 s |
| Loudness | 136 s | was 300 s, now 1200 s |
| Rhythm | 200 s | was 600 s, now 1200 s |
| Final render | not run; about 4,070 s, calculated from 165 s at full load | 5400 s: enough, but only 1.3 times |

**Not checked:** the full suite; a PC with less than 4 GB of free memory.

**Correction to #72:** drawn text adds next to nothing to the final render (61 and 67 s with, 64 and 64 s without). The tight time limit concerns every tall video on a busy PC. The comment in the code is corrected; the limits are unchanged.
