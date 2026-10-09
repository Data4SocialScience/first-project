# STATUS.md — honest capability matrix

Legend: `REAL (pipeline)` (implemented and exercised in end-to-end pipeline) ·
`REAL (test-only)` (unit/fixture tested only; not wired into user pipeline path) ·
`REAL (standalone CLI)` (runnable standalone tool, not part of pipeline run) ·
`FAKE_ONLY` (works with fake/local adapters only) · `BENCH_ONLY` (evaluation harness, cannot publish) ·
`TEMPLATE` (documented non-runnable) · `BLOCKED` (needs owner/external) ·
`BROKEN` · `NOT_STARTED`.

Nothing in this repo is claimed done unless it is implemented, tested and the
tests pass. Last updated: M5.1 (Post-Audit Remediation).

| Capability | Status | Notes |
|---|---|---|
| Safe repository bootstrap | REAL (repo) | git init on `main`, identity verified, defensive .gitignore, .gitattributes, brief stored verbatim |
| Versioned capability contracts | REAL (pipeline: 22 / test-only: 9) | 31 typed contract pairs (§5.4) tested in `test_contracts.py`. Pipeline runs 22 pairs; 4 adapters (owner_media_analysis, asset_matching, graphics, animatic) and 5 external contracts are test-exercised only; fake_evidence_review runs in pipeline |
| Adapter registry + manifests | REAL (pipeline) | 38 adapters (30 builtin + 8 external/mock) via entry points; duplicate/version rejection; BENCH_ONLY gating; verified in pipeline and test suites |
| Profile/style/targets resolution | REAL (pipeline) | override order defaults→tenant→format→job tested; freeze+hash; profiles validate against registry |
| Timeline & edit-plan schemas | REAL (pipeline) | v1 validation: overlap, ordering, pinned inserts, durable anchors |
| Artifact store, lineage, cache | REAL (pipeline) | filesystem object store + content-addressed tenant-scoped cache; hits record stage runs; invalidation tested (S3 backend lands with M4 provider work) |
| Spend ledger, kill switch | REAL (pipeline: zero-cost / paid-path: enforced / test-only: caps & kill switch) | Zero-cost reserve→release in offline pipeline; hard budget caps, kill switch, and run approvals actively enforced in ProviderHTTPClient on all external provider calls (§4.2, P0 F02 remediated); multi-transaction balance checks and synthetic trips tested in `test_ledger.py`, `test_failures.py`, and `test_p0_remediation.py` |
| Temporal orchestration skeleton | REAL (test-only) | 1 top-level workflow, 4 task queues, typed failures, live workflow tests (in-process env in `test_workflow.py`). The user-facing pipeline path (`OfflinePipeline`) is a synchronous in-process Python loop; no CLI command runs Temporal |
| Contract-test harness | REAL (test-only) | shared suite (`test_contract_harness.py`: manifest, round-trip, artifact integrity, seeded determinism) |
| Offline fake adapters (all capabilities) | REAL (pipeline: 25 / test-only: 4) | 29 offline adapters; 25 called in pipeline (including fake_evidence_review); 4 (owner_media_analysis, asset_matching, graphics, animatic) tested in unit tests only |
| Edit planner + compiler | REAL (pipeline) | style-constrained planner; deterministic compiler to timeline v1 incl. style-driven transitions with overlap; pinned inserts never dropped/moved/covered |
| Renderer (post-spike) | REAL (pipeline: FFmpeg primary) | ADR-0003: golden edit measured on FFmpeg; deadlock on long-form renders resolved (NF06); Remotion leg BLOCKED (npm EPERM directory lock on Windows; to unblock, owner/CI must test via pnpm/yarn, shallow install, or a Linux/WSL container; revisit criteria in ADR-0003); composed architecture preserved — one canonical timeline |
| §5.13 editing feature set | REAL (pipeline: cuts/dissolves/pip/blur-fill/pan-zoom / test-only: J/L cuts & slide/dip transitions) | Pipeline planner emits cuts, dissolves, pip, blur-fill, still pan-zoom, ducked music, loudnorm. J/L audio offset cuts and complex transitions (dip-to-black, slide, zoom) are exercised only by the hand-crafted fixture in `test_golden_edit.py` |
| Golden edit 16:9 + 9:16 | REAL (pipeline) | 16:9 master/proxy (1920x1080 / 960x540) and derived 9:16 vertical reframing (proxy resolution 540x960; master 1080x1920 in pipeline) wired in pipeline; technical QC independently gates proxy, master, and 9:16 vertical delivery |
| Style profiles visibly different | REAL (pipeline) | fast_explainer vs calm_documentary produce measurably different cadence from the same brief (tested in `test_golden_edit.py` and verified in evaluation pipeline) |
| Urdu/English animated captions | REAL (pipeline) | bundled Noto Nastaliq Urdu (OFL, licence + hash recorded); ASS override tag syntax cleanly wrapped ({\\k0}text{\\k0}) without raw markup bleeding into pixels; golden pixel test detects missing captions |
| Review UI | REAL (standalone CLI / test-only) | local FastAPI app via `vp review serve`: move/trim/swap/caption/regen-mark → new immutable version + downstream invalidation; tested in `test_golden_edit.py` via TestClient; not part of batch pipeline runner |
| OTIO interchange | REAL (standalone CLI / test-only) / UNVERIFIED (manual Resolve) | export + unsupported_features.json; import merges trims/order/markers into a new version; tested in `test_golden_edit.py` and exposed via `vp interchange`; not called in pipeline path; **manual DaVinci Resolve verification NOT performed yet** |
| Structured logs / ops summary | REAL (pipeline) | structlog JSON with correlation ids + redaction; `vp ops-summary` |
| Approvals (CLI & Human Gating) | REAL (pipeline & CLI) | Hash-bound approval1/approval2. Interactive gating via `--wait-approvals`; paused jobs save state to `checkpoints/{job_id}.json`. Operator commands: `vp approvals list`, `vp approve <job_id> <kind>`, `vp reject <job_id> <kind>`, `vp resume <job_id>`, `vp status <job_id>`. Auto-approval is NOT the default |
| Quarantine inspection | REAL (standalone CLI) | `vp quarantine list` inspects and reports poisoned/quarantined runs or jobs; excludes corrupted artifacts from worker polling (§5.17, OPERATIONS.md) |
| Human Run Authorization | REAL (enforced on paid path) | Specified in `docs/RUN_APPROVALS.md`. Operator places JSON in `run_approvals/{run_id}.json` outside `artifacts/`. Strict schema validation, budget cap checking, `expires_at` enforcement, and precise run-scoped consumption (NF01). Tooling, pipeline, CLI, and test suite are strictly forbidden from creating approval files |
| Offline end-to-end video | REAL (pipeline) | `vp demo offline-e2e` and `run_eval_pipeline.py`: playable proxy+master with owner photo + clip at their anchors |
| Technical/edit/policy QC gating | REAL (pipeline: fail-closed gating) | Technical QC accurately detects black gaps, frozen frames, audio silence, and peaks (missing audio streams detected via ffprobe NF03). Edit QC enforces anchor alignments, treatment restrictions, and caption safe margins. Policy QC enforces component rights and fail-closed synthetic disclosure (NF02, P1). QC failures halt execution before approval 2 and master render |
| Profile-driven adapter selection | REAL (pipeline) | Stack profiles dynamically resolve adapters per capability, honouring fallback chains up to `max_repairs` limit |
| External LLM/TTS/stock/footage adapters | REAL (pipeline profile + test-only mock transports) | Task 5 (NF05) resolved: Ollama Cloud (Gemma 4 31B, web search & fetch), ElevenLabs (eleven_v3, voice EYuRJHRGEiUhUtCLc33A), Pixabay (?key=... scrubbed query), OpenAI, and HF router. Credentials read from env at call time. Host allowlisting in config/providers.yaml. Zero-leak canary verified in test_r5_canary.py (developer-reported) |
| First real video (M4.5) | BLOCKED | Owner approval required; pre-flight 4-item review complete; dry run verified under caps; zero paid calls until owner approves |
| Remote-GPU protocol + reference service | REAL (test-only) | M5: outbound-only HTTP client via ProviderHTTPClient, bearer token auth, ephemeral GPU storage, immediate deletion; tested via mock transport in `test_remote_gpu.py`; no pipeline integration; Dockerfile.pod/startup.sh marked UNTESTED_LOCALLY (no Docker on host) |
| Avatar adapter template + integration path | REAL (pipeline: placeholder / test-only: mock external) | M5: AvatarAdapterTemplate + MockExternalAvatarAdapter pluggable by configuration alone; placeholder avatar runs in pipeline; MockExternalAvatarAdapter tested only in `test_avatar.py`; isolation bench via `vp bench avatar` |
| YouTube publisher (real) | NOT_STARTED | M6 (dry-run publisher REAL in pipeline since M2) |
| Rights consent flow + deletion UI | NOT_STARTED | M6 (fail-closed hooks + traversal primitives REAL) |
| Benchmark harness (blind review, isolation) | REAL (standalone CLI: isolation) / DEFERRED (M6 blind review) | M5 delivers runnable minimal isolation-mode avatar comparison against frozen inputs across 20s/40s/60s takes (`vp bench avatar`); not part of pipeline run; multi-model blind review harness deferred to M6 |

