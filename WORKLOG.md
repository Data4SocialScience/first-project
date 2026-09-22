# WORKLOG.md — dated work journal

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
