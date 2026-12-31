## What the viewer notices
- **Quicker opening:** in the first 15 seconds no picture should stand still for much more than 3.5 seconds (longer in a calm style). No extra clips and no extra picture questions; both formats.
- **Calm ending:** the film stays 0.7 seconds after the last word instead of breaking off (test video 1: 0.12 seconds).

## How
- `visual_story.py`: when a script has more sentences than picture groups, they are shared out by length and the first group gets the least. Before, the first three pictures got the extra ones. The sentences of one script part stay together, so no subject is shown twice or lost.
- `recipes.py`: plans with a long still picture near the start cost more; pictures far from their sentence and a restless opening cost more too. It is a preference, not a new check.
- `recipes.py`: a plan must be 2% above the lowest pace. A plan at exactly 1.75 was measured as 1.74 in the film (cuts move to whole pictures) and was rightly stopped. The check is unchanged. When no plan passes safely (films of about 20 s), the later tries plan without the wish for a quick opening.
- `pipeline.py`: only `effective_timeline_duration` and its one call (and the import). The pause is counted from the last sound. The 60 s of a Short and the 1200 s of a long film are never passed because of it. The length is rounded up to thousandths, so the last word never ends after the film (60.600333 s against 60.600 s, found by Platform; it stopped a job after the voice was paid). The caption check is unchanged.
- `renderer.py`: at most 1 s of silence is added after the voice, so sound and picture have the same length. The check of the two lengths is not changed; a lost voice still fails it.

## Good to know
- The full effect of the opening shows in new videos: sentences are grouped before the clips are chosen.
- A film whose presenter is made before the edit (`lipsync_avatar`) keeps its old ending. With the newer presenter the last picture is held for the 0.7 s if the person is on screen at the end.
- A video that was stopped under the old code and is continued with this one gets a new edit plan. If its presenter was already made, other seconds could be needed. Finish such a video first.
- Changed expectations in existing tests: none because of the 0.7 s. `test_presenter_in_a_video.py`: its shot plan now asks for the step closer that the test looks for; before, the planner happened to put it there. What the test expects is the same.

## Tests
Free, through the waiting line:
- passed: 300 (opening, planner, picture subjects, director, client clips), 122 (sound and calm ending, before the rounding fix), 65 (both approvals, continued video, faces), 75 (last look, script stage, own voice), 37 (rhythm, example edit), 60 (long films, before the last planner repairs)
- passed on the last commit (`522550c`): 39 (`test_presenter_in_a_video.py`; both whole videos failed before and led to two planner repairs) and the 7 new rounding tests, through the real edit check
- passed: 6 whole videos with the older presenter and the real engine package (`test_lipsync_pipeline_e2e.py`, before the rounding fix)
- still in the waiting line: the whole ending file once more after the rounding fix
- not run by me: the full suite

🤖 Generated with [Claude Code](https://claude.com/claude-code)
