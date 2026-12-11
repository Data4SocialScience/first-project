"""Artifact identity, lineage and tenant-scoped cache-key design (§5.10).

Opaque tenant-scoped object keys (raw content hashes are never object names).
Cache keys include every quality-affecting input: capability, contract
version, adapter/version, resolved model, all input hashes, quality
parameters, seed, language, aspect ratio, policy version and code version.
Cache hits still create a stage-run record; caching is tenant-scoped by
default and cross-tenant deduplication is prohibited.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from vp.hashing import canonical_hash

CODE_VERSION = "0.1.0"  # kept in lockstep with package version


class LineageEdge(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    parent_artifact_id: str
    child_artifact_id: str
    relation: str = "derived"  # derived|rendered_from|subtitled_from|…


class ArtifactRecord(BaseModel):
    """Domain record for an artifact; the bytes live in the object store."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    artifact_id: str
    tenant_id: str
    job_id: str | None = None
    object_key: str  # opaque, tenant-scoped
    sha256: str
    media_type: str
    schema_version: str = "1"
    size_bytes: int = Field(ge=0, default=0)
    produced_by_stage: str | None = None
    adapter_id: str | None = None
    adapter_version: str | None = None
    exact_params: dict[str, Any] = Field(default_factory=dict)
    seed: int | None = None
    profile_hashes: dict[str, str] = Field(default_factory=dict)
    synthetic: bool = False


def object_key_for(tenant_id: str, artifact_id: str, media_type: str) -> str:
    """Opaque, tenant-scoped key. Ext/hash never leak into the key (§5.10)."""
    ext = {
        "video/mp4": "mp4",
        "audio/wav": "wav",
        "audio/mpeg": "mp3",
        "audio/mp3": "mp3",
        "image/png": "png",
        "image/jpeg": "jpg",
        "application/json": "json",
        "text/plain": "txt",
        "application/x-subrip": "srt",
    }.get(media_type, "bin")
    return f"{tenant_id}/{artifact_id}.{ext}"


def cache_key(
    *,
    tenant_id: str,
    capability: str,
    contract_version: str,
    adapter_id: str,
    adapter_version: str,
    resolved_model: str | None,
    input_hashes: dict[str, str],
    quality_params: dict[str, Any],
    seed: int | None,
    language: str | None,
    aspect_ratio: str | None,
    policy_version: str,
) -> str:
    """Full key per §5.10. Tenant-scoped by construction: the tenant id is part
    of the hashed material, so cross-tenant collision is impossible by design."""
    material = {
        "code_version": CODE_VERSION,
        "tenant_id": tenant_id,
        "capability": capability,
        "contract_version": contract_version,
        "adapter_id": adapter_id,
        "adapter_version": adapter_version,
        "resolved_model": resolved_model,
        "input_hashes": dict(sorted(input_hashes.items())),
        "quality_params": _canon_params(quality_params),
        "seed": seed,
        "language": language,
        "aspect_ratio": aspect_ratio,
        "policy_version": policy_version,
    }
    return "ck_" + canonical_hash(material)


def _canon_params(params: dict[str, Any]) -> dict[str, Any]:
    """Sort nested dicts so semantically equal params hash equal."""
    return dict(sorted((k, _canon(v)) for k, v in params.items()))


def _canon(v: Any) -> Any:
    if isinstance(v, dict):
        return _canon_params(v)
    if isinstance(v, (list, tuple)):
        return [_canon(x) for x in v]
    return v
