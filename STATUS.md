# STATUS.md — honest capability matrix

Legend: `REAL` (implemented, tested) · `FAKE_ONLY` (works with fake/local
adapters only) · `BENCH_ONLY` (evaluation harness, cannot publish) ·
`TEMPLATE` (documented non-runnable) · `BLOCKED` (needs owner/external) ·
`BROKEN` · `NOT_STARTED`.

Nothing in this repo is claimed done unless it is implemented, tested and the
tests pass. Last updated: M0.

| Capability | Status | Notes |
|---|---|---|
| Safe repository bootstrap | REAL | git init on `main`, identity verified, defensive .gitignore, .gitattributes, brief stored verbatim |
| Versioned capability contracts | NOT_STARTED | M1 |
| Adapter registry + manifests | NOT_STARTED | M1 |
| Profile/style/targets resolution | NOT_STARTED | M1 |
| Timeline & edit-plan schemas | NOT_STARTED | M1 |
| Artifact store, lineage, cache | NOT_STARTED | M1 (design), M2 (behaviour) |
| Spend ledger, kill switch | NOT_STARTED | M1 |
| Temporal orchestration skeleton | NOT_STARTED | M1 |
| Offline fake adapters (all capabilities) | NOT_STARTED | M2 |
| Edit planner + compiler | NOT_STARTED | M2 |
| Baseline FFmpeg renderer | NOT_STARTED | M2 |
| Approvals (CLI) | NOT_STARTED | M2 |
| Offline end-to-end video | NOT_STARTED | M2 |
| Production renderer (post-spike) | NOT_STARTED | M3 spike + ADR first |
| Style profiles (2, visibly different) | NOT_STARTED | M2/M3 |
| Technical/edit QC adapters | NOT_STARTED | M3 |
| Urdu/English animated captions | NOT_STARTED | M3, needs bundled licensed Nastaliq font |
| Review UI | NOT_STARTED | M3 |
| OTIO interchange | NOT_STARTED | M3 |
| External LLM/TTS/stock/footage adapters | NOT_STARTED | M4, disabled by default |
| First real video (M4.5) | BLOCKED | Owner budget approval required; zero paid calls until then |
| Remote-GPU protocol + reference service | NOT_STARTED | M5 |
| Avatar adapter template + integration path | NOT_STARTED | M5 |
| YouTube publisher (dry-run default) | NOT_STARTED | M6 |
| Rights/authorization enforcement + deletion | NOT_STARTED | M6 |
| Benchmark harness (blind review, isolation) | NOT_STARTED | M6 (path from M5) |

## Non-functional targets

Measured values are reported per milestone; at M0 nothing is measurable.
Reference values live in `config/targets.yaml` (lands in M1), documented in
`docs/TARGETS.md`.
