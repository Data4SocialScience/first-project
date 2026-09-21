# PLANS.md — living execution plan

Source of truth for current milestone, tasks, decisions, blockers and next
exact actions. Updated in the same commit as behaviour changes.

## Current milestone

**M0 — safe repository and executable plan** (bootstrap, this commit).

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
- Renderer choice deferred to the M3 spike (FFmpeg filter graphs vs Remotion
  vs MLT) per brief §5.14. Node.js is not installed yet; will be installed
  per-user only if the spike needs Remotion.

## Next exact actions (M1)

1. `pyproject.toml` + `uv` lockfile: pydantic, pyyaml, sqlalchemy 2 + alembic,
   temporalio, typer, structlog, pytest, ruff, mypy.
2. Versioned capability contracts + adapter registry (entry-point discovery),
   adapter manifests, `BENCH_ONLY` flag, startup duplicate/version rejection.
3. Stack profile / style profile / targets resolvers (versioned YAML,
   defaults → tenant → format → job resolution, freeze+hash at job start).
4. Timeline schema v1 + edit-plan schema (pinned owner inserts included).
5. Owner-media + rights data model; artifact refs + lineage + tenant-scoped
   cache design; versioned migrations (SQLite-testable, Postgres-target).
6. Ledger state machine (ESTIMATED→RESERVED→SUBMITTED→SETTLED/RECONCILING…),
   typed failures, policy gates, kill switch.
7. Temporal workflow skeleton with fake activities on four task queues
   (`api`, `media_cpu`, `gpu`, `delivery`) + workflow/replay tests.
8. Shared contract-test harness; CI workflow; green `uv run pytest -q`,
   `ruff check`, `mypy src` → commit, tag `m1`.

## Blockers

None. M4.5 remains gated on owner budget approval (by design, not a blocker
for M0–M4/M5/M6 work).
