When a presenter is asked for and nothing in the video would show the person, the run now stops with a clear message.

**Built on #70** (its branch is the base here, so only my own changes show). After #70 is merged, point this at `main`. It belongs together with #71.

## What it checks, all in `pipeline.py`
1. **Before the script is paid,** when the outcome is already certain: the profile has no presenter; its shot planner plans stock footage only; or split screen is chosen but the job does not make the vertical video.
2. **Right after the shot plan, before approval 1.** It reads the saved plan itself, so it holds for every planner.
3. **On every resume,** also for older jobs waiting at approval 1 or 2, and for an edit retry. Nothing is rendered or paid first.

A presenter is asked for with `presenter: footage` or `photo`, or with a `lipsync` part in the brief.

## Split screen shows the person in fewer cases than we thought
It is built only into the extra vertical video of a long-form job; the 16:9 video stays stock footage (this is also in `docs/PORTRAIT_PRESENTER_TOP.md`). A short, or a job with `render_short: false`, was finished without the person. Those are refused too. Long-form with its vertical video does not change.

**Please check this one:** the example kit with an own vertical (1080x1920) source makes a short with the split-screen style. That rehearsal used to finish without the person and is now refused.

## What this means until a planner can plan the person
A real profile can make a presenter video only as split screen, in the extra vertical video of a long-form job. `STOCK_ONLY_PLANNERS` lists the two planners that plan stock only. A test fails when one of them starts reading `allowed_visual_sources`, as a reminder to take it off the list.

## Proof
- The new tests fail without the guard. The ones for runs that must not change passed before and after.
- Presenter, plan, session and resume tests: 348 passed, 12 skipped, 3 failed. The 3 are not from this change: `test_f27_build_brief_is_verbatim` (known, a private folder of another user) and two in `test_r7_task2_stock_and_planning.py`, which failed the same way on the older #70 (a5e504e). #70 has repaired them since: with its newest version (763b8ea) merged in, they pass together with the new tests.
- Together with #67 and #71, in a temporary copy: 114 passed. That includes six of the eight pipeline-and-engine tests with the real kit, full picture and split screen; the two 46-second ones were left out to save time. The only merge conflict was `docs/PROGRESS.md`.
- `ruff`: no new warnings (5 older ones in `pipeline.py`); `mypy`: none in `pipeline.py`.

The full suite has not run. No paid calls were made. `ollama.py` is not touched.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
