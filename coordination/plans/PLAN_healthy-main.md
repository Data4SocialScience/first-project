# Plan: healthy main for content-engine-video-pipeline

Author: fix agent (Claude), 24 Dec 2026. Status: **waiting for approval. No code changed.**
Checked against `origin/main` = `2c726d5` in a fresh clone at
`content-engine-full-pipeline/fix_healthy_main` (raw outputs in `fix_healthy_main_evidence/`).
All commands ran with `OLLAMA_API_KEY`, `PIXABAY_API_KEY` and `ELEVENLABS_API_KEY` removed and
`VP_NETWORK_POLICY=deny`. No paid calls, no pushes.

## 1. What I found (and where the brief was wrong)

| Area | Evidence | vs brief |
|---|---|---|
| **Tests don't even start the documented way** | `uv run pytest -q` (the AGENTS.md command and the CI command) stops at collection: 2 errors, `ModuleNotFoundError: No module named 'tests'` in `test_compiler_grounded_clip.py` and `test_provider_call_storage.py` (they `import tests.…`; no `tests/__init__.py`, no `pythonpath`). Only `python -m pytest` works: 146 files, 910 tests. | **Brief wrong.** "All 146 pass" is true only with `python -m pytest`. Clean CI would fail at once. |
| Full serial run, no keys | `python -m pytest`: 910 tests, **891 passed, 5 failed, 14 skipped**, 24.5 min. The 5 failures are all `test_owner_stock_media.py`. Skips: 11 need the avatar engine checkout (expected), 1 Windows symlink, and **2 in `test_render_jpeg_still.py` skip with "ffmpeg not installed" although FFmpeg is present**: the test looks only at `PATH`, while the product finds FFmpeg through `VP_FFMPEG` or the stack folder. | "All pass" is wrong without keys; 2 tests silently never run here. |
| Machine-dependent test | `test_owner_stock_media.py`: 5 of its tests fail without `PIXABAY_API_KEY` (`PipelineFailure: required secret … 'PIXABAY_API_KEY' is missing`). Three are named `…without_pixabay`, so the product itself may demand the Pixabay key even when owner media covers a scene. | Confirmed; may be a product bug, not just a test fixture. |
| Format / lint | CI's changed-file check against pre-merge main `40c3f85`: 40 files with new formatting issues **and 2 new lint errors** (F811 duplicate imports in `pipeline.py` and `test_r9_task2_script_review.py`). Whole repo: `ruff check .` 425 errors (161 are RUF001 on Urdu characters in tests, 121 unused imports, 64 import order), `ruff format --check .` 76 files. | Brief only mentioned format. |
| Types | Changed-file mypy: 4 errors (`observability.py:131`, `openverse.py:361-363`), as the brief says. Full `mypy src`: 7 (also `redaction.py:104`, `external.py:39`, `youtube.py:109`). | Confirmed, plus 3 older ones. |
| Unused values that may hide bugs | `ollama.py:1491` computes `lic_info` (the model licence) then declares MIT for every model; `pipeline.py:382/2182` build a `LedgerService` that is never used. | New. Will check, not delete blindly. |
| **Shared job registry** | `record_job_db` (`cli.py:133`) reads, changes and rewrites `.vp_jobs.json` with no lock and no atomic write, and swallows every error (a half-written file reads as `{}` and wipes all entries). Reproduced: 8 processes recording 200 jobs kept **21, 34 and 38** (3 runs); 2 processes × 1 job kept both. | **Confirmed**, with a second cause (below). |
| Why `test_item1_gate` fails in parallel | `vp approve` finds the approval bundle through the registry's `work_dir`. The test passes no `--work-dir`, so a lost entry makes approve look in the DB folder and stop with "No approval bundle is stored". Entries are lost by the race above **and** because `conftest.py:180` deletes the repo's `.vp_jobs.json` when any pytest process ends. | New: the teardown also deletes the **owner's live-job registry** whenever tests run in the working repo. |
| **Daily spend cap is per session, not per day** | `session_driver.py:726` gives each one-prompt session its own `jobs.db`. The $75 daily cap and the kill switch (`ledger/service.py:226-256`) sum spend only inside that DB, so two sessions (at once or one after another) never see each other's spend, and a kill switch set in one does not stop the other. Per-session typed caps still work. | New. Safety-relevant; part of goal 2. |
| Slow tests | One test, `test_r7_verification_e2e.py::test_news_middle_east_oil_urdu_e2e_verification`, took **611 s, 41% of the run**. The 12 slowest tests take about 1,250 s of 1,472 s (85%); next are policy gating 83 s, duration 79 s, approval gate CLI 74 s, offline e2e setup 58 s, YouTube private e2e 49 s. The other ~900 tests take about 4 minutes together. | Brief said "over 6 minutes"; it is 10 here. The cost sits in about 12 render-heavy tests. |
| Leftover PRs | #24: its only change not on main is formatting (its Windows-skip commit is already on main). #10 ⊂ #11 ⊂ #12 are one stack that also carries #9's two commits. #8 (flag-gated cut policy, dissolve fix, caption size) is **not** on main. #17's cost bug (`actual_cost_usd`) no longer exists on main; its script clamp overlaps main's local trim. #10-#12 contain ideas main lacks: OCR text check, frame/geometry checks, `footage_type`/`color_mode` gates, Gemini vision, a sturdier FFmpeg install step in CI. | Brief mostly right; #10-#12 are only partly replaced. |
| PROGRESS.md | 203 lines / 45 KB, "Updated: 15 Dec" while entries run to 17 Dec, does not mention the 24 Dec merges. | Confirmed. |
| Presenter bugs | Speaking rate: `config/targets.yaml:45` assumes Urdu 12.0 chars/s. Portrait layout: `media/portrait.py::presenter_top`. Captions: caption timing from alignment in the edit adapters. I have **not** read the run log yet (see decision D2). | Not yet verified. |

