# Changelog

All notable changes to this project are documented here.
Format follows Keep a Changelog; versioning is milestone-based
(`m0`, `m1`, … tags; dates in ISO-8601).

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
