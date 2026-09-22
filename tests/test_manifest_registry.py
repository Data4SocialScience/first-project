"""Adapter manifests and registry behaviour (brief §5.4)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from vp.adapters.manifest import AdapterManifest
from vp.adapters.registry import AdapterRegistry
from vp.contracts.base import Capability


def manifest(**over: Any) -> AdapterManifest:
    base: dict[str, Any] = {
        "adapter_id": "fake_voice",
        "version": "1.0.0",
        "capability": Capability.VOICE,
        "supported_contract_versions": ("1",),
        "languages": ("ur", "en"),
        "deterministic": True,
        "licences": {"code": "MIT", "commercial_use_status": "cleared"},
    }
    base.update(over)
    return AdapterManifest.model_validate(base)


def test_manifest_validation() -> None:
    m = manifest()
    assert m.supports_contract_version("1")
    assert not m.supports_contract_version("2")


def test_manifest_rejects_bad_version_or_id() -> None:
    with pytest.raises(ValidationError):
        manifest(adapter_id="Bad-Id")
    with pytest.raises(ValidationError):
        manifest(version="1.0")


def test_registry_rejects_duplicate_ids() -> None:
    reg = AdapterRegistry()
    m = manifest()
    reg.register(m, lambda: None)
    with pytest.raises(ValueError, match="duplicate adapter id"):
        reg.register(m, lambda: None)


def test_registry_rejects_incompatible_contract_versions() -> None:
    reg = AdapterRegistry()
    with pytest.raises(ValueError, match="does not support contract version"):
        reg.register(manifest(supported_contract_versions=("2",)), lambda: None)


def test_bench_only_excluded_from_production() -> None:
    reg = AdapterRegistry()
    reg.register(manifest(bench_only=True), lambda: None)
    reg.require("fake_voice", capability=Capability.VOICE, production=False)  # harness ok
    with pytest.raises(ValueError, match="BENCH_ONLY"):
        reg.require("fake_voice", capability=Capability.VOICE, production=True)


def test_capability_mismatch_rejected() -> None:
    reg = AdapterRegistry()
    reg.register(manifest(), lambda: None)
    with pytest.raises(ValueError, match="capability"):
        reg.require("fake_voice", capability=Capability.MUSIC, production=True)


def test_entry_point_group_declared_in_pyproject() -> None:
    # Third-party adapters must plug in without core edits (§5.4): the group
    # is declared in packaging metadata.
    content = Path("pyproject.toml").read_text(encoding="utf-8")
    assert '[project.entry-points."vp.adapters"]' in content
