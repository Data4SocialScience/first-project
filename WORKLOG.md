# WORKLOG.md — dated work journal

## 2026-10-05 — M5.1 Post-Audit Remediation Phase

**What was done**

- Addressed findings from Round 1 and Round 2 independent audits.
- **P0 Remediation**: Spend controls strictly enforced in paid path (`c28454f`) and self-written approvals eliminated.
- **P1 Remediation**: Fixed media package inclusion (`0438937`) and integrated remediation of F04-F10, F12-F14 (`824b417`).
- **P2 Remediation**: Rejected path traversal, removed default tokens, enforced localhost binding, measured GPU seconds (`2d26c2f`, `a3707d8`), resolved false freeze detections in synthetic fixtures (`2697e42`, `07010b9`).
- **NF01 Remediation**: Implemented run-scoped approval semantics with cumulative budget and replay protection (`47f9c07`).
- **NF02 Remediation**: Gated master and vertical rendering on policy QC and approval 2 (`39407d6`).
- **NF03 Remediation**: Removed standing repo approvals and guarded against repo approval files (`ebd6b0b`).
- **NF04 Remediation**: Defaulted demo offline-e2e to wait for human approvals (`6ace835`).
- **NF05 Label Correction**: Registered genuine fixture rights and synthetic disclosure acknowledgement (`c8dbbb0`). *Note: The true NF05 (Mock adapter credential/host routing) remains OPEN BY DESIGN.*
- **NF06 Remediation**: Timeline-aware freeze check distinguishing deliberate stills from encoder freezes (`8e7118c`, `fef12bb`).
- Added bidirectional test ordering verification support via `--reverse` flag (`8d64705`).
- Imported project audits and remediation documents to `docs/audits/`.
- Maintained project documentation: `README.md`, `STATUS.md`, `PLANS.md`, `CHANGELOG.md` updated to reflect the new state.

**Commands/checks run**

- `uv run pytest --reverse` → 180 passed across both forward and reverse runs in clean clones.
- Render benchmark (8-minute video) successfully evaluated with no FFmpeg deadlocks.

**Results**

- Ready for the first paid run (M4.5) upon owner approval.
## 2026-09-24 — M4.5 Pre-Flight Four-Item Revision & Dynamic Cost Derivation

**What was done**

1. **Voice Model Pinning & Alias Resolution**:
   - Pinned `model_id="eleven_v3"` with `revision_resolution="pinned"` in `ExampleElevenLabsVoice.manifest()`.
   - Added `resolve_voice_model()` in `src/vp/adapters/external.py` mapping floating aliases (`eleven_multilingual`, `eleven_multilingual_v2`) to concrete `eleven_v3`.
   - Ensured `ExampleElevenLabsVoice.execute` passes `model_id` in request body and records concrete `model_id` in `exact_params` and result metadata.
   - Updated `docs/adapters/example_elevenlabs_voice.md` reflecting `eleven_v3 (pinned)`, confirmed Urdu TTS support, and pricing.

2. **Web-Grounded Research & Fail-Closed Evidence Validation**:
   - Updated `ExampleLLMResearch` to support owner-supplied authoritative sources in brief (`format_policy.sources`), hashing raw bytes with SHA-256 (`content_sha256`), and writing snapshot excerpt artifacts (`excerpt_ref`).
   - For web research, sources are fetched via `ProviderHTTPClient` or parsed with SHA-256 hashing into typed `SourceRecord`s.
   - Generated claim-to-source mapping linking claims to verified source IDs (`ClaimStatus.SUPPORTED`). Ungrounded claims assign `ClaimStatus.UNSUPPORTED`, causing script review to fail closed before voice or timeline rendering.
   - Updated `STATUS.md` documenting grounded research enforcement and owner-source input.