## 2. Approach per goal

**Goal 1 (clean clone passes).** Make `uv run pytest` collect (add `pythonpath = ["."]` to pytest config; smaller than moving helpers). Make the FFmpeg tests use the product's own FFmpeg lookup, so they run instead of skipping. Make owner-stock tests independent of keys: if the product needlessly requires Pixabay when owner media is enough, fix the product; otherwise give the test a fake secret, never a skip. Then fix the whole repo, not only changed files: one format-only PR, one lint+types PR, then switch CI from the changed-file scripts to full `ruff check .`, `ruff format --check .` and `mypy src`. *Why full rather than changed-file:* the changed-file gate is what let 425 lint errors pile up and makes any later edit to an old file fail unexpectedly. RUF001 on Urdu text is handled with ruff's `allowed-confusables` for the specific Urdu characters (the repo already ignores RUF001 for Urdu in four files), not by deleting text. Unused variables that look like bugs (`lic_info`, unused ledgers) get their own fix with a test, or a note, never a silent delete.

**Goal 2 (concurrent jobs).** Replace the single shared registry with one small file per job (`.vp_jobs/<job_id>.json`) written atomically (temp file + `os.replace`); readers still read the old `.vp_jobs.json` so existing jobs resume. *Why over a lock on one file:* no read-modify-write at all, nothing to corrupt, works on Windows without a lock library. Tests get their own registry folder through an environment variable, so they never touch or delete the owner's records. Then fix the daily cap: put daily totals and the kill switch in one machine-wide spend database shared by all sessions, with the check-and-reserve done in one write transaction (`BEGIN IMMEDIATE`), so two jobs cannot both pass the cap. This only makes the cap stricter. I will also audit the other shared files (default `vp_dev.db`, `run_approvals`, object store, caches) and fix anything else the same tests expose.

**Goal 3 (fast suite).** Target: full suite under 5 minutes on this PC. Start with the 12 tests that take 85% of the time: (a) shorten or share the expensive fixtures in them (render length, resolution, session-scoped renders) where the assertion does not depend on them; (b) add `pytest-xdist` and run `-n auto`, which is safe only after goal 2's isolation. *Why both:* parallelism alone leaves one 6-minute test as the floor. Coverage must not drop: same 910+ test ids and `pytest-cov` line coverage of `src` equal or higher, measured before and after.

**Goal 4 (leftover PRs).** For each PR, port its own tests onto main and run them: a test that fails on main means behaviour main lost. Carry over only what fails and is still wanted, in one salvage PR with the original tests. Expected verdicts (to confirm): #24 close (format-only, covered by the format PR); #17 close (superseded) unless its tests fail; #9 close (main has strict tag relevance) unless its tests fail; #10/#11/#12 close as superseded, carry the FFmpeg-on-PATH CI step, list OCR/frame-check/style-gate ideas as owner options (they change paid behaviour and need live runs); #8 rework only if you want the cut policy (D4), but carry the dissolve fix if its test fails on main.

