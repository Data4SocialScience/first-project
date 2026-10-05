# Changelog

All notable changes to this project are documented here.
Format follows Keep a Changelog; versioning is milestone-based
(`m0`, `m1`, … tags; dates in ISO-8601).

## [0.6.1] — 2026-10-05 — M5.1: Post-Audit Remediation

### Added

- Addressed findings from Round 1 and Round 2 independent audits.
- **P0 Remediation**: Spend controls strictly enforced in paid path (`c28454f`) and self-written approvals eliminated.
- **P1 Remediation**: Fixed media package inclusion (`0438937`) and integrated remediation of F04-F10, F12-F14 (`824b417`).
- **P2 Remediation**: Rejected path traversal, removed default tokens, enforced localhost binding, measured GPU seconds (`2d26c2f`, `a3707d8`), resolved false freeze detections in synthetic fixtures (`2697e42`, `07010b9`).
- **NF01 Remediation**: Implemented run-scoped approval semantics with cumulative budget and replay protection (`47f9c07`).
- **NF02 Remediation**: Gated master and vertical rendering on policy QC and approval 2 (`39407d6`).
- **NF03 Remediation**: Removed standing repo approvals and guarded against repo approval files (`ebd6b0b`); replaced magic pixel count envelope with structural invariants (`08f99df`).
- **NF04 Remediation**: Defaulted demo offline-e2e to wait for human approvals (`6ace835`).
- **NF05 Label Correction**: Registered genuine fixture rights and synthetic disclosure acknowledgement (`c8dbbb0`). *Note: The true NF05 (Mock adapter credential/host routing) remains OPEN BY DESIGN.*
- **NF06 Remediation**: Timeline-aware freeze check distinguishing deliberate stills from encoder freezes (`8e7118c`, `fef12bb`).
- Added bidirectional test ordering verification support via `--reverse` flag (`8d64705`).
- Imported project audits and remediation documents to `docs/audits/`.

### Checks

- `uv run pytest --reverse` → 180 passed across both forward and reverse runs.
- `uv run ruff check .` clean; `mypy src` clean.


## [0.6.0] — 2026-09-24 — M5: avatar boundary, remote-GPU protocol, and isolation benchmark

### Added

- Avatar capability boundary & integration templates:
  - `AvatarAdapterTemplate` (`src/vp/adapters/avatar_template.py`) defining external and remote-GPU adapter authoring standards.
  - `MockExternalAvatarAdapter` registered via entry points (`pyproject.toml`); plugs in by configuration alone without touching timeline code.
  - Enforced continuity groups: ensures character styles remain unmixed and fallbacks apply at group level (§5.6).
  - Avatar rendering inside complete video: verified integration with `Timeline` and `FFmpegRenderer`.
  - Placeholder avatar preserved as permanent, deterministic test fixture.
- Outbound remote-GPU protocol (`src/vp/remote_gpu/`):
  - `RemoteGPUClient` strictly routed through `ProviderHTTPClient` (inheriting host allowlist, TLS, redirect checks, header redaction, run-approval token gate, and loopback SSRF defense).
  - Reference pod-side inference service (`src/vp/remote_gpu/service.py`) with token verification, pinned model revisions (`open-footage-v1`, `avatar-test-v1`), GPU-seconds tracking, and ephemeral cleanup (`DELETE /jobs/{id}`).
  - Pod container files (`Dockerfile.pod`, `startup.sh`) marked `UNTESTED_LOCALLY` (Windows host has no Docker).
- Isolation-mode avatar comparison benchmark:
  - `src/vp/benchmark/avatar.py` runnable via `vp bench avatar`.
  - Evaluates candidate avatar adapters against frozen narration and word-timing inputs across 20s, 40s, 60s takes in 16:9 and 9:16 aspect ratios.
  - Multi-model blind review and quality harness recorded as deferred to M6 in `STATUS.md`.
- M4.5 dry-run demonstration & verification:
  - `vp demo dry-run-m45` exercising run-approval gate refusal (when token absent) and verification (when present), printing per-provider cost breakdowns for Step 1 (2.5m, $0.96 est) and Step 2 (8m, $2.57 est).