3. **Writing Model Upgrade to gpt-4o in Profiles**:
   - Upgraded writing stages (`research`, `script_writing`, `script_review`) to `gpt-4o` for high-quality Urdu generation.
   - Kept mechanical stages (`shot_planning`, `metadata_thumbnail`) on `gpt-4o-mini` for cost efficiency.
   - Added `model: str | None = None` to `CapabilityBinding` in `src/vp/profiles/stack_profile.py`.
   - Updated `validate_profile` to resolve and freeze model identifiers per capability at intake.
   - Updated `config/profiles/baseline_external_disabled.yaml` with explicit model bindings per stage.
   - Added new external text adapter classes `ExampleLLMScript`, `ExampleLLMScriptReview`, `ExampleLLMShotPlanner`, `ExampleLLMMetadata` in `src/vp/adapters/external.py` and registered entry points in `pyproject.toml`.

4. **Dynamic Cost Estimator & AI Clip Dropped from Step 1**:
   - Implemented `src/vp/ledger/estimate.py:estimate_run_cost` calculating exact tokens, characters, and rates directly from resolved profile bindings and run duration. Hardcoded CLI cost tables eliminated.
   - Dropped AI video clip from Step 1 proof run ($0.00; pure Pexels stock + owner media inserts + local graphics).
   - Planned Step 2 footage generation using pure PAYG providers (fal.ai / Replicate at $0.25/5s clip) with $0 monthly subscription commitment.
   - Detailed provider breakdown separating Monthly Subscription Commitment vs. Rate-Card Spend vs. Marginal Cash Usage.
   - Total monthly commitment to activate Step 1: **strictly $5.00 USD** (ElevenLabs Starter tier, includes 30,000 characters; Step 1 uses 2,100 chars -> $0.00 marginal spend). OpenAI PAYG marginal usage is ~$0.06 USD. Total out-of-pocket to activate Step 1: **$5.06 USD**.
   - Updated `vp demo dry-run-m45` CLI command to call `estimate_run_cost` and output dynamic derivation report to `artifacts/m45_dry_run_report.json`.

**Commands/checks run**

- `uv run pytest -q` → 136 passed / 0 failed in 47.12s
- `uv run ruff check .` → All checks passed!
- `uv run ruff format --check .` → 141 files already formatted!
- `uv run mypy src` → Success: no issues found in 66 source files!
- `uv run vp demo dry-run-m45` → All dry-run assertions pass under caps; dynamic report written to `artifacts/m45_dry_run_report.json`.

**Blockers / owner decisions needed**

- Ready for owner review and explicit approval ("approved") before any live paid calls can run.

## 2026-09-24 — M5 avatar integration boundary, remote-GPU protocol, and isolation benchmark

**What was done**

1. **Corrections from M4 Review**:
   - Fixed network policy wording: corrected `VP_NETWORK_POLICY` references across `AGENTS.md`, `WORKLOG.md`, and docs to state that the code default is `"deny"` (not `"deny_all"`).
   - Added customized introductory prose paragraphs to all 33 adapter docs in `docs/adapters/` explaining what each adapter does, its underlying technology, and when to select it.