## Provider Settlement Capabilities (Real vs. Estimated)

| Provider | Capability | Settlement Source | Status |
|---|---|---|---|
| **OpenAI / OpenAI-compatible** | Research, Script, Shot Planner, Metadata | Response body `usage.prompt_tokens` & `usage.completion_tokens` | **REAL (actual usage)** |
| **ElevenLabs** | TTS Voice Narration | Response body `character_cost` / alignment characters / headers | **REAL (actual usage)** |
| **Ollama Cloud** | Research (Web search/fetch), Script, Review, Edit, Metadata | Zero-cost free tier included usage | **REAL (actual usage: $0)** |
| **Pixabay** | Stock B-roll Search & Download | Zero-cost API free tier included usage | **REAL (actual usage: $0)** |
| **Remote GPU Pod** | Avatar / Lipsync Rendering | Service response `gpu_seconds` | **REAL (actual usage)** |
| **Stock Providers (Pexels, etc.)** | Stock Footage / B-Roll | Fixed catalog tier estimate (API returns no usage metrics) | **ESTIMATE ONLY** |
| **Video Generation (Kling, etc.)** | Generative Video Clips | Fixed tier estimate (API returns no token/time metrics in sync response) | **ESTIMATE ONLY** |
| **Image Generation** | Generative Thumbnails / Still Visuals | Fixed per-image rate estimate | **ESTIMATE ONLY** |

## Non-functional targets (measured, reference machine)

| Target | Value | Limit | Status |
|---|---|---|---|
| Offline e2e total (fixtures) | ~24 s | acceptance <10 min | PASS |
| Golden edit proxy render (10 s timeline) | ~2–4 s | ≤900 s for 8 min | PASS |
| Golden edit master render (1920×1080) | ~5–7 s | ≤5400 s for 8 min | PASS |
| Loudness/TP | ebur128-measured, targets −14 LUFS/−1 dBTP ±2 LU | | enforced |
| Spend | $0.00 | caps enforced by ledger | PASS (zero paid calls ever) |
| Test suite | 159 passed / 0 failed | | PASS |
