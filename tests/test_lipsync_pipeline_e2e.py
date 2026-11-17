"""Optional cross-repo offline proof using the real bridge and local simulator."""

import hashlib
import json
import math
import os
import subprocess
import wave
from array import array
from pathlib import Path

import pytest

from vp.adapters.builtins import BUILTIN_ADAPTERS
from vp.adapters.lipsync_avatar import LipsyncAvatarAdapter
from vp.adapters.registry import AdapterRegistry
from vp.approvals import decide, latest
from vp.db.models import StageRun
from vp.media.ffmpeg import ffprobe, run_ffmpeg
from vp.pipeline import OfflinePipeline, PipelinePaths
from vp.profiles.stack_profile import CapabilityBinding, load_stack_profile
from vp.profiles.style_profile import load_style_profile
from vp.storage import ArtifactStore, FilesystemObjectStore

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("request_mode", ["explicit", "automatic"])
def test_real_local_bridge_through_both_pipeline_approvals(
    session, tmp_path, monkeypatch, request_mode
):
    package_root = os.environ.get("VP_TEST_AVATAR_ROOT")
    package_python = os.environ.get("VP_TEST_AVATAR_PYTHON")
    if not package_root or not package_python:
        pytest.skip(
            "Set VP_TEST_AVATAR_ROOT and VP_TEST_AVATAR_PYTHON for the offline cross-repo proof"
        )
    monkeypatch.setenv("VP_NETWORK_POLICY", "deny")
    monkeypatch.setenv("VP_ALLOW_OWNER_MEDIA_EGRESS", "1")  # explicit local fake backend only
    monkeypatch.setenv("PYTHONPATH", str(Path(package_root) / "src"))
    source = tmp_path / "presenter.mp4"
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=1920x1080:rate=25:duration=6",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            str(source),
        ]
    )
    audio = tmp_path / "narration.wav"
    with wave.open(str(audio), "wb") as w:
        w.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
        w.writeframes(
            array(
                "h", (int(5000 * math.sin(2 * math.pi * 196 * i / 48000)) for i in range(6 * 48000))
            ).tobytes()
        )
    text = "پہلے پوری بات سنیں، پھر فیصلہ کریں۔ یہی انصاف کی طرف پہلا قدم ہے۔"  # noqa: RUF001 — Urdu punctuation
    transcript = tmp_path / "transcript.txt"
    transcript.write_text(text, encoding="utf-8")
    timings = tmp_path / "timings.json"
    timings.write_text(
        json.dumps(
            {
                "word_timings": [
                    {"word": word, "start_s": i * 0.35, "end_s": i * 0.35 + 0.25}
                    for i, word in enumerate(text.split())
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    supplied = {"synthetic": True}
    for name, path in (("audio", audio), ("transcript", transcript), ("timings", timings)):
        supplied[name + "_path"] = str(path)
        supplied[name + "_sha256"] = digest(path)
    local = {
        "request_id": "offline-full-pipeline",
        "scenes": [
            {
                "scene_id": "presenter",
                "source": str(source),
                "source_sha256": digest(source),
                "source_start_seconds": "0",
                "source_end_seconds": "6",
                "delivery_audio": str(audio),
                "audio_sha256": digest(audio),
            }
        ],
        "output_dir": str(tmp_path / "avatar-delivery"),
    }
    request_path = tmp_path / "package-request.json"
    request_path.write_text(json.dumps(local))
    identity = subprocess.run(
        [
            package_python,
            "-c",
            "import json,sys; from lipsync import Request; print(Request.from_dict(json.load(open(sys.argv[1]))).identity)",
            str(request_path),
        ],
        cwd=package_root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    backend = tmp_path / "fake-backend.json"
    backend.write_text(
        json.dumps(
            {
                "kind": "fake",
                "root": str(tmp_path / "fake-provider"),
                "ffmpeg": "ffmpeg",
                "ffprobe": "ffprobe",
            }
        )
    )
    opts = {
        "package_root": package_root,
        "package_python": package_python,
        "request_path": str(request_path),
        "backend_config": str(backend),
        "store_root": str(tmp_path / "avatar-store"),
        "bridge_record": str(tmp_path / "bridge.json"),
        "identity": identity,
    }
    if request_mode == "automatic":
        request_path.unlink()  # the application must create its own request
        opts = {
            "package_root": package_root,
            "package_python": package_python,
            "backend_config": str(backend),
            "store_root": str(tmp_path / "avatar-store"),
            "work_dir": str(tmp_path / "scene-work"),
            "source": str(source),
            "source_sha256": digest(source),
            "limits": {
                "hourly_usd": 2.5,
                "allowance_usd": 1.8,
                "provider_minutes": 35,
                "whole_seconds": 2280,
                "queue_seconds": 600,
                "cancel_reserve_seconds": 90,
            },
        }
    registry = AdapterRegistry()
    for cls in BUILTIN_ADAPTERS.values():
        registry.register(cls.manifest(), cls)
    registry.register(LipsyncAvatarAdapter.manifest(), LipsyncAvatarAdapter)
    profile = load_stack_profile(ROOT / "config/profiles/offline_fake.yaml")
    profile = profile.model_copy(
        update={
            "bindings": {
                **profile.bindings,
                "avatar": CapabilityBinding(adapter="lipsync_avatar", max_repairs=0),
            }
        }
    )
    objects = FilesystemObjectStore(tmp_path / "objects")
    pipe = OfflinePipeline(
        session, registry, objects, PipelinePaths(work_dir=tmp_path, font_dir=ROOT / "config/fonts")
    )
    report = pipe.run(
        brief={
            "topic": "justice",
            "language": "ur",
            "format": "long_form",
            "target_duration_s": 6,
            "supplied_narration": supplied,
            "lipsync": opts,
            "synthetic_disclosure": True,
        },
        owner_inserts=[],
        style=load_style_profile(ROOT / "config/style_profiles/fast_explainer.yaml"),
        stack_profile=profile,
        auto_approve=False,
    )
    for kind in ("approval1", "approval2"):
        assert report.status == "waiting_approval", report.to_json()
        approval = latest(session, job_id=report.job_id, kind=kind)
        assert approval is not None
        decide(
            session,
            approval_id=approval.id,
            decision="approved",
            decided_by="offline-test",
            notes="Synthetic fixture only",
            bundle_hash=approval.required_config_hash,
        )
        report = pipe.resume(report.job_id, auto_approve=False)
    assert report.status == "completed", report.to_json()
    if request_mode == "automatic":
        work = tmp_path / "scene-work" / report.job_id
        assert (work / "request.json").is_file()
        assert not request_path.exists()
        assert digest(work / "narration.wav") == digest(audio)
        bridge_path = work / "bridge.json"
    else:
        bridge_path = tmp_path / "bridge.json"
    bridge = json.loads(bridge_path.read_text())
    assert bridge["status"]["simulated_backend"] is True
    assert bridge["status"]["state"] == "SUCCESS"
    fake_job = json.loads(
        (tmp_path / "fake-provider" / ("fake-" + identity) / "job.json").read_text()
    )
    assert fake_job["submit_count"] == 1
    assert (
        session.query(StageRun).filter_by(job_id=report.job_id, adapter_id="lipsync_avatar").count()
        == 1
    )
    for key, dimensions in (("master", (1920, 1080)), ("vertical", (1080, 1920))):
        probe = ffprobe(report.outputs[key])
        assert (probe.width, probe.height) == dimensions
        assert probe.has_audio and probe.has_video
    store = ArtifactStore(session, objects)
    timeline = json.loads(store.get_bytes(report.artifacts["timeline"]))
    assert sum(clip["artifact"]["sha256"] == digest(audio) for clip in timeline["audio_clips"]) == 1
    assert all(
        clip["artifact"]["sha256"] != bridge["output_sha256"] for clip in timeline["audio_clips"]
    )
    assert any(
        clip["artifact"]["sha256"] == bridge["output_sha256"] for clip in timeline["video_clips"]
    )
    assert timeline["caption_clips"]
    assert any("پہلے" in str(clip) for clip in timeline["caption_clips"])
    (tmp_path / "offline-integration-result.json").write_text(report.to_json())