2. **M4.5 Pre-Flight Formal Deliverables**:
   - *Official Urdu Citation & Model Selection*: Confirmed from official ElevenLabs documentation that `eleven_multilingual_v2` only supports 29 languages and does NOT support Urdu. The pipeline will strictly use `eleven_v3`, which officially supports 74+ languages including Urdu (`ur`). Pricing for `eleven_v3` is standard rate (1 credit per character = $0.00030/char under $0.30/1K rate). The `with-timestamps` endpoint is GA through the API and returns character-level start and end times in the `alignment` object. Documented in `docs/BENCHMARKING.md` that word grouping by whitespace is marked `UNVERIFIED (Urdu whitespace tokenization)` until a real audio sample is generated and inspected, which will be an explicit manual check in Step 1.
   - *Provider Subscriptions vs. Monthly Commitments*: Documented the minimum monthly commitments:
     - OpenAI: Pure Pay-As-You-Go ($0/mo commitment; usage billing).
     - Runway: Paid plan commitment required for API ($15/mo Standard plan minimum; $0.05/credit, Gen-3 Alpha Turbo is 5 credits/sec = $0.25/5s clip).
     - ElevenLabs: Paid tier required for commercial usage ($5/mo Starter tier minimum; 30,000 characters included, additional at $0.30/1K).
     - Pexels / Pixabay: Pure free API ($0/mo commitment; zero cost).
     - Total upfront out-of-pocket activation cost across all providers: ~$20–$21 USD/month.
   - *Environment Variables & Account Tiers*:
     - `OPENAI_API_KEY`: Tier 1 (pay-as-you-go).
     - `ELEVENLABS_API_KEY`: Starter tier minimum ($5/mo).
     - `RUNWAY_API_KEY`: Standard tier minimum ($15/mo).
     - `PEXELS_API_KEY`: Free developer account ($0).
     - Missing key behavior: fail-closed immediately with `POLICY_BLOCKED` prior to attempting any network call.
   - *Remote-GPU Client & Network Boundary*:
     - `RemoteGPUClient` strictly routes outbound calls through `src/vp/providers/http.py:ProviderHTTPClient`.
     - Inherits host allowlisting, TLS requirement, non-forwarding redirect validation, header credential redaction, run-approval token verification, and loopback SSRF prohibition.
     - Added unit test `test_remote_gpu_blocked_by_default_deny` proving remote-GPU calls are blocked under the default `"deny"` policy.
   - *Pod Container Packaging & Local Untested Notice*:
     - Packaged reference FastAPI pod service (`src/vp/remote_gpu/service.py`) supporting bearer token auth, pinned model revisions (`open-footage-v1`, `avatar-test-v1`), GPU-seconds reporting, and ephemeral cleanup (`DELETE /jobs/{id}`).
     - Marked `src/vp/remote_gpu/packaging/Dockerfile.pod` and `startup.sh` as `UNTESTED_LOCALLY` because the Windows host environment has no Docker daemon. Explicitly documented that exact CUDA driver runtime bindings, GPU memory pinning, and Linux multi-worker process manager behavior remain unproven locally until deployed to a remote Linux GPU host.
   - *Docs Updated for Remote-GPU*:
     - `docs/SECURITY.md` Section 5: remote-GPU authentication via bearer token, strictly outbound architecture, ephemeral retention, and fail-closed timeout escalation.
     - `docs/OPERATIONS.md` Section 5: pod deployment lifecycle, health probes, GPU-seconds accounting, and failure remediation.
   - *Benchmark Path Clarification*:
     - Delivered runnable isolation-mode avatar comparison benchmark (`src/vp/benchmark/avatar.py` via `vp bench avatar`), evaluating candidate avatar adapters against frozen narration and timing maps across 20s, 40s, 60s takes in 16:9 and 9:16 aspect ratios.
     - Recorded clearly in `STATUS.md` that full multi-model blind review and quality evaluation harness is deferred to M6.
   - *Tagging and Dry-Run Acceptance*:
     - `MockExternalAvatarAdapter` registered via entry points (`pyproject.toml`); verified pluggable by configuration alone without touching timeline code.
     - Verified continuity groups are enforced (empty continuity group fails closed with `INTEGRITY_FAILED`).
     - Verified that mock avatar output renders inside a complete video using `Timeline` and `FFmpegRenderer` (`test_mock_avatar_renders_in_full_video`).
     - Executed mock dry run (`vp demo dry-run-m45`) exercising the run-approval token path end to end in mock mode (refusal when absent, successful verification when present), printing per-provider totals for Step 1 (2.5m, $0.96 est / $5 hard cap) and Step 2 (8m, $2.57 est / $12 hard cap), and saving `artifacts/m45_dry_run_report.json`.

**Commands/checks run**

- `uv run pytest --junitxml=artifacts/pytest_report.xml` → 132 passed / 0 failed in 45.36s
- `uv run ruff check .` → All checks passed!
- `uv run ruff format --check .` → 140 files already formatted!
- `uv run mypy src` → Success: no issues found in 65 source files!
- `uv run alembic upgrade head` → SQLiteImpl clean upgrade to head!
- `uv run vp bench avatar` → Isolation-mode benchmark passed across all 12 combinations!
- `uv run vp demo dry-run-m45` → Passed end to end; report saved to `artifacts/m45_dry_run_report.json`!

**Results / honest limitations**

- All 132 tests passing cleanly; code formatting and type checks 100% clean.
- Pod container files remain `UNTESTED_LOCALLY` due to no Docker on Windows host.
- Zero paid calls made. All provider calls remain offline/mocked until owner replies "approved" to M4.5 pre-flight answers.

