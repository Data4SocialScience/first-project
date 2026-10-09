# Security Architecture & Threat Model

This document outlines the pipeline's security principles, attack surface analysis, and defense-in-depth mitigations (brief §4, §7, §8).

---

## 1. Threat Model & Risk Vectors

| Attack Vector | Threat Scenario | Mitigation Strategy |
|---|---|---|
| **SSRF to Local Services** | Malicious or misconfigured external adapter attempts to reach internal services (Postgres, SeaweedFS, Temporal). | Strict loopback prohibition in `ProviderHTTPClient`; loopback allowed only via explicit test-only switch `VP_ALLOW_LOOPBACK_MOCK=1`. |
| **Secret Leakage** | API keys or credentials exposed in logs, traces, exception outputs, or Git commits. | Central regex redaction of headers; secret references stored instead of values; defensive `.gitignore`; `tests/test_no_secrets.py`. |
| **Arbitrary Network Egress** | Adapter executes unauthorized network calls, consuming budget or leaking private media. | Application-level `ProviderHTTPClient` with default-deny policy, host allowlists, and owner run-approval gating. |
| **Untrusted Media Exploits** | Corrupt or malicious video/audio files exploit decoder vulnerabilities during rendering or analysis. | Pre-flight `ffprobe` format inspection; bounded process timeouts; isolated temporary staging directories. |
| **Prompt Injection** | Untrusted web content fetched during research injects malicious instructions into downstream script generation. | Schema-separated research JSON payloads; strict separation of source evidence from LLM system prompt instructions. |
| **Cross-Tenant Data Leakage** | Cached assets from one tenant served to another tenant. | Tenant-scoped object keys (`<tenant_id>/...`); cache keys include tenant identity; cross-tenant deduplication strictly forbidden. |

---

## 2. SSRF Defense: The Loopback Decision

The local development host runs critical infrastructure on the loopback interface:
- **Postgres 16**: `127.0.0.1:5432`
- **SeaweedFS S3**: `127.0.0.1:9000`
- **Temporal Server & UI**: `127.0.0.1:7233` and `127.0.0.1:8233`

### Security Rule
Under `VP_NETWORK_POLICY=allow_listed`, **all requests targeting loopback addresses (`127.0.0.1`, `localhost`) are strictly forbidden and immediately rejected with `FailureType.POLICY_BLOCKED`**, even if an adapter attempts to add loopback to its allowed hosts list.

### Test-Only Exemption Switch
Loopback communication is permitted **only** when an explicit, test-only environment switch is active:
```bash
VP_ALLOW_LOOPBACK_MOCK=1
```
This switch is set exclusively by local in-process test fixtures (`tests/test_providers.py`) and is **never present in any shipped configuration or production profile**.

This behavior is verified by automated regression test `tests/test_providers.py::test_loopback_prohibited_under_allow_listed_without_test_flag`.

---

## 3. Central Provider HTTP Client & Egress Model

All outbound provider calls must execute through `vp.providers.http.ProviderHTTPClient`:

1. **Default Deny Policy**: Unless `VP_NETWORK_POLICY=allow_listed` is explicitly configured, all outbound HTTP calls are blocked.
2. **Owner Run-Approval Gate**: In live environments, outbound calls additionally require an owner-written run-approval record at `artifacts/run_approvals/<run_id>.json` specifying the provider, max budget, currency, and purpose.
3. **Host Allowlisting**: The client validates the target URL host against the adapter manifest's `allowed_hosts`. Unlisted domains raise `POLICY_BLOCKED`.
4. **HTTPS Enforcement**: Live calls must use HTTPS. Insecure plaintext HTTP is blocked (with the sole exception of the test-only mock server under `VP_ALLOW_LOOPBACK_MOCK=1`).
5. **Redirect Validation**:
   - Redirects default to `same_host` policy.
   - Max hop count is capped at 3.
   - Cross-host redirects are refused immediately with `POLICY_BLOCKED`.
6. **Payload Size Caps**:
   - Request bodies are capped at 8 MB (`MAX_REQUEST_BYTES`).
   - Response bodies are capped at 64 MB (`MAX_RESPONSE_BYTES`).
7. **Header & URL Redaction**:
   - Request headers matching `(?i)(authorization|api[-_]?key|token|secret|xi-api-key)` are scrubbed to `<REDACTED>` before storage or logging.
   - Sensitive URL query parameters (e.g. `?key=...`, `&api_key=...`, required by Pixabay) are scrubbed via `vp.providers.secrets.redact_url` before any URL is logged, stored in artifacts/metadata, or included in exception messages.

---

## 4. Secret Hygiene, Environment Variables & Canary Protection (Task 5 / NF05)

*Status: Developer-reported (tested against mock transports and schema validations).*

- **Environment Variables at Call Time**: All provider API keys (`OLLAMA_API_KEY`, `ELEVENLABS_API_KEY`, `PIXABAY_API_KEY`, `OPENAI_API_KEY`, `HF_TOKEN`) are resolved exclusively from environment variables at call time via `vp.providers.secrets.resolve_secret`.
- **Fail Closed Without Leakage**: If an environment variable is unset or empty, the pipeline halts immediately with `FailureType.POLICY_BLOCKED` before making any network call, naming the variable without showing any value.
- **No Secret in Artifacts, Database, or Commits**: Profiles, manifests, and database tables name the variable or store redacted identifiers, never the token value. Defensive `.gitignore` prevents staging `.env`, keys, certificates, or database files.
- **Canary Secret Leak Audit**: `tests/test_r5_canary.py` injects distinctive high-entropy canary strings for all providers, executes all pipeline operations against mock transports, and recursively inspects every written file, database column, and log line to guarantee zero secret leakage.
- **Automated Static Scanning**: `tests/test_no_secrets.py` scans tracked repository files to verify no API tokens, private keys, or passwords exist in the tree.

---

## 5. Remote-GPU Inference Boundary Security

Per brief §5.3, remote GPU execution uses an outbound-only HTTPS model from the local worker to an authenticated pod service:

1. **Outbound-Only Route**: The local development machine exposes zero inbound network ports.
2. **Central HTTP Boundary Integration**: Remote-GPU calls are issued strictly through `vp.providers.http.ProviderHTTPClient`. They inherit host allowlisting, TLS enforcement, payload limits, credential redaction, loopback SSRF protection, and run-approval token verification. Direct or unmanaged `httpx` or `requests` usage is forbidden.
3. **Authentication & Token Handling**: The pod service requires a Bearer token (`Authorization: Bearer <VP_REMOTE_GPU_TOKEN>`). Secret headers are redacted in all logs and execution records.
4. **Data Egress**:
   - Only minimum required assets leave the machine: prompt text, driving audio/reference frame bytes, and model revision IDs.
   - Internal database rows, local credentials, and unrelated owner media never leave the host.
5. **Ephemeral Pod Storage & Deletion**:
   - The reference pod service stores inputs and outputs in ephemeral storage (`/tmp/vp_pod_jobs/`).
   - All input files and output artifacts are immediately and permanently deleted upon successful artifact fetch completion.
6. **Failure & Cancellation**:
   - The client supports active job cancellation via `POST /jobs/{id}/cancel`.
   - On network drop or timeout, the job enters `UNKNOWN_OUTCOME` and triggers reconciliation against the remote job ID before retrying. Blind retries are blocked.

