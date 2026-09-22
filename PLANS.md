# PLANS.md — living execution plan

Source of truth for current milestone, tasks, decisions, blockers and next
exact actions. Updated in the same commit as behaviour changes.

## Current milestone

**M3 — editing, rendering, QC and review** (next).

## Status

- M0 done (tag `m0`): safe repository bootstrap.
- M1 done (tag `m1`): domain foundation. 91 tests green.
- M2 done (tag `m2`): complete offline product workflow. 101 tests green;
  `vp demo offline-e2e` produces playable proxy (960×540) and master
  (1920×1080) with owner photo + clip at their anchors, hash-bound CLI
  approvals, QC, ledger entries and a dry-run publish intent. **M2 owner
  gate report delivered** (see WORKLOG); continuing per owner's full-sprint
  instruction — M2/M3 outputs remain reviewable at any time under
  `artifacts/demo/outputs/`.

## Milestone order (from build brief §9)

M0 ✓ → M1 ✓ → M2 ✓ → **M3 editing/rendering/QC/review** → M4 external
adapters (disabled by default) → M4.5 first real video (**owner gate**:
needs owner-approved budget; no paid calls without it) → M5 avatar boundary
+ remote-GPU protocol → M6 delivery, rights, deletion, hardening.

Human stop gates (brief §10) are honored: first paid API use, GPU rental,
real-person media without authorization, live upload, external account
mutation, admin/machine-wide installs, macro-requirement changes, missing
git identity.

## Decisions so far

- **Repo location** (owner decision): workspace path, not the brief default
  (containment checks verified). See `docs/ENVIRONMENT.md`.
- **Persistence**: dual-backend (SQLite offline/tests, Postgres runtime) —
  ADR-0001. Toolchain — ADR-0002.
- **Full-screen owner inserts** are realized on the inserts track (V2); the
  renderer layers V2 over V1 by track order so an insert covers the base
  scene (a cutaway) while never being covered itself — the property edit QC
  enforces.
- **Cache keys are content-addressed**: artifact references in requests
  collapse to (sha256, media_type, schema_version) so cache hits depend on
  input content, not producing-run identity.
- **Offline ledger semantics**: zero-cost fixture work is recorded as
  ESTIMATED → RESERVED → RELEASED (nothing is ever SUBMITTED — no provider
  exists to charge).
- **Fixture rights fail closed**: fixture owner media blocks publishing by
  design; the demo surfaces `publishing_blocked=true` and stays on dry-run.
- Renderer choice: M3 spike (FFmpeg filter graphs vs Remotion vs MLT) per
  brief §5.14; the M2 baseline renderer is the FFmpeg candidate.

## Next exact actions (M3)

1. Renderer spike on a documented golden edit (FFmpeg filter graphs vs
   Remotion vs MLT if plausible) → renderer ADR-0003.
2. Extend the production renderer to the full §5.13 set: J/L cuts,
   cross-dissolve/dip/zoom/slide transitions, keyframed transforms with
   easing, chapter cards/end screen, per-format derived 9:16 timeline
   versions with own caption layout and safe areas.
3. Bundle a legally redistributable Nastaliq font (Noto Nastaliq Urdu, OFL)
   with licence evidence; Urdu+English caption golden tests incl. animated
   captions, verified in final pixels.
4. Review UI (local web): clip-level edits → new immutable timeline version
   with downstream invalidation.
5. OTIO export/import spike + best-effort interchange with
   `unsupported_features.json`.
6. Structured logs (correlation ids, redaction), per-stage metrics, ops
   summary. Commit + tag `m3`; M3 owner gate report.

## Blockers

None for M3. M4.5 remains gated on owner budget approval (by design).