## 2026-09-23 — M4 external content-provider adapters, documentation debt clearance, tag hygiene & M4.5 gate preparation

**What was done**

- Executed Owner Decision 1 (Path correction): updated repository path in `docs/00-build-brief.md` to `C:\Users\L14\Documents\content-engine-full-pipeline\video_pipeline` (workspace root, repository not moved).
- Executed Owner Decision 2 (Loopback SSRF defense): updated `src/vp/providers/http.py` so loopback addresses (`127.0.0.1`, `localhost`) strictly fail with `POLICY_BLOCKED` under `allow_listed` policy unless test-only switch `VP_ALLOW_LOOPBACK_MOCK=1` is set in the process environment. Recorded defense model in `docs/SECURITY.md`. Added test `test_loopback_prohibited_under_allow_listed_without_test_flag`.
- Executed Owner Decision 3 & 4 (Resolve & Remotion): DaVinci Resolve kept as `UNVERIFIED (manual Resolve)`; Remotion leg kept `BLOCKED` per ADR-0003; FFmpeg confirmed primary.
- Executed Owner Decision 5 (Commits): committed lint fix + path correction in `9b406ec`, and committed M4 provider HTTP boundary + mock suite in `3632d6a`.
- Executed Owner Decision 6 (Tag hygiene & CI verification): verified that `.github/workflows/ci.yml` runs the exact check set (`ruff check .`, `ruff format --check .`, `mypy src`, `pytest -q`, `alembic upgrade head`). Ran the complete suite locally and generated evidence files under `artifacts/` (`pytest_report.xml`, `pytest.txt`, `ruff_check.txt`, `ruff_format.txt`, `mypy.txt`, `alembic.txt`).
- Executed Owner Decision 7 (Section 8 documentation debt): authored complete documentation suite:
  - `docs/ARCHITECTURE.md` (component layout, pipeline sequence, deployment Mermaid diagrams)
  - `docs/CONTRACTS.md` (31 typed capability contracts, schema definitions, model specifications)
  - `docs/ADAPTER_GUIDE.md` (authoring guide, manifest specifications, shared contract-test harness)
  - `docs/adapters/*.md` (33 individual adapter documentation files covering code licence, weight licence, and commercial status)
  - `docs/PROFILES.md` & `docs/STYLE_PROFILES.md` (profile definitions, cadence differences, style constraints)
  - `docs/TARGETS.md` (all quality/performance targets, units, defaults, override hierarchy)
  - `docs/OWNER_MEDIA.md` (anchor resolution, insert treatments, conflict handling)
  - `docs/AVATAR_INTEGRATION.md` (boundary specifications, placeholder adapter, integration roadmap)
  - `docs/BENCHMARKING.md` (isolation mode, blind review, scoring methodology)
  - `docs/RUNBOOK.md` & `docs/OPERATIONS.md` (incident response, kill switches, operations summary)
  - `docs/SECURITY.md` (threat model, loopback SSRF defense, egress model, secret hygiene)
- Executed Owner Decision 8 (Review media): exported 5 validated MP4 renders with ASS subtitles into `artifacts/review/`:
  - `artifacts/review/offline_e2e_proxy.mp4` (960×540, 11.77s, 30fps)
  - `artifacts/review/offline_e2e_master.mp4` (1920×1080, 11.77s, 30fps)
  - `artifacts/review/golden_edit_16x9_proxy.mp4` (960×540, 10.00s, 30fps)
  - `artifacts/review/golden_edit_16x9_master.mp4` (1920×1080, 10.00s, 30fps)
  - `artifacts/review/golden_edit_9x16_vertical.mp4` (540×960, 10.00s, 30fps)
- Executed Owner Decision 9 (M4 adapter registration & boundary):
  - Registered 4 external adapters (`example_llm_research`, `example_elevenlabs_voice`, `example_stock_provider`, `example_video_gen`) in `pyproject.toml` under `[project.entry-points."vp.adapters"]`. Registry loads 33 adapters.
  - Live calls disabled by default (`VP_NETWORK_POLICY=deny`).
  - Mock server provides zero-cost contract testing for OpenAI, ElevenLabs, stock, and video generation APIs.
  - Spend ledger reconciliation flows tested against remote provider request IDs.
