"""Stack profile + style profile resolution (brief §5.5)."""

from __future__ import annotations

from pathlib import Path

import pytest

from vp.adapters.manifest import AdapterManifest
from vp.adapters.registry import AdapterRegistry
from vp.contracts.base import Capability
from vp.profiles.stack_profile import (
    StackProfileDocument,
    load_stack_profile,
    stack_profile_hash,
    validate_profile,
)
from vp.profiles.style_profile import (
    StyleProfile,
    load_style_profile,
    style_profile_hash,
)

ROOT = Path(__file__).resolve().parents[1]


def _voice_adapter(adapter_id: str = "fake_voice", bench: bool = False) -> AdapterManifest:
    return AdapterManifest.model_validate(
        {
            "adapter_id": adapter_id,
            "version": "1.0.0",
            "capability": Capability.VOICE,
            "supported_contract_versions": ("1",),
            "licences": {"code": "MIT", "commercial_use_status": "cleared"},
            "bench_only": bench,
        }
    )


def test_repo_profiles_load() -> None:
    pdir = ROOT / "config" / "profiles"
    offline = load_stack_profile(pdir / "offline_fake.yaml")
    assert offline.runnable is True
    assert offline.bindings["voice"].adapter == "fake_voice"
    ext = load_stack_profile(pdir / "baseline_external_disabled.yaml")
    assert ext.runnable is False  # external calls disabled by policy
    tpl = load_stack_profile(pdir / "self_hosted_gpu_template.yaml")
    assert tpl.runnable is False  # documented template (§5.5)


def test_profile_secret_refs_hold_names_not_values() -> None:
    ext = load_stack_profile(ROOT / "config" / "profiles" / "baseline_external_disabled.yaml")
    for name, ref in ext.secret_refs.items():
        assert ref.startswith("VP_SECRET_"), f"{name} must reference an env var name"
        assert "key=" not in ref.lower()


def test_validate_profile_against_registry() -> None:
    reg = AdapterRegistry()
    reg.register(_voice_adapter(), lambda: None)
    doc = StackProfileDocument.model_validate(
        {
            "schema_version": "1",
            "name": "test_profile",
            "bindings": {"voice": {"adapter": "fake_voice", "version": "1.0.0"}},
        }
    )
    resolved = validate_profile(doc, reg, production=True)
    assert resolved["voice"]["adapter"] == "fake_voice"
    assert resolved["voice"]["version"] == "1.0.0"


def test_validate_profile_rejects_bench_only_in_production() -> None:
    reg = AdapterRegistry()
    reg.register(_voice_adapter(bench=True), lambda: None)
    doc = StackProfileDocument.model_validate(
        {
            "schema_version": "1",
            "name": "p",
            "bindings": {"voice": {"adapter": "fake_voice"}},
        }
    )
    with pytest.raises(ValueError, match="BENCH_ONLY"):
        validate_profile(doc, reg, production=True)
    validate_profile(doc, reg, production=False)  # harness may use it


def test_validate_profile_rejects_unknown_adapter_or_capability() -> None:
    reg = AdapterRegistry()
    doc = StackProfileDocument.model_validate(
        {"schema_version": "1", "name": "p", "bindings": {"voice": {"adapter": "ghost"}}}
    )
    with pytest.raises(KeyError):
        validate_profile(doc, reg, production=True)


def test_nonrunnable_profile_rejected_at_job_creation() -> None:
    reg = AdapterRegistry()
    doc = StackProfileDocument.model_validate(
        {"schema_version": "1", "name": "tpl", "runnable": False, "bindings": {}}
    )
    with pytest.raises(ValueError, match="non-runnable"):
        validate_profile(doc, reg, production=True)


def test_two_style_profiles_load_and_differ() -> None:
    fast = load_style_profile(ROOT / "config" / "style_profiles" / "fast_explainer.yaml")
    calm = load_style_profile(ROOT / "config" / "style_profiles" / "calm_documentary.yaml")
    assert fast.pacing.max_shot_s < calm.pacing.max_shot_s
    assert set(fast.transitions) != set(calm.transitions)
    assert style_profile_hash(fast) != style_profile_hash(calm)
    # explicit bundled font, never system font lookup (§3)
    assert fast.captions.font.startswith("bundled/")


def test_style_profile_rejects_unknown_transition() -> None:
    with pytest.raises(ValueError, match="not in allowed set"):
        StyleProfile(name="x", transitions=("star_wipe",)).validated()


def test_profile_hashes_are_stable() -> None:
    doc = load_stack_profile(ROOT / "config" / "profiles" / "offline_fake.yaml")
    assert stack_profile_hash(doc) == stack_profile_hash(doc)


def test_validate_profile_resolves_and_freezes_models() -> None:
    reg = AdapterRegistry()
    reg.register(_voice_adapter(), lambda: None)
    doc = StackProfileDocument.model_validate(
        {
            "schema_version": "1",
            "name": "test_models",
            "bindings": {
                "voice": {
                    "adapter": "fake_voice",
                    "version": "1.0.0",
                    "model": "eleven_multilingual",  # alias that must resolve to pinned eleven_v3
                }
            },
        }
    )
    resolved = validate_profile(doc, reg, production=False)
    assert resolved["voice"]["model"] == "eleven_v3", (
        "voice model alias resolved to pinned identifier"
    )
