# PLANS.md — living execution plan

Source of truth for current milestone, tasks, decisions, blockers and next
exact actions. Updated in the same commit as behaviour changes.

## Current milestone

**M4.5 — first real video (owner gate)** (next).

## Status

- M0 done (tag `m0`): safe repository bootstrap.
- M1 done (tag `m1`): domain foundation.
- M2 done (tag `m2`): complete offline product workflow (playable proxy +
  master with owner inserts; M2 gate report in WORKLOG).
- M3 done (tag `m3`): renderer spike + ADR-0003 (FFmpeg primary; Remotion leg
  BLOCKED with revisit criteria), full §5.13 renderer feature set, golden edit
  16:9 + derived 9:16, bundled Nastaliq font + Urdu pixel tests, review UI
  (immutable versions + invalidation), OTIO export/import with
  unsupported_features.json (library-level; Resolve verification pending),
  structured logs + ops summary. 110 tests green.
- M4 done (tag `m4`): external content-provider adapters registered via entry-points;
  hardened HTTP boundary with strict SSRF defense (loopback blocked without test flag);
  mock-server test suite; reconciliation flows against provider request IDs;
  review media exported; Section 8 documentation suite.
- M5 done (tag `m5`): Avatar capability boundary (`AvatarAdapterTemplate`, `MockExternalAvatarAdapter` pluggable by configuration alone), outbound remote-GPU protocol (`RemoteGPUClient`, reference pod service with pinned revisions and ephemeral cleanup; container packaging marked `UNTESTED_LOCALLY`), runnable isolation-mode avatar comparison benchmark (`vp bench avatar`), docs updated (`SECURITY.md`, `OPERATIONS.md`, `BENCHMARKING.md`). 132 tests green.
- M5.1 done (Post-Audit Remediation): Addressed findings from Round 1 and Round 2 independent audits. Remediated P0 (ledger), P1/NF02 (synthetic disclosure), P2 (ffprobe stream parsing), NF01 (approval semantics), NF03 (audio validation), NF04 (mock server port discovery), and NF06 (FFmpeg deadlock). 180 tests green across forward and reverse runs.
- **Task 5 (NF05) done**: Real provider credentials and hosts implemented. Test isolation prerequisite resolved. Environment variable secret resolution at call time, HTTPS allowlisting in `config/providers.yaml`, documented auth formats (Ollama Cloud, ElevenLabs, Pixabay with `?key=...` query scrubbing, OpenAI, Hugging Face router), placeholders removed, `ollama_cloud_elevenlabs_pixabay` profile pinned with Gemma 4 31B and voice `EYuRJHRGEiUhUtCLc33A`, production entry point `vp run <brief_file>` with UTF-8 YAML, fail-closed semantics on missing keys and missing run approvals, typed `RATE_LIMITED` failures, real usage settlement, safe preflight CLI `vp providers check --network`, and zero-leak canary test verified. (All claims developer-reported).
- **M4.5 owner gate prepared**: awaiting owner budget approval ("approved") before any paid external calls run.

## Milestone order (from build brief §9)

M0 ✓ → M1 ✓ → M2 ✓ → M3 ✓ → M4 ✓ → M5 ✓ (offline/mock) →
**M4.5 first real video (owner gate: needs owner-approved budget; no paid calls without it)** →
M6 delivery, rights, deletion, hardening.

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

## Next exact actions (M4.5 owner gate & execution)

1. Await owner review and approval of M4.5 per-provider budget cap and exact
   provider selection.
2. Verify live provider API keys are present in tenant vault/environment.
3. Execute real pipeline run with spend ledger tracking each reserve/commit.
4. Verify rights clearance, QC passes, and playable delivery artifacts.

## Blockers & Deferred Items

- Remotion spike leg: BLOCKED on Windows npm EPERM (ADR-0003) — does not
  block any milestone work.
- M4.5: awaits owner budget approval (by design; zero paid calls until approved).
- **R3-11 (Deferred)**: Move hard-coded provider rate-card prices in `src/vp/providers/http.py` to configuration per spec §2.4.
- **R3-13 (Deferred)**: Address broadband click in stand-in mix near music fade-out; implement click/pop detection in audio/edit QC (spec §5.13).
