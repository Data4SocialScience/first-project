# video_pipeline

[**Start Here: Project Status & Audits**](docs/PROJECT_STATUS.md)

An automated pipeline that turns an approved idea into a verified, publishable YouTube video in Urdu or English. The system orchestrates AI avatars, B-roll visuals, licensed stock, AI-generated footage/images, owner media inserts, graphics, and music — all edited automatically to contemporary YouTube standards and rendered for long-form (16:9) and Shorts (9:16).

## Current State

The repository has successfully passed two independent audits and remediated all P0, P1, P2, and Non-Functional findings (NF01–NF06). The core offline engine, mock provider integrations, test suite, and governance boundaries (spending caps, rights management, and manual execution approvals) are fully implemented and verified via end-to-end benchmark tests. The pipeline is ready to generate its first paid video upon owner approval. See `docs/PROJECT_STATUS.md` for full context.

## Prerequisites (verified in `docs/ENVIRONMENT.md`)

- Windows 11, Git Bash (`C:\Program Files\Git\bin\bash.exe`)
- Python 3.12 via [uv](https://docs.astral.sh/uv/) (installed per-user)
- Local service stack: Postgres 16, SeaweedFS (S3 on `127.0.0.1:9000`), Temporal dev server (`127.0.0.1:7233`), FFmpeg 9.0.1
- No Docker, no WSL, no admin rights required for anything in this repo

## Quickstart

```powershell
# from the repository root
uv sync                      # creates .venv with Python 3.12, installs locked deps
uv run pytest                # run the fully isolated test suite
uv run vp demo offline-e2e   # run the fully offline end-to-end demo
```

## Current status

The first strict real Urdu video was delivered locally as a dry run. See [development handoff](docs/HANDOFF.md) for the proven workflow, operating steps and remaining work.

## Documentation

- **[Project Status & Audits](docs/PROJECT_STATUS.md)**
- **Honest capability matrix:** `STATUS.md`
- **Execution plan:** `PLANS.md`
- **Audit Reports:** `docs/audits/`
- **Build brief:** `docs/00-build-brief.md`
- **Operating Commands:** `AGENTS.md`

