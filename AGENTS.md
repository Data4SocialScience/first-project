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
| Start local services (Postgres, S3, Temporal) | `& "C:\Program Files\Git\bin\bash.exe" C:\Users\L14\tools\content-engine-stack\stack.sh start` | m2 (needed at runtime) |
| Services status / stop | same with `status` / `stop` | — |
| Offline end-to-end demo (fixtures, no network) | `uv run vp demo offline-e2e` | m2 |
| Run full multi-style offline evaluation pipeline | `uv run python scripts/run_eval_pipeline.py` | m5 |
| Run evaluation harness (bench) | `uv run vp bench --help` | m6 |

## Test discipline

- Before changing script prompts, read `docs/guides/SCRIPT_STORYTELLING_GUIDE.md`.
- Before changing footage selection or editing, read `docs/guides/VISUAL_EDITING_TASK.md`.
- A pipeline change is complete only after a real run produces a video and the owner approves both gates.
- `uv run pytest -q` must pass with no local services running (unit/schema/
  migration tests run on SQLite-backed variants) and no paid calls.
- Tests that need Temporal use the SDK's in-process test environment.
- Real integration tests are marked `real_integration` and deselected by default.
- Task 15 uses short concrete stock subjects, strict tag relevance, and one exact
  subject-phrase fallback before narration; do not replace these with curated IDs.
- Task 16 adds sentence-level visual intents via `config/style_guides/visual_news.md`.
  Strict visual selection requires subject/context score >=8, no confusions and
  the requested shot size. Unique Pixabay identities are checked in compiler/QC;
  only an explicit owner curation override permits reuse and is flagged at gate 2.
-   Live Pixabay selection goes through topic-agnostic `select_clip` via the
  `ClipScorer` interface (lexical tag floor → `judge` / best-of-K → download →
  resolution/aspect → FFmpeg scene-change multi-cut → OCR frames → motion).
  Primary vision score floor defaults to 7 (floor 8 left too many live scenes
  soft/failing; override with `VP_STOCK_SCORE_FLOOR`). Per-item
  `must_show_found` is a hard reject at every tier including soft-select.
  Post-download samples at 25/50/75% are re-scored; median or weakest below
  the floor rejects the clip. Every reject reason is structured-logged
  (`tag_floor`, `vision_score`, `matches_topic`, `has_overlay_or_watermark`,
  `frame_check`, `must_not_show`, `style_mismatch`, `resolution`, `multi_cut`,
  `ocr`, `motion`). Under `allow_listed`, `VisionScorer` uses OpenAI vision
  (`gpt-4o`, temperature 0, `OPENAI_API_KEY`) with full shot intent, per-item
  must_show evidence, overlay vs incidental_text, `footage_type` /
  `color_mode` vs brief `stock_style` (default live_action+color;
  animation/AI hard-reject, grayscale demoted, incidental text soft-penalized
  unless the shot/must_show implies text — book, screen, sign, document, ticker,
  etc. waive the -1), and 429 backoff; under `deny`, `FixtureScorer` is used.
  Candidates within 1 point of the vision floor are scored 3x (distinct cache
  suffixes) and the median effective score is used. Soft-select
  `review_required` stock never unlocks paid narration.
  Planner emits `must_show` / `must_not_show` / `tag_synonyms` and merges
  must_not into `exclude_terms`. Tag-floor coverage (global lex 0.6) counts
  synonym matches; synonym search queries run only after the planned ladder
  fails. Then a relaxed retry (lex 0.4, vision >= 8, must_show via
  matches_topic, must_not_show still enforced) may select; if still empty,
  soft-select surfaces the best remaining clip with `review_required` for
  Approval 2 (never auto-accept). Each selection logs `fallback_tier` via
  `stock_select`. Post-download OCR samples 2-3 frames via FFmpeg and runs
  `tesseract` when available (`VP_STOCK_OCR=0` disables); missing tesseract is
  logged as `ocr_unavailable` and does not invent detections. Live stock vision
  defaults to OpenAI. Set `VP_STOCK_VISION_PROVIDER=gemini` to swap in Gemini
  (`GEMINI_API_KEY`, default model `gemini-3-flash-preview`, override with
  `VP_STOCK_VISION_MODEL`) using the same prompt and fail-closed JSON parse.
  CLIP is not wired. Topic denylists are not part of this path. Strict Task 16
  picture review uses the same OpenAI vision path and the same post-download
  geometry/multi-cut/OCR/motion gates.