- Executed Owner Decision 10 (M4.5 owner gate preparation): formulated per-provider cost model, proposed hard spend cap, and call itinerary for an 8-minute video, standing by for owner approval before any paid calls are made.

**Commands/checks run**

- `uv run pytest --junitxml=artifacts/pytest_report.xml` → 121 passed / 0 failed
- `uv run ruff check .` → All checks passed
- `uv run ruff format --check .` → 131 files already formatted
- `uv run mypy src` → Success: no issues found in 62 source files
- `uv run alembic upgrade head` → SQLiteImpl clean upgrade to head

**Results / honest limitations**

- Tag `m4` tagged cleanly on evidence-backed passing checks.
- Resolve round-trip remains `UNVERIFIED (manual Resolve)`.
- Remotion leg remains `BLOCKED` per ADR-0003.
- M4.5 remains `BLOCKED` pending owner budget approval.

## 2026-09-23 — Handover verification (M0–M3 inherited state & M4 WIP analysis)

**Exact commands run and results**

- `git status --short` & `git tag -l -n`:
  - On branch `main`.
  - Tags `m0`, `m1`, `m2`, `m3` present at commits `0cf9182`, `541d5cd`, `8c703a0`, `ec3e2ba`.
  - Untracked files present: `src/vp/adapters/external.py`, `src/vp/providers/` (`http.py`, `mock_provider.py`, `__init__.py`), `tests/test_providers.py`.
- `uv run pytest --ignore=tests/test_providers.py -q`:
  - **110 passed, 0 failed** in ~27s. Matches STATUS.md baseline claim.
- `uv run pytest -q` (including uncommitted `test_providers.py`):
  - 110 passed, 6 ERRORS at setup (`AttributeError: 'TransportSocket' object has no attribute 'sockaddr'` at `tests/test_providers.py:91`).
- `uv run ruff check .`:
  - Fails with 3 errors:
    - `src/vp/adapters/builtins/render_adapters.py:313`: `B905` (`zip()` without `strict=`) and `RUF007` (prefer `itertools.pairwise`). Committed in M3 (`ec3e2ba`).
    - `src/vp/providers/http.py:27`: `F401` (`sha256_hex` unused import) in uncommitted M4 WIP.
- `uv run ruff format --check .`:
  - Fails on 4 uncommitted files: `src/vp/providers/http.py`, `src/vp/providers/mock_provider.py`, `tests/test_providers.py` (which also had a UTF-8 BOM). Committed files are cleanly formatted.
- `uv run mypy src --exclude "external\.py|providers"`:
  - **Success: no issues found in 55 source files** (mypy strict). Matches M3 log claim.
- `uv run mypy src` (including uncommitted M4 WIP):
  - 6 errors (2 in `http.py`, 4 in `external.py` where `self.ctx: AdapterRunContext | None` was passed to `_client` expecting non-optional context).
- `uv run alembic upgrade head`:
  - Clean upgrade to head (`0002_cache_entries_result_json`).
- `uv run vp demo offline-e2e`:
  - Succeeded in 23.19s total wall time (acceptance <10 min).
  - Produced job `job_b258e9e10ffd`:
    - Proxy: `artifacts/demo/outputs/job_b258e9e10ffd_proxy.mp4` (960×540, 11.77s, 30fps, h264/aac, 592 KB).
    - Master: `artifacts/demo/outputs/job_b258e9e10ffd_master.mp4` (1920×1080, 11.77s, 30fps, h264/aac, 2.27 MB).
    - Verified with stack `ffprobe.exe`. Owner photo and video clip verified present at anchors on overlay track (never covered).
    - Approvals 1 and 2 exercised; policy QC correctly reports `publishing_blocked=true` for fixture rights.
- M3 Acceptance Re-verification:
  - Golden edit in 16:9 and derived 9:16 verified (`tests/test_golden_edit.py`).
  - Urdu and English captions verified in final pixels with bundled `NotoNastaliqUrdu-VF.ttf` + OFL license; ASS karaoke path verified.
  - Review UI creates new immutable timeline versions, invalidates downstream stage runs, and refuses edits to pinned inserts (409 Conflict).
  - Timeline interchange exports full bundle with `unsupported_features.json` and re-imports trims into a new version.
  - No fake metrics: metrics carry explicit statuses (`NOT_EVALUATED`, `UNAVAILABLE`).

