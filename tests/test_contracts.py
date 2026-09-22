"""Contract envelopes: artifact refs, versioning, serialization (§5.4)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from vp.contracts.base import ArtifactRef, Capability, CostUsage
from vp.contracts.capabilities import AvatarRequest, Lang, VoiceRequest, VoiceResult, WordTiming


def _ref(tenant: str = "t1") -> ArtifactRef:
    return ArtifactRef(
        tenant_id=tenant, object_key=f"{tenant}/abc.mp4", sha256="a" * 64, media_type="video/mp4"
    )


def test_capability_enum_matches_brief_list() -> None:
    values = {c.value for c in Capability}
    for expected in (
        "research",
        "evidence_review",
        "brief_normalization",
        "script_writing",
        "script_review",
        "shot_planning",
        "edit_planning",
        "planning_preview",
        "voice",
        "avatar",
        "stock_broll",
        "video_generation",
        "image_generation",
        "owner_media_analysis",
        "asset_matching",
        "graphics",
        "captions",
        "music",
        "sfx",
        "reframing",
        "timeline_building",
        "rendering",
        "timeline_interchange",
        "technical_qc",
        "visual_qc",
        "edit_qc",
        "policy_qc",
        "metadata_thumbnail",
        "publishing",
        "delivery_verification",
        "retention",
    ):
        assert expected in values
    assert len(values) == 31


def test_artifact_ref_is_opaque_and_tenant_scoped() -> None:
    ref = _ref()
    assert ref.object_key.startswith("t1/")
    assert ref.sha256 not in ref.object_key  # raw hash never an object name


def test_artifact_ref_frozen() -> None:
    ref = _ref()
    with pytest.raises(ValidationError):
        ref.sha256 = "b" * 64  # type: ignore[misc]


def test_voice_request_result_round_trip() -> None:
    req = VoiceRequest(tenant_id="t1", job_id="job_1", text_ref=_ref(), language=Lang.URDU)
    data = req.model_dump(mode="json")
    clone = VoiceRequest.model_validate(data)
    assert clone.language is Lang.URDU
    res = VoiceResult(
        request_id="req_1",
        adapter_id="fake_voice",
        adapter_version="1.0.0",
        artifacts=(_ref(),),
        word_timings=(WordTiming(word="سلام", start_s=0.0, end_s=0.3),),
        cost=CostUsage(amount_minor=1, currency="USD", billing_unit="character", evidence="test"),
    )
    clone_res = VoiceResult.model_validate(res.model_dump(mode="json"))
    assert clone_res.word_timings[0].word == "سلام"
    assert clone_res.cost is not None and clone_res.cost.amount_minor == 1


def test_avatar_request_carries_contract_minimums() -> None:
    req = AvatarRequest(
        tenant_id="t1",
        job_id="job_1",
        narration_ref=_ref(),
        timing_map_ref=_ref(),
        language=Lang.URDU,
        duration_s=20.0,
        aspect_ratio="16:9",
        continuity_group="cg_1",
    )
    dumped = req.model_dump(mode="json")
    assert dumped["continuity_group"] == "cg_1"
    with pytest.raises(ValidationError):
        AvatarRequest(
            tenant_id="t1",
            job_id="job_1",
            narration_ref=_ref(),
            timing_map_ref=_ref(),
            language=Lang.URDU,
            duration_s=0.0,  # must be > 0
            aspect_ratio="16:9",
            continuity_group="cg_1",
        )


def test_requests_reject_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        VoiceRequest(tenant_id="t1", job_id="j", text_ref=_ref(), language=Lang.URDU, hacker="yes")
