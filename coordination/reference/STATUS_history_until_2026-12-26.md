# Current status: content engine (evaluator's working notes)

Update this file at the end of each review. Last updated 2026-11-10.

- **`main` at `6e12bd6`.** It has a proven real-run history (reference job `job_8414348dd4c7`, at `3dba9d5`).
- **Commit `2c9c054`** (visual stories, unique Pixabay sources) **has not been verified by a real run.**
- **PR #1 `feat/supplied-narration`: APPROVE WITH NOTES.**
  - 4 of 4 tests pass;
  - the FFprobe fix is correct;
  - lint warnings were already present on `main` (488; the branch adds 1).
- **PR #2 `feat/supplied-narration-linux-ci`: FIX BEFORE MERGE.**
  - `c8b5bb8` (103 files, mostly autofix and formatting) should be its own pull request.
  - The guard check flags 59 test functions removed or renamed in that branch. Confirm whether these are only reformatted signatures.
- **`parked/lipsync-integration`** (on GitHub): an earlier single-scene avatar adapter from 2026-10-17, based on old `main` (53 commits behind). Reference only.
- **Open known defect:** the true peak of the supplied-audio render reaches +0.9 dBFS. QC allows at most −0.5. There is no limiter after the single loudness pass.
- **Avatar boundary gaps** (see `ADAPTER_REQUIREMENTS.md`):
  - `AvatarRequest` has no interval fields;
  - `audio_alignment_offset_s` defaults to 0.0;
  - the `aspect_ratio` field allows 9:16, but the engine is landscape-only.
- **Waiting for owner decisions:**
  - the cost target (see `ACCEPTANCE.md` C6);
  - whether the final timeline stays at 25 fps when the video has avatar scenes (see `ADAPTER_REQUIREMENTS.md` item 4).

## Update 2026-11-26 (PR #6 review)

- **PR #6 `feat/pipeline-lipsync-orchestration` (head `94dd3b6`): APPROVE WITH NOTES (ceiling).** Report: `reviews/2026-11-26_PR6_lipsync-orchestration.md`.
  - It supersedes #1, #3, #4 and #5 (identical or re-implemented commits), except #1's CI commit `9006a76`, which is not included. `c8b5bb8` is absent.
  - To fix or accept before merge: consent is checked only after the paid GPU job; on resume the bridge is re-launched with `render`, so avoiding a second payment depends on the engine; there is no engine version pin.
  - Owner decisions: 9:16 is now sent to the engine (Shorts); `offline_fixture_rehearsal` lets production profiles bind fixture adapters.
  - Suite at `94dd3b6` (Windows, e2e file excluded): 490 passed, 4 failed, 5 skipped, the same forward and reversed. 2 failures come from this PR (CLI help width, symlink privilege); 2 were already present on `main` (date-hard-coded test, `vp` not on PATH).
  - Lint: 488 → 493. CI stops at Lint, so no tests run in CI.
- **Stale:** the `audio_alignment_offset_s` gap is fixed in #6 (the default is now `None`). The true-peak limiter (`104c8e6`) still needs a real-render measurement.

## Update 2026-11-27 (coordinator first actions)

- **No new commits:** pipeline PR #6 head still `94dd3b6`; pipeline `main` `6e12bd6`; engine `main` `754daa9`. Open: pipeline #1–#6, engine #1–#3.
- **VERIFIED:** engine `main` rejects 1080×1920 (`src/lipsync/media.py:217`, `V1_CFR25_OR_CFR30_1080P_SOURCE_REQUIRED`); engine PR #1 (`1f489b1`) accepts both. So #6 depends on unmerged engine PR #1 → merge and pin as a pair.
- **VERIFIED:** PR #6 adds no engine commit/version pin.
- **Safeguards (section 3):**
  - Pipeline: has `AGENTS.md`, `.github/workflows/ci.yml`, `docs/CONTRACTS.md` (internal Pydantic stage contracts, not the versioned engine boundary). Missing: `CONTRACT.md` (engine boundary + pin), `ACCEPTANCE.md`, `CODEOWNERS`, `CLAUDE.md`.
  - Engine: has `AGENTS.md` only. Missing: CI, `CONTRACT.md`, `ACCEPTANCE.md`, `CODEOWNERS`, `CLAUDE.md`.
  - Branch protection and rulesets: unavailable on both (private repo, free plan; GitHub returns 403 "Upgrade to GitHub Pro").
