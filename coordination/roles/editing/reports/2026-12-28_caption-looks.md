# Report: caption looks and long client clips, 28 December 2026

**Captions:** https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/72. **Proposal for long client clips, no code:** `plans/PROPOSAL_long-client-clips.md`. $0 spent. The six earlier branches are unchanged. Picture from the offline run: `roles/editing/proof/caption_looks_offline_run.jpg`.

Real news videos now get the captions the owner scored in the blind test. **Stacked on #70**; merge the six before it first.

| Style | 16:9 | 9:16 |
|---|---|---|
| `task15_news` (default for news) | `calm_plate`, from pair 2, scored 8 | `pop_word`, from pair 3, scored 8 |
| `task16_news` (default for marketing) | `box_word`, from pair 1, scored 7.5 | `pop_word`, scored 8 |

**No Chrome or Edge:** a new video stops before its first step, a paused job before the voice is paid, each with a clear message. In `pipeline.py` this is one import and two calls, agreed with the coordinator. The message names what to install. Tests hold that the other styles, a job whose video is already cut, and `vp profiles` work on a computer without a browser.

**More time for these videos.** I measured 165 s of video with real Urdu words on the shared PC at full load:

| | Drawing the text | FFmpeg | Old limit |
|---|---|---|---|
| 16:9 | 154 s | 425 s | 658 s |
| 9:16 | 516 s | 559 s | 658 s |

That was too close, so videos with drawn text get twice the time before a render counts as hung. All others keep the old limit. This is a guard against a stuck program, not a quality check.

**Checked:** two complete offline runs in Urdu, 20 s: a 16:9 video with its 9:16 version (`task15_news`) and a direct 9:16 video (`task16_news`). Both finished and passed their checks, and I compared the pictures with the test videos. All related tests pass (186, and 85 after the last change). mypy clean, no new lint errors.

**Not checked:** the full suite, a live run, English news videos by eye.

**Known limit:** drawing is slow in 9:16: almost 9 minutes for 165 s of video on the busy PC, at final size; the preview is drawn separately. It costs no money. It can be made faster, as its own change.

The opening text, numbers and lists from the test still need Script; this change is only the captions.

