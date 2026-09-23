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
7. **Header Redaction**:
   - Request headers matching `(?i)(authorization|api[-_]?key|token|secret)` are scrubbed to `<REDACTED>` before storage or logging.

---

## 4. Secret Hygiene & Commits

- **Secret References Only**: Profiles and database rows store secret references (such as `VP_SECRET_ELEVENLABS_API_KEY`), never actual token strings.
- **Git Safety**: Defensive `.gitignore` prevents staging `.env`, keys, certificates, credentials, database files, and generated media.
- **Automated Verification**: `tests/test_no_secrets.py` scans tracked repository files to verify no API tokens, private keys, or passwords exist in the tree.
