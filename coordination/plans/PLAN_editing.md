# Plan: editing

Editing lead. Version 2, 27 December 2026, in line with the owner's decisions. Sources, licences and measurements: `RESEARCH_editing.md`.

**State:** steps 1 to 4 are built and wait for the coordinator's check. **The owner has scored the before/after test: new 7.5, 8 and 8, old 6, 6 and 6.** Step 5, the AI director, is written out in `PLAN_ai-director.md`: the coordinator checks it, then the owner says when to build. Where the two differ, that document wins. Step 6 (music) waits. There is no test money now.

## What I recommend
**An "AI director" chooses, for each part of the script, one of about twelve proven editing recipes. Our own code builds it, checks it and renders it.** The AI never edits freely.

Why: in a test with real editing tasks the best free AI agents passed barely 30%. Where AI only proposes and fixed code builds and checks, one team got 92 of 93 of its own test tasks right. It also fits what we have: a good plan format and a solid renderer, both only half used.

## What was wrong when we started (measured)
- **Every video has the same rhythm.** Three December videos about coffee, herbs and walking are cut at almost the same seconds (about 5.1, 8.7, 11.3, 15.7, 18.8). The code forces wide, medium, close, with at least 4 s for each wide shot. Fast cuts are impossible.
- **A client clip for 1:34 lands at 0:00**, and the check would then reject the video.
- Text graphics, zooms, speed and split screen exist in the plan format, but the renderer ignores them. Sound effects are never placed. There is no music.
- Better than we thought: **Urdu captions in 9:16 do work.** A complete 83-second video from October is in the archive. It is plain, not broken.

## How a video will look
**Recipes, version 1**

| For | Recipe |
|---|---|
| Opening | Bold designed text; fast montage; strongest picture first with a short line of text |
| Telling | Full shot; same shot with a jump closer; two windows; four to five windows; montage on the beat |
| Explaining | Big number that counts; key words on screen; list that builds up |
| Person | Presenter full, with a new framing at sentence ends; presenter with a window beside or above |
| Client | Own clip at the exact second, with its own sound or under the voice |

- **Pace follows the content.** Opening: something new every 1 to 2 s. Normal: 2 to 4 s. An important or emotional sentence may stay longer, with movement. Each style has its own range.
- **AI-made still pictures from test video 3 on (owner, 31 Dec 2026); no AI-made moving video for now.** B-roll, and real photos with gentle movement when no clip fits.
- **Fast does not need three times the footage.** One good 8 s clip gives two or three views by jumping closer.
- **Bold text opening** only when the script has a line of at most 6 words that deserves it, and not in every video of a client.
- **Captions:** large, at most two lines, spoken word highlighted, never over a mouth or under YouTube's buttons. A separate caption file is always made too. Urdu is animated by whole words, never by letters.
- **Transitions:** mostly hard cuts, in real speech pauses. Soft or moving ones only between chapters.
- **Music** follows the mood, drops under the voice, may rise in pauses and ends properly. Few sound effects.
- **Variety:** a client's last videos are remembered, so opening, rhythm and layouts change. YouTube does not pay for "repetitive" videos.
- **Vertical is planned as vertical**, with stacked windows. A 16:9 presenter is never cropped; the person goes in a panel.

**An editing problem must not stop a run.** If a recipe does not fit (text too long, clip too small), the code takes the next simpler one, in the end a plain full shot, and notes it in the report. Missing rights and failed quality checks still stop the run.

## What I take from others, and what I rejected
**Taken:** "AI proposes, code checks" (Cassette-Editor), a critic (EditDuet), text designs and the joined-letters check from HyperFrames (Apache-2.0), smooth movement formulas (xfade-easing, MIT).

| Rejected | Why |
|---|---|
| AI writes the whole edit or FFmpeg commands | Unreliable, and every video could break in a new way |
| Move everything to Remotion or HyperFrames | We would rebuild a renderer that works. Remotion costs at least $100 a month above 3 people; HyperFrames changes several times a day. **Only text becomes HTML**, made transparent and laid over the FFmpeg picture. I tried this here: Urdu looks right |
| A fixed template per style | Quick, but gives the sameness we have now |
| A paid editing service | Cost per video, little Urdu proof, no control |

## How we will know that it works
1. **Free before/after test first.** The archive has more than 100 clips and 3 Urdu narrations. I edit the same material the old and the new way, and the owner compares without knowing which is which. Goal: the new one wins, and scores at least 8/10 for editing. Footage choice is not judged here.
2. **Never-seen topics:** 10 scripts the system was not tuned on (Urdu and English, both formats, all three routes), no code change in between. All 10 must render and pass.
3. **Measured on every finished file,** not on the plan: time to first change, shots per minute, longest still moment, caption size and place, text cut off, text over a face, every client clip within 1 frame of its place, music against voice, likeness to the client's last videos. On December's videos this must flag the rhythm, the small captions and the missing music.
4. **Existing checks** for black, freeze, silence and loudness stay as they are.
5. I cannot hear. **The owner must listen** to music level and mood in the first 5 videos.