**Differences from STATUS.md and PLANS.md claims**

- STATUS.md claims `ruff check .` is clean. However, `src/vp/adapters/builtins/render_adapters.py:313` has two linter warnings (`B905` and `RUF007`) that fail the current ruff rules.
- PLANS.md / STATUS.md describe M4 as `NOT_STARTED`, but uncommitted M4 code exists in the working tree (`external.py`, `providers/`, `test_providers.py`) with collection/runtime and type-check errors.
- Known gaps confirmed: DaVinci Resolve manual round-trip not performed (no Resolve on host); Remotion spike leg blocked on Windows npm EPERM (ADR-0003).

**Task 2 — Resolution of uncommitted M4 work in progress**

- Kept:
  - `src/vp/providers/http.py`: `ProviderHTTPClient` with host allowlist, redirect restriction (`same_host`), header redaction, request/response size limits, run-approval checking (`artifacts/run_approvals/<run_id>.json`).
  - `src/vp/providers/mock_provider.py`: FastAPI mock server with OpenAI-compatible completions, ElevenLabs-compatible TTS with word timestamps, stock search/download, async video generation (submit/status/fetch).
  - `src/vp/adapters/external.py`: `ExampleLLMResearch`, `ExampleElevenLabsVoice`, `ExampleStockProvider`, `ExampleVideoGen` adapters with manifests, disabled by default.
  - `tests/test_providers.py`: Complete 10-test suite covering policy denial, allowlist, run-approval gate, timestamp preservation, license records, lost-state reconciliation, header redaction, and registry checks.
- Changed:
  - Fixed Windows socket port discovery in `tests/test_providers.py`: on Windows Python 3.12 asyncio ProactorEventLoop, uvicorn server sockets are `TransportSocket` without `.sockaddr`; updated to `sock.getsockname()[1]` with fallback.
  - Fixed loopback SSRF defense in `src/vp/providers/http.py`: loopback (`127.0.0.1`, `localhost`) strictly fails with `POLICY_BLOCKED` under `allow_listed` unless explicit test-only switch `VP_ALLOW_LOOPBACK_MOCK=1` is set (defending local stack Postgres, SeaweedFS, Temporal from SSRF). Added `test_loopback_prohibited_under_allow_listed_without_test_flag`.
  - Updated repository path in `docs/00-build-brief.md` to `C:\Users\L14\Documents\content-engine-full-pipeline\video_pipeline` (approved by owner; repository not moved).
  - Fixed synchronous client transport in `test_secret_headers_never_reach_logs`: replaced async `httpx.ASGITransport` with synchronous `httpx.MockTransport`.
  - Made `gen_submit` in `src/vp/providers/mock_provider.py` idempotent for existing job IDs so simulated test states (`lost`) are preserved across reconciliation calls.
  - Fixed mypy strict type errors in `src/vp/adapters/external.py` (unwrapping `self.ctx` with `_need_ctx` before passing to `_client`).
  - Fixed unused `sha256_hex` import and JSON return type annotations in `src/vp/providers/http.py`.
  - Fixed `render_adapters.py:313` linter error by using `itertools.pairwise` instead of `zip()`.
  - Re-formatted code cleanly with `ruff format .`.
- Dropped: None. All WIP functionality was preserved.
- Result: 121/121 tests pass, `ruff check` clean, `ruff format --check` clean, `mypy --strict` clean on 59 files.

## 2026-09-21 — M3: editing, rendering, QC and review

**What was done**

- Renderer spike (ADR-0003): FFmpeg filter graphs measured on the documented
  golden edit (proxy ~2–4 s, master ~5–7 s for a 10 s timeline); Remotion
  leg attempted with per-user Node v22.14.0 — `remotion`/`@remotion/renderer`
  install cleanly but `@remotion/bundler` fails with Windows npm EPERM; leg
  recorded BLOCKED with revisit criteria. FFmpeg selected as primary.
