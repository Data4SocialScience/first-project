# video_pipeline

An automated pipeline that turns an approved idea into a verified, publishable
YouTube video in Urdu or English — AI avatar or B-roll visuals, licensed stock,
AI-generated footage/images, owner media inserts, graphics, music — edited
automatically to contemporary YouTube standards and rendered for long-form
(16:9) and Shorts (9:16).

Authority: `docs/00-build-brief.md` (the verbatim build brief). Honest status:
`STATUS.md`. Plan: `PLANS.md`.

## Status

**M0 (safe repository and executable plan) — in progress.** No pipeline code
exists yet. See `STATUS.md` for the capability matrix and `PLANS.md` for the
execution plan.

## Prerequisites (this machine, verified in `docs/ENVIRONMENT.md`)

- Windows 11, Git Bash (`C:\Program Files\Git\bin\bash.exe`)
- Python 3.12 via [uv](https://docs.astral.sh/uv/) (installed per-user)
- Local service stack: Postgres 16, SeaweedFS (S3 on `127.0.0.1:9000`),
  Temporal dev server (`127.0.0.1:7233`), FFmpeg 9.0.1 under
  `C:\Users\L14\tools\content-engine-stack`
- No Docker, no WSL, no admin rights required for anything in this repo

## Setup

```powershell
# from the repository root
uv sync                      # creates .venv with Python 3.12, installs locked deps
```

## Safety defaults

- The default profile is `offline_fake`: no external network, no paid calls,
  complete end-to-end runs on local fixtures.
- Real provider calls require explicit, per-run owner approval (build brief §4).
- CI runs with fake adapters only and can never upload or spend.

## Commands

See `AGENTS.md` for the actual build/test/lint/type-check/service commands.
