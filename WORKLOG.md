# WORKLOG.md — dated work journal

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
