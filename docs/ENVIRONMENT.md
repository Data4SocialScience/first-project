# Environment facts (recorded M0, 2026-09-21)

Reference machine per build brief §2.4. All facts below were verified on this host.

## Toolchain

| Component | Fact |
|---|---|
| OS | Windows 11, PowerShell 5.1 present |
| Git | git version 2.55.0.windows.5 |
| Git identity | `user.name` and `user.email` resolve from existing global config (verified inside the repo). Never changed by this project. |
| Python | System `python` is 3.14.7; **no 3.12 preinstalled**. Python 3.12.11 installed **per-user** via uv (`uv python install 3.12`) — satisfies brief §3 (Python 3.12) with no machine-wide change. |
| uv | 0.12.17, installed per-user to `C:\Users\L14\.local\bin` (installer run with process-scoped `-ExecutionPolicy Bypass`; no persistent execution-policy change was made). |
| Node.js | **Not installed.** Needed only if the renderer spike (brief §5.14) selects Remotion; per-user install is permitted by the brief and will be recorded in the renderer ADR if it happens. |
| FFmpeg | `C:\Users\L14\tools\content-engine-stack\ffmpeg\bin\ffmpeg.exe` — ffmpeg 9.0.1 (gyan essentials build), includes `--enable-libass --enable-libfreetype --enable-libfribidi --enable-libharfbuzz --enable-libx264` (and `--enable-fontconfig`). Per brief §3 the project must still pass an explicit bundled fonts directory and never rely on system font lookup. |
| Bash for stack control | `C:\Program Files\Git\bin\bash.exe` (Git Bash). Invoke explicitly; never assume WSL (`where.exe bash` finds nothing on PATH). |
| GPU | Intel Iris Xe only, no NVIDIA GPU. `h264_qsv` proxy encoding must be verified with a real encode comparison before adoption (brief §2.4). |

## Local service stack (`C:\Users\L14\tools\content-engine-stack`)

Controlled read-only by us: `& "C:\Program Files\Git\bin\bash.exe" C:\Users\L14\tools\content-engine-stack\stack.sh start|stop|status|init`.

| Service | Endpoint | Notes |
|---|---|---|
| Postgres 16 | `127.0.0.1:5432` | bundled under `pg/pgsql/bin`, data dir `pgdata`, DB `content_engine`, user `temporal`. Credentials are created by `stack.sh init` and must only be referenced (env/secret-ref), never hardcoded. |
| SeaweedFS S3 | `127.0.0.1:9000` (S3), 8088 volume, 8888 filer, 9333 master | data dir `seaweed-data`; identity config in stack-local `s3.json` created by `init`. |
| Temporal dev server | `127.0.0.1:7233` (gRPC), UI `127.0.0.1:8233` | SQLite persistence (`temporal.db` in the stack dir). |
| FFmpeg 9.0.1 | stack `ffmpeg/bin` | see toolchain table. |

Everything binds `127.0.0.1` (use it, never `localhost`). No Docker, no WSL.

Note: `stack.sh init` applies SQL from `REPO=/c/Users/L14/Documents/content-engine-eval/sql` (stack-internal default, not this project's migrations). This project ships its own versioned migrations and must not depend on that path.

## Read-only reference repositories (never modify)

| Repo | Path | Git state | Licence | Implication |
|---|---|---|---|---|
| content-engine | `C:\Users\L14\Documents\content-engine` | commit `45f8a0a46ce8ae83ee4a799562bed9931459e11e` | **no LICENSE file found** | Ideas may be ported with provenance notes; **code must not be copied** (no licence grants reuse). Do not port metrics/claims. |
| avatar_screen | `C:\Users\L14\Documents\Codex\avatar_screen` | git worktree, **unborn HEAD (no commits yet)** | **no LICENSE file found** | Same rule as above. No commit SHA exists to cite; provenance can only cite path + state. |

## Repository location deviation (owner decision, 2026-09-21)

Brief §1 names `C:\Users\L14\Documents\Codex\video_pipeline` as the *default* repository
path. The owner chose to place the repository inside the current workspace instead:
`C:\Users\L14\Documents\content-engine-full-pipeline\video_pipeline`. All hard
containment checks still hold: it is not `content-engine`, not `avatar_screen`, not a
descendant of either, and it is its own Git root (`git rev-parse --show-toplevel`
resolves to the target itself). Recorded in `PLANS.md`; treated as an owner-approved
override of a default, not a macro-requirement change.

## Conflicts / risks observed

- System Python is 3.14; anything that puts a `python` on PATH ahead of the project venv may target the wrong version. All project commands go through `uv run` so the 3.12 venv wins inside the project.
- PowerShell execution policy is restricted; installers must be run with process-scoped `-ExecutionPolicy Bypass` (as done for uv). Recorded so future steps don't silently change user policy.
- `content-engine` working tree contains a `.env` (owner's). Never read, copy, stage or expose it.
