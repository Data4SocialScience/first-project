Hi Isa, good work, most of it is in. I've merged CE #7 and Avatar #1 and #3, and closed Avatar #2 (it was inside #3).

*1. Pull the new versions*
- Avatar engine: `git checkout main && git pull`. Main now has #1, #2 and #3. Delete your old local branches for them.
- Pipeline: `git checkout main && git pull`. Main now has the new CI from #7.

*2. CE #6: still not green. Its own CI fails:*
- It isn't updated against main. #6 carries older copies of #7's CI commits, so it still runs the old lint script, which crashes. Rebase #6 onto main (drop your old copies of the CI commits; keep main's version).
- 5 tests fail on CI: `test_avatar_scene_command_help_is_available`, `test_demo_offline_e2e_defaults_to_wait_approvals` and the 3 `test_run_rejects_arbitrary_profile_paths_before_creating_job` cases. Cause: on CI the command line prints colour codes (ANSI), so the expected text doesn't match. Fix: run the CLI in tests with colour off (e.g. `NO_COLOR=1`, `TERM=dumb`) or strip ANSI before asserting.
- Type errors in the new file `src/vp/domain/lipsync_rights.py` (handle the `None` case before `.valid_until`, `.consent` etc., and add type arguments to `dict`).
- Proof: link to a fully green CI run on #6 (lint, types, tests, integration) with the test counts. Then I'll merge it.

*3. Small engine fix (new small PR)*
- `tests/test_static_photo.py::test_static_photo_prepares_real_request_offline` calls `ffmpeg` directly and fails when FFmpeg isn't installed. Add the same skip-if-FFmpeg-missing marker the other tests use.

*4. Cut CI minutes (they cost money)*
- Right now every PR push runs CI twice (`push` and `pull_request`), on Windows, which counts double. About 150 billed minutes per push.
- Run `push` only for `main`; PRs run through `pull_request`.
- Add `concurrency` with `cancel-in-progress: true` so a new push cancels the old run.
- Run the 44-minute integration job only when PRs change the avatar files (`paths:` filter), plus on main.

*5. Don't close or change CE #1, #3, #4, #5.* I'll close them after #6 merges.

*6. If not sent yet:* the log of your 32 GPU jobs (ID, date, purpose, result) and what the `lipsync-blue-test` repo is.
