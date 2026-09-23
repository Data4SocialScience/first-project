# Pipeline Operational Runbook

Concise reference for developers and operators managing, running, testing, and debugging the video pipeline on the Windows host.

---

## 1. Quick Operating Commands

| Action | Command | Purpose |
|---|---|---|
| Sync Dependencies | `uv sync` | Reconciles locked dependencies against virtual environment. |
| Run Test Suite | `uv run pytest -q` | Runs complete offline test suite (unit, schema, workflow, golden renders). |
| Run Linter | `uv run ruff check .` | Executes Ruff lint checks. |
| Format Code | `uv run ruff format .` | Formats all source and test files. |
| Type Check | `uv run mypy src` | Runs Mypy strict type checking across all domain packages. |
| Database Migration | `uv run alembic upgrade head` | Applies pending database schema migrations. |
| Offline Demo E2E | `uv run vp demo offline-e2e` | Runs full production pipeline offline with mock fixtures (~24s). |
| Operational Summary | `uv run vp ops-summary` | Displays aggregated spend, stage latencies, and cache statistics. |
| Launch Review UI | `uv run vp review serve --port 8000` | Starts local FastAPI review web app for interactive timeline editing. |
| Export OTIO Bundle | `uv run vp interchange export <job_id>` | Generates OpenTimelineIO bundle and `unsupported_features.json`. |
| Import OTIO Bundle | `uv run vp interchange import <bundle>` | Merges editorial trims back into a new immutable timeline version. |

---

## 2. Managing Local Service Stack

The local stack (Postgres, SeaweedFS S3, Temporal, FFmpeg) is controlled through Git Bash:

```powershell
# Discover and start services
& "C:\Program Files\Git\bin\bash.exe" C:\Users\L14\tools\content-engine-stack\stack.sh start

# Check status of local services
& "C:\Program Files\Git\bin\bash.exe" C:\Users\L14\tools\content-engine-stack\stack.sh status

# Stop services
& "C:\Program Files\Git\bin\bash.exe" C:\Users\L14\tools\content-engine-stack\stack.sh stop
```

### Endpoints
- **Postgres**: `127.0.0.1:5432` (database: `video_pipeline`, user: `postgres`)
- **SeaweedFS S3**: `127.0.0.1:9000` (S3 API endpoint)
- **Temporal Server**: `127.0.0.1:7233` (gRPC endpoint)
- **Temporal Web UI**: `http://127.0.0.1:8233`
- **FFmpeg Binaries**: `C:\Users\L14\tools\content-engine-stack\ffmpeg\bin`

> [!IMPORTANT]
> Always connect using `127.0.0.1`, never `localhost`, to prevent IPv6 / DNS resolution delays and ensure loopback security assertions function consistently.

---

## 3. Common Troubleshooting

### 3.1 FFmpeg Not Recognized in Shell
- **Symptom**: `ffprobe : The term 'ffprobe' is not recognized` when running commands directly in PowerShell.
- **Cause**: The local stack's FFmpeg binary directory is not on the user's global system PATH.
- **Resolution**: Use `& "C:\Users\L14\tools\content-engine-stack\ffmpeg\bin\ffmpeg.exe"` or rely on the pipeline's internal `vp.media.ffmpeg.ffmpeg_bin()` resolver, which locates the stack binary automatically.

### 3.2 Review UI Rejects Edits (HTTP 409 Conflict)
- **Symptom**: Attempting to trim or move an owner insert in the Review UI returns HTTP 409.
- **Cause**: Pinned inserts are immutable by design (brief §5.8). They cannot be moved, truncated, or dropped via the review interface.
- **Resolution**: To alter owner media placement, update the intake brief's anchor definition or change the underlying script segment rather than nudging clips on the timeline.

### 3.3 Test Suite Port Failures on Windows
- **Symptom**: `AttributeError: 'TransportSocket' object has no attribute 'sockaddr'`.
- **Cause**: Windows Python 3.12 asyncio `ProactorEventLoop` wraps sockets in `TransportSocket` without `.sockaddr`.
- **Resolution**: Use `sock.getsockname()[1]` to retrieve bound ephemeral ports.
