"""Adapter manifests (brief §5.4).

Every adapter ships a machine-readable manifest declaring capability,
contract versions, execution behaviour, licences, secrets-by-name-only,
network permissions, provider identity and typed failure mappings.
Profiles may only reference adapters whose manifests validate.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from vp.contracts.base import Capability
from vp.failures import FailureType


class LicenceInfo(BaseModel):
    model_config = ConfigDict(frozen=True)

    code: str  # licence id of the adapter code
    weights: str | None = None  # model weights licence, if any
    dataset: str | None = None
    output_ownership: str | None = None
    commercial_use_status: str  # cleared|not_cleared|unknown — evidence required (§5.12)
    evidence_ref: str | None = None  # path/URL to the evidence, not a claim


class NetworkPolicy(BaseModel):
    model_config = ConfigDict(frozen=True)

    allowed_hosts: tuple[str, ...] = ()
    redirect_policy: str = "same_host"  # same_host|https_only|deny
    data_retention: str = "unknown"
    owner_media_leaves_machine: bool = False


class ProviderIdentity(BaseModel):
    model_config = ConfigDict(frozen=True)

    provider_id: str
    model_id: str | None = None
    revision_resolution: str = "alias"  # alias|pinned|unresolved


class AdapterManifest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    adapter_id: str = Field(min_length=3, pattern=r"^[a-z][a-z0-9_]*$")
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    capability: Capability
    supported_contract_versions: tuple[str, ...] = Field(min_length=1)
    execution_mode: str = "activity"  # activity (in-process adapter call)
    task_queue: str = "api"  # api|media_cpu|gpu|delivery
    retry: dict[str, Any] = Field(default_factory=dict)  # max_attempts, backoff_s…
    timeout_s: float = Field(default=300.0, gt=0)
    heartbeat_s: float | None = None
    cancellable: bool = True
    max_concurrency: int = Field(default=1, ge=1, le=64)
    languages: tuple[str, ...] = ()  # empty = language-agnostic
    min_duration_s: float | None = None
    max_duration_s: float | None = None
    aspect_ratios: tuple[str, ...] = ()
    codecs: tuple[str, ...] = ()
    output_formats: tuple[str, ...] = ()
    deterministic: bool = False  # True = honours seed
    nondeterminism_notes: str = ""
    cost_estimation: dict[str, Any] = Field(
        default_factory=dict
    )  # method, currency, billing_unit, idempotency_supported
    licences: LicenceInfo
    synthetic_output: bool = False
    required_secrets: tuple[str, ...] = ()  # NAMES only, never values (§4)
    network: NetworkPolicy = NetworkPolicy()
    provider: ProviderIdentity | None = None
    limitations: str = ""
    failure_mapping: dict[str, FailureType] = Field(default_factory=dict)
    bench_only: bool = False  # BENCH_ONLY adapters cannot enter production profiles (§5.4)

    def supports_contract_version(self, version: str) -> bool:
        return version in self.supported_contract_versions
