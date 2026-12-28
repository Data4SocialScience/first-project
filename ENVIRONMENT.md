# Environment Configuration

This document records the actual physical file paths and environment details for this repository deployment.
As specified in the build brief (§1.2) and audit requirements, `docs/00-build-brief.md` preserves the verbatim reference `C:\Users\L14\Documents\Codex\video_pipeline`. The active workspace path for this host environment is documented below.

## Repository Location

- **Active Workspace Root**: `C:\Users\L14\Documents\content-engine-full-pipeline\video_pipeline`
- **Parent Workspace Root**: `C:\Users\L14\Documents\content-engine-full-pipeline`
- **Historical Brief Reference**: `C:\Users\L14\Documents\Codex\video_pipeline` (retained verbatim in `docs/00-build-brief.md` per specification)

## Tooling and Runtime

- **Python Environment**: Managed via `uv` at `.venv` (`Python 3.11+`)
- **FFmpeg Binary**: `C:\Users\L14\tools\content-engine-stack\ffmpeg\bin\ffmpeg.exe` (or override via `VP_FFMPEG` environment variable)
- **Text on screen**: installed Google Chrome or Microsoft Edge; override with `VP_BROWSER`
- **Script stage**: `VP_SCRIPT_STAGE` unset or `old` keeps the current stage; `new` uses `src/vp/scripting/` (see `docs/M1_BRIEF_RESEARCH_SCRIPT.md`)
- **FFprobe Binary**: Discovered next to the selected FFmpeg binary or on `PATH`; override with `VP_FFPROBE` if needed
- **Database**: SQLite database at `vp_dev.db` (managed via Alembic migrations)
