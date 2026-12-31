Hi Isa, both reviews are back. Good work overall. Nothing merges until these are fixed. Please work in this order and send proof for each step.

*1. CI (new small PR from main)*
- Problem: CI runs `ruff check .` first, and main already has about 490 old lint errors, so the job stops there. Pytest never runs, so no PR (#6 included) has ever been tested by CI.
- Fix: put lint and tests in separate jobs so the tests always run. Lint and format-check only the files the PR changes: old errors don't block, new code must be clean.
- Also fix the 2 tests already failing on main: one has a hard-coded `2026-10-` date (it broke when the month changed), and one expects the `vp` command on PATH (call it through the venv or `python -m` instead).
- Move your CI commit `9006a76` from PR #1 into this PR.
- Proof: a link to the CI run showing the pytest counts.

*2. Engine PR #1*
- Problem: you changed the video check to take width and height (for portrait), but the fake version used by the tests (`LocalChecks.verify_video`, `tests/test_handshake_latency_review.py` line 104) still has the old signature. So 11 recovery and restart tests crash. The real code is fine, but recovery (what stops us paying twice) is untested.
- Fix: update the fake to the new signature. Also use a full path for `hf` in the backend config: on Windows a bare `hf` can pick up an `hf.exe` from the current folder.
- Proof: full test counts (passed/failed/skipped).

*3. Pipeline PR #6 (rebase on step 1)*
a. Consent: today the consent and rights check runs at policy QC, after rendering. By then the face has already been uploaded to Hugging Face. Move it before any upload or Job, and add a test showing a job without consent is blocked.
b. Resume: on resume the pipeline calls the engine with `render` again and re-runs finished segments. Only the engine's duplicate check prevents a second payment, and it only works if the files are byte-identical: a re-encode or a different trim means a new paid Job. Call `resume` for submitted segments, skip finished ones, and make the no-double-submit tests run in CI with the fake engine (today they skip).
c. Engine pin: #6 sends 9:16, but engine main rejects 1080×1920; only engine PR #1 accepts it. So #6 depends on unmerged engine code without saying so. Record the engine commit used and fail clearly if it isn't the pinned one.
d. Cost ledger: after a Job the entry stays "unknown" with only the reserved amount, so we can't measure cost per avatar-minute. Record the actual running time and charge (mark it if it's an estimate).
e. Commit `94dd3b6`: the `offline_fixture_rehearsal` flag lets a production profile use fake adapters, and the command line can load a profile from any path. Fake output could pass as real. Remove both; use a separate rehearsal profile whose outputs are labelled fake and can never upload.
f. Tests and lint: the help-text test fails because the new `--supplied-narration` option makes the help wrap at 80 columns. The symlink test fails on Windows without symlink permission (skip it there). The branch adds 6 new Ruff errors; remove them.

*4. Engine PR #3*
- The new request tool can cut a section of the narration. Choosing that section stays in the pipeline; the engine only receives it.

*5. Video format (replaces the 9 Nov advice)*
- Don't crop 16:9 to vertical: the crop is only 608×1080 enlarged 1.8×, which looks soft. Record presenters in 4K, prepare native 1920×1080 and 1080×1920 inputs from the same take, and lip-sync each separately.

*6. GPU run log (this week)*
- 32 Hugging Face Jobs ran on my account since 13 Nov with no record. For each, send: Job ID, date, purpose, inputs, result, outputs, and which PR's code it used.
- Also tell me what the `lipsync-blue-test` repo is and where it lives.

*Rules from now on*
- No paid GPU job without my written OK first. Log every run.
- I record scores and acceptances, not you.
- One topic per PR. Don't mix reformatting with features (PR #2's commit changed 103 files and couldn't be reviewed). No duplicate or stacked PRs; update the existing one.
- Run the full tests before pushing and send the counts. Never add skips to hide failures.
- Back every claim with proof: CI link, test counts, Job IDs.
- Never weaken a safety check (consent, approvals, budgets, allowlists).
- No media or test data in Git.

When a step is done, reply with the PR link, head commit, test counts, and one line per point fixed.

After that: a short re-review, then one real run with an avatar scene in both formats, approved and scored by me. Then everything merges and you pull a fresh main in both repos.
