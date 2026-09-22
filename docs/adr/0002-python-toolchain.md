# ADR-0002: Python toolchain (uv, pytest, ruff, mypy strict, temporalio, typer)

Status: accepted
Date: 2026-09-21

## Context

Brief §3 requires Python 3.12 via `uv` with a committed lockfile; brief §7
requires formatting, linting and static type checking enforced in CI, plus
Temporal workflow/replay tests and an offline-first test suite.

## Decision

- **uv** for dependency management (`uv.lock` committed, all commands via
  `uv run`, Python 3.12 pinned per-user).
- **pytest** (+ `pytest-asyncio`) for tests; offline by default, real
  integration tests marked `real_integration` and deselected.
- **ruff** (format + lint, line length 100, E/F/I/UP/B/SIM/RUF rules).
- **mypy --strict** on `src/` with the pydantic plugin; `warn_unreachable` on.
- **temporalio** SDK: workflows in `vp/orchestration/workflow.py`; tests use
  the in-process time-skipping `WorkflowEnvironment` (no external server), and
  degrade to an explicit, reason-logged skip if the test-server binary cannot
  be provisioned — never a fake pass.
- **typer** for the `vp` CLI (offline commands only; nothing in the CLI can
  trigger a paid call).
- **pydantic v2** for every contract/schema (frozen models, `extra="forbid"`)
  so requests/results/config hash deterministically.

## Consequences

- CI is a thin mirror of local commands (see `AGENTS.md`, `ci.yml`).
- Strict typing costs a little more code (isinstance narrowing for pydantic
  discriminated unions) and pays for it in contract safety across adapters.

## Alternatives considered

- Poetry/PDM — brief mandates uv.
- flake8+black+isort — ruff covers all three with one config and one lock.
