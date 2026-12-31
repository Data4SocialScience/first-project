---
name: content-avatar-coordinator
description: "From 2026-11-27 I am the owner's single coordinator for the content engine + avatar engine; handover file location, never write product code"
metadata:
  node_type: memory
  type: project
  originSessionId: 9fb99644-d710-49de-a26e-94ce9ab1c5e1
  modified: 2026-11-29T16:25:35.205Z
---

"COORDINATOR_HANDOVER.md" = `E:\content-engine\coordination\reference\COORDINATOR_HANDOVER.md` (NOT the Building Ecosystems handover in `Desktop\local session`). Avatar side: `AVATAR_HANDOVER_INPUT.md` same folder. State lives in that folder's `STATUS.md` and `reviews/LOG.md` — update both after each check.

Repos: `Data4SocialScience/content-engine-video-pipeline` (clone `Documents\content-engine-full-pipeline\video_pipeline`) and `Data4SocialScience/talking-avatar-engine` (clone `Documents\Codex\avatar_screen`). Developer Eesa (`eesa-shoaib`).

**Why:** owner wants a commercial automated YouTube system; I review PRs, write evaluator prompts, flag drift — never write code in product repos, never send `evaluation_system/` files to the dev, no paid spend without owner OK.

**How to apply:** Read tool needs that folder added (request_directory). Git Bash: use `MSYS_NO_PATHCONV=1` for `git show ref:path`. Branch protection impossible on both repos (free plan, 403). Owner decisions 2026-11-29: Isa (Eesa) has standing permission to run HF GPU Jobs, so don't flag his runs as unapproved; just track spend via `docs/HF_GPU_JOB_LOG.md`. Consent-before-upload is deferred to pre-launch. 2026-11-29: CE #6/#7 and engine #1/#3/#4 merged, old PRs closed. 2026-11-27: PR #6 = CHANGES REQUESTED; verified it depends on unmerged engine PR #1 (portrait) and has no engine pin. Related [[video-pipeline-evaluation]], [[content-engine-evaluation-system]], [[essa-integration-report]].

**2026-12-26:** Raza approved a 7-lead team and three phases for a client-facing SaaS (engine, private test, paid launch). Two builders by default, more only when unrelated; leads may start helpers but must not waste tokens. Project is to move to `E:\content-engine` for agents under another Windows user. Current state is always in `evaluation_system/COORDINATOR_HANDOVER.md`. Related [[coordinator-not-planner]].
