"""Reject invalid scene bindings before presenter import or remote work."""

import json
from unittest.mock import Mock

import pytest

from vp.adapters.lipsync_inputs import bind_lipsync_inputs
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import AvatarRequest
from vp.failures import FailureType, PipelineFailure
from vp.hashing import sha256_hex


@pytest.mark.parametrize(
    "fault,kind",
    [
        ("missing_options", FailureType.USER_INPUT),
        ("invalid_json", FailureType.USER_INPUT),
        ("missing_audio", FailureType.USER_INPUT),
        ("different_audio", FailureType.INTEGRITY_FAILED),
        ("changed_presenter", FailureType.INTEGRITY_FAILED),
        ("multiple_scenes", FailureType.NOT_SUPPORTED),
        ("too_long", FailureType.NOT_SUPPORTED),
    ],
)
def test_bad_scene_never_imports_presenter(tmp_path, fault, kind):
    audio = tmp_path / "audio.wav"
    video = tmp_path / "video.mp4"
    audio.write_bytes(b"audio")
    video.write_bytes(b"video")
    ref = ArtifactRef(
        artifact_id="a",
        tenant_id="t",
        object_key="a",
        sha256=sha256_hex(b"audio"),
        media_type="audio/wav",
    )
    request = AvatarRequest(
        tenant_id="t",
        job_id="j",
        narration_ref=ref,
        timing_map_ref=ref,
        language="ur",
        duration_s=46 if fault == "too_long" else 1,
        aspect_ratio="16:9",
        continuity_group="main",
    )
    scene = {
        "source": str(video),
        "source_sha256": sha256_hex(b"video"),
        "delivery_audio": str(audio),
        "audio_sha256": ref.sha256,
    }
    path = tmp_path / "request.json"
    path.write_text(
        json.dumps({"scenes": [scene, scene] if fault == "multiple_scenes" else [scene]})
    )
    options = {
        key: "configured"
        for key in (
            "package_root",
            "package_python",
            "backend_config",
            "store_root",
            "bridge_record",
            "identity",
        )
    }
    options["request_path"] = str(path)
    if fault == "missing_options":
        options = None
    elif fault == "invalid_json":
        path.write_text("{")
    elif fault == "missing_audio":
        audio.unlink()
    elif fault == "different_audio":
        audio.write_bytes(b"different narration")
    elif fault == "changed_presenter":
        video.write_bytes(b"changed video")
    store = Mock()
    with pytest.raises(PipelineFailure) as error:
        bind_lipsync_inputs(request, options, store)
    assert error.value.failure_type == kind
    store.put.assert_not_called()
