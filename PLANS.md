# PLANS.md — living execution plan

Source of truth for current milestone, tasks, decisions, blockers and next
exact actions. Updated in the same commit as behaviour changes.

## Current milestone

**M2 — complete offline product workflow** (next commit onwards).

## Status

- M0 done (tag `m0`): safe repository bootstrap.
- M1 done (tag `m1`): contracts, registry, manifests, profiles, timeline +
  edit-plan schemas, ledger, typed failures, migrations, Temporal skeleton,
  contract-test harness, CLI. 91 tests green; ruff + mypy strict clean.

## Milestone order (from build brief §9)

M0 repo+plan → M1 domain foundation → M2 complete offline product workflow →
M3 editing/rendering/QC/review → M4 external adapters (disabled by default) →
M4.5 first real video (**owner gate: needs owner-approved budget; no paid
calls without it**) → M5 avatar boundary + remote-GPU protocol → M6 delivery,
rights, deletion, hardening.

Human stop gates (brief §10) are honored exactly: end of M2 and end of M3
reports, first paid API use, GPU rental, real-person media without
authorization, live upload, external account mutation, admin/machine-wide
installs, macro-requirement changes, missing git identity.

## Decisions so far

- **Repo location** (owner decision 2026-09-21): repository lives at
  `C:\Users\L14\Documents\content-engine-full-pipeline\video_pipeline` instead
  of the brief's default `C:\Users\L14\Documents\Codex\video_pipeline`. All
  containment checks (own git root; not content-engine/avatar_screen or their
  descendants) verified. See `docs/ENVIRONMENT.md`.
- **Python 3.12** obtained via per-user uv install (system python is 3.14).
- **Reference repos**: no LICENSE in either → no code porting; ideas only,
  provenance-noted. avatar_screen has unborn HEAD (no citable SHA).
- **Persistence**: dual-backend (SQLite offline/tests, Postgres runtime) —
  ADR-0001. Toolchain choices — ADR-0002.
- **Contract-test determinism**: results are compared with volatile envelope
  fields (fresh artifact/request IDs) normalized; determinism means identical
  content, not identical identifiers.
- Renderer choice deferred to the M3 spike (FFmpeg filter graphs vs Remotion
  vs MLT) per brief §5.14. Node.js is not installed yet; will be installed
  per-user only if the spike needs Remotion.

## Next exact actions (M2)

1. Object store + artifact store implementation (SeaweedFS S3 backend via
   `127.0.0.1:9000` + local filesystem backend for offline), stage-run
   recording, cache hit/reuse semantics with dependency invalidation.
2. Fake/local adapters for every capability in the `offline_fake` profile,
   registered via the `vp.adapters` entry point, each passing the shared
   contract suite (research/evidence, brief, script, review, shot plan,
   animatic, placeholder avatar, fake voice with word timings, stock,
   generated footage/images, owner-media analysis, asset matching, graphics,
   captions, music, SFX, compliance, metadata, dry-run publisher).
3. Owner media import (fixture photos/clips) with rights records and pinned
   inserts bound to durable anchors.
4. Edit planner (style-profile-constrained) + deterministic edit-plan
   compiler → timeline v1; honour pinned inserts, never drop/move them.
5. Baseline FFmpeg renderer adapter: proxy (960×540/540×960) + master
   (1920×1080) presets from the same frozen timeline.
6. Approval 1 / Approval 2 through the CLI with hash-bound configs.
7. Offline end-to-end: `vp demo offline-e2e` produces a playable proxy and
   master containing an owner photo and an owner clip at their anchors.
8. Migration/behaviour tests, then commit and tag `m2`; STOP at the M2 owner
   gate with a reviewable report + produced files.

## Blockers

None for M2. M4.5 remains gated on owner budget approval (by design).
