"""Shared contract-test harness: good adapter passes, bad artifacts fail (§5.4)."""

from __future__ import annotations

import hashlib

from vp.adapters.manifest import AdapterManifest
from vp.contracts.base import ArtifactRef, Capability
from vp.contracts.capabilities import VoiceRequest, VoiceResult
from vp.testing.contract_harness import run_contract_suite

TENANT = "t1"


def _manifest(deterministic: bool = True) -> AdapterManifest:
    return AdapterManifest.model_validate(
        {
            "adapter_id": "fake_voice",
            "version": "1.0.0",
            "capability": Capability.VOICE,
            "supported_contract_versions": ("1",),
            "deterministic": deterministic,
            "licences": {"code": "MIT", "commercial_use_status": "cleared"},
        }
    )


def _request() -> VoiceRequest:
    return VoiceRequest(
        tenant_id=TENANT,
        job_id="job_1",
        seed=7,
        text_ref=ArtifactRef(
            tenant_id=TENANT, object_key=f"{TENANT}/s.txt", sha256="a" * 64, media_type="text/plain"
        ),
        language="ur",
    )


class GoodVoiceAdapter:
    def execute(self, request: VoiceRequest) -> dict:
        content = f"audio-for-{request.seed}".encode()
        sha = hashlib.sha256(content).hexdigest()
        art = ArtifactRef(
            tenant_id=request.tenant_id,
            object_key=f"{request.tenant_id}/vo_{sha[:8]}.wav",
            sha256=sha,
            media_type="audio/wav",
            size_bytes=len(content),
        )
        return {
            "request_id": "req_1",
            "adapter_id": "fake_voice",
            "adapter_version": "1.0.0",
            "artifacts": [art.model_dump()],
        }


class HashLeakingAdapter(GoodVoiceAdapter):
    def execute(self, request: VoiceRequest) -> dict:
        data = super().execute(request)
        art = data["artifacts"][0]
        art["object_key"] = f"{request.tenant_id}/{art['sha256']}.wav"  # §5.10 violation
        return data


def test_good_adapter_passes_suite() -> None:
    report = run_contract_suite(_manifest(), GoodVoiceAdapter, _request(), result_type=VoiceResult)
    assert report.passed, [c for c in report.checks if not c.passed]
    names = [c.name for c in report.checks]
    assert "manifest_schema" in names and "execute_round_trip" in names
    assert "deterministic_with_seed" in names


def test_hash_named_object_key_fails_suite() -> None:
    report = run_contract_suite(
        _manifest(), HashLeakingAdapter, _request(), result_type=VoiceResult
    )
    assert not report.passed
    check = next(c for c in report.checks if c.name == "artifact_refs_valid")
    assert not check.passed and "invalid" in check.detail


def test_nondeterministic_flag_skips_seed_check() -> None:
    report = run_contract_suite(
        _manifest(deterministic=False), GoodVoiceAdapter, _request(), result_type=VoiceResult
    )
    assert "deterministic_with_seed" not in [c.name for c in report.checks]
    assert report.passed


def test_result_type_mismatch_reported() -> None:
    class WrongAdapter(GoodVoiceAdapter):
        def execute(self, request: VoiceRequest) -> dict:
            return {"totally": "wrong"}

    report = run_contract_suite(_manifest(), WrongAdapter, _request(), result_type=VoiceResult)
    assert not report.passed
