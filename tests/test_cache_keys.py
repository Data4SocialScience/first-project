"""Tenant-scoped cache keys: full material, sensitivity, opacity (§5.10)."""

from __future__ import annotations

from vp.domain.artifacts import cache_key, object_key_for


def _key(**over: object) -> str:
    args: dict = dict(
        tenant_id="t1",
        capability="voice",
        contract_version="1",
        adapter_id="fake_voice",
        adapter_version="1.0.0",
        resolved_model="fake-voice-v2",
        input_hashes={"script": "a" * 64},
        quality_params={"speaking_rate": 1.0},
        seed=42,
        language="ur",
        aspect_ratio="16:9",
        policy_version="1",
    )
    args.update(over)
    return cache_key(**args)


def test_key_is_deterministic_and_opaque() -> None:
    k1 = _key()
    k2 = _key()
    assert k1 == k2 and k1.startswith("ck_")
    assert "script" not in k1 and ("a" * 64) not in k1  # inputs not recoverable from key


def test_every_quality_input_changes_key() -> None:
    base = _key()
    assert _key(seed=43) != base
    assert _key(language="en") != base
    assert _key(adapter_version="1.0.1") != base
    assert _key(resolved_model="fake-voice-v3") != base
    assert _key(input_hashes={"script": "b" * 64}) != base
    assert _key(quality_params={"speaking_rate": 1.1}) != base
    assert _key(aspect_ratio="9:16") != base
    assert _key(policy_version="2") != base
    assert _key(capability="music") != base
    assert _key(contract_version="2") != base


def test_tenant_scoped_by_construction() -> None:
    assert _key(tenant_id="t1") != _key(tenant_id="t2")  # cross-tenant dedup impossible


def test_param_order_irrelevant() -> None:
    assert _key(quality_params={"a": 1, "b": 2}) == _key(quality_params={"b": 2, "a": 1})


def test_object_key_opaque_not_hash_named() -> None:
    key = object_key_for("t1", "art_123", "video/mp4")
    assert key == "t1/art_123.mp4"
    assert len(key.split("/")[0]) == 2 or key.startswith("t1/")
