---
name: content-engine-evaluation-system
description: "Owner's private evaluator files for content engine + avatar adapter (2026-11-10) — location, rules, and that they must never go to the developer"
metadata:
  node_type: memory
  type: project
  originSessionId: 3e821914-adc3-44d2-a113-a0134d82c4c9
  modified: 2026-11-10T18:44:57.232Z
---

Private evaluation system at E:\content-engine\coordination\reference\ (outside the git repo). Files: README, EVALUATOR_CHARTER (read-only toward developer, own clone, no spend without owner OK, VERIFIED/UNVERIFIED/FALSE claims), ACCEPTANCE (A safety invariants, B engineering, C milestone done = real run + owner score ≥8 + 3 runs + ≤$1/finished min, ≤$0.60/avatar-min), RISKY_FILES, ADAPTER_REQUIREMENTS, PR_REVIEW, MILESTONE_EVALUATION, WEEKLY_SUMMARY_PROMPT, reviews/LOG.md (PR #1 approve-with-notes, PR #2 fix-before-merge). Added 2026-11-10: CLAUDE.md (auto-imports rules), STATUS.md, tools/check_pr.py (run with repo .venv python -I), cost target ≤$1.00/avatar-min for scenes ≥20 s ($0.60 goal), adapter must request 16:9 only. Added COMMERCIAL_READINESS.md (owner's real goal = commercial automated video system, not MVP; production-grade claim VERIFIED only when sections 1–5 MET) + ACCEPTANCE E. Shared inbox with avatar evaluator: E:\content-engine\archive\documents\evaluation_inbox.md; avatar kit at E:\content-engine\archive\avatar_evaluator.

**Why:** owner explicitly does not want evaluator files sent to the developer (Essa, who now owns both repos); one evaluator per repo, avatar engine evaluated by the avatar owner agent.
**How to apply:** never commit these into either repo or forward them; evaluator sessions start fresh in that folder. Related: [[essa-integration-report]], [[video-pipeline-evaluation]].
