Step 1 of the editing plan: four repairs, each with a test that fails on `6c4c0fe` (12 of the 13 new tests failed there; the 13th is a control).

- **Client clip at its exact second.** A clip asked for at 1:34 appears at 1:34; before, every timecode landed at 0:00. A clip that does not fit before the end of the video stops for human review.
- **Words without a length.** The voice service sometimes returns several words at one instant. Captions and subtitles now give them a short place of their own; other word times never change.
- **Zoom and speed.** The renderer obeys clip speed and scale/position keyframes on one clip. Rotation, opacity curves and freeze frames are refused with an error; before, they were silently ignored.
- **Music under the voice.** The voice itself lowers the music (about 12 dB) and it comes back in pauses. Before, the music was simply quieter all the time.

**Checked:** 103 related tests pass on a clean checkout of this commit (editing, captions, timeline, renderer, golden edit, QC, Urdu, shorts). No new lint errors, mypy clean on the changed files.

**Not checked:** the full suite (needs a turn), a live run, and a real client clip.

**Left as is:** inserts with a "meaning" anchor still go to the first scene, and `pipeline.py` gives every client clip a length of 2.5 s. That file belongs to another area now.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