## What I need, and what I give

| Area | I need | I give |
|---|---|---|
| Script | Opening line with optional bold text, key words, chapters, strongest moments, fixed sentence ids | Maximum on screen: 6 words English, 5 words Urdu, two lines in 16:9, three in 9:16. To be fine-tuned in step 3 |
| Voice | One WAV; words with start and end, never zero length; **list of real pauses** | Final loudness is mine |
| Visuals | Before the cut plan: picture ideas per phrase. After it: one checked file per shot with the best start second, the subject's position and two spares (all in their plan). **Still to agree:** the file's resolution, 1440p or 4K if possible, for jumping closer | Start, end, layout and shape of every shot, including windows |
| Presenter | One clip per appearance with 0.5 s extra on both sides, and the face position | **Exact presenter times after the voice and before lips are made**; afterwards I move a cut by at most 0.5 s. I agree to 25 pictures per second for videos with a presenter |
| Release | Video address after publishing, for the music protection; the AI label | Rights record for music, fonts and sounds |

**Order:** script, voice, cut plan, then footage and lips, then final edit. The Visuals plan has the same order. Today footage is chosen before the cuts are known. If their final check replaces a shot, the new one keeps the same start and end.

## Steps

| # | Step | Main files | Paid? |
|---|---|---|---|
| 1, built | **Repairs:** client clip at the exact second; captions survive zero-length words; renderer obeys zoom and speed; real lowering of music under the voice | `edit_adapters.py`, `renderer.py`, `captions.py` | No |
| 2, built | **Recipes and free pace, with the measurements on the finished file** (moved here from step 7): the fixed wide-medium-close timing is gone; full shot, jump closer, two to five windows. Montage on the beat waits for music, "strongest picture first" for scores from Visuals | `timeline.py`, `visual_story.py` (only the timing; Visuals later removes the old picture part), new `recipes.py` and `media/rhythm.py` | No |
| 3, built | **Text layer:** 3 caption styles, 4 openings, number, list, chapter; Urdu and English, both formats | new `media/graphics.py`, bundled fonts | No |
| 4, scored | **Before/after test for the owner:** result in `roles/editing/reports/2026-12-27_blind-test-result.md` | archive material | No |
| 5, waits | **AI director**, see `PLAN_ai-director.md` (the critic is proposed for later) | new `edit/director.py`, small part of `pipeline.py` | up to **$1.00** for 10 topics |
| 6, waits | **Music and sounds** | new music adapter, profile, `providers.yaml` | $0 with the free test key |
| 7 | Memory per client: hand the rhythm of the last videos to the check. More measurements: caption size and place, text over a face, music against voice | `pipeline.py`, `render_adapters.py` | No |
| 8 | One full video per route, with the other leads | - | in the shared test budget |

`pipeline.py` is changed only when it is my turn. It needs a few lines before real runs use everything from steps 2 and 3; they are listed in `roles/editing/HANDOVER.md`.

## Cost per video
| | Estimate |
|---|---|
| AI director and critic | 2 to 5 cents (measured in step 5) |
| Music, Epidemic Sound | $99 a month: 20 cents per video at 500 videos, but $2 at 50 videos |
| Music, ElevenLabs instead | 15 cents per minute, plus its plan |
| Rendering | No fee on this PC. The text layer adds about 15 s for a 45 s video if only changed pictures are drawn, up to 2.5 minutes if everything moves. Server cost is open |

The Visuals plan expects $0.70 to $0.90 a minute for script, voice and pictures, and says little is left for Editing. The coordinator must balance this.

## Risks
- **Better editing cannot save wrong footage.** Visuals stays the most important area.
- **Too much effect** looks cheap. Limits per style, and the owner's score decides.
- **Music licence:** Epidemic Sound's plan page covers our clients, but its general terms say personal use only. Nothing is published before we have a clear written answer.
- **Chrome becomes part of the system.** The version is fixed, and simple captions still work without it.
- **I am unsure** how well the AI judges beauty. So the critic only reports clear faults such as covered faces or unreadable text.

## Decided by the owner, 27 December 2026
1. Steps 1 to 4 are built now. AI director and music wait for the before/after test.
2. The "wide, medium, close" check may be replaced by measurements on the finished video. "No clip twice" and every other check stay.
3. AI-made still pictures from test video 3 on (owner, 31 Dec 2026); no AI-made moving video for now.

## Still open for the owner
1. **Before/after test, pair 1.** Settled: the new version wins all three pairs (7.5, 8, 8 against 6, 6, 6); the owner corrected the choice in pair 1 to the new one. The goal of at least 8/10 is **not fully met**: pair 1 is 7.5. Exact answers: `roles/editing/reports/2026-12-27_blind-test-result.md`. The owner wants the list box redesigned later.
2. Later, only if the test is won: music service (Epidemic Sound test account and a written answer about client videos) and up to $1.00 for step 5.
3. **Example videos you like**, two or three with the seconds you like best. This still helps more than anything else.
