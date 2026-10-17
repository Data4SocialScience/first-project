# AGENTS.md — repository operating instructions

Concise rules and the actual commands. Detailed architecture lives in `docs/`.
Keep this file current in the same commit as behaviour changes.

## Ground rules

- Default and CI profile is `offline_fake`: zero external network, zero paid
  calls. Network policy is controlled by `VP_NETWORK_POLICY`: default is `"deny"`
  (all outbound HTTP calls blocked); `"allow_listed"` permits outbound HTTPS calls
  only to hosts in the adapter's manifest allowlist. Under `"allow_listed"`, loopback
  addresses (`127.0.0.1`, `localhost`) are strictly blocked unless `VP_ALLOW_LOOPBACK_MOCK=1`
  is set in the test fixture. No other policy values exist.
- Never stage secrets, media, model weights, generated artifacts, owner media
  or private blind-review mappings. Stage explicit paths; check
  `git status --short` and the staged diff before every commit.
- Windows host, PowerShell; the local service stack is driven through Git Bash
  explicitly (`C:\Program Files\Git\bin\bash.exe`). Never WSL, never Docker.
- All Python commands go through `uv run` (project venv, Python 3.12).
- Milestone tags (`m0`, `m1`, …) are only ever attached to green states.

## Commands

| Purpose | Command | Available since |
|---|---|---|
| Install/sync locked dependencies | `uv sync` | m1 |
| Run all tests (offline) | `uv run pytest -q` | m1 |
| Run one test file | `uv run pytest tests/test_ledger.py -q` | m1 |
| Lint | `uv run ruff check .` | m1 |
| Format check / apply | `uv run ruff format --check .` / `uv run ruff format .` | m1 |
| Type-check | `uv run mypy src` | m1 |
| DB migrations upgrade / downgrade / status | `uv run alembic upgrade head` / `downgrade -1` / `history` | m1 |
| CLI entry point | `uv run vp --help` | m1 |
| One supplied lip-sync scene (explicit approval; no script/voice/publish stages) | `uv run vp avatar-scene --spec PRIVATE_SPEC.json --workdir artifacts/SCENE` (`--action resume` recovers the same HF Job) | lip-sync integration |
| Start local services (Postgres, S3, Temporal) | `& "C:\Program Files\Git\bin\bash.exe" C:\Users\L14\tools\content-engine-stack\stack.sh start` | m2 (needed at runtime) |
| Services status / stop | same with `status` / `stop` | — |
| Offline end-to-end demo (fixtures, no network) | `uv run vp demo offline-e2e` | m2 |
| Run full multi-style offline evaluation pipeline | `uv run python scripts/run_eval_pipeline.py` | m5 |
| Run evaluation harness (bench) | `uv run vp bench --help` | m6 |

## Test discipline

- Supplied lip-sync recovery must retain both content and execution-attempt
  identities. A replacement requires its own explicit hash-bound authorization;
  never erase the old intent or use a new record root to bypass one submission.
  For `post-run-v2`, the remote worker does not wait for the host. Provider
  COMPLETED must include bound, fresh storage-service verification before an
  avatar artifact can be returned. Sleep/read failures never authorize a retry.

- `uv run pytest -q` must pass with no local services running (unit/schema/
  migration tests run on SQLite-backed variants) and no paid calls.
- Tests that need Temporal use the SDK's in-process test environment.
- Real integration tests are marked `real_integration` and deselected by default.

## Local services

Postgres `127.0.0.1:5432`, SeaweedFS S3 `127.0.0.1:9000`, Temporal
`127.0.0.1:7233` (UI `:8233`), FFmpeg `…\content-engine-stack\ffmpeg\bin`.
Always `127.0.0.1`, never `localhost`. Credentials come from the stack's own
init; reference them via env/secret refs, never hardcode.
