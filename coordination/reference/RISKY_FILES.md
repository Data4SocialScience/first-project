# Risky files: content engine

Any change to these paths needs a line-by-line review and the **owner's explicit sign-off**. Until then the verdict is at most APPROVE WITH NOTES.

Paths are relative to the repository root and were checked against `main` on 2026-11-10.

| Path | Why it is risky |
|---|---|
| `src/vp/providers/http.py` | Run approvals, budget cap, ledger reservation and settlement, the paid-repeat guard, network policy, redirects, response size limits |
| `src/vp/providers/secrets.py`, `src/vp/redaction.py`, `src/vp/observability.py` | Key handling and log redaction |
| `src/vp/providers/youtube.py` | Publishing: privacy guard, refusal of test-mode jobs, upload retries |
| `src/vp/providers/elevenlabs.py` | Paid narration: chunking, settlement, voice settings |
| `src/vp/providers/ollama.py` | All model prompts, the evidence review, the fact/opinion rules, strict JSON handling |
| `src/vp/providers/pixabay.py` | Stock selection and licence records |
| `src/vp/ledger/` | Spending records and their state machine |
| `src/vp/approvals.py`, `src/vp/review.py` | The human gates, approval hashing |
| `src/vp/pipeline.py` | Stage order (free steps before paid ones), gates, strict checks, resume and retry |
| `src/vp/stages.py` | Caching and stage execution |
| `src/vp/adapters/builtins/render_adapters.py` | QC checks and thresholds |
| `src/vp/media/renderer.py`, `src/vp/media/captions.py` | Render and audio chain (loudness, true peak), RTL captions |
| `src/vp/contracts/capabilities.py` | Stage contracts, including `AvatarRequest`/`AvatarResult` (the avatar boundary) |
| any avatar adapter file (for example `src/vp/adapters/*avatar*`, `src/vp/remote_gpu/`) | The avatar boundary, GPU spend, version pin |
| `config/providers.yaml` | Network allowlist |
| `config/targets.yaml` | QC and length thresholds |
| `config/profiles/ollama_cloud_elevenlabs_pixabay.yaml` | The production profile: production flag, `not_used` list, bindings |
| `src/vp/db/migrations/` | Database schema |
| `.github/workflows/` | CI. Watch for checks being removed or made non-blocking. |
| `tests/conftest.py` | Test isolation and the network-deny guard |

**Also flag:**

- any **deleted or skipped test**;
- any **loosened assertion**;
- any new `# noqa` or `type: ignore` on safety logic;
- any change that **turns a typed failure into a warning** outside test mode.
