"""Versioned stack profiles (brief §5.5).

A stack profile chooses one primary adapter plus optional repair/fallback
policy per capability. Profiles validate before job creation; provider/model
aliases resolve when the provider supports it. The resolved profile is frozen
and hashed at job start; secret references only, never values.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from vp.adapters.registry import AdapterRegistry
from vp.contracts.base import Capability
from vp.hashing import canonical_hash

STACK_PROFILE_SCHEMA_VERSION = "1"

RUNNABLE_PROFILES = (
    "offline_fake",
    "baseline_external_disabled",
    "ollama_cloud_elevenlabs_pixabay",
)
NON_RUNNABLE_TEMPLATES = ("self_hosted_gpu_template",)


class CapabilityBinding(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    adapter: str
    version: str = "*"  # exact pin recommended; "*" means latest registered
    model: str | None = None
    voice_id: str | None = None
    fallbacks: tuple[str, ...] = ()
    max_repairs: int = Field(default=2, ge=0)
    repair_policy: dict[str, Any] = Field(default_factory=dict)


class StackProfileDocument(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = STACK_PROFILE_SCHEMA_VERSION
    name: str
    runnable: bool = True
    description: str = ""
    bindings: dict[str, CapabilityBinding] = Field(default_factory=dict)  # key = capability id
    secret_refs: dict[str, str] = Field(default_factory=dict)  # name → env var name (refs only!)
    synthetic_disclosure: bool = False


def load_stack_profile(path: Path) -> StackProfileDocument:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    try:
        doc = StackProfileDocument.model_validate(raw)
    except ValidationError as exc:
        raise ValueError(f"invalid stack profile {path}: {exc}") from exc
    for cap in doc.bindings:
        try:
            Capability(cap)
        except ValueError:
            raise ValueError(f"unknown capability {cap!r} in profile {doc.name!r}") from None
    return doc


def validate_profile(
    doc: StackProfileDocument,
    registry: AdapterRegistry,
    *,
    production: bool,
) -> dict[str, Any]:
    """Full validation used before job creation: every bound adapter must be
    registered, match the capability and contract, and (production) not be
    BENCH_ONLY. Returns the resolved binding map with exact versions and
    resolved models."""
    if not doc.runnable:
        raise ValueError(f"profile {doc.name!r} is a non-runnable template")
    resolved: dict[str, Any] = {}
    for cap_name, binding in doc.bindings.items():
        capability = Capability(cap_name)
        chosen = registry.require(binding.adapter, capability=capability, production=production)
        if binding.version != "*" and chosen.version != binding.version:
            raise ValueError(
                f"profile {doc.name!r} pins {binding.adapter!r} at {binding.version}, "
                f"but {chosen.version} is registered"
            )
        fallbacks = []
        for fb in binding.fallbacks:
            fb_reg = registry.require(fb, capability=capability, production=production)
            fallbacks.append({"adapter": fb, "version": fb_reg.version})
        model_id = binding.model
        if model_id is None and chosen.manifest.provider:
            model_id = chosen.manifest.provider.model_id
        if model_id is not None and capability == Capability.VOICE:
            from vp.adapters.external import resolve_voice_model

            model_id = resolve_voice_model(model_id)
        resolved[cap_name] = {
            "adapter": chosen.adapter_id,
            "version": chosen.version,
            "model": model_id,
            "fallbacks": tuple(fallbacks),
            "max_repairs": binding.max_repairs,
        }
    return resolved


def stack_profile_hash(doc: StackProfileDocument) -> str:
    return canonical_hash(doc)
