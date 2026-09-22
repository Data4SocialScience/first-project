# WORKLOG.md — dated work journal

## 2026-09-21 — M2: complete offline product workflow

**What was done**

- Artifact/object store (filesystem backend; content-addressed, tenant-scoped
  cache with full-key material per §5.10; hits record stage runs; lineage).
- 29 offline builtin adapters registered via the `vp.adapters` entry-point
  group: research/evidence/brief/script/review/shot-plan, animatic (JSON
  storyboard), fake voice (synthesized tone + synthetic word timings),
  placeholder avatar, stock, video/image generation, owner-media analysis,
  asset matching, graphics, captions (SRT), music, SFX, edit planner,
  edit-plan → timeline compiler, reframing, FFmpeg renderer, technical/edit/
  policy QC, metadata, dry-run publisher, delivery verification, retention.
- Edit planner (style-constrained) + deterministic compiler producing
  timeline v1: scene cuts, full-frame/pip owner inserts realized on V2
  (never covered), anchor resolution with conflict-blocking, narration +
  ducked music bed, burned word-highlight captions for Shorts.
- Baseline FFmpeg renderer: proxy/master presets from the same frozen
  timeline; cover/contain/blur-fill; still pan-and-zoom via zoompan;
  libass karaoke captions with explicit fontsdir; amix + loudnorm.
- Hash-bound approvals service + two gates exercised in the e2e; stale
  bundles rejected by hash mismatch.
- Owner media import (rights records + ffprobe analysis) with fixture
  photo/clip synthesized locally.
- `vp demo offline-e2e`: full production sequence offline.

**Commands/checks run**

- `uv run pytest` → 101 passed (incl. real-render e2e with owner inserts at
  segment anchors; no network, no paid calls)
- `uv run ruff check .` → clean; `uv run mypy src` → clean (strict, 52 files)
- `vp demo offline-e2e` → job_b2d0355ee254: playable 960×540 proxy +
  1920×1080 master (h264/aac, 11.77 s, 30 fps), verified by ffprobe;
  total wall time ~24 s on the reference machine.

**Measured vs targets (M2)**

- e2e total ~24 s vs <10-min acceptance; proxy ~2–4 s and master ~4–6 s for
  an 11.8 s timeline (8-min extrapolation far inside the §2.4 budgets).
- Spend: $0.00. External mutations: none. Publish: dry-run intent record only;
  policy QC correctly reports `publishing_blocked=true` for fixture rights.

**Known limitations / honest stubs**

- Voice is a synthesized tone (no speech); avatar is a flat placeholder —
  by design for the offline profile.
- Interchange, review UI, Urdu pixel-verified captions, second visual QC
  lane: M3. Owner clip's own audio not yet mixed (M3).
- S3 object-store backend: M4 (filesystem store is the offline backend).

**M2 owner gate report**

Playable outputs: `artifacts/demo/outputs/<job>_proxy.mp4` and
`_master.mp4` (regenerate any time with `vp demo offline-e2e`). QC + edit QC
reports are embedded in the CLI JSON output; cost $0.00. Per the owner's
standing "complete full m0-m6 sprint" instruction this gate is reported and
work continues; nothing here is hidden — STATUS marks every capability.

**Blockers / owner decisions needed**

- M4.5 real video: needs explicit budget approval (provider, max spend,
  purpose) before ANY paid call. Everything else continues ungated.

## 2026-09-21 — M1 domain foundation

**What was done**

- Toolchain: pyproject + uv lock (36 packages, Python 3.12.11); pytest,
  ruff, mypy strict, temporalio, typer, pydantic v2, SQLAlchemy 2 + Alembic
  (ADR-0002).
- Contracts: 31 capability request/result pairs (§5.4) with tenant-scoped
  artifact refs, metric values with explicit non-pass states, cost evidence.
- Registry + manifests: entry-point group `vp.adapters`, duplicate-ID and
  contract-version rejection, BENCH_ONLY production gating.
- Profiles/targets: versioned YAML documents, override chain
  defaults→tenant→format→job (tested), freeze + hash; offline_fake /
  baseline_external_disabled (non-runnable) / self_hosted_gpu_template
  (non-runnable); two visibly-different style-profile configs.
