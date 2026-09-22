# STATUS.md — honest capability matrix

Legend: `REAL` (implemented, tested) · `FAKE_ONLY` (works with fake/local
adapters only) · `BENCH_ONLY` (evaluation harness, cannot publish) ·
`TEMPLATE` (documented non-runnable) · `BLOCKED` (needs owner/external) ·
`BROKEN` · `NOT_STARTED`.

Nothing in this repo is claimed done unless it is implemented, tested and the
tests pass. Last updated: M2.

| Capability | Status | Notes |
|---|---|---|
| Safe repository bootstrap | REAL | git init on `main`, identity verified, defensive .gitignore, .gitattributes, brief stored verbatim |
| Versioned capability contracts | REAL | 31 typed contract pairs (§5.4), frozen pydantic, tenant-scoped artifact refs |
| Adapter registry + manifests | REAL | 29 builtin adapters via entry points; duplicate/version rejection; BENCH_ONLY gating |
| Profile/style/targets resolution | REAL | override order defaults→tenant→format→job tested; freeze+hash; profiles validate against registry |
| Timeline & edit-plan schemas | REAL | v1 validation: overlap, ordering, pinned inserts, durable anchors |
| Artifact store, lineage, cache | REAL | filesystem object store + content-addressed tenant-scoped cache; hits record stage runs; invalidation tested (S3 backend lands with M4 provider work) |
| Spend ledger, kill switch | REAL | state machine, caps, idempotency, reconciliation, kill-switch tests pass; offline e2e records zero-cost reserve→release entries |
| Temporal orchestration skeleton | REAL | 1 top-level workflow, 4 task queues, typed failures, live workflow tests (in-process env) |
| Contract-test harness | REAL | shared suite (manifest, round-trip, artifact integrity, seeded determinism) |
| Offline fake adapters (all capabilities) | REAL (FAKE semantics) | 29 offline adapters; produce real local fixture media; nothing network/paid; honest synthetic flags |
| Edit planner + compiler | REAL | style-constrained planner; deterministic compiler to timeline v1; pinned inserts never dropped/moved/covered; conflicts raise for human review |
| Baseline FFmpeg renderer | REAL | proxy 960×540 + master 1920×1080 from the same frozen timeline; cuts, full-frame/pip inserts, blur-fill, still pan-zoom, karaoke captions, ducked music, loudnorm |
| Approvals (CLI) | REAL | hash-bound approval1/approval2 via the approvals service; stale bundles rejected |
| Offline end-to-end video | REAL | `vp demo offline-e2e`: playable proxy+master with owner photo + clip at segment anchors; ~24 s wall time on the reference machine |
| Technical/edit/policy QC | REAL | ffprobe + black/freeze/silence/ebur128 scans; edit rules (gaps, reuse distance, pacing, insert presence/coverage); fail-closed rights check (demo reports publishing_blocked=true on fixture rights — correct behaviour) |
| Owner media import | REAL | fixture photo/clip with rights records + analysis via ffprobe; insert requests bound to artifacts |
| Production renderer (post-spike) | NOT_STARTED | M3 spike + ADR first |
| Style profiles (2, visibly different) | REAL (configs) | YAMLs load and hash; visibly-different *renders* proven in M3 |
| Urdu captions rendered | NOT_STARTED | M3 (needs bundled licensed Nastaliq font; ASS/karaoke path implemented) |
| Review UI | NOT_STARTED | M3 |
| OTIO interchange | NOT_STARTED | M3 |
| External LLM/TTS/stock/footage adapters | NOT_STARTED | M4, disabled by default |
| First real video (M4.5) | BLOCKED | Owner budget approval required; zero paid calls until then |
| Remote-GPU protocol + reference service | NOT_STARTED | M5 |
| Avatar adapter template + integration path | NOT_STARTED | M5 (placeholder avatar is permanent, contract-tested) |
| YouTube publisher (dry-run default) | REAL (dry-run only) | DryRunPublisher refuses live/private-violating uploads; intent records written; real publisher M6 |
| Rights/authorization enforcement | REAL (data model + fail-closed hook) | deletion traversal design in store.descendants_exclusively_owned; full consent flow M6 |
| Benchmark harness (blind review, isolation) | NOT_STARTED | M6 (path from M5) |

## Non-functional targets (measured, M2 offline demo, reference machine)

| Target | Value | Limit | Status |
|---|---|---|---|
| Offline e2e total (fixtures, 20 s brief) | ~24 s | n/a (acceptance: <10 min setup+run) | PASS |
| Proxy render (11.8 s timeline) | ~2–4 s | ≤900 s for 8 min | PASS (extrapolation favourable) |
| Master render (1920×1080, 11.8 s) | ~4–6 s | ≤5400 s for 8 min | PASS (extrapolation favourable) |
| Loudness/TP | measured via ebur128 in QC (target −14 LUFS/−1 dBTP, ±2 LU) | | enforced |
| Spend | $0.00 | caps enforced by ledger | PASS (zero paid calls ever) |
