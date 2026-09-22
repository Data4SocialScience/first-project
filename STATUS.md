# STATUS.md — honest capability matrix

Legend: `REAL` (implemented, tested) · `FAKE_ONLY` (works with fake/local
adapters only) · `BENCH_ONLY` (evaluation harness, cannot publish) ·
`TEMPLATE` (documented non-runnable) · `BLOCKED` (needs owner/external) ·
`BROKEN` · `NOT_STARTED`.

Nothing in this repo is claimed done unless it is implemented, tested and the
tests pass. Last updated: M1.

| Capability | Status | Notes |
|---|---|---|
| Safe repository bootstrap | REAL | git init on `main`, identity verified, defensive .gitignore, .gitattributes, brief stored verbatim |
| Versioned capability contracts | REAL | 31 typed contract pairs (§5.4), frozen pydantic, tenant-scoped artifact refs |
| Adapter registry + manifests | REAL | entry-point discovery, duplicate/version rejection, BENCH_ONLY gating; suite-tested |
| Profile/style/targets resolution | REAL | override order defaults→tenant→format→job tested; freeze+hash; repo YAMLs load |
| Timeline & edit-plan schemas | REAL | v1 validation: overlap, ordering, pinned inserts, durable anchors |
| Artifact store, lineage, cache | REAL (design) | models + migrations + cache keys tested; store behaviour lands M2 |
| Spend ledger, kill switch | REAL | state machine, caps, idempotency, reconciliation, kill-switch tests pass |
| Temporal orchestration skeleton | REAL | 1 top-level workflow, 4 task queues, typed failures, live workflow tests (in-process env) |
| Contract-test harness | REAL | shared suite (manifest, round-trip, artifact integrity, seeded determinism) |
| CLI (offline commands) | REAL | adapters/targets/profiles/capabilities/db/engine-info |
| Offline fake adapters (all capabilities) | NOT_STARTED | M2 |
| Edit planner + compiler | NOT_STARTED | M2 |
| Baseline FFmpeg renderer | NOT_STARTED | M2 |
| Approvals (CLI) | NOT_STARTED | M2 |
| Offline end-to-end video | NOT_STARTED | M2 |
| Production renderer (post-spike) | NOT_STARTED | M3 spike + ADR first |
| Style profiles (2, visibly different) | REAL (configs) | YAMLs load and hash; visibly-different *renders* proven in M3 |
| Technical/edit QC adapters | NOT_STARTED | M3 |
| Urdu/English animated captions | NOT_STARTED | M3, needs bundled licensed Nastaliq font |
| Review UI | NOT_STARTED | M3 |
| OTIO interchange | NOT_STARTED | M3 |
| External LLM/TTS/stock/footage adapters | NOT_STARTED | M4, disabled by default |
| First real video (M4.5) | BLOCKED | Owner budget approval required; zero paid calls until then |
| Remote-GPU protocol + reference service | NOT_STARTED | M5 |
| Avatar adapter template + integration path | NOT_STARTED | M5 |
| YouTube publisher (dry-run default) | NOT_STARTED | M6 |
| Rights/authorization enforcement + deletion | NOT_STARTED | M6 (data model REAL: fail-closed rights hook tested) |
| Benchmark harness (blind review, isolation) | NOT_STARTED | M6 (path from M5) |

## Non-functional targets

Nothing measurable yet. `config/targets.yaml` (all §2.4 fields) loads,
validates and hash-freezes per format — tested. Measured values begin at M2
(machine-time and render) and are reported per milestone thereafter.