- To replace a pending/rejected preview, `uv run vp resume <job> --retry-edit`
  preserves a checkpoint snapshot, supersedes that preview review, revalidates
  approval 1 and reruns edit/QC; approval 2 must be granted again for the new hash.

## Local services

Postgres `127.0.0.1:5432`, SeaweedFS S3 `127.0.0.1:9000`, Temporal
`127.0.0.1:7233` (UI `:8233`), FFmpeg `…\content-engine-stack\ffmpeg\bin`.
Always `127.0.0.1`, never `localhost`. Credentials come from the stack's own
init; reference them via env/secret refs, never hardcode.

## Explicit lip-sync pipeline inputs

When the stack binds `avatar` to `lipsync_avatar`, the normal pipeline requires
`brief.lipsync` with the existing explicit scene bridge configuration. Local
intake binds the presenter to the canonical narration SHA256 before dispatch.
Explicit request files describe one whole-narration scene (<=45 seconds); automatic
long narration uses the batching path below. Preserve independent approval,
budget and output checks.
Focused proof: `uv run pytest -q tests/test_lipsync_inputs.py tests/test_supplied_narration.py tests/test_lipsync_avatar.py`.

The optional `tests/test_lipsync_pipeline_e2e.py` uses a real external package
subprocess and its local simulator. Supply `VP_TEST_AVATAR_ROOT` and
`VP_TEST_AVATAR_PYTHON` to exercise it; absent settings cause an explicit skip.
It renders synthetic fixtures only, uses both approval checkpoints, and proves
single submission and no duplicate narration. It grants no remote authority.

Real lip-sync artifacts must not use generic fixture face rights. Policy QC
requires evidence-backed, non-fixture presenter-hash and model rights records;
missing simulator provenance is treated as real. Only the explicit local fake
backend can record simulator provenance. Tests: `tests/test_lipsync_rights.py`.

Automatic lip-sync input preparation omits manual request/identity fields and
uses explicit source/hash, work directory, package paths and limits. It snapshots
canonical WAV bytes and invokes only local `create-request`; no remote authority
is generated. The selected package interpreter must contain the matching CLI.
Cross-repo tests exercise both explicit and automatic modes with fake backends.

Paid `lipsync_avatar` dispatch requires a hash-bound accepted `presenter_review`
covering the effective source interval before approval consumption or bridge
execution. Never generate an owner acceptance. Explicit fake runs stay local and
exempt. Adapter v1.2.0 prevents reuse of pre-gate cache entries. Regression proof:
`tests/test_presenter_review_gate.py` and `tests/test_lipsync_avatar.py`.
Automatic avatar approvals use a separate job/attempt-scoped identifier, never
silently consume the research/TTS approval, and retain existing budget controls.
Mutable backend bytes participate in stage cache identity; changing fake/real
configuration invalidates that cache. UNKNOWN_OUTCOME must not select a fallback
or replacement provider. Resume the recorded identity and attempt instead.

Long narration with automatic options now uses `lipsync_batch`: sample/frame-aligned
cuts, existing per-part request/bridge gates and silent ordered assembly. Preserve
per-part approvals and aggregate budget checks; do not turn the old direct-engine
$1 experiment into new product spending policy. Use `tests/test_lipsync_batch.py`
with explicit local Avatar environment paths for offline cross-repo proof.

Production `vp run` accepts registered profiles from `config/profiles/`, never an
arbitrary profile path or the removed `offline_fixture_rehearsal` flag. Use
`vp rehearse` with `offline_lipsync_rehearsal` for simulated, network-denied jobs;
its fake backend and dry-run publisher are rechecked on resume. Production Avatar
uses `ollama_cloud_elevenlabs_pixabay_lipsync` and requires a real backend plus
synthetic disclosure; this does not exempt fixture adapters or rights checks.

Paid Avatar preparation/dispatch requires the clean revision in
`config/lipsync_engine.json` and an interpreter importing that checkout. Retain
`.dispatch.json` and `.result.json` records: retries resume submitted identities
and reuse verified completed batch artifacts. Provider running time is distinct
from GPU utilization. Costs marked ESTIMATED must never settle an unknown bill.
The cross-repo offline CI workflow requires read-only `AVATAR_ENGINE_DEPLOY_KEY` access;
missing access or skipped integration cases must fail visibly.