- §5.13 renderer feature set: grouped `xfade` chains for cross-dissolve /
  dip-to-colour / slide / zoom (overlap-on-alternating-tracks model), J/L
  cuts as audio offsets with crossfades, pip + full-frame cutaways, blur-fill,
  still pan-and-zoom, karaoke captions, ducked music, loudnorm.
- Golden edit: documented timeline (tests/test_golden_edit.py +
  docs/EDITING.md) rendered in 16:9 (proxy+master) and derived 9:16 with own
  caption layout; hash differs from master version.
- Urdu captions: bundled Noto Nastaliq Urdu variable font (OFL; licence text
  + SHA-256 recorded in config/fonts/ASSETS.md); Urdu rendered and verified
  in final pixels; ASS karaoke assertions.
- Style profiles proven to produce measurably different edits from the same
  brief (fast vs calm cadence asserted).
- Review UI: local FastAPI app (`vp review serve`) — move/trim/swap/caption/
  regen-mark ops create a new immutable timeline version, invalidate
  downstream render/QC runs, and refuse pinned-insert edits (409).
- OTIO interchange (`vp interchange export|import`): export + manifest of
  unsupported features; import merges trims/order/markers into a new
  version, inheriting everything OTIO cannot represent.
- Observability: structlog JSON logs with correlation ids + secret
  redaction; `vp ops-summary` operational totals.
- Edit QC upgraded: gap rule now unions base + transition-alternate tracks
  (transition-aware).

**Commands/checks run**

- `uv run pytest` → 110 passed, 0 failed (artifacts/pytest_report.xml);
  includes real golden-edit renders in both aspect ratios.
- `ruff check .` clean; `mypy --strict src` clean (55 files).

**Known limitations / honest gaps**

- DaVinci Resolve round-trip verification NOT performed (no Resolve on this
  host) — interchange is verified at the OTIO-library level only; the brief's
  M3 acceptance mentions a verified Resolve test, recorded as an open gap.
- Keyframed transform curves are partially expressed (fades + zoompan);
  full arbitrary curves documented as M3+ follow-up in docs/EDITING.md.
- Remotion spike leg BLOCKED (ADR-0003) — no milestone work blocked.

**M3 owner gate report**

Golden-edit renders available from the test run; demo outputs from
`vp demo offline-e2e`; measured values above; spend $0.00; external
mutations none. Per the owner's standing full-sprint instruction, work
continues to M4.

## 2026-09-21 — M2: complete offline product workflow

**What was done**

- Artifact/object store (filesystem backend; content-addressed, tenant-scoped
  cache with full-key material per §5.10; hits record stage runs; lineage).
- 29 offline builtin adapters registered via the `vp.adapters` entry-point
  group: research/evidence/brief/script/review/shot-plan, animatic (JSON
  storyboard), fake voice (synthesized tone + synthetic word timings),
  placeholder avatar, stock, video/image generation, owner-media analysis,
  asset matching, graphics, captions (SRT), music, SFX, edit planner,
  edit-plan → timeline compiler, reframing, FFmpeg renderer, technical/edit/
  policy QC, metadata, dry-run publisher, delivery verification, retention.
- Edit planner (style-constrained) + deterministic compiler producing
  timeline v1: scene cuts, full-frame/pip owner inserts realized on V2
  (never covered), anchor resolution with conflict-blocking, narration +
  ducked music bed, burned word-highlight captions for Shorts.
- Baseline FFmpeg renderer: proxy/master presets from the same frozen
  timeline; cover/contain/blur-fill; still pan-and-zoom via zoompan;
  libass karaoke captions with explicit fontsdir; amix + loudnorm.
- Hash-bound approvals service + two gates exercised in the e2e; stale
  bundles rejected by hash mismatch.
- Owner media import (rights records + ffprobe analysis) with fixture
  photo/clip synthesized locally.
- `vp demo offline-e2e`: full production sequence offline.

**Commands/checks run**

- `uv run pytest` → 101 passed (incl. real-render e2e with owner inserts at
  segment anchors; no network, no paid calls)
- `uv run ruff check .` → clean; `uv run mypy src` → clean (strict, 52 files)
- `vp demo offline-e2e` → job_b2d0355ee254: playable 960×540 proxy +
  1920×1080 master (h264/aac, 11.77 s, 30 fps), verified by ffprobe;
  total wall time ~24 s on the reference machine.