- Updated security and operational documentation:
  - `docs/SECURITY.md` Section 5: remote-GPU boundary, token authentication, ephemeral retention, fail-closed defaults.
  - `docs/OPERATIONS.md` Section 5: pod deployment, health checks, autoscaling, log aggregation, cleanup failure escalation.
  - `docs/BENCHMARKING.md` Section 4: verified provider commitments, pure PAYG vs monthly plans, exact env vars, and official model citations for ElevenLabs v3 Urdu support.
  - Introductory prose paragraphs added to all 33 adapter docs in `docs/adapters/`.

### Checks

- 132 passed / 0 failed (`uv run pytest`); `ruff check` clean; `ruff format --check` clean; `mypy src` clean; `alembic upgrade head` verified.

## [0.5.0] — 2026-09-23 — M4: external content-provider adapters (disabled by default)

### Added

- External adapter interfaces and HTTP boundary:
  - `example_llm_research` (OpenAI-compatible research/scripting)
  - `example_elevenlabs_voice` (ElevenLabs-compatible TTS preserving word timings)
  - `example_stock_provider` (Stock b-roll with commercial licence tracking)
  - `example_video_gen` (AI footage generation with job polling)
- Strict application-level HTTP security boundary (`vp.providers.http`):
  - Host allowlisting, TLS requirement, non-forwarding redirect validation.
  - SSRF protection: loopback (`127.0.0.1`, `localhost`) strictly prohibited under `allow_listed` policy unless test-only switch `VP_ALLOW_LOOPBACK_MOCK=1` is explicitly set (defending local Postgres :5432, SeaweedFS :9000, and Temporal :7233/:8233).
  - Outbound payload size limits and automatic header/body credential redaction.
- Local mock server (`vp.providers.mock_server`) for zero-cost contract testing.
- Provider reconciliation flows recording remote request IDs against ledger transactions.
- Comprehensive Section 8 documentation suite:
  - `docs/ARCHITECTURE.md`, `docs/CONTRACTS.md`, `docs/ADAPTER_GUIDE.md`
  - 33 detailed adapter specifications (`docs/adapters/<id>.md`) including code licence, weight licence, and commercial status.
  - `docs/PROFILES.md`, `docs/STYLE_PROFILES.md`, `docs/TARGETS.md`
  - `docs/OWNER_MEDIA.md`, `docs/AVATAR_INTEGRATION.md`, `docs/BENCHMARKING.md`
  - `docs/RUNBOOK.md`, `docs/OPERATIONS.md`, `docs/SECURITY.md`
- Exported offline review media (`artifacts/review/`) for owner evaluation.

### Changed

- Updated repository path in `docs/00-build-brief.md` to match the active workspace.
- Added migration execution check (`uv run alembic upgrade head`) to CI pipeline (`.github/workflows/ci.yml`).

### Checks

- `uv run pytest` → 121 passed / 0 failed (`artifacts/pytest_report.xml`); ruff check clean; ruff format clean; mypy --strict clean; alembic clean.

## [0.4.0] — 2026-09-21 — M3: editing, rendering, QC and review

### Added

- Renderer spike + ADR-0003 (FFmpeg primary; Remotion leg blocked with
  revisit criteria; one canonical timeline preserved).
- Full §5.13 renderer: grouped xfade transitions (cross-dissolve,
  dip-to-colour, slide, zoom), J/L audio-offset cuts, pip/full-frame
  cutaways, blur-fill, pan-and-zoom stills, karaoke captions, ducked music,
  EBU R128 loudness.
- Golden edit (documented in docs/EDITING.md) rendered in 16:9 proxy/master
  and derived 9:16 with its own caption layout.
- Bundled Noto Nastaliq Urdu variable font (OFL) with licence evidence and
  hash; Urdu captions verified in final pixels.
- Review UI (local FastAPI): clip-level edits → new immutable timeline
  version with downstream invalidation; pinned inserts immutable.
- OTIO export/import with unsupported_features.json; supported-edit merge on
  re-import (library-level verification; Resolve pass pending).
- Structured logging (correlation ids, redaction) and `vp ops-summary`.
- Style profiles proven to produce measurably different edits.

### Changed

- Edit QC gap rule unions base + transition-alternate tracks.

### Checks

- `uv run pytest` → 110 passed / 0 failed; ruff clean; mypy --strict clean.

## [0.3.0] — 2026-09-21 — M2: complete offline product workflow

### Added

- Artifact/object store (filesystem backend), lineage, content-addressed
  tenant-scoped cache with stage-run records on hits and invalidation tests.
- 29 offline adapters (entry-point registered) covering every capability in
  the `offline_fake` profile with real local fixture media.
