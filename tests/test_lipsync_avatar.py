"""Offline adapter dispatch with a deterministic fake bridge response."""

from __future__ import annotations

import json
import subprocess
import sys
import tomllib
import wave
from pathlib import Path
from typing import Any

import pytest

from vp.adapters.lipsync_avatar import (
    LipsyncAvatarAdapter,
    verify_delivery_evidence,
    verify_post_run_evidence,
)
from vp.adapters.registry import AdapterRegistry
from vp.avatar_scene import run_scene
from vp.contracts.base import Capability
from vp.contracts.capabilities import AvatarResult
from vp.failures import PipelineFailure
from vp.hashing import sha256_hex
from vp.media.ffmpeg import ffprobe, run_ffmpeg


@pytest.fixture
def scene_spec(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, dict[str, Any]]:
    monkeypatch.setenv("VP_NETWORK_POLICY", "deny")
    monkeypatch.setenv(
        "VP_ALLOW_OWNER_MEDIA_EGRESS", "1"
    )  # potential egress; explicit fake remains local
    original_subprocess_run = subprocess.run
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
    package_root = tmp_path / "fake-package"
    package_root.mkdir()
    identity = "test-content-identity"
    backend = tmp_path / "fake.json"
    backend.write_text(
        json.dumps(
            {
                "kind": "fake",
                "root": str(tmp_path / "fake-storage"),
                "ffmpeg": "ffmpeg",
                "ffprobe": "ffprobe",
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
            "package_root": str(package_root),
            "package_python": sys.executable,
            "request_path": str(request_path),
            "backend_config": str(backend),
            "store_root": str(tmp_path / "package-store"),
            "bridge_record": str(tmp_path / "bridge.json"),
            "identity": identity,
        },
    }
    path = tmp_path / "spec.json"
    path.write_text(json.dumps(spec))

    def fake_bridge(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        if "-m" not in command:
            return original_subprocess_run(command, **kwargs)
        source_probe = ffprobe(video)
        output = tmp_path / "fake-output.mp4"
        output.write_bytes(b"offline fake bridge video bytes")
        record_path = Path(command[command.index("--record") + 1])
        record_path.write_text(
            json.dumps(
                {
                    "identity": identity,
                    "execution_attempt_id": identity,
                    "operation": command[command.index("--operation") + 1],
                    "status": {"state": "SUCCESS", "simulated_backend": True},
                    "output_path": str(output),
                    "output_sha256": sha256_hex(output.read_bytes()),
                    "probe": {
                        "streams": [
                            {
                                "codec_type": "video",
                                "width": source_probe.width,
                                "height": source_probe.height,
                                "codec_name": "h264",
                                "pix_fmt": "yuv420p",
                                "avg_frame_rate": "25/1",
                                "r_frame_rate": "25/1",
                                "start_time": "0.000000",
                            },
                            {"codec_type": "audio", "start_time": "0.000000"},
                        ]
                    },
                    "mechanical_validation": {
                        "technical_status": "SUCCESS",
                        "verification": {
                            "full_decode": True,
                            "audio_present": True,
                            "pts_exact_25fps_grid": True,
                        },
                    },
                    "job": {"job_id": "1" * 24},
                }
            )
        )
        return subprocess.CompletedProcess(command, 0, b"", b"")

    monkeypatch.setattr("vp.adapters.lipsync_avatar.subprocess.run", fake_bridge)

    discover = AdapterRegistry.discover_entry_points

    def discover_with_local_adapter(registry: AdapterRegistry) -> None:
        discover(registry)
        if "lipsync_avatar" not in {item.adapter_id for item in registry.list_all()}:
            registry.register(LipsyncAvatarAdapter.manifest(), LipsyncAvatarAdapter)

    monkeypatch.setattr(AdapterRegistry, "discover_entry_points", discover_with_local_adapter)
    return path, spec


def test_registered_real_footage_adapter_does_not_remove_photo_routes() -> None:
    registry = AdapterRegistry()
    registry.discover_entry_points()
    with (Path(__file__).resolve().parents[1] / "pyproject.toml").open("rb") as f:
        entry_points = tomllib.load(f)["project"]["entry-points"]["vp.adapters"]
    assert entry_points["lipsync_avatar"] == "vp.adapters.lipsync_avatar:LipsyncAvatarAdapter"
    if "lipsync_avatar" not in {item.adapter_id for item in registry.list_all()}:
        registry.register(LipsyncAvatarAdapter.manifest(), LipsyncAvatarAdapter)
    assert registry.get("lipsync_avatar").capability is Capability.AVATAR
    assert registry.get("mock_external_avatar") and registry.get("placeholder_avatar")
    m = LipsyncAvatarAdapter.manifest()
    assert m.aspect_ratios == ("16:9", "9:16") and m.retry["max_attempts"] == 1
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


def _valid_delivery_evidence(width: int = 1920, height: int = 1080) -> dict[str, Any]:
    return {
        "mechanical_validation": {
            "technical_status": "SUCCESS",
            "verification": {
                "full_decode": True,
                "audio_present": True,
                "pts_exact_25fps_grid": True,
            },
        },
        "probe": {
            "streams": [
                {
                    "codec_type": "video",
                    "width": width,
                    "height": height,
                    "codec_name": "h264",
                    "pix_fmt": "yuv420p",
                    "avg_frame_rate": "25/1",
                    "r_frame_rate": "25/1",
                },
                {"codec_type": "audio"},
            ]
        },
    }


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda data: data["probe"]["streams"][0].update(width=1280), "1080p25 H.264"),
        (lambda data: data["probe"]["streams"][0].update(avg_frame_rate="30/1"), "1080p25 H.264"),
        (lambda data: data["probe"]["streams"].pop(), "stream layout"),
        (
            lambda data: data["mechanical_validation"].update(technical_status="UNKNOWN"),
            "delivery validation",
        ),
        (
            lambda data: data["mechanical_validation"]["verification"].update(full_decode=False),
            "delivery validation",
        ),
        (lambda data: data.update(probe=None), "stream probe"),
        (
            lambda data: data["mechanical_validation"].update(verification=None),
            "delivery validation",
        ),
    ],
)
def test_invalid_delivery_probe_or_validation_fails_closed(change, message: str) -> None:
    data = _valid_delivery_evidence()
    change(data)
    with pytest.raises(PipelineFailure, match=message):
        verify_delivery_evidence(data)


