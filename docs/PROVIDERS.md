# External Providers & Credentials Guide (Task 5 / NF05)

*Status: Developer-reported (tested against mock transports and schema validations).*

This guide explains how provider credentials, endpoints, stack profiles, and preflight checks work in the video pipeline.

---

## 1. Provider Credentials & Environment Variables

Per Task 5 §1, **secrets come exclusively from environment variables read at call time**. No secrets or tokens are ever stored in code, config files, git repositories, database rows, artifact objects, log lines, or command-line arguments.

| Provider | Environment Variable | Auth Header / URL Format | Allowed Base URL | Default Role |
|---|---|---|---|---|
| **Ollama Cloud** | `OLLAMA_API_KEY` | `Authorization: Bearer $OLLAMA_API_KEY` | `https://ollama.com` | Research, Script, Review, Edit Planning, Metadata |
| **ElevenLabs** | `ELEVENLABS_API_KEY` | `xi-api-key: $ELEVENLABS_API_KEY` *(no Bearer)* | `https://api.elevenlabs.io/v1` | TTS Voice Narration (`eleven_v3`) |
| **Pixabay** | `PIXABAY_API_KEY` | Query parameter `?key=$PIXABAY_API_KEY` *(no auth header)* | `https://pixabay.com/api` | Stock B-roll search & download |
| **OpenAI** | `OPENAI_API_KEY` | `Authorization: Bearer $OPENAI_API_KEY` | `https://api.openai.com/v1` | LLM Research, Script, Review, Edit Planning |
| **Hugging Face** | `HF_TOKEN` | `Authorization: Bearer $HF_TOKEN` | `https://router.huggingface.co/openai/v1` | OpenAI-compatible open model router |

---

## 2. Host Configuration (`config/providers.yaml`)

Per Task 5 §2, provider base URLs and network boundaries are managed strictly through `config/providers.yaml`:
- **HTTPS Only**: All provider endpoints must use HTTPS. Plaintext HTTP is blocked by `ProviderHTTPClient`.
- **Allowed Hosts**: Outbound traffic is restricted to explicitly allowlisted domains (e.g., `ollama.com`, `api.elevenlabs.io`, `pixabay.com`, `cdn.pixabay.com`, `api.openai.com`, `router.huggingface.co`).
- **Strict Redirects**: Redirects are followed only if the target is HTTPS and resides on an allowlisted host. Cross-host redirects outside the allowlist are rejected immediately with `FailureType.POLICY_BLOCKED`.

---

## 3. Owner Profile: `ollama_cloud_elevenlabs_pixabay`

The primary production profile configured for the owner's first video is `ollama_cloud_elevenlabs_pixabay` (`config/profiles/ollama_cloud_elevenlabs_pixabay.yaml`):

- **LLM Capabilities (Research, Script, Review, Edit Planning, Metadata):**
  - Model: `gemma4:31b` on Ollama Cloud (`https://ollama.com/api/chat`).
  - Web Research: Uses Ollama Cloud's `/api/web_search` and `/api/web_fetch` endpoints to genuinely find, fetch, hash, and cite sources.
  - Licensing & Cost: Gemma model licence terms and commercial-use status recorded in manifest. Settle at $0 cost under "included usage (from ollama cloud free tier)".
  - Rate Limits: HTTP 429 responses surface as typed `FailureType.RATE_LIMITED`.
- **Narration:**
  - Model: `eleven_v3` on ElevenLabs with timestamp alignment for Urdu support.
  - Voice ID: `EYuRJHRGEiUhUtCLc33A` (configured in profile).
  - Settlement: Characters billed settled against response body alignment or character headers.
- **Stock B-Roll:**
  - Provider: Pixabay (`https://pixabay.com/api/videos/`).
  - Auth: URL query parameter `?key=...`. Automatic URL query scrubbing ensures the key is stripped before URLs are logged or stored.
  - Rate Limits & Caching: Capped at 100 requests/minute with a 24-hour local query cache. `download=1` appended to media download URLs. Pixabay Content License and source page URL preserved in clip licence records.

---

## 4. Preflight Diagnostics: `vp providers check`

Before running a job, the owner can run safe preflight credential checks:

### Offline Check (Default)
Inspects environment variables without making any network calls:
```bash
uv run python -m vp.cli providers check
```
Output confirms which keys are set and instructs how to run live checks.

### Live Read-Only Network Check (`--network`)
Validates each present key using only free, read-only endpoints and records zero spend:
```bash
uv run python -m vp.cli providers check --network
```
- **Ollama Cloud:** Calls `GET https://ollama.com/api/tags` to verify free model availability.
- **ElevenLabs:** Calls `GET https://api.elevenlabs.io/v1/user/subscription` and reports the character allowance remaining (e.g. `remaining: 10,000 / 10,000`).
- **Pixabay:** Calls `GET https://pixabay.com/api/videos/?key=...&q=oil` with 0 spend.
- **OpenAI / Hugging Face:** Queries `/models` endpoints with Bearer auth.
- **Safety Guarantee:** The command refuses to dispatch network calls unless `--network` is explicitly specified.

---

## 5. Starting a Production Run: `vp run`

To start a real video job from a UTF-8 YAML brief file:
```bash
uv run python -m vp.cli run examples/news_middle_east_oil_urdu.yaml
```

- **UTF-8 Safe:** Reads Urdu text cleanly from file, avoiding Windows terminal encoding corruption.
- **Human Gated:** Halts at `waiting_approval_1` by default and prints:
  - The job ID.
  - The exact approval template path and unfilled contents.
  - The exact approval and resume commands (`vp approve <job_id> approval1 --by <name>`, `vp resume <job_id>`).
