"""Targets: versioned, schema-validated, override order, freeze/hash (§2.4)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from vp.profiles.targets import (
    ResolvedTargets,
    TargetsDocument,
    resolve_targets,
    targets_hash,
)


def test_defaults_match_brief() -> None:
    r = ResolvedTargets()
    # Owner: $5.00 a sprint (1 Jan 2027), warning at $3.00 (24 Dec 2026).
    assert r.cost_cap_long_minor == 300
    assert r.cost_cap_short_minor == 300
    assert r.daily_spend_cap_minor == 500
    assert r.daily_spend_warn_minor == 300
    assert r.loudness_lufs == -14.0
    assert r.true_peak_dbtp == -1.0
    assert r.gen_footage_max_long_s == 45
    assert r.gen_footage_max_short_s == 10
    assert r.max_repairs_per_scene == 2
    assert r.retention_master_days == 90
    assert r.supported_languages == ("ur", "en")


def test_override_order_defaults_tenant_format_job(targets_doc: TargetsDocument) -> None:
    doc = TargetsDocument(
        schema_version="1",
        defaults={"long_target_duration_s": 480, "loudness_lufs": -14.0},
        per_tenant={"tenant_a": {"loudness_lufs": -16.0}},
        per_format={"shorts": {"shorts_target_duration_s": 45, "loudness_lufs": -20.0}},
    )
    # tenant layer beats defaults
    tenant = resolve_targets(doc, fmt="long_form", tenant_id="tenant_a")
    assert tenant.long_target_duration_s == 480
    assert tenant.loudness_lufs == -16.0
    # format layer beats tenant
    shorts = resolve_targets(doc, fmt="shorts", tenant_id="tenant_a")
    assert shorts.loudness_lufs == -20.0
    assert shorts.shorts_target_duration_s == 45
    # job layer beats format
    job = resolve_targets(
        doc, fmt="shorts", tenant_id="tenant_a", job_overrides={"loudness_lufs": -23.0}
    )
    assert job.loudness_lufs == -23.0


def test_unknown_override_key_rejected(targets_doc: TargetsDocument) -> None:
    with pytest.raises(ValueError, match="unknown target field"):
        resolve_targets(targets_doc, fmt="long_form", job_overrides={"nonsense": 1})


def test_unknown_format_rejected(targets_doc: TargetsDocument) -> None:
    with pytest.raises(ValueError, match="unknown format"):
        resolve_targets(targets_doc, fmt="square")


def test_invalid_values_rejected_with_clear_message(targets_doc: TargetsDocument) -> None:
    with pytest.raises(ValueError, match="invalid resolved targets"):
        resolve_targets(targets_doc, fmt="long_form", job_overrides={"loudness_lufs": 0.0})


def test_resolved_targets_frozen_and_hashed(targets_doc: TargetsDocument) -> None:
    r = resolve_targets(targets_doc, fmt="long_form")
    with pytest.raises(ValidationError):
        r.loudness_lufs = -9.0  # type: ignore[misc]
    assert targets_hash(r) == targets_hash(resolve_targets(targets_doc, fmt="long_form"))
    assert targets_hash(r) != targets_hash(resolve_targets(targets_doc, fmt="shorts"))


def test_repo_targets_yaml_shorts_proxy_is_vertical(targets_doc: TargetsDocument) -> None:
    shorts = resolve_targets(targets_doc, fmt="shorts")
    assert (shorts.proxy_width, shorts.proxy_height) == (540, 960)
    long = resolve_targets(targets_doc, fmt="long_form")
    assert (long.proxy_width, long.proxy_height) == (960, 540)
