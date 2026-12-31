# video_pipeline

[**Start Here: Project Status & Audits**](docs/PROJECT_STATUS.md)

[**Take over the work on another PC (coordinator and all leads)**](coordination/START_HERE.md)

An automated pipeline that turns an approved idea into a verified, publishable YouTube video in Urdu or English. The system orchestrates AI avatars, B-roll visuals, licensed stock, AI-generated footage/images, owner media inserts, graphics, and music — all edited automatically to contemporary YouTube standards and rendered for long-form (16:9) and Shorts (9:16).

## Current State

The pipeline has completed two strict real Urdu dry-run deliveries with both owner approval gates. The reference improved run is documented in [the development handoff](docs/HANDOFF.md); later visual-selection work at `2c9c054` still needs a real verification run.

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

## Stack used in the real runs

| Service or tool | Role | Plan / observed cost | Required setting |
|---|---|---|---|
| Ollama Cloud `gemma4:31b` | Web search/fetch, outline, script, evidence and script reviews, shot plan, thumbnail scoring, metadata | Account free/included usage; ledger records $0 and is not account-reconciled | `OLLAMA_API_KEY` |
| ElevenLabs `eleven_v4`, voice Amjid `vH5LP38dcYJ3CIbC2rKX` | Urdu narration with word timings | Paid Starter-level plan, usage-based billing off; ledger estimate about $0.08–0.09 per narration | `ELEVENLABS_API_KEY`; missing `user_read` makes preflight show FAIL although narration works |
| Pixabay API | Stock videos and preview thumbnails | Free; Pixabay Content License; 100 requests/minute and 24-hour query cache | `PIXABAY_API_KEY` |
| FFmpeg / FFprobe | CPU `libx264` rendering, libass ASS karaoke captions, black/freeze/silence and loudness QC | Local content-engine stack | Local FFmpeg binaries |
| Bundled fonts | Noto Nastaliq Urdu (default), Gulzar, Noto Naskh Arabic | OFL 1.1 | `config/fonts/` |
| Core | Python 3.12, `uv`, Typer, SQLAlchemy/Alembic with SQLite, filesystem object store, pytest | Local | `VP_DATABASE_URL`; run data in `C:\Users\<user>\Documents\vp_run` |
| OpenAI, Hugging Face router, YouTube private uploader, Temporal | Available, not used in the real runs | No real-run spend | `OPENAI_API_KEY`, `HF_TOKEN`, YouTube OAuth variables, or local Temporal configuration when enabled |

The ledger estimate for all real runs was **$0.25**, not a provider invoice. Model calls and Ollama web research, ElevenLabs narration, and Pixabay search/download used the internet; orchestration, retained research artifacts, rendering, captions, QC and storage ran locally. Hardware was one Windows 11 Pro laptop: Intel Core i5-1245U (10 cores, 12 threads), 32 GB RAM, integrated Intel Iris Xe, and a 216 GB C: drive. Iris Xe was not used for encoding; `libx264` ran on the CPU, with no cloud GPU.

Observed on that laptop: the 80.6 s first video rendered in about 159 s (master) and 153 s (vertical); the 83.4 s improved video took about 189 s and 192 s. Full-suite runs take roughly 17–32 minutes. Sleep or hibernation caused false timeouts during long renders and test runs, so keep the machine awake.

## Documentation

- **[Project Status & Audits](docs/PROJECT_STATUS.md)**
- **Honest capability matrix:** `STATUS.md`
- **Execution plan:** `PLANS.md`
- **Audit Reports:** `docs/audits/`
- **Build brief:** `docs/00-build-brief.md`
- **Operating Commands:** `AGENTS.md`

