For test video 3, from the owner's answers of 31 December 2026.

**What a viewer sees**
- Subtitles in both shapes: white letters, a thin dark line, the spoken word in soft yellow, no box, and smaller.
- Openings, numbers, lists and chapters on a soft card: light on a dark picture, dark on a light one. The picture just around the card decides, at its worst spots.
- The upright film keeps the person with hands and the thing in use (`keep` from the picture check, in main with 158). Too wide for a phone: that part over the full width on a blurred ground. Without `keep` nothing changes.
- The opening text stays in the upright film when a face is in the middle: the picture makes room for it.
- Still pictures move visibly (18 to 30 percent of the picture, at most 9 percent a second), each one differently, and never lose the person.
- Split screens can happen: the AI editor is offered only what is possible, a split screen may last one and a half shots, and three windows become two when there is no room.

**One change in a check, please look:** `pacing_max_shot` counted the first picture of a split screen as one unchanged shot, although the picture changes when the others join. It now counts the time before and after that moment one by one. The limit itself is the same, and the check of the finished film is untouched.

**Not in here:** the pipeline does not hand `keep` to the planner yet (one line in `pipeline.py`, a shared file). Until then a split screen that would cut something off is dropped after planning, as today.

**Checked, no paid call:**
- Test video 2 made again as a draft in both shapes from its saved parts, with `keep` set by hand: edit check and film check pass in both, one split screen (wide film), the opening text in both.
- The 34 pictures of Visuals before and after; none got worse to my eye.
- Subtitle contrast on white at the smaller size, middle value before and after: Urdu 3.3 / 3.3 wide, 3.8 / 3.7 upright; English 5.6 / 5.3 and 6.4 / 6.4. "Before" is the same look at the old size.
- Every test file around the change, in groups; the last group (318 tests) on main `a398593`, none failed. Main `5c3b056` (160 and 161) was joined after that and not tested again; only the progress log overlapped. The full suite was not run.

**Known:** in the upright draft no split screen was left: its first picture stands alone on the narrow screen first, and what must stay did not fit there.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
