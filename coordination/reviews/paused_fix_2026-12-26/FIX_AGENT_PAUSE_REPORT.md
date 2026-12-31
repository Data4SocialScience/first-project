# Fix agent's report when paused (26 Dec 2026). A claim, not yet checked by the coordinator

Based on commit `0dab8e2` (`fix/shared-daily-cap`, #49). Backup here: `fixes_1_and_2.patch` plus the new test file. The live copy is uncommitted in `fix_healthy_main`.

**Done, not committed**
- Fix 1: the presenter scene's $1.80 limit only limits that job. Other sessions' spend is checked against the $4.00 daily cap, and only reaching $4.00 turns the shared kill switch on. A brief cannot set or raise the $4.00 cap.
- Fix 2: a presenter retry that finds the job reserved but not sent goes through the kill-switch check first. A job recorded as sent with nothing to recover from is never sent again; it is marked unknown and the error says how to settle it. Recovering a sent job still works without paying again.
- `tests/test_presenter_spend_guard.py`: 5 tests, 3 failed before the fixes. With the targets tests: 12 passed, after the last change.
- Related test files: 255 passed, 0 failed, 12 skipped, run just BEFORE the last change. Lint and types pass on changed files.

**Not done**
- Commit on #49, then merge that branch into `fix/honest-approvals` (#50) without rewriting history.
- Fix 3 on #50 (old job databases crash). The agent's idea, for information only: add the missing approval column, default "unknown", when a job database is first opened. The next lead decides.
- Full suite on the #50 tip, push both branches, update the PR texts, report.
