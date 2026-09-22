# PLANS.md — living execution plan

Source of truth for current milestone, tasks, decisions, blockers and next
exact actions. Updated in the same commit as behaviour changes.

## Current milestone

**M4 — external content-provider adapters (disabled by default)** (next).

## Status

- M0 done (tag `m0`): safe repository bootstrap.
- M1 done (tag `m1`): domain foundation.
- M2 done (tag `m2`): complete offline product workflow (playable proxy +
  master with owner inserts; M2 gate report in WORKLOG).
- M3 done: renderer spike + ADR-0003 (FFmpeg primary; Remotion leg BLOCKED
  with revisit criteria), full §5.13 renderer feature set, golden edit
  16:9 + derived 9:16, bundled Nastaliq font + Urdu pixel tests, review UI
  (immutable versions + invalidation), OTIO export/import with
  unsupported_features.json (library-level; Resolve verification pending),
  structured logs + ops summary. 110 tests green.
- **M3 owner gate report delivered** (WORKLOG); continuing per owner's
  full-sprint instruction.

## Milestone order (from build brief §9)

M0 ✓ → M1 ✓ → M2 ✓ → M3 ✓ → **M4 external adapters (disabled)** →
M4.5 first real video (**owner gate**: needs owner-approved budget; no paid
calls without it) → M5 avatar boundary + remote-GPU protocol → M6 delivery,
rights, deletion, hardening.

## Decisions so far

- **Repo location** (owner decision): workspace path, not the brief default.
- **Persistence**: dual-backend (SQLite offline/tests, Postgres runtime) —
  ADR-0001. Toolchain — ADR-0002.
- **Renderer**: FFmpeg filter graphs primary; Remotion leg of the spike
  BLOCKED on Windows npm EPERM (ADR-0003, revisit criteria recorded).
  Composed architecture preserved: one canonical timeline; any future
  Remotion lane consumes the same frozen version.
- **Transitions**: dissolve-family joins overlap clips by the transition
  duration on alternating video tracks; the renderer groups them into xfade
  chains that reproduce the exact timeline span (docs/EDITING.md).
- **J/L cuts** are expressed as audio-offset pairs with crossfades — the
  audio timeline is independent of the video cut points by design.
- **Cache keys are content-addressed**; offline ledger records free work as
  ESTIMATED→RESERVED→RELEASED; fixture rights fail closed (publishing
  blocked, dry-run only).

## Next exact actions (M4)

1. Provider HTTP client: host allowlist, redirect validation, timeouts,
   request-size limits, log redaction; typed as application-level
   enforcement (§4.6).
2. Configurable LLM adapter interface (OpenAI-compatible shape) for
   research/script/review/edit-planning/metadata; ElevenLabs-compatible TTS
   adapter preserving word timings; stock provider with licence records;
   AI video/image adapters — ALL disabled by policy, no network by default.
3. Mock-server integration tests (local aiohttp/httpx mock) as the only
   enabled path; real integration tests marked `real_integration`,
   deselected by default.
4. Owner-media analysis adapters (transcription/face) behind cleared
   components — BENCH_ONLY until approved.
5. Reconciliation flows recorded against provider request IDs.
6. Commit + tag `m4`; then M4.5 gate report (BLOCKED pending owner budget).

## Blockers

- Remotion spike leg: BLOCKED on Windows npm EPERM (ADR-0003) — does not
  block any milestone work.
- M4.5: awaits owner budget approval (by design).
