#56 is merged; this branch points at `main` and has a1c3b84 (with #55 and #64) merged in. The paid step uses the new `sending_now` of #64. The engine part is https://github.com/Data4SocialScience/talking-avatar-engine/pull/5; merge that first.

## What this adds
- **Presenter set up once** (`lipsync_presenters.py`): own video or photo, one look by a person, then reused in every video.
- **One paid job for all appearances of a video**, at most 180 s of speech. Long ones are cut only at a real pause. Editing gets half a second extra on both sides and the position of the face.
- **The paid step** (`lipsync_jobs.py`), outside `vp run` but counted: the highest possible cost goes into the shared spend record before the job is sent.

## Safety
- Nothing starts without: the fixed engine version, both switches for network and personal media, recorded consent for every file, the owner's approval file for exactly this job and amount, the kill switch off, and enough left today.
- A sent job is only looked up, never sent again. Tested with power cuts before and after sending and with a lost answer.
- The old route and its `config/lipsync_engine.json` are not changed. `pipeline.py` is not touched, so nothing uses the new route yet.

## Proof
- On a1c3b84: 78 passed (new presenter tests and both spend tests). One of them locks the spend record after a crash just before sending; it fails with the former two steps. On 6a35346: `175 passed, 12 skipped` for the presenter, lipsync and spend tests on Windows. I ran 11 of the skipped ones with `VP_TEST_AVATAR_ROOT` and `VP_TEST_AVATAR_PYTHON` set: 5 pass, 6 fail. The same 6 fail on unchanged `main`; the cause and the repair are in a separate pull request (`fix/lipsync-kit-presenter`).
- `ruff` is clean on the new files; `mypy` has no errors in them (7 older errors in other files).
- Set-up and planning also ran against the real engine on this PC. The real check refuses the test clip, because no consent is recorded.

## Not tested
- **Nothing has run on a GPU or at Hugging Face.** No paid call, upload or login was made.
- The full suite has not run; it needs a turn. CI does not start (GitHub billing).

🤖 Generated with [Claude Code](https://claude.com/claude-code)
