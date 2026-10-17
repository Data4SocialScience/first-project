"""Offline adapter dispatch using the actual package's explicitly fake backend."""

from __future__ import annotations

import json
import subprocess
import wave
from pathlib import Path
from typing import Any

import pytest

from vp.adapters.lipsync_avatar import LipsyncAvatarAdapter, verify_post_run_evidence
from vp.adapters.registry import AdapterRegistry
from vp.avatar_scene import run_scene
from vp.contracts.base import Capability
from vp.contracts.capabilities import AvatarResult
from vp.failures import PipelineFailure
from vp.hashing import sha256_hex
from vp.media.ffmpeg import run_ffmpeg

PACKAGE = Path(r"C:\Users\L14\Documents\Codex\avatar_screen")
FF = Path(r"C:\Users\L14\tools\content-engine-stack\ffmpeg\bin")


@pytest.fixture
def scene_spec(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, dict[str, Any]]:
    monkeypatch.setenv("VP_NETWORK_POLICY", "deny")
    monkeypatch.setenv(
        "VP_ALLOW_OWNER_MEDIA_EGRESS", "1"
    )  # potential egress; explicit fake remains local
    video = tmp_path / "source.mp4"
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "color=c=blue:s=1920x1080:r=25:d=1",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            str(video),
        ]
    )
    audio = tmp_path / "master.wav"
    with wave.open(str(audio), "wb") as w:
        w.setparams((2, 2, 44100, 0, "NONE", "not compressed"))
        w.writeframes(b"\0" * (17 * 44100 // 25) * 4)
    request = {
        "request_id": "pipeline-offline",
        "scenes": [
            {
                "scene_id": "A",
                "source": str(video),
                "source_sha256": sha256_hex(video.read_bytes()),
                "source_start_seconds": "0",
                "source_end_seconds": "1",
                "delivery_audio": str(audio),
                "audio_sha256": sha256_hex(audio.read_bytes()),
            }
        ],
        "output_dir": str(tmp_path / "delivery"),
        "limits": {
            "hourly_usd": 2.5,
            "allowance_usd": 1.8,
            "provider_minutes": 35,
            "whole_seconds": 2280,
            "queue_seconds": 600,
            "cancel_reserve_seconds": 90,
        },
    }
    request_path = tmp_path / "package-request.json"
    request_path.write_text(json.dumps(request))
    python = PACKAGE / ".venv/Scripts/python.exe"
    identity = subprocess.check_output(
        [
            str(python),
            "-c",
            "from lipsync import Request; import json,sys; print(Request.from_dict(json.load(open(sys.argv[1]))).identity)",
            str(request_path),
        ],
        cwd=PACKAGE,
        text=True,
    ).strip()
    backend = tmp_path / "fake.json"
    backend.write_text(
        json.dumps(
            {
                "kind": "fake",
                "root": str(tmp_path / "fake-storage"),
                "ffmpeg": str(FF / "ffmpeg.exe"),
                "ffprobe": str(FF / "ffprobe.exe"),
            }
        )
    )
    spec = {
        "job_id": "offline_lipsync",
        "tenant_id": "test",
        "source": str(video),
        "source_sha256": request["scenes"][0]["source_sha256"],
        "audio": str(audio),
        "audio_sha256": request["scenes"][0]["audio_sha256"],
        "duration_s": 17 / 25,
        "lipsync": {
            "package_root": str(PACKAGE),
            "package_python": str(python),
            "request_path": str(request_path),
            "backend_config": str(backend),
            "store_root": str(tmp_path / "package-store"),
            "bridge_record": str(tmp_path / "bridge.json"),
            "identity": identity,
        },
    }
    path = tmp_path / "spec.json"
    path.write_text(json.dumps(spec))
    return path, spec


def test_registered_real_footage_adapter_does_not_remove_photo_routes() -> None:
    registry = AdapterRegistry()
    registry.discover_entry_points()
    assert registry.get("lipsync_avatar").capability is Capability.AVATAR
    assert registry.get("mock_external_avatar") and registry.get("placeholder_avatar")
    m = LipsyncAvatarAdapter.manifest()
    assert m.aspect_ratios == ("16:9",) and m.retry["max_attempts"] == 1
    assert (
        m.network.owner_media_leaves_machine and m.licences.commercial_use_status == "not_cleared"
    )


@pytest.mark.parametrize("bad", ["missing", "attempt", "job", "unverified"])
def test_completed_provider_without_bound_service_proof_fails_closed(bad: str) -> None:
    data = {
        "job": {"job_id": "1" * 24},
        "hf_post_job_persistence": {
            "storage_service_verified": True,
            "binding": {
                "identity": "content",
                "execution_attempt_id": "attempt",
                "job_id": "1" * 24,
            },
            "completion_manifest_sha256": "a" * 64,
        },
    }
    verify_post_run_evidence(data, "content", "attempt")
    if bad == "missing":
        del data["hf_post_job_persistence"]
    elif bad == "unverified":
        data["hf_post_job_persistence"]["storage_service_verified"] = False
    else:
        data["hf_post_job_persistence"]["binding"][
            "execution_attempt_id" if bad == "attempt" else "job_id"
        ] = "other"
    with pytest.raises(PipelineFailure, match="storage-service"):
        verify_post_run_evidence(data, "content", "attempt")


def test_normal_dispatch_real_fake_package_and_artifacts(
    scene_spec: tuple[Path, dict[str, Any]], tmp_path: Path
) -> None:
    path, spec = scene_spec
    first = run_scene(path, tmp_path / "pipeline")
    assert first["status"] == "SUCCESS", first
    result = AvatarResult.model_validate(first["result"])
    assert result.video and result.native_fps == 25 and result.native_width == 1920
    assert result.audio_alignment_offset_s is None
    assert any(
        m.code == "mouth_to_speech_alignment" and m.state == "NOT_EVALUATED" for m in result.metrics
    )
    assert sha256_hex(Path(first["pipeline_artifact_path"]).read_bytes()) == result.video.sha256
    assert (
        json.loads(Path(spec["lipsync"]["bridge_record"]).read_text())["status"][
            "simulated_backend"
        ]
        is True
    )
    second = run_scene(path, tmp_path / "pipeline")
    assert second["result"]["video"]["artifact_id"] == first["result"]["video"]["artifact_id"]
    before = json.loads(Path(spec["lipsync"]["bridge_record"]).read_text())
    recovered = run_scene(path, tmp_path / "pipeline", "resume")
    after = json.loads(Path(spec["lipsync"]["bridge_record"]).read_text())
    assert recovered["status"] == "SUCCESS"
    assert before["job"]["job_id"] == after["job"]["job_id"]
    assert after["operation"] == "resume"
    assert recovered["result"]["video"]["sha256"] == result.video.sha256


def test_hf_cannot_run_under_default_deny(
    scene_spec: tuple[Path, dict[str, Any]], tmp_path: Path
) -> None:
    path, spec = scene_spec
    backend = Path(spec["lipsync"]["backend_config"])
    backend.write_text(json.dumps({"kind": "hf-jobs"}))
    outcome = run_scene(path, tmp_path / "pipeline")
    assert outcome["status"] == "FAILURE"
    assert outcome["error"]["failure_type"] == "POLICY_BLOCKED"
    assert not Path(spec["lipsync"]["bridge_record"]).exists()


def test_cross_attempt_backend_rejected_before_bridge(
    scene_spec: tuple[Path, dict[str, Any]], tmp_path: Path
) -> None:
    path, spec = scene_spec
    backend = Path(spec["lipsync"]["backend_config"])
    config = json.loads(backend.read_text())
    config["execution_attempt_id"] = "a" * 64
    backend.write_text(json.dumps(config))
    result = run_scene(path, tmp_path / "pipeline")
    assert result["status"] == "FAILURE"
    assert result["error"]["failure_type"] == "INTEGRITY_FAILED"
    assert not Path(spec["lipsync"]["bridge_record"]).exists()