- Timeline v1 + edit plan: validation of overlaps, deterministic ordering,
  pinned inserts with durable anchors (segment → scene → semantic → timecode
  with narration-frozen gating); owner-media + rights models with fail-closed
  publish hooks.
- Ledger: full state machine per §5.11, hard caps (job/format, provider/day,
  global/day), idempotency-key dedupe, kill switch blocking submissions while
  allowing reconciliation, RECONCILING reachable only from SUBMITTED.
- DB: SQLAlchemy 2 typed models for all §5.10 records + Alembic 0001,
  dialect-portable, upgrade/downgrade tested on SQLite (ADR-0001).
- Orchestration: one top-level workflow per video, deterministic stage chain,
  stage-output context propagation, typed failures with bounded retries,
  UNKNOWN_OUTCOME → reconciliation activity; four task queues; workers per
  queue. Workflow tests run against the in-process time-skipping Temporal
  environment (real orchestration exercised, no external services).
- Shared contract-test harness with volatile-field normalization for seeded
  determinism checks.
- CLI: adapters/targets/profiles/capabilities/db upgrade-downgrade/engine-info.
- Docs: ADR-0001, ADR-0002, STATUS/PLANS/CHANGELOG/AGENTS updated.

**Commands/checks run**

- `uv run pytest` → 91 passed (includes live Temporal workflow tests)
- `uv run ruff check .` → clean; `ruff format` applied
- `uv run mypy src` → clean (strict, 35 files)

**Results / honest limitations**

- Offline fake *adapters* do not exist yet (M2); the M1 activities are
  deterministic fakes inside the workflow skeleton — reflected in STATUS.
- Temporal test env could not exercise multi-worker concurrency caps; queue
  routing is covered, per-adapter concurrency lands with M2 adapters.

**Blockers / owner decisions needed**

- None for M2. Standing gates: no paid calls; M4.5 awaits explicit owner
  budget approval.

## 2026-09-21 — M0 bootstrap

**What was done**

- Verified environment (all facts in `docs/ENVIRONMENT.md`): git 2.55 identity
  resolves; system Python is 3.14 so Python 3.12.11 was installed per-user via
  uv 0.12.17; FFmpeg 9.0.1 confirmed (libass/fribidi/harfbuzz present);
  Git Bash located; local service stack present with Postgres/SeaweedFS/
  Temporal/FFmpeg; `h264_qsv` left unverified pending a real encode test.
- Inspected read-only reference repos without modifying them:
  `content-engine` @ `45f8a0a4` (no LICENSE), `avatar_screen` (unborn HEAD,
  no LICENSE). Consequence: no code ported from either; ideas require
  provenance notes.
- Read `stack.sh` (read-only) and recorded endpoints/ports and the note that
  its `init` pulls SQL from `content-engine-eval` — this project ships its own
  migrations and must not depend on that path.
- Repository location: owner chose the workspace path over the brief's default
  (both verified as own-git-root; see `docs/ENVIRONMENT.md`).
- Created `.gitignore` (secrets, owner media, generated media, weights,
  venvs/caches, local DB/object-store data), `.gitattributes` (LF-deterministic,
  binary-safety for media), this worklog, `PLANS.md`, `STATUS.md`,
  `CHANGELOG.md`, `AGENTS.md`, `README.md`, ADR skeleton, CI skeleton.
- Stored the build brief verbatim at `docs/00-build-brief.md`
  (SHA-256 verified equal to the source copy).

**Commands/checks run**

- `git init -b main`; `git config user.name/user.email` (resolved, not set)
- `uv python install 3.12`; `uv --version`
- `ffmpeg -version` (build flags inspected)
- `Get-FileHash` brief source vs stored copy (match)
- Reference repo `git rev-parse` + top-level listing + licence check

**Results**

- Repo clean, first commit contains only the allowed M0 file set.

**Blockers / owner decisions needed**

- None for M1. Standing gates: no paid calls; M4.5 real video awaits explicit
  owner budget approval.