**Goal 5 (PROGRESS.md).** After the code PRs: rewrite to one page (state per milestone, open PRs with links, blockers, decisions needed, last 10 dated lines), move the old log to `docs/progress-history.md` unchanged. Check every PR number and state against `gh pr list`.

**Goal 6 (presenter bugs).** After goals 1-2, one PR per bug, each with a test that fails on main and passes with the fix: (1) speaking rate: derive the expected Urdu rate from the run's measured alignment and fix the target; (2) portrait wide-shot cuts: build a portrait timeline with stock below and assert cut points and crops; (3) truncated alignment: feed a cut-off alignment and assert no caption has zero length. If the run log does not give enough to rebuild a case offline, I say so in the PR instead of guessing.

## 3. Pull requests, in order (each against main, one purpose)

1. `fix/tests-collect-clean-clone`: `uv run pytest` collects; owner-stock tests pass without keys; FFmpeg tests stop skipping.
2. `style/format-repo`: `ruff format .` only, no other change.
3. `fix/lint-and-types`: whole-repo lint and mypy clean; suspicious unused values fixed with tests or noted.
4. `ci/full-checks`: CI runs full lint, format, mypy and `uv run pytest`; sturdier FFmpeg step from #11.
5. `fix/job-registry-per-job`: per-job atomic registry; tests isolated from the real registry.
6. `fix/shared-daily-cap`: machine-wide daily cap and kill switch (needs D3).
7. `test/faster-suite`: slow fixtures trimmed, `pytest-xdist`.
8. `fix/salvage-leftover-prs`: only behaviour proven lost (may be empty → no PR).
9. `docs/progress-rewrite`.
10-12. `fix/presenter-urdu-rate`, `fix/presenter-portrait-wide-cuts`, `fix/presenter-truncated-captions`.

## 4. How I will prove each goal

- G1: in a new clone with no keys and no owner config: `uv sync --frozen`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src`, `uv run pytest -q -ra` all exit 0; counts posted (passed/failed/skipped, skipped must stay at today's number or lower). GitHub CI result too, once Actions runs (D1).
- G2: a test that starts 8 processes recording 200 jobs and asserts 0 lost (fails on main: 21-38 kept); two offline jobs run at the same time, each approved and resumed; two sessions whose combined reservations exceed the daily cap: the second is refused (fails on main).
- G3: wall time before/after on this PC and in CI, same test ids, coverage report before/after.
- G4: table per PR: tests ported, result on main, verdict, what was carried.
- G5: line count, and a script check that every PR number in it matches `gh pr view` state.
- G6: per PR, the test's failure output on main and pass on the branch.

## 5. Risks and decisions for the owner

- **D1. GitHub Actions billing.** Until it is fixed, "passes CI" is only my local proof. Please fix it before merging PR 1.
- **D2. Run log download.** I need `Run log.xlsx` from the Drive folder. Please confirm I may download it into a temp folder (never committed). If the folder needs your sign-in, put the file locally and tell me the path.
- **D3. Shared daily cap.** Making the $75 daily cap and kill switch apply across all sessions on this PC may stop a session that would run today. Approve PR 6, or tell me to leave it as a recorded finding.
- **D4. PR #8 cut policy.** Do you still want the flag-gated cut policy? If not, I carry only proven bug fixes from it.
- Risk: the format and lint PRs touch many files and will conflict with any branch not yet merged (only the leftover PRs, which I recommend closing). Mitigation: they are mechanical and land first.
- Risk: whole-repo lint may reveal real bugs; each gets its own commit and test, not a style fix.
- Avatar-offline CI needs the `AVATAR_ENGINE_DEPLOY_KEY` secret and the private engine repo; I do not change it.

## 6. Left out

No live or paid runs (spend $0; a real Urdu presenter run can follow later with a cap you set). No work on the avatar engine repo. No new product features from #10-#12 (listed as options only). No changes to the root `STATUS.md`, `PLANS.md`, `WORKLOG.md` beyond pointing to PROGRESS if they contradict it. No merging, closing or pushing to main.

---

# Coordinator's answer, 24 Dec 2026: APPROVED with changes

The full answer, with the final order of work, is in `reviews/WORK_ORDER_fix-agent_2026-12-24.md`. Follow that file.
