# Review request: PR #6, "Feat/pipeline lipsync orchestration"

Act as the content-engine evaluator under `EVALUATOR_CHARTER.md`, following the steps in `PR_REVIEW.md`.

- **PR:** #6 by `eesa-shoaib`, branch `feat/pipeline-lipsync-orchestration`, head `94dd3b6`, base `main` at `6e12bd6`.
- **Size:** 58 files, about +7,500 lines.
- **Real runs:** none. The pull request says no paid GPU run or visual assessment was done.

## Token budget: be economical

- **Do not read the whole diff.** Use `git diff --stat` and `tools/check_pr.py` to find what matters. Read line by line **only the risky files and the code behind points 1–7 below**. For everything else, use `grep` or `git show <sha> -- <file>` on demand.
- **Long commands:** run them in the background, write their output to a file, and read only the summary line. For tests, use `pytest -q -p no:cacheprovider --junitxml=…` and read the counts and any failure names, never the full log.
- **Read nothing twice.** Batch independent commands into one turn.
- **Don't paste large output** into your reasoning or into the report.
- **Report:** at most about 120 lines. Findings are one line each, with the file and line, the evidence and a fix.

## Points to settle (one line of evidence each)

1. **Supersession.**
   - Run `git range-diff` of PR #1, #3, #4 and #5's commits against their rebased copies in #6. Are they identical, and is it safe to close #1, #3, #4 and #5 after #6?
   - Confirm that PR #2's catch-all commit `c8b5bb8` is absent from #6.
2. **Portrait (required by the owner).** The owner requires native 1080×1920 lip-sync, alongside 1920×1080, at equal quality (option (a), 2026-11-27). This supersedes `ADAPTER_REQUIREMENTS.md` item 5. Verify that:
   - each format is requested and lip-synced natively, with no crop or stretch of a landscape result;
   - both outputs keep their dimensions;
   - the cost of two renders per scene is enforced within the budgets.
3. **Money.** Every paid avatar path:
   - needs an owner-created approval;
   - respects run and batch budgets (`676a29e`);
   - never re-sends a job whose outcome is unknown;
   - writes spend to the ledger.
4. **Consent.** `dbe355f`, `6505b0e` and `1107125`: no face is processed without a recorded consent or rights entry, and this is not bypassable by default settings.
5. **Timing and QC.**
   - The `presenter_clock` check only **adds** a check.
   - `narration_aligned: continue` does not exempt presenter clips from other QC checks.
   - Batch outputs are joined with the narration added exactly once.
6. **Recovery.** `94ef61c` and the resume path: resuming after a partial batch failure never re-pays for completed segments.
7. **`94dd3b6`** (a mixed commit): list its non-documentation changes.
8. **Engine boundary.** Which avatar-engine version or commit is called, and how it is located. Is it pinned?
9. **CI.**
   - Count Ruff errors on `main` and on the branch, and give the difference.
   - State that the `checks` job stops at lint, so no tests run in CI.

## Tests

1. Run the pull request's new and changed tests.
2. Run the full suite from a clean clone, **forward and `--reverse`**, both in the background, reading only the summary lines. `VP_NETWORK_POLICY` must be unset.
3. **Skip** `tests/test_lipsync_pipeline_e2e.py`, which needs the external engine. Note it as untested.
4. **Never** run anything paid or GPU-backed.

## Output

- **Verdict:** at most **APPROVE WITH NOTES**, because risky files are touched and there is no real run.
- List the merge conditions, including one real run with an avatar scene, approved by the owner at both gates, within the budget.
- Write the report to `reviews/2026-11-26_PR6_lipsync-orchestration.md` using the `PR_REVIEW.md` template, and add one line to `reviews/LOG.md`.
- "Notes the owner may forward" must be neutral, and must never quote `evaluation_system/` files.
- Delete your clone afterwards. Do not touch the pull request or the developer's branches.
