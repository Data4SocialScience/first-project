# ADR-0001: Dual-backend persistence (SQLite offline/tests, Postgres runtime)

Status: accepted
Date: 2026-09-21

## Context

Brief §5.10 mandates Postgres as the store and versioned migrations.
Brief §1/M1/M2 also require that unit, schema and migration tests pass with
**no external services**, and that the offline workflow runs with **no
network** on a clean checkout. The local Postgres lives in the owner's stack
and is not guaranteed to be running during development or CI.

## Decision

All domain tables are defined once as SQLAlchemy 2.0 typed models
(`vp/db/models.py`) that are dialect-portable (no Postgres-only column types;
naive UTC datetimes; JSON columns). One Alembic migration stream serves both
backends:

- runtime: `postgresql+psycopg2://…` via `VP_DATABASE_URL` (the local stack);
- tests/offline: `sqlite:///…` (default), provisioned per test via the same
  `alembic upgrade head` path.

The initial migration builds `Base.metadata` so the models remain the single
source of truth for revision 0001; later revisions are hand-written.

## Consequences

- M1 acceptance holds with zero services running.
- Dialect-specific features (e.g. JSONB, partial indexes) are deferred until a
  Postgres-only optimization is measured to matter; if introduced, they must
  ship with a SQLite-compatible fallback or a guarded branch.
- Postgres-specific behaviour (concurrency of the ledger row locks) is tested
  later against the real stack; SQLite tests cover logic, not locking.

## Alternatives considered

- Testcontainers/Docker Postgres — forbidden by brief §3 (no Docker locally).
- A second hand-written SQLite migration stream — two sources of truth to
  keep in sync; rejected.
