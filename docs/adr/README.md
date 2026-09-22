# Architecture Decision Records

Significant decisions are recorded here as short, numbered documents.
An ADR is written when a decision is non-obvious, constrains future work,
or reverses a previous decision. Micro-level implementation choices do not
need an ADR; macro requirements from `docs/00-build-brief.md` may never be
silently weakened — a change to one requires an ADR plus owner approval.

## Format

Each ADR is `NNNN-title.md` with the sections:
Context, Decision, Consequences, Alternatives considered.

Status is one of: `proposed`, `accepted`, `superseded by NNNN`.

## Index

| ADR | Title | Status |
|---|---|---|
| 0001 | Dual-backend persistence (SQLite offline/tests, Postgres runtime) | accepted |
| 0002 | Python toolchain (uv, pytest, ruff, mypy strict, temporalio, typer) | accepted |
| 0003 | Renderer selection — FFmpeg filter graphs primary for v1 | accepted |
