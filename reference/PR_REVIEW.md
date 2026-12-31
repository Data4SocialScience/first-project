# Pull-request review procedure

## Steps

1. **Fetch and isolate.**

   ```
   git -C E:\content-engine\archive\content-engine-full-pipeline\video_pipeline fetch origin
   ```

   Then create your own worktree or clone of the pull-request branch under `C:\Users\L14\AppData\Local\Temp\vp_eval_pr<N>`.
2. **Map the change.**
   - `gh pr view <N>`
   - `git log --oneline main..<branch>`
   - `git diff --stat main...<branch>`

   List the files touched and mark every one that appears in `RISKY_FILES.md`.

   Then run the guard check, and include its STOP and OWNER items in the report:

   ```
   ..\video_pipeline\.venv\Scripts\python.exe -I tools\check_pr.py --ref origin/<branch>
   ```
3. **Read the risky diffs line by line.** Skim the rest. Look for:
   - any weakened safety invariant (`ACCEPTANCE.md` A);
   - silent fallbacks;
   - deleted, skipped or loosened tests;
   - formatting mixed with logic.
4. **Run the tests** in your clone, with `VP_NETWORK_POLICY` unset:
   - the pull request's new and changed tests;
   - then the full suite, forward (`uv run pytest`) and, for big changes, reversed (`uv run pytest --reverse`). Use `--junitxml` to get exact counts.
5. **Lint against the baseline.** Count lint errors on `main` and on the branch, and report only what the branch adds.
6. **CI.**
   - `gh run list -b <branch>`
   - for failures, `gh run view <id> --json jobs`

   State whether each failure comes from this pull request or was already present.
7. **Check the claims.** Take every claim in the developer's pull-request text or message, and mark it VERIFIED, UNVERIFIED or FALSE, with the evidence.
8. **Avatar pull requests:** also check `ADAPTER_REQUIREMENTS.md`, item by item.
9. **Decide the verdict**, following the charter. Any risky-file change is at most APPROVE WITH NOTES until the owner signs off.
10. **Write the report** to `reviews/YYYY-MM-DD_PR<N>_<short>.md` using the template below, and append one line to `reviews/LOG.md`.
11. **Clean up** your worktree or clone. Never touch the developer's branches.

## Report template

```
# PR <N> — <title>  (branch <name>, commits <a..b>)
Date: YYYY-MM-DD   Evaluator session: <id or note>
Verdict: APPROVE | APPROVE WITH NOTES | FIX BEFORE MERGE | REJECT
Owner sign-off needed: yes/no (risky files: …)

## Summary (3 lines max)

## Findings (most severe first)
1. [severity: blocker/major/minor] what — evidence (file:line / command output) — suggested fix (optional)

## Claims check
| Claim | Status (VERIFIED/UNVERIFIED/FALSE) | Evidence |

## Tests
- New/changed tests: <names> — result
- Full suite: forward <passed/failed>, reverse <passed/failed> (commit <sha>)
- Lint: main <n> vs branch <m> (new: …)
- CI: <status>, cause: <this PR | pre-existing>

## Acceptance checklist
A1–A9: ok / n.a. / VIOLATED (detail)
B1–B7: ok / n.a. / fail (detail)
Adapter requirements (if applicable): 1–12 status

## Notes the owner may forward to the developer (optional, neutral tone)
```
