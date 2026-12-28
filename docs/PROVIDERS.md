# External Providers & Credentials Guide (Task 5 / NF05)

*Status: Developer-reported (tested against mock transports and schema validations).*

This guide explains how provider credentials, endpoints, stack profiles, and preflight checks work in the video pipeline.

---

## 1. Provider Credentials & Environment Variables

Per Task 5 §1, **secrets come exclusively from environment variables read at call time**. No secrets or tokens are ever stored in code, config files, git repositories, database rows, artifact objects, log lines, or command-line arguments.

| Provider | Environment Variable | Auth Header / URL Format | Allowed Base URL | Default Role |
|---|---|---|---|---|
| **Ollama Cloud** | `OLLAMA_API_KEY` | `Authorization: Bearer $OLLAMA_API_KEY` | `https://ollama.com` | Research, Script, Review, Edit Planning, Metadata |
| **ElevenLabs** | `ELEVENLABS_API_KEY` | `xi-api-key: $ELEVENLABS_API_KEY` *(no Bearer)* | `https://api.elevenlabs.io/v1` | TTS Voice Narration (`eleven_v4`) |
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
  - Model: `eleven_v4` on ElevenLabs, with Urdu, through the endpoint that also returns the time of every character. The voice is a professional one, trained for the v4 models only; `eleven_v3` has no professional voices. Both models cost the same.
  - Voice: `voice_id` and `model` of the `voice` binding in the stack profile (today "Amjid - Urdu Documentary Narrator", `vH5LP38dcYJ3CIbC2rKX`). Changing them there is enough; the voice must be in the owner's ElevenLabs account, trained for that model, and the model needs a price in `src/vp/ledger/estimate.py`.
  - Paid once: the key of a call holds the exact words of the part, the voice, the model and the take. A whole script recorded before scripts were cut into parts is found under its old key and reused.
  - Text, parts and the one retake: see [VOICE.md](VOICE.md).
  - Length: taken from the audio itself. Words that ElevenLabs sends without time get a share of the audio around them; audio that stops before its words stops the run.
  - Settlement: Characters billed settled against response body alignment or character headers, at $0.30 per 1,000 until the price of the owner's plan is confirmed (the list price is lower).
- **Stock B-Roll:**
  - Provider: Pixabay (`https://pixabay.com/api/videos/`).
  - Auth: URL query parameter `?key=...`. Automatic URL query scrubbing ensures the key is stripped before URLs are logged or stored.
  - Rate Limits & Caching: Capped at 100 requests/minute with a 24-hour local query cache. `download=1` appended to media download URLs. Pixabay Content License and source page URL preserved in clip licence records. For paced production jobs needing at most 30 distinct shots, the selected-candidate ceiling scales with duration (up to 30); downloaded clips with a frozen first four seconds are rejected before narration is purchased. Longer jobs retain the existing stock path and unchanged QC until a longer-coverage strategy is implemented.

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

---

## 6. Private YouTube Upload Setup (`youtube_private`)

The pipeline includes a private publishing adapter (`youtube_private`) that performs resumable uploads for 16:9 master videos, 9:16 Shorts, and `.srt` sidecar captions directly to YouTube Data API v3.

### Quota Costs
- `videos.insert`: 1600 quota units
- `captions.insert`: 50 quota units (~3.1% of video upload; reasonable per task brief)
- Quota reference: [YouTube Data API Quota Costs](https://developers.google.com/youtube/v3/determine_quota_cost)
- Zero financial spend is billed in the ledger.

### One-Time Owner Setup Steps

1. **Create Google Cloud Project:**
   - Navigate to the [Google Cloud Console](https://console.cloud.google.com/).
   - Create a new project (e.g. `video-pipeline-publisher`).

2. **Enable YouTube Data API v3:**
   - In APIs & Services > Library, search for **YouTube Data API v3**.
   - Click **Enable**.

3. **Configure OAuth Consent Screen:**
   - Under APIs & Services > OAuth consent screen, select **External** user type.
   - Set app name (e.g., `Video Pipeline Publisher`) and support email.
   - Keep publishing status in **Testing** mode.
   - Add your Google account email under **Test users** so your account is authorized to generate tokens.
   - Add scope: `https://www.googleapis.com/auth/youtube.upload`.

4. **Create OAuth 2.0 Credentials:**
   - Under APIs & Services > Credentials, click **Create Credentials > OAuth client ID**.
   - Application type: **Web application** (or **Desktop app**).
   - Set authorized redirect URI to `https://developers.google.com/oauthplayground` (if using OAuth Playground to generate the token).
   - Save your **Client ID** and **Client Secret**.

5. **Obtain Refresh Token:**
   - Go to [Google OAuth 2.0 Playground](https://developers.google.com/oauthplayground/).
   - Click the gear icon in the top right, check **Use your own OAuth credentials**, and enter your Client ID and Client Secret.
   - Under Step 1, select `YouTube Data API v3 > https://www.googleapis.com/auth/youtube.upload`.
   - Authorize with your test account.
   - Under Step 2, click **Exchange authorization code for tokens**.
   - Copy the resulting **refresh_token**.

6. **Set Environment Variables:**
   ```bash
   export YOUTUBE_CLIENT_ID="<your-client-id>.apps.googleusercontent.com"
   export YOUTUBE_CLIENT_SECRET="<your-client-secret>"
   export YOUTUBE_REFRESH_TOKEN="<your-refresh-token>"
   ```
   *(On Windows PowerShell, use `$env:YOUTUBE_CLIENT_ID="..."`)*.

7. **Switch Profile Binding:**
   The default profile binding in `config/profiles/*.yaml` is `dry_run_publisher`. After your first manual inspection, switch the profile's `publishing` binding to enable live private uploads:
   ```yaml
   publishing: { adapter: youtube_private, version: "*" }
   ```

