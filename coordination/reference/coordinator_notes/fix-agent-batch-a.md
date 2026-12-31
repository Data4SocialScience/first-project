---
name: fix-agent-batch-a
description: Fix agent Batch A (2026-12-24) — six stacked PRs #45–#50 on content-engine-video-pipeline, clone paths, what the owner must do, what stays open
metadata:
  type: project
---
Batch A of the fix agent's work order (`evaluation_system/reviews/WORK_ORDER_fix-agent_2026-12-24.md`) finished 2026-12-24. There are six stacked PRs on Data4SocialScience/content-engine-video-pipeline, merged in this order:
1. #45 clean-clone tests
2. #46 $4 daily cap ($3 warn, Short $3)
3. #47 no resend after crash, plus `vp ledger unknown/settle`
4. #48 one job record file per job
5. #49 shared daily cap/kill switch at `~/.vp/spend.db` plus `vp spend`
6. #50 approver_role / `--as-owner`, no auto-approve on real jobs, owner-only publish

Full suite on the tip: 968 passed, 0 failed, 12 skipped. GitHub Actions jobs never start (account billing), so the PR checks show red.

Clone: `content-engine-full-pipeline\fix_healthy_main`; evidence in `fix_healthy_main_evidence\`; second worktree `fix_suite_run`.

**Why:** the owner must run `vp spend init --by <name>` once after #49 merges, or every paid call is refused, on purpose. Real runs then need `vp approve --by <name> --as-owner` to be publishable.
**How to apply:** for Batch B, start from #50's branch. Still open:
- no login, so `--as-owner` and the run-approval JSON are unsigned
- pixabay.py asks for the key even when owner media covers the scene
- legacy lint debt
Related [[engineering-review-2026-12-24]], [[content-engine-evaluation-system]].