def test_delivery_probe_reports_verified_25fps_stream() -> None:
    video, audio = verify_delivery_evidence(_valid_delivery_evidence())
    assert video["avg_frame_rate"] == "25/1"
    assert audio is not None and audio["codec_type"] == "audio"


def test_portrait_delivery_evidence_requires_native_9_16_canvas() -> None:
    video, _ = verify_delivery_evidence(_valid_delivery_evidence(1080, 1920), "9:16")
    assert (video["width"], video["height"]) == (1080, 1920)
    with pytest.raises(PipelineFailure, match=r"1080p25 H\.264"):
        verify_delivery_evidence(_valid_delivery_evidence(), "9:16")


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


def test_normal_dispatch_accepts_portrait_source_and_keeps_portrait_canvas(
    scene_spec: tuple[Path, dict[str, Any]], tmp_path: Path
) -> None:
    path, spec = scene_spec
    video = Path(spec["source"])
    portrait = tmp_path / "portrait.mp4"
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "color=c=blue:s=1080x1920:r=25:d=1",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            str(portrait),
        ]
    )
    video.write_bytes(portrait.read_bytes())
    digest = sha256_hex(video.read_bytes())
    request_path = Path(spec["lipsync"]["request_path"])
    request = json.loads(request_path.read_text())
    request["scenes"][0]["source_sha256"] = digest
    request_path.write_text(json.dumps(request))
    spec["source_sha256"] = digest
    path.write_text(json.dumps(spec))
    outcome = run_scene(path, tmp_path / "portrait-pipeline")
    assert outcome["status"] == "SUCCESS", outcome
    result = AvatarResult.model_validate(outcome["result"])
    assert result.video and (result.native_width, result.native_height) == (1080, 1920)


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


def test_missing_presenter_review_blocks_before_consuming_paid_approval(
    scene_spec, tmp_path, monkeypatch
):
    from unittest.mock import Mock

    import vp.adapters.lipsync_avatar as module

    path, spec = scene_spec
    backend = Path(spec["lipsync"]["backend_config"])
    backend.write_text(json.dumps({"kind": "hf-jobs"}))
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setattr(
        module,
        "run_approval",
        lambda *a, **kw: {
            "provider": "huggingface_jobs",
            "currency": "USD",
            "max_budget_minor": 180,
            "package_identity": spec["lipsync"]["identity"],
            "maximum_paid_jobs": 1,
            "expires_at": "2099-01-01T00:00:00Z",
        },
    )
    consumed = Mock(side_effect=AssertionError("Approval must remain unconsumed"))
    monkeypatch.setattr(module, "consume_run_approval", consumed)
    result = run_scene(path, tmp_path / "pipeline")
    assert result["status"] == "FAILURE"
    assert result["error"]["failure_type"] == "POLICY_BLOCKED"
    consumed.assert_not_called()
    assert not Path(spec["lipsync"]["bridge_record"]).exists()


