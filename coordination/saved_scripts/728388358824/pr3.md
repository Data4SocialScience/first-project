Six old tests of the proven lip-sync route failed on `main`, because the tests and the example kit were out of date. **These tests use a stand-in shot planner.** The real one (`ollama.py`) always plans stock footage, so it shows the person only in split screen; that is not solved here.

## Causes
- **Four tests in `test_lipsync_pipeline_e2e.py`:** since 26d7ff7 the shot plan adds the person only when the brief says `presenter: footage` or `photo`. The tests did not say it, so the video was finished without the person.
- **Two tests in `test_lipsync_operator_example.py`:** the approve commands did not name the work folder, so the approval package was not found (85b4fab). The kit's brief also lacked the `presenter` line.

These tests are skipped unless `VP_TEST_AVATAR_ROOT` and `VP_TEST_AVATAR_PYTHON` are set, so nobody saw it.

## Change
- The kit writes `presenter`, and its `approvals show` and `approve` commands carry `--work-dir`. The example briefs and the manual say it too.
- No check is removed. The kit test now requires that the presenter was really made, exactly once. A small check that needs no engine runs everywhere.
- No file under `src/` changes.

## Proof
- With the two settings, offline, against engine PR 5 (its `src/lipsync` is identical to the pinned engine): **all 8 tests pass**. Before: 6 failed.
- 7 passed in one run. `automatic_long_lost_ack` failed twice while the PC was overloaded or asleep, because time limits ran out. It passed alone on the quiet PC, with the same code.
- After merging `main` (a1c3b84) I repeated three of the eight, both kit tests and `explicit`: 3 passed.
- `test_prepare_lipsync_operator_run.py` passes; `ruff` is clean on the changed files.

## Not covered
- No GPU and no Hugging Face: the tests use the engine's stand-in. The full suite has not run with this change.
- A brief with a `lipsync` part but no `presenter` line still loses the person without a warning (`brief.py`), and the one-prompt session never writes the `lipsync` part (`session_driver.py`). Both need their own change.
- `docs/PROGRESS.md`: this and #61 add a line at the same place, so the second one to merge needs `main` merged in.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