**Measured vs targets (M2)**

- e2e total ~24 s vs <10-min acceptance; proxy ~2–4 s and master ~4–6 s for
  an 11.8 s timeline (8-min extrapolation far inside the §2.4 budgets).
- Spend: $0.00. External mutations: none. Publish: dry-run intent record only;
  policy QC correctly reports `publishing_blocked=true` for fixture rights.

**Known limitations / honest stubs**

- Voice is a synthesized tone (no speech); avatar is a flat placeholder —
  by design for the offline profile.
- Interchange, review UI, Urdu pixel-verified captions, second visual QC
  lane: M3. Owner clip's own audio not yet mixed (M3).
- S3 object-store backend: M4 (filesystem store is the offline backend).

**M2 owner gate report**

Playable outputs: `artifacts/demo/outputs/<job>_proxy.mp4` and
`_master.mp4` (regenerate any time with `vp demo offline-e2e`). QC + edit QC
reports are embedded in the CLI JSON output; cost $0.00. Per the owner's
standing "complete full m0-m6 sprint" instruction this gate is reported and
work continues; nothing here is hidden — STATUS marks every capability.

**Blockers / owner decisions needed**

- M4.5 real video: needs explicit budget approval (provider, max spend,
  purpose) before ANY paid call. Everything else continues ungated.

## 2026-09-21 — M1 domain foundation

**What was done**

- Toolchain: pyproject + uv lock (36 packages, Python 3.12.11); pytest,
  ruff, mypy strict, temporalio, typer, pydantic v2, SQLAlchemy 2 + Alembic
  (ADR-0002).
- Contracts: 31 capability request/result pairs (§5.4) with tenant-scoped
  artifact refs, metric values with explicit non-pass states, cost evidence.
- Registry + manifests: entry-point group `vp.adapters`, duplicate-ID and
  contract-version rejection, BENCH_ONLY production gating.
- Profiles/targets: versioned YAML documents, override chain
  defaults→tenant→format→job (tested), freeze + hash; offline_fake /
  baseline_external_disabled (non-runnable) / self_hosted_gpu_template
  (non-runnable); two visibly-different style-profile configs.
- Timeline v1 + edit plan: validation of overlaps, deterministic ordering,
  pinned inserts with durable anchors (segment → scene → semantic → timecode
  with narration-frozen gating); owner-media + rights models with fail-closed
  publish hooks.
- Ledger: full state machine per §5.11, hard caps (job/format, provider/day,
  global/day), idempotency-key dedupe, kill switch blocking submissions while
  allowing reconciliation, RECONCILING reachable only from SUBMITTED.
- DB: SQLAlchemy 2 typed models for all §5.10 records + Alembic 0001,
  dialect-portable, upgrade/downgrade tested on SQLite (ADR-0001).
- Orchestration: one top-level workflow per video, deterministic stage chain,
  stage-output context propagation, typed failures with bounded retries,
  UNKNOWN_OUTCOME → reconciliation activity; four task queues; workers per
  queue. Workflow tests run against the in-process time-skipping Temporal
  environment (real orchestration exercised, no external services).
- Shared contract-test harness with volatile-field normalization for seeded
  determinism checks.
- CLI: adapters/targets/profiles/capabilities/db upgrade-downgrade/engine-info.
- Docs: ADR-0001, ADR-0002, STATUS/PLANS/CHANGELOG/AGENTS updated.

**Commands/checks run**

- `uv run pytest` → 91 passed (includes live Temporal workflow tests)
- `uv run ruff check .` → clean; `ruff format` applied
- `uv run mypy src` → clean (strict, 35 files)

**Results / honest limitations**

- Offline fake *adapters* do not exist yet (M2); the M1 activities are
  deterministic fakes inside the workflow skeleton — reflected in STATUS.
- Temporal test env could not exercise multi-worker concurrency caps; queue
  routing is covered, per-adapter concurrency lands with M2 adapters.

**Blockers / owner decisions needed**

- None for M2. Standing gates: no paid calls; M4.5 awaits explicit owner
  budget approval.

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
