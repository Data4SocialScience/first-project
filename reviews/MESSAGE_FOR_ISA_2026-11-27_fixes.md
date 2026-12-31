# Message for Isa: fixes before merge (2026-11-27)

Neutral, self-contained, safe to forward.

---

Hi Isa, both reviews are back. Good work overall. Nothing gets merged until the points below are fixed. Please work in this order and send proof for each step.

**Step 1: pipeline CI (new small PR from `main`)**
- Make the tests run even when lint fails (put lint and tests in separate jobs).
- Lint and format-check only the files a PR changes.
- Fix the two tests that already fail on `main`: the hard-coded `2026-10-` date, and `vp` not on PATH.
- Move commit `9006a76` (from #1) into this PR.
- Proof: a link to the CI run showing the pytest counts.

**Step 2: engine PR #1**
- Update the test stand-in in `tests/test_handshake_latency_review.py` (`verify_video`) to the new call, so the 11 recovery tests pass.
- Use a full path for `hf` in the backend config.
- Proof: full test counts (passed/failed/skipped).

**Step 3: pipeline PR #6 (rebase on Step 1)**
1. Check consent and rights **before** any upload or Job submission. Add a test that shows the job is blocked without consent.
2. On resume, call the engine's `resume` for segments already submitted and skip finished ones. Keep inputs byte-identical. The no-double-submit tests must run in CI with the fake engine, not skip.
3. Record and check the engine commit #6 was tested with (engine PR #1 after Step 2).
4. After each Job, close the ledger entry with the actual running time and charge (mark it if it's an estimate).
5. Remove the `offline_fixture_rehearsal` flag on production profiles and the any-path profile loading (`94dd3b6`). Use a separate rehearsal profile whose outputs are labelled fake and can never upload.
6. Fix the help-text test, skip the symlink test on Windows without permission, and add zero new Ruff errors.

**Step 4: engine PR #3**
- Choosing which part of the narration to cut stays in the pipeline, not the engine.

**Video format (replaces the 9 Nov advice)**
- No cropping 16:9 to vertical. Record presenters in 4K, prepare native 1920×1080 and 1080×1920 inputs from the same take, lip-sync each separately.

**GPU run log (please send this week)**
- For all 32 Hugging Face Jobs since 13 Nov: Job ID, date, purpose, inputs, outcome, outputs, and which PR's code it used.
- What the `lipsync-blue-test` repo is and where it lives.

**Working rules from now on**
- No paid GPU job without my OK in writing beforehand. Log every run.
- Leave scores and acceptances for me to record.
- One topic per PR. Don't mix reformatting with features. Don't stack PRs or open duplicates; update the existing PR.
- Run the full test suite before pushing and paste the counts. Never add skips to hide failures.
- Back every claim with proof: CI link, test counts, Job IDs.
- Never weaken a safeguard: consent, approvals, budgets, allowlists, frozen settings.
- No media or test data in Git.
- When a step is done, reply with: PR link, head commit, test counts, and one line per point fixed.

**After the fixes:** a short re-review, then one real run with an avatar scene in both formats, which I approve and score. Then #6 and engine PR #1 are merged together, and you'll pull a fresh `main` in both repos.
