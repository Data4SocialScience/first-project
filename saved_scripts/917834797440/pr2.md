Step 2 of the editing plan. **Stacked on #52**; merge that one first.

The fixed "wide 4-6 s, medium 3-4 s, close 2-3 s" timing gave every video the same feel. The owner dropped that rule on 27 December 2026, on the condition that measurements on the finished video replace it. Both happen in this change.

**Free pace and recipes** (`vp/recipes.py`)
- Quick opening, a picture starts with its own sentence, cuts sit on words or pauses, quick and calm stretches follow each other.
- Per shot: plain, "jump closer" inside one clip, or 2 to 5 clips side by side (stacked in 9:16).
- The choice comes from the narration: same input, same edit; another text, another rhythm.
- A clip slightly too short plays a little slower (down to 0.75x) and leaves no gap.

**Measurements on the finished file** (`vp/media/rhythm.py`, in the technical check)

| Check | Passes when |
|---|---|
| `opening_change` | the picture changes within 3.5 s |
| `longest_unchanged` | nothing stays unchanged longer than 8 s |
| `pace_changes` | the slowest three shots last at least 1.75 times the quickest three |
| `unlike_recent_videos` | fewer than 80% of the changes in the first 20 s match an earlier video |

All four December videos passed the old check. All four fail `opening_change` (4.2 to 5.2 s) and `pace_changes` (1.30 to 1.67).

**Checks removed: one.** `visual_beat_order`, by the owner's decision. "No clip twice" and every other check stay. The client-clip check became stricter: within one frame instead of one second.

**Tests changed because the rule is gone:**
- `test_planner_stock_terms.py`: 45 s with 3-4 s shots now fits, so the gap message has a new example; a fast voice no longer loses pictures.
- `test_task16_visuals.py`: fixed lengths 4-4-2 replaced by "inside the style range and on a word"; two assertions on the removed check.

**Needs one line each in files that are not mine now**
- `pipeline.py` passes only the shortest and longest shot to the planner, so a style's zoom limit does not reach it yet.
- `pipeline.py` must hand over the rhythm of recent videos (`recent_changes_s`); until then `unlike_recent_videos` does not run.

**Checked:** 135 related tests on a clean checkout of this commit: planning, cutting, timeline, renderer, golden edit, QC, Urdu, shorts. No new lint errors, mypy clean on the changed files.

**One test hit its time limit:** `test_render_150_clips_without_winerror_206` stopped after 180 s while the shared PC was at 100% load. It passed on #52, and the FFmpeg graph it runs is byte-identical here. I am running it again and will add the result as a comment.

**Not checked:** the full suite (needs a turn) and a live run.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
