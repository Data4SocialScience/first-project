# STATUS.md — honest capability matrix

Legend: `REAL` (implemented, tested) · `FAKE_ONLY` (works with fake/local
adapters only) · `BENCH_ONLY` (evaluation harness, cannot publish) ·
`TEMPLATE` (documented non-runnable) · `BLOCKED` (needs owner/external) ·
`BROKEN` · `NOT_STARTED`.

Nothing in this repo is claimed done unless it is implemented, tested and the
tests pass. Last updated: M5.

| Capability | Status | Notes |
|---|---|---|
| Safe repository bootstrap | REAL | git init on `main`, identity verified, defensive .gitignore, .gitattributes, brief stored verbatim |
| Versioned capability contracts | REAL | 31 typed contract pairs (§5.4), frozen pydantic, tenant-scoped artifact refs |
| Adapter registry + manifests | REAL | 33 adapters (29 builtin + 4 external) via entry points; duplicate/version rejection; BENCH_ONLY gating |
| Profile/style/targets resolution | REAL | override order defaults→tenant→format→job tested; freeze+hash; profiles validate against registry |
| Timeline & edit-plan schemas | REAL | v1 validation: overlap, ordering, pinned inserts, durable anchors |
| Artifact store, lineage, cache | REAL | filesystem object store + content-addressed tenant-scoped cache; hits record stage runs; invalidation tested (S3 backend lands with M4 provider work) |
| Spend ledger, kill switch | REAL | state machine, caps, idempotency, reconciliation, kill-switch tests pass; offline e2e records zero-cost reserve→release entries |
| Temporal orchestration skeleton | REAL | 1 top-level workflow, 4 task queues, typed failures, live workflow tests (in-process env) |
| Contract-test harness | REAL | shared suite (manifest, round-trip, artifact integrity, seeded determinism) |
| Offline fake adapters (all capabilities) | REAL (FAKE semantics) | 29 offline adapters; produce real local fixture media; nothing network/paid; honest synthetic flags |
| Edit planner + compiler | REAL | style-constrained planner; deterministic compiler to timeline v1 incl. style-driven transitions with overlap; pinned inserts never dropped/moved/covered |
| Renderer (post-spike) | REAL (FFmpeg primary) | ADR-0003: golden edit measured on FFmpeg; Remotion leg BLOCKED (npm EPERM directory lock on Windows; to unblock, owner/CI must test via pnpm/yarn, shallow install, or a Linux/WSL container; revisit criteria in ADR-0003); composed architecture preserved — one canonical timeline |
| §5.13 editing feature set | REAL | cuts, J/L via audio offsets, cross-dissolve/dip/slide/zoom via grouped xfade, pip, blur-fill, still pan-zoom, karaoke captions, ducked music, loudnorm; keyframed curves: partial (fades + zoompan), documented in docs/EDITING.md |
| Golden edit 16:9 + 9:16 | REAL | documented golden timeline renders in both; vertical is a derived version with own layout (tests/test_golden_edit.py) |
| Style profiles visibly different | REAL | fast_explainer vs calm_documentary produce measurably different cadence from the same brief (test asserts) |
| Urdu/English animated captions | REAL | bundled Noto Nastaliq Urdu (OFL, licence + hash recorded); Urdu verified in final pixels; ASS karaoke path tested |
| Review UI | REAL | local FastAPI app: move/trim/swap/caption/regen-mark → new immutable version + downstream invalidation; pinned inserts refused (409) |
| OTIO interchange | REAL (lib-level) / UNVERIFIED (manual Resolve) | export + unsupported_features.json; import merges trims/order/markers into a new version; **manual DaVinci Resolve verification NOT performed yet** (DaVinci Resolve not installed on host; to verify, owner must import exported .otio bundle into Resolve, perform editorial trims/reorder, export .otio, and run vp interchange import) |
| Structured logs / ops summary | REAL | structlog JSON with correlation ids + redaction; `vp ops-summary` |
| Approvals (CLI) | REAL | hash-bound approval1/approval2; stale bundles rejected |
| Offline end-to-end video | REAL | `vp demo offline-e2e`: playable proxy+master with owner photo + clip at their anchors |
| Technical/edit/policy QC | REAL | ffprobe + black/freeze/silence/ebur128; gap-union/reuse/pacing/insert rules (transition-aware); fail-closed rights (publishing_blocked=true on fixtures — correct) |
| External LLM/TTS/stock/footage adapters | REAL (disabled by policy) | M4/M4.5: External adapters registered via entry-points; hardened HTTP boundary with strict SSRF defense (loopback blocked without test flag); eleven_v3 pinned with alias resolution; web-grounded research with source hashing and fail-closed claim mapping (supports owner-provided verified sources in brief); gpt-4o pinned for writing stages, gpt-4o-mini for mechanical stages; dynamic dry-run cost estimation derived from resolved profile; AI clip dropped from Step 1; total monthly commitment strictly $5.00 USD (ElevenLabs Starter). |
| First real video (M4.5) | BLOCKED | Owner approval required; pre-flight 4-item review complete; dry run verified under caps; zero paid calls until owner approves |
| Remote-GPU protocol + reference service | REAL (UNTESTED_LOCALLY: container packaging) | M5: outbound-only HTTP client via ProviderHTTPClient, bearer token auth, ephemeral GPU storage, immediate deletion; Dockerfile.pod/startup.sh marked UNTESTED_LOCALLY (no Docker on host) |
| Avatar adapter template + integration path | REAL | M5: AvatarAdapterTemplate + MockExternalAvatarAdapter pluggable by configuration alone; continuity groups enforced; renders inside complete video; placeholder avatar preserved as permanent deterministic fixture |
| YouTube publisher (real) | NOT_STARTED | M6 (dry-run publisher REAL since M2) |
| Rights consent flow + deletion UI | NOT_STARTED | M6 (fail-closed hooks + traversal primitives REAL) |
| Benchmark harness (blind review, isolation) | REAL (isolation) / DEFERRED (M6 blind review) | M5 delivers runnable minimal isolation-mode avatar comparison against frozen inputs across 20s/40s/60s takes (`vp bench avatar`); multi-model blind review harness deferred to M6 |

## Non-functional targets (measured, reference machine)

| Target | Value | Limit | Status |
|---|---|---|---|
| Offline e2e total (fixtures) | ~24 s | acceptance <10 min | PASS |
| Golden edit proxy render (10 s timeline) | ~2–4 s | ≤900 s for 8 min | PASS |
| Golden edit master render (1920×1080) | ~5–7 s | ≤5400 s for 8 min | PASS |
| Loudness/TP | ebur128-measured, targets −14 LUFS/−1 dBTP ±2 LU | | enforced |
| Spend | $0.00 | caps enforced by ledger | PASS (zero paid calls ever) |
| Test suite | 136 passed / 0 failed (`artifacts/pytest_report.xml`) | | PASS |