- Edit planner + deterministic edit-plan→timeline compiler honouring pinned
  owner inserts (never dropped/moved/covered; conflicts block for review).
- Baseline FFmpeg renderer: proxy + master presets; cuts, full-frame/pip
  inserts, blur-fill, still pan-and-zoom, karaoke captions (libass, explicit
  fontsdir), ducked music, EBU R128 loudness normalization.
- Hash-bound approval service; approval 1 + 2 exercised through the CLI flow.
- Owner media import with rights records and analysis.
- Technical QC (ffprobe + black/freeze/silence/ebur128), edit QC (gaps,
  reuse distance, pacing, insert presence/coverage), policy QC (fail-closed
  commercial clearance; disclosure decision).
- Dry-run publisher with auditable intent records (refuses live uploads).
- Retention/deletion traversal primitives.
- `vp demo offline-e2e` producing playable proxy (960×540) and master
  (1920×1080) videos with owner photo + clip at their anchors, fully offline.

### Checks

- `uv run pytest` → 101 passed; `ruff check` clean; `mypy --strict src` clean.
- Demo run: ~24 s wall time, $0.00 spend, zero external mutations.

## [0.2.0] — 2026-09-21 — M1: domain foundation

### Added

- 31 versioned capability contracts (brief §5.4) as frozen pydantic models;
  media crosses boundaries only as tenant-scoped `ArtifactRef`s.
- Adapter registry: entry-point discovery (`vp.adapters` group), duplicate-ID
  and contract-version rejection at startup, BENCH_ONLY gating.
- Machine-readable adapter manifests (§5.4 field list) with licences,
  secret names only, network policy and typed failure mappings.
- Targets (`config/targets.yaml`), stack profiles (`offline_fake`,
  `baseline_external_disabled`, `self_hosted_gpu_template`) and two style
  profiles (`fast_explainer`, `calm_documentary`) — all versioned,
  schema-validated, hash-freezable.
- Timeline schema v1 (§5.14): tracks, clips with keyframed transforms,
  captions with word timings, transitions, pinned owner inserts with durable
  anchors; deterministic ordering and overlap validation.
- Edit-plan schema (§5.13) with per-scene source policy and owner inserts.
- Owner media + rights data model with fail-closed publish hooks (§5.16).
- Artifact records, lineage edges, opaque object keys, tenant-scoped cache
  keys covering every quality-affecting input (§5.10).
- Spend ledger state machine (§5.11): ESTIMATED→RESERVED→SUBMITTED→SETTLED
  with RECONCILING, RELEASED, FAILED; hard caps per job/day, idempotency
  keys, kill switch.
- Nine typed failures with derived retry policies (§5.2).
- Postgres-targeted SQLAlchemy 2 models + Alembic migration 0001, runnable
  on SQLite for offline tests (ADR-0001).
- Temporal skeleton: top-level workflow per video, four task queues, typed
  fake activities, reconciliation path; workflow tests run in the in-process
  time-skipping environment.
- Shared adapter contract-test harness (§5.4/§7).
- CLI: `vp adapters/targets/profiles/capabilities/db/engine-info`.
- ADR-0001 (persistence), ADR-0002 (toolchain).

### Checks

- `uv run pytest`: 91 passed (0 paid calls, no external services; Temporal
  tests run in-process).
- `uv run ruff check .`: clean. `uv run mypy src`: clean (strict).

## [0.1.0] — 2026-09-21 — M0: safe repository and executable plan

### Added

- Build brief stored verbatim at `docs/00-build-brief.md` (SHA-256 verified).
- Defensive `.gitignore` (secrets, owner media, generated media, weights,
  caches, local DB/object-store data) and deterministic `.gitattributes`.
- `README.md`, `AGENTS.md` (operating commands), `PLANS.md` (living plan),
  `STATUS.md` (honest capability matrix), `WORKLOG.md`, this changelog.
- Documentation/ADR skeleton (`docs/adr/README.md` with index + process) and
  environment facts in `docs/ENVIRONMENT.md`.
- CI skeleton (`.github/workflows/ci.yml`) — offline checks only.

### Decisions

- Repository path moved from the brief's default to the workspace path by
  owner decision (containment checks still verified; see `docs/ENVIRONMENT.md`).
- Python 3.12 provided per-user via uv (system python is 3.14).
- No code ported from reference repos (both lack LICENSE files).