def test_scoped_avatar_approval_does_not_consume_production_approval(
    scene_spec, tmp_path, monkeypatch
):
    from unittest.mock import Mock

    import vp.adapters.lipsync_avatar as module

    path, spec = scene_spec
    spec["lipsync"]["approval_id"] = "offline_lipsync__avatar__scoped"
    path.write_text(json.dumps(spec))
    Path(spec["lipsync"]["backend_config"]).write_text(json.dumps({"kind": "hf-jobs"}))
    approvals = tmp_path / "approvals"
    approvals.mkdir()
    general = approvals / (spec["job_id"] + ".json")
    general.write_text(
        json.dumps(
            {
                "provider": "production_profile",
                "max_budget_minor": 500,
                "currency": "USD",
                "purpose": "fixture only",
                "approved_by": "test reviewer",
                "expires_at": "2099-01-01T00:00:00Z",
            }
        )
    )
    before = general.read_bytes()
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals))
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    lookup = Mock(wraps=module.run_approval)
    monkeypatch.setattr(module, "run_approval", lookup)
    outcome = run_scene(path, tmp_path / "pipeline")
    assert outcome["status"] == "FAILURE"
    lookup.assert_called_once_with(spec["lipsync"]["approval_id"], for_run=spec["job_id"])
    assert general.read_bytes() == before
    assert not Path(spec["lipsync"]["bridge_record"]).exists()


def test_backend_change_cannot_reuse_simulated_cache(scene_spec, tmp_path):
    path, spec = scene_spec
    first = run_scene(path, tmp_path / "pipeline")
    assert first["status"] == "SUCCESS"
    record = Path(spec["lipsync"]["bridge_record"])
    before = record.read_bytes()
    Path(spec["lipsync"]["backend_config"]).write_text(json.dumps({"kind": "hf-jobs"}))
    changed = run_scene(path, tmp_path / "pipeline")
    assert changed["status"] == "FAILURE"
    assert changed["error"]["failure_type"] == "POLICY_BLOCKED"
    assert record.read_bytes() == before


def test_lost_bridge_reply_switches_render_to_resume(scene_spec, tmp_path, monkeypatch):
    path, _spec = scene_spec
    bridge = subprocess.run
    operations = []

    def lose_reply(command, **kwargs):
        result = bridge(command, **kwargs)
        if "lipsync.pipeline_bridge" in command:
            operations.append(command[command.index("--operation") + 1])
            if len(operations) == 1:
                raise subprocess.TimeoutExpired(command, timeout=5400)
        return result

    monkeypatch.setattr(subprocess, "run", lose_reply)
    first = run_scene(path, tmp_path / "pipeline")
    assert first["status"] == "UNKNOWN"
    assert first["error"]["failure_type"] == "UNKNOWN_OUTCOME"
    second = run_scene(path, tmp_path / "pipeline")
    assert second["status"] == "SUCCESS", second
    assert operations == ["render", "resume"]


def test_provider_accounting_distinguishes_estimate_from_charge(scene_spec, tmp_path, monkeypatch):
    path, _spec = scene_spec
    bridge = subprocess.run

    def accounting_reply(command, **kwargs):
        result = bridge(command, **kwargs)
        if "lipsync.pipeline_bridge" in command:
            record = Path(command[command.index("--record") + 1])
            data = json.loads(record.read_text())
            data["hf_accounting"] = {
                "durations": {"running_secs": 30},
                "estimated_charge_usd": 0.1,
                "provider_reported_charge_usd": "UNKNOWN",
                "note": "Minute-rounded elapsed-time estimate",
            }
            record.write_text(json.dumps(data))
        return result

    monkeypatch.setattr(subprocess, "run", accounting_reply)
    result = run_scene(path, tmp_path / "pipeline")
    assert result["status"] == "SUCCESS", result
    metrics = {m["code"]: m for m in result["result"]["metrics"]}
    assert metrics["provider_running_seconds"]["value"] == 30
    assert metrics["estimated_provider_charge_usd"]["state"] == "ESTIMATED"
    assert metrics["provider_reported_charge_usd"]["state"] == "UNAVAILABLE"
    assert metrics["provider_reported_charge_usd"]["value"] is None