- **CI:** `ci.yml` runs ruff check → ruff format → mypy → pytest → alembic in one job; first step fails, so nothing after it runs. Note for the developer: `reviews/NOTE_FOR_EESA_2026-11-27_CI.md` (also tells him the crop advice is superseded).

## Update 2026-11-27 (engine PRs #1–#3 reviewed by avatar evaluator)

- Report: `C:\Users\L14\Documents\Codex\avatar_evaluator\reviews\2026-11-27_engine_PR1-3.md`. #1 APPROVE WITH FIXES (stale test stub `tests/test_handshake_latency_review.py:104` `verify_video(self,path,frames)` → 11 recovery tests fail, VERIFIED stub signature); #2, #3 APPROVE WITH NOTES.
- Engine resume never resubmits; render identity = footage+audio hashes, interval, frozen settings (evaluator; #1 doesn't change it). Relevant to PR #6 blocker 2.
- **Owner to confirm:** #3 commit `47d81af` (Eesa, 2026-11-25) adds a `research/SCORES.md` row "Owner ACCEPTED … 2026-11-24" for A100 Job `6b05e376…` (English dubbing 10 s), evidence in an unknown repo `lipsync-blue-test`. One of the 32 unlogged Jobs. Owner scores must be written by the owner/evaluator only.
- **Resolved 2026-11-27:** owner confirms he accepted Job `6b05e376…` on 2026-11-24, so the SCORES.md row is true. Rule stands: only owner/evaluator write scores and acceptances. `lipsync-blue-test` repo still unexplained → ask in run log.

## Update 2026-11-29 (coordinator re-review after Isa's fixes)

- **CE #7** `fix/ci-independent-tests` @ `93d6054`: lint/types/tests separate jobs; changed-files lint + mypy; FFprobe discovery fix; stale date + host-path fixtures fixed. No tests removed, no skips added. CI: **389 tests, 0 failed, 0 skipped**. Verdict **APPROVE**. Note: `on: push` + `pull_request` runs every PR twice, Windows minutes bill ×2, tests ~25 min → CI minutes cost.
- **Avatar #1** @ `a3d6f9a`: stub fixed (`verify_video(..., width, height)`), `hf_executable` must be absolute (example uses a placeholder path; owner's real backend config needs the full path). #3 @ `f677329` contains #1 (range-diff identical) + #2 + #3. **CE #6 pins engine `f6773290…` = #3 head → merge engine PRs with merge commits (no squash/rebase) or the pin SHA disappears.**
- **CE #6** @ `c15ce32` (not rebased on #7). CI: lint (old script crash) + types fail; tests **527, 5 failed, 11 skipped** (2 CLI help + 3 profile-path tests: ANSI colour in CLI output on CI); **integration 32 passed, 0 skipped** (pinned engine, deploy key) ✔.
  - Blocker 1 consent-before-submit: **NOT FIXED** — still only `pipeline.py:2647` at policy QC (after render); no pre-submit check or test.
  - 2 resume: FIXED (`lipsync_avatar.py:296` render→resume; changed inputs → INTEGRITY_FAILED, no resubmit); batch reuses completed parts.
  - 3 pin: FIXED (`config/lipsync_engine.json`).
  - 4 ledger: PARTIAL — estimated charge + cost/avatar-minute recorded as ESTIMATED evidence; ledger keeps reservation (`lipsync_avatar.py:329`). Acceptable if reconciled against HF billing.
  - 5 rehearsal flag: FIXED (removed; separate `offline_lipsync_rehearsal` profile; any-path test exists).
  - 6 tests/lint: NOT DONE in CI (5 failures, mypy errors in new `src/vp/domain/lipsync_rights.py`).
  - Isa's "Windows CI green" is true for #7 and the integration job only, FALSE for #6's own CI.
- **Owner decision 2026-11-29:** consent-before-submit (blocker 1) is **deferred to before commercial launch**, not required for merging #6. Until it is built: only footage of people with recorded consent (owner's own presenter footage) may be sent to Hugging Face. Track it as a launch blocker (with the InsightFace licence).
- **Engine tests (local, Windows, no FFmpeg):** #1 @ `a3d6f9a` **191 passed, 0 failed** (was 11 failed) → APPROVE. #3 @ `f677329` **218 passed, 1 failed, 5 skipped**; the failure is `test_static_photo_prepares_real_request_offline` calling `ffmpeg` without a skip-if-missing marker (environment, nit) → APPROVE WITH NOTES. #2's content is inside #3 → close #2 after merge.
- **Merged 2026-11-29 (owner said "merge all that can be"):** CE #7 → pipeline `main` `5caf3c0`; engine #1 → `4ab6d4a`, engine #3 → engine `main` `9482b82` (merge commits; pin `f677329` reachable). Engine #2 closed (included in #3). CE #1, #3, #4, #5 stay open until #6 merges.
- **Next:** Isa updates #6 against main (it carries older copies of #7's commits), fixes 5 CLI tests (ANSI colour), mypy in `lipsync_rights.py`; then re-check CI and merge. Note: `reviews/MESSAGE_FOR_ISA_2026-11-29.md`.
- **2026-11-29 Isa:** `lipsync-blue-test` (now renamed `ce-avatar-lab`) is his **local folder** holding records of all his Hugging Face runs; not a repo we have. The 32-Job run log is still owed; it should come from that folder.

## Update 2026-11-29 (CE #6 re-check after rebase)

- **CE #6** @ `d3bc0b7`, rebased on main (46 commits), MERGEABLE. CI all green, one run per push: tests **529, 0 failed, 11 skipped** (the 11 are the cross-repo tests, which run in the integration job); integration green (36 min). No tests removed, no skips added since `c15ce32`. CI triggers fixed: `push` only on main, `concurrency` cancel-in-progress, integration `paths:` filter. Verdict: **APPROVE WITH NOTES** (consent-before-submit deferred by owner; ledger keeps estimates as evidence, not settled).
- **Engine #4** @ `9127e4f` (+2): skip-if-no-FFmpeg on the static-photo test. **APPROVE**.
- **GPU log** `docs/HF_GPU_JOB_LOG.md` (in #6): 33 Jobs, 25 completed / 5 cancelled / 3 error, 114 min running ≈ **$4.77** at $2.50/h (estimate). Gives ID, date, result, seconds only — **purpose, inputs, outputs and code version still missing** (kept in his local `ce-avatar-lab`). Job 33 `6b098feb…` ran **2026-11-27 14:12 UTC**: check whether the owner approved it.
- **Merged 2026-11-29 (owner "Yes, merge both"):** CE #6 → pipeline `main` `22fb73a`; engine #4 → engine `main` `d00c600`. CE #4, #5 closed (0 unique patches vs main). CE #1 (2), #2 (6), #3 (2) still show unique patches by patch-id (rewritten in #6 / #7, or `c8b5bb8`); left open for the owner's decision.
- **Next:** first real run with an avatar scene, 16:9 + 9:16, pinned engine, owner-approved cap, owner scores both gates. Owner's real backend config needs an absolute `hf_executable` path.
- CE #1, #2, #3 closed as superseded (owner OK 2026-11-29). No open PRs in the pipeline repo.
- **Owner decision 2026-11-29:** Isa has **standing permission to run Hugging Face GPU Jobs** without asking first (supersedes the per-run approval rule for his work). Coordinator still tracks spend via `docs/HF_GPU_JOB_LOG.md` and the HF billing page; job 33 (27 Nov) question is moot.
- **Owner direction 2026-11-29:** output format is chosen per job (brief `format: long_form` = 16:9, `shorts` = 9:16; already how main works). A GPU run renders only the chosen format; both only when asked for. Single-format 45 s scene ≈ $0.58–0.74/avatar-min (meets the $1 gate). Batching task revised: several segments per Job, not 'always both formats'.
- **2026-11-30:** 2-week plan to 14 Dec written as a Claude Doc: https://claude.ai/artifact/6vaAHJJUCCCwfJXsRYn4Hr (M1 2 Dec first avatar video; M2 7 Dec cost/batching; M3 9 Dec quality + Short; M4 14 Dec three videos ≥8, ≤$1/min). Replaces Isa's SUPERVISOR_PLAN (one 10 s clip by 23 Dec).

## Update 2026-12-04 (CE #8, #9 review)

- **CE #8** `lab/ce-cut-policy-only` @ `7a01af3` (+1159/−242, 9 files): flag-gated (`VP_CE_CUT_POLICY`, default off) speech-pause cuts + 3 "teaching" style profiles. CI green: 536 tests, 0 failed, 12 skipped (11 cross-repo + **1 new placeholder skip** `test_shot_plan_requires_shot_sequence_pattern_schema` "not enforced yet"). **Not fully flag-gated:** caption default `font_size_px` 54→160 and minimum 64→160 in `edit_adapters.py` apply to every video. pipeline.py +474/−176 mixes reformatting. No real render. Verdict **FIX BEFORE MERGE**.
- **CE #9** `lab/pixabay-tag-relevance` @ `68a3189` (+686/−192): rejects Pixabay hits whose tags miss the query's head noun; plus hard-coded `_BOTANICAL_QUERY` / `_BOTANICAL_CONFLICT_TAGS` lists (lipstick, koi, skyline…) = tuned to one plant video. CI green: 537, 0 failed, 11 skipped. Only 8 unit cases; fixtures got tags added. Risk: stricter tag match thins already-thin news stock. No real-search evidence. Verdict **FIX BEFORE MERGE** (topic list → config or remove; before/after hit counts on real queries).

## Update 2026-12-05 (M1 stack review: CE #14 → #15 → #16)

- Stacked PRs (#14 base main, #15 base #14's branch, #16 base #15's). All CI green incl. integration. Safety counts unchanged through the stack (`require_approved` 5, `raise PipelineFailure` 27); no skips added; "removed" tests in `test_r13_b1_script_length.py` are reformatted (4 → 15 tests).
- **#14 [M1-T1-T3]** @ `fc66cf5` (+3134/−225): brief validation before any provider call; script styles **news, explainer, marketing** only (sad, storytelling, motivational missing); bilingual research; marketing uses `offer_facts`. Adds optional **Gemini** (`gemini-3.5-flash-lite`) and OpenAI text providers via `VP_M1_PROVIDER`; default stays Ollama when its key is set. **Gemini cost recorded as $0** (`http.py`). APPROVE WITH NOTES.
- **#15 [M1-T4]** @ `81a5341`: live runs stop at Approval 1; length repair edits the current script; marketing claims checked against offer facts. Heavy reformatting in `pipeline.py`. APPROVE WITH NOTES.
- **#16 [M1-T5]** @ `30deb32`: news/explainer kept inside sources; leftover unsupported clauses stripped (`drop_unsupported_clauses`), saved as a new artifact, re-checked, still fails closed. Open question: does Approval 1 show what was stripped, and is length re-checked after? APPROVE WITH NOTES.
- No real M1 run yet (M1 done-when needs one real brief per style passed at Approval 1).
- **Drift:** 9 open PRs. #10, #11, #12 are three competing stock-vision approaches (Pixabay select-clip, OpenAI vision, Gemini vision; +2.8k/+4.7k/+5.3k) overlapping #9. #8, #9 still waiting for fixes. #13 progress log open.
- **Merged 2026-12-05 (owner "Yes, merge them"):** CE #14, #15, #16 → pipeline `main` `1458cb2` (merge commits; #15/#16 retargeted to main first). Notes for Isa still open: Gemini cost $0, 3 missing styles, stripped-line visibility at Approval 1, real M1 runs, close 2 of #10/#11/#12.

## Update 2026-12-08
- CE #13 merged (210588f, head 43c07b1): AGENTS.md rule + docs/PROGRESS.md (living owner log). Stale as of 5 Dec: #14-#16 shown unpushed, IDs M1-01 not M1-T1. Isa to refresh in next PR.
- PROGRESS.md owner decisions open: 3 vs 6 styles; pick one of #10/#11/#12; drop "time spent" at Approval 2; M5-05 cut. 5 live text runs, 0 reached Approval 1.

## Update 2026-12-24
- Merged on the owner's "merge everything": CE #27, #21, #22, #23, #25, #28-#44 -> main `2c726d5` (merge commits, tree identical to the locally tested code). Not merged: #8, #9, #17, #10, #11, #12 (conflicts), #24 (spacing only).
- Tests: 146/146 files pass locally (3 needed a re-run alone or with less load). Format check fails on many files, 4 mypy errors. GitHub Actions blocked by billing since about 10 Dec.
- Developer away about 2 weeks. New agents work plan-first; prompts in reviews/, plans in plans/. Handover rewritten.
- Developer shared a work log and a runs folder (links in the handover). The 17 Dec Urdu presenter run and its 3 fixes are not on any GitHub branch; push requested through the owner.
- Developer unreachable while away (owner, 24 Dec). The 3 unpushed presenter fixes are now goal 6 of the fix agent. On return: push the originals, back up `lipsync-runs` and `ce-avatar-lab`.
- Owner confirmed: did NOT approve `job_62e9f2b30037` (coffee, 15 Dec), although docs/runs says "Approval 2 granted by the owner" with an owner verdict. No December approval is the owner's.
- Fix-agent plan approved with changes (batch A = PRs 1-6, B = 7-12). New findings: `uv run pytest` fails at collection on a clean clone; daily cap/kill switch are per session (`session_driver.py:726`); tests delete the repo `.vp_jobs.json` (`conftest.py`). D3 waits for the owner; D4: #8 stays open, no work.
- Owner decision: daily spend cap $4.00 hard stop, warning at $3.00, all sessions together (was $75 per session). In the fix agent plan as part of batch A.
- Engineering review done: 56/100, ladder step 3 of 7. Coordinator confirmed in code: resend of SUBMITTED paid calls (`http.py:951`), owner-default approvals and `--auto-approve` on real jobs. Both added to the fix agent's Batch A (`reviews/WORK_ORDER_fix-agent_2026-12-24.md`). New footage agent prompt written.
- Fix agent: A1 + A2 done, A3 WIP, local only (`fix_healthy_main`, `d89c4e4`). Coordinator read the diffs: Short cap back to $3.00; two A3 gaps to close (retry keys cut at 65 characters; call sent even if the SUBMITTED record fails to save).

## 2026-12-24: Batch A reviewed (#45–#50)
- #45 c900455, #46 4340efc, #47 a3614f3, #48 79fe58c: accepted, waiting for the owner's OK to merge (in this order, merge commits, retarget each to main).
- #49 0dab8e2, #50 53e84f4: held for three small fixes. See the end of reviews/WORK_ORDER_fix-agent_2026-12-24.md.
- Agent reports 968 passed, 0 failed, 12 skipped on #50; the coordinator re-ran only the affected files (all pass).
- No paid runs until #49 is merged and the owner has run `vp spend init --by <name>`.
- Presenter limits under the $4 cap: each segment (max 45 s) reserves $1.63, so one paid segment per video ($3.00 limit) and two per day.
- After the daily cap is hit, the kill switch stays on until a person turns it off, also on the next day.
- Update, 24 Dec: #45 to #48 merged on the owner's OK. Main is d3de123, identical to 79fe58c. #49 and #50 still open for the three fixes; retarget #49 to main before merging it.

## 2026-12-26
- Fix agent paused by the owner (token use). Fixes 1 and 2 uncommitted in fix_healthy_main, backup in reviews/paused_fix_2026-12-26/. Fix 3, full suite and push not done.
- Owner decisions: agents will run from another Windows user on E; everything may move there, keys and old results included; the coordinator never writes plans; plan requests ask for the planner's best thinking. Handover rewritten.
- Owner decision: the product is a client-facing SaaS, prompt in, finished video out, as automated as possible, with own clips, own script and on-screen text. Details in COORDINATOR_HANDOVER.md section 7.
- Owner decision: the client confirms the finished video with one click before publishing.
- Owner approved the team (7 leads plus evaluator) and three phases. More than two builders may run when unrelated; leads may start helpers, used sparingly.
