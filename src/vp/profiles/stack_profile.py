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

# Local-only adapters permitted in the fixed, non-production rehearsal profile.
OFFLINE_REHEARSAL_LOCAL_ADAPTERS = frozenset(
    {
        "brief_normalizer",
        "dry_run_publisher",
        "edit_plan_compiler",
        "edit_qc_checker",
        "ffmpeg_renderer",
        "ffmpeg_technical_qc",
        "lipsync_avatar",
        "policy_checker",
        "retention_service",
        "srt_captions",
        "supplied_script",
        "supplied_voice",
    }
)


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
    production: bool = False
    description: str = ""
    bindings: dict[str, CapabilityBinding] = Field(default_factory=dict)  # key = capability id
    not_used: tuple[str, ...] = Field(
        default_factory=tuple
    )  # capabilities explicitly exempted/disabled
    secret_refs: dict[str, str] = Field(default_factory=dict)  # name → env var name (refs only!)
    synthetic_disclosure: bool = False
    # Paid text stages read these. Empty means the process environment decides.
    text_provider: str = ""
    text_model: str = ""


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


def _is_offline_rehearsal_adapter(adapter_id: str) -> bool:
    return adapter_id.startswith(("fake_", "placeholder_")) or (
        adapter_id in OFFLINE_REHEARSAL_LOCAL_ADAPTERS
    )


def validate_profile(
    doc: StackProfileDocument,
    registry: AdapterRegistry,
    *,
    production: bool,
) -> dict[str, Any]:
    """Full validation used before job creation: every bound adapter must be
    registered, match the capability and contract, and (production) not be
    BENCH_ONLY or unexempted fixture. Returns the resolved binding map with exact
    versions and resolved models."""
    if not doc.runnable:
        raise ValueError(f"profile {doc.name!r} is a non-runnable template")
    is_prod_profile = bool(doc.production)
    fixture_rehearsal = doc.name == "offline_lipsync_rehearsal"
    if fixture_rehearsal:
        from vp.providers.http import network_policy

        if doc.production or not doc.synthetic_disclosure or network_policy() != "deny":
            raise ValueError(
                "Offline rehearsal requires non-production, disclosure and network deny"
            )
    resolved: dict[str, Any] = {}
    for cap_name, binding in doc.bindings.items():
        capability = Capability(cap_name)
        is_cap_not_used = cap_name in doc.not_used
        pass_prod_check = (
            bool(production or is_prod_profile) and not is_cap_not_used and not fixture_rehearsal
        )
        chosen = registry.require(
            binding.adapter, capability=capability, production=pass_prod_check
        )
        if is_prod_profile and not is_cap_not_used and not fixture_rehearsal:
            disclosed_avatar = (
                chosen.adapter_id in ("lipsync_avatar", "presenter_person")
                and capability == Capability.AVATAR
                and doc.synthetic_disclosure
                and chosen.manifest.provider is not None
                and chosen.manifest.provider.provider_id == "huggingface_jobs"
            )
            # Pictures made for a film are artificial too, but no fixture; they must be disclosed.
            disclosed_pictures = (
                chosen.adapter_id == "openrouter_pictures"
                and capability == Capability.IMAGE_GENERATION
                and doc.synthetic_disclosure
            )
            is_fixture = (
                (chosen.manifest.synthetic_output and not (disclosed_avatar or disclosed_pictures))
                or chosen.manifest.bench_only
                or chosen.adapter_id.startswith(("fake_", "placeholder_"))
            )
            if is_fixture:
                raise ValueError(
                    f"Production profile '{doc.name}' cannot bind fixture adapter "
                    f"'{binding.adapter}' for capability '{cap_name}' without explicit exemption in 'not_used'"
                )
        if (
            fixture_rehearsal
            and not is_cap_not_used
            and not _is_offline_rehearsal_adapter(chosen.adapter_id)
        ):
            raise ValueError(
                f"profile {doc.name!r} offline rehearsal cannot bind "
                f"non-offline adapter '{chosen.adapter_id}' for capability '{cap_name}'"
            )

        if binding.version != "*" and chosen.version != binding.version:
            raise ValueError(
                f"profile {doc.name!r} pins {binding.adapter!r} at {binding.version}, "
                f"but {chosen.version} is registered"
            )
        fallbacks = []
        for fb in binding.fallbacks:
            fb_reg = registry.require(fb, capability=capability, production=pass_prod_check)
            if fixture_rehearsal and not _is_offline_rehearsal_adapter(fb_reg.adapter_id):
                raise ValueError(
                    f"profile {doc.name!r} offline rehearsal cannot use "
                    f"non-offline fallback '{fb_reg.adapter_id}' for capability '{cap_name}'"
                )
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
            "voice_id": binding.voice_id,
            "fallbacks": tuple(fallbacks),
            "max_repairs": binding.max_repairs,
            "not_used": is_cap_not_used,
        }
    return resolved


def stack_profile_hash(doc: StackProfileDocument) -> str:
    return canonical_hash(doc)
