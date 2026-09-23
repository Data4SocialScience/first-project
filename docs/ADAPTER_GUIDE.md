# Adapter Development Guide

Adapters implement capability contracts and encapsulate provider-specific SDKs, API logic, or local tools (such as FFmpeg). The pipeline core never imports provider-specific types directly; all capabilities interact through standard contracts and entry-point discovery.

---

## 1. Adapter Responsibilities & Lifecycle

Every adapter:
1. Implements exactly one capability contract from `vp.contracts.capabilities`.
2. Exposes a class-level or factory `manifest() -> AdapterManifest`.
3. Implements an `execute(self, request: Req) -> dict[str, Any]` method.
4. Accepts an optional `AdapterRunContext` carrying artifact storage, logger, tenant ID, and stage run metadata.
5. Emits typed pipeline failures (`PipelineFailure`) on errors rather than leaking third-party exceptions.
6. Must pass the shared contract test suite before being registered in a runnable profile.

---

## 2. Adapter Manifest Schema

Every adapter declares an immutable `AdapterManifest`:

```python
class AdapterManifest(BaseModel):
    adapter_id: str  # Unique identifier (e.g. "fake_voice")
    version: str  # Semantic version (e.g. "1.0.0")
    capability: Capability  # Bound capability enum
    supported_contract_versions: tuple[str, ...]  # Typically ("1",)
    deterministic: bool  # True if output is reproducible for identical seed/inputs
    nondeterminism_notes: str | None  # Notes on jitter, remote provider variance
    licences: LicenceInfo  # Code licence, model weights licence, commercial clearance
    required_secrets: tuple[str, ...]  # Environment variable names (values never stored)
    network: NetworkPolicy  # Permitted hosts, redirect policy, data retention
    provider: ProviderIdentity  # Provider name, model revision, alias resolution
    bench_only: bool = False  # If True, forbidden in production profiles
    failure_mapping: dict[str, FailureType]  # Maps HTTP status or error codes to FailureType
```

### Licences and Commercial Use
Brief §5.4 mandates explicit licence tracking. Every manifest must declare:
- `licences.code`: SPDX identifier of the adapter code (e.g. `MIT`, `Apache-2.0`).
- `licences.weights`: Licence of any machine-learning model weights used (e.g. `OFL-1.1`, `Apache-2.0`, `non-commercial-only`).
- `licences.commercial_use_status`: One of `cleared`, `non_commercial_only`, or `unverified`. Adapters marked `non_commercial_only` are restricted to `bench_only: true`.

---

## 3. Discovery & Registration

Adapters are registered via Python entry points in `pyproject.toml` under `[project.entry-points."vp.adapters"]`:

```toml
[project.entry-points."vp.adapters"]
my_voice = "my_package.adapters:MyVoiceAdapter"
```

The registry discovers and validates entry points at startup:
- Rejects duplicate adapter IDs.
- Rejects adapters missing support for the active contract version (`CONTRACT_SCHEMA_VERSION = "1"`).
- Enforces `bench_only` gating (preventing unapproved models from running in production profiles).

---

## 4. Contract Test Suite Procedure

Before committing an adapter, run the standard contract harness:

```python
from vp.testing.contract_harness import run_contract_suite


def test_my_adapter_contract():
    suite_result = run_contract_suite(
        adapter_factory=MyVoiceAdapter,
        sample_request=my_sample_request,
        expected_capability=Capability.VOICE,
    )
    assert suite_result.passed
```

The harness tests:
1. **Manifest Validation**: Confirms valid semver, required secrets schema, and legal metadata.
2. **Schema Compliance**: Validates that returned dictionary parses into the typed result model.
3. **Artifact Integrity**: Ensures returned artifact IDs exist in the store with matching SHA-256 digests.
4. **Lineage Edits**: Checks that parent artifact IDs are properly linked in child metadata.
5. **Seeded Determinism**: If `deterministic: true`, verifies identical output hashes across separate runs with the same seed.

---

## 5. Network & Secret Rules for External Adapters

- **No Direct Sockets / Subprocesses**: Live network access must use `ProviderHTTPClient`.
- **Default Deny**: Default network policy is `deny`.
- **SSRF Defense**: Loopback (`127.0.0.1`, `localhost`) is blocked under `allow_listed` unless `VP_ALLOW_LOOPBACK_MOCK=1` is set.
- **Run-Specific Approval**: Live external runs require an owner-signed run approval file (`artifacts/run_approvals/<run_id>.json`).
