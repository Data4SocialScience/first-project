# Work order: safe and healthy main (24 Dec 2026)

This is the coordinator's final answer to `plans/PLAN_healthy-main.md`. **The plan is approved with the changes below.** Where this file differs from the plan or the first brief, follow this file. The limits in the first brief (`reviews/FIX_AGENT_PROMPT_2026-12-24.md`) still apply: no spending, no weakened safety rule, no skipped tests, no merging, closing or pushing to main.

An independent review has since scored the product 56 out of 100 (`reviews/ENGINEERING_REVIEW_2026-12-24.md`). It found two safety gaps your plan does not cover. They are now included, and the order has changed: money and approvals first, tidying later.

## Batch A: money, approvals, reliable records
Each item is one pull request with its own proof.
1. **Tests start on a clean clone** (your PR 1).
2. **Daily spend cap of $4.00.** The owner's decision: hard stop at $4.00, clear warning at $3.00, for all providers. No other cap may be higher than the daily one (`cost_cap_long_minor` is $15.00 today), so choose sensible values and explain them. December videos cost about $0.35 to $0.62, and the presenter job $1.86. Raising the daily cap must be a deliberate change by the owner, never possible from a brief, prompt, profile or environment setting.
3. **No double payment after a crash (new).** In `src/vp/providers/http.py`, around line 951, a paid call left as `SUBMITTED` is only blocked if this same process sent it. After a restart it is sent again. A paid call with an unknown result must never be sent again automatically, and the operator needs a clear, safe way to settle it and continue.
4. **Job records survive jobs running at the same time** (your PR 5), and tests never touch or delete real job records.
5. **The daily cap and kill switch count all sessions together** (your PR 6, approved). If the shared spend record is missing or locked, refuse to spend. Say which time zone the "day" uses, show what is left before each paid run, and give the owner a clear way to see and reset the kill switch.
6. **Honest approvals (new).** Today `vp approve` records "owner" for whoever runs it, a prompt can name any approver, and `vp resume --auto-approve` works on real jobs. The result we want:
   - no approval is ever recorded as the owner's by default or by accident
   - automatic approval is impossible on a real or paid job
   - a developer's test approval is clearly marked as a test everywhere it appears, and such a job can never be published
   - a full login is not needed yet; say what remains open until there is one

**Then stop and report.** The coordinator checks Batch A and the owner decides on merging.

## Batch B: clean code and fast checks (after A is merged)
7. Whole-repo formatting, alone. Add a short note to `AGENTS.md` on bringing an old branch up to date, because the developer has unpushed work.
8. Lint and types, with no change in behaviour.
9. **Model licences.** The code computes the model's licence and then records MIT for every model. Record the true licence of each configured model, and mark what cannot be confirmed.
10. Full checks in CI. Do not wait for the billing fix; local proof from a new clone is enough for now.
11. Faster tests. Keep at least one full-length end-to-end render test; it may be a separate CI job.

## Batch C: Urdu presenter and leftovers (after B is merged)
12. The three presenter fixes, one pull request each. You may download `Run log.xlsx` into a temporary folder. For the speaking rate, `targets.yaml` says 12 characters per second while earlier project notes say about 16 for real Urdu speech. Compare the evidence and explain the difference; do not fit the value to one run.
13. Leftover pull requests: your recommendations with evidence. Leave #8 open and do no work on its cut policy; carry over its dissolve fix only if its test fails on main.
14. The `docs/PROGRESS.md` rewrite. The owner did not approve any December video, so no document may say so (for example `job_62e9f2b30037`, "Approval 2 granted by the owner", with an "Owner verdict").

## Working rules
- You may stack pull requests inside a batch. Give the merge order.
- Another agent is planning work on footage selection (`providers/pixabay.py`, `visual_story.py`, `stock_probe.py` and the shot planner). Stay out of those files in Batch A. If you must change one, say so in your report.
- Run at most 4 tests at a time; the PC is shared.
- If something important changes, update your plan and ask before you go on.
- Report for each pull request: link, what changed in plain words, test counts and proof. End with what is still not fixed.

## Coordinator's check of A1 to A3 (24 Dec 2026)

**A1: accepted. A2: accepted with one change. A3: good design, with two gaps to close.** The coordinator read the code but did not run it.

**A2, change:** the $1.00 limit for a Short is too low. The next product goal is a vertical Urdu video with a presenter, and presenter costs count towards the same per-video limit (the December presenter job cost $1.86). Set the Short limit to $3.00, the same as long videos.

**A3, please prove or fix:**
1. **Long payment keys.** Retry keys are cut to 65 characters (`base_idem[:65]`), but the search for earlier attempts looks for the full key. Some keys look longer than 65 (`openverse:` plus a full hash, `owner16:` plus a hash). A crashed retry of such a call may therefore not be found and could be sent again: the final check only asks whether the entry is `SUBMITTED`, not whether this attempt is the one that submitted it. The result we want: a call is only sent by the attempt that has just recorded it.
2. **Record not saved.** If saving the `SUBMITTED` record fails, the code carries on and sends the call (`except: flush`). A crash after that leaves no trace of a paid call. If the record cannot be saved, do not send.

Rewriting `test_addition2_real_provider_settlement` as you describe is fine, as long as it checks the same charges.

**New stopping point:** finish A1 to A3, run the full suite once, push the three branches, open the three pull requests, and report. This saves the work on GitHub and lets the owner merge it. Then continue with A4 to A6 without waiting, stacked on top.

## Coordinator's check of Batch A, #45 to #50 (24 Dec 2026)

**#45, #46, #47, #48: accepted.** Read in full; affected tests re-run without keys on the #48 tip, all pass. Changed tests still check the same things.
**#49 and #50: good design, three problems to fix before merge.** Each was reproduced offline on `53e84f4`. The probe is `reviews/probe_batchA_2026-12-24.py`: copy it into `tests/` to run it, do not commit it as is.

1. **#49: one presenter scene can stop every session.** `avatar_scene.py:140` lowers its own daily cap to $1.80, but that number is now compared with the total of all sessions. After $0.50 of other spend, a $1.63 presenter job is refused and the kill switch turns on for everyone ("daily cap $1.80 reached") with $3.50 still left. Result we want: only reaching the configured $4.00 daily cap turns the shared kill switch on, and a job's own lower limit only limits that job.
2. **Presenter: a retry gets past the kill switch.** Older than this batch, but it belongs with #49. With the switch on, the first try of a Hugging Face presenter job reserves and is refused at submit. The second try finds the entry RESERVED, skips both steps (`lipsync_avatar.py:264`) and starts the job. Result we want: the same rule as #47. A paid presenter job starts only from an attempt that has just passed the caps and the kill switch and recorded SUBMITTED; recovering a job that was already sent must still work without paying again.
3. **#50: December jobs can no longer be opened.** On a job database made before #50, `vp status`, `vp approvals list` and `vp approve` crash with "no such column: approvals.approver_role". Result we want: older jobs open normally and show their approvals as "unknown, not the owner's".

Add a test for each that fails without the fix. Fix 1 and 2 on `fix/shared-daily-cap` and 3 on `fix/honest-approvals`, keep the stack in order, re-run the full suite on the #50 tip (split into parallel parts, but not so many that video renders time out), push and report. No new features. Then stop.
