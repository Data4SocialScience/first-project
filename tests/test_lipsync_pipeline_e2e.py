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


@pytest.mark.parametrize(
    "request_mode",
    [
        "explicit",
        "automatic",
        "automatic_lost_ack",
        "automatic_long_lost_ack",
        "automatic_split",
        "automatic_photo_long_lost_ack",
    ],
)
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
    split_layout = request_mode in ("automatic_split", "automatic_photo_long_lost_ack")
    photo_mode = request_mode == "automatic_photo_long_lost_ack"
    long_batch = request_mode in ("automatic_long_lost_ack", "automatic_photo_long_lost_ack")
    lost_reply = request_mode in (
        "automatic_lost_ack",
        "automatic_long_lost_ack",
        "automatic_photo_long_lost_ack",
    )
    duration = 46 if long_batch else 10
    source = tmp_path / "presenter.mp4"
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            f"testsrc2=size=1920x1080:rate=25:duration={duration}",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-crf",
            "35",
            str(source),
        ]
    )
    audio = tmp_path / "narration.wav"
    with wave.open(str(audio), "wb") as w:
        w.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
        w.writeframes(
            array(
                "h",
                (
                    int(5000 * math.sin(2 * math.pi * 196 * i / 48000))
                    for i in range(duration * 48000)
                ),
            ).tobytes()
        )
    text = "پہلے پوری بات سنیں، پھر فیصلہ کریں۔ یہی انصاف کی طرف پہلا قدم ہے۔"  # noqa: RUF001 — Urdu punctuation
    if long_batch:
        text = " ".join([text] * 5)
    spacing = (duration - 0.5) / len(text.split()) if long_batch else 0.35
    transcript = tmp_path / "transcript.txt"
    transcript.write_text(text, encoding="utf-8")
    timings = tmp_path / "timings.json"
    timings.write_text(
        json.dumps(
            {
                "word_timings": [
                    {
                        "word": word,
                        "start_s": i * spacing,
                        "end_s": i * spacing + min(0.25, spacing * 0.7),
                    }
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
                "source_end_seconds": "10",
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
    if request_mode.startswith("automatic"):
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
    if photo_mode:
        photo = tmp_path / "presenter.png"
        run_ffmpeg(
            ["-f", "lavfi", "-i", "testsrc2=size=320x320:rate=25", "-frames:v", "1", str(photo)]
        )
        photo_hash = digest(photo)
        opts.pop("source")
        opts.pop("source_sha256")
        opts.update(photo=str(photo), photo_sha256=photo_hash)
        source.unlink()  # Only the photo can supply the presenter now.
    lost_ack = {"raised": False}
    if lost_reply:
        original_run = subprocess.run

        def drop_completed_bridge_reply(command, *args, **kwargs):
            completed = original_run(command, *args, **kwargs)
            if (
                "lipsync.pipeline_bridge" in command
                and completed.returncode == 0
                and not lost_ack["raised"]
            ):
                lost_ack["raised"] = True
                raise subprocess.TimeoutExpired(command, timeout=5400)
            return completed

        monkeypatch.setattr(subprocess, "run", drop_completed_bridge_reply)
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
    style = load_style_profile(ROOT / "config/style_profiles/fast_explainer.yaml")
    if split_layout:
        style = style.model_copy(update={"portrait_layout": "presenter_top"})
    report = pipe.run(
        brief={
            "topic": "justice",
            "language": "ur",
            "format": "long_form",
            "target_duration_s": duration,
            "supplied_narration": supplied,
            "presenter": "photo" if photo_mode else "footage",
            "lipsync": opts,
            "synthetic_disclosure": True,
        },
        owner_inserts=[],
        style=style,
        stack_profile=profile,
        auto_approve=False,
    )
    for kind in ("approval1", "approval2"):
        assert report.status == "waiting_approval", report.to_json()
        approval = latest(session, job_id=report.job_id, kind=kind)
        assert approval is not None
        if split_layout and kind == "approval2":
            from typer.testing import CliRunner

            from vp.cli import app

            preview_store = ArtifactStore(session, objects)
            portrait_preview = tmp_path / "approval2-portrait.mp4"
            portrait_preview.write_bytes(
                preview_store.get_bytes(report.artifacts["portrait_proxy"])
            )
            preview_probe = ffprobe(portrait_preview)
            assert (preview_probe.width, preview_probe.height) == (540, 960)
            shown = CliRunner().invoke(
                app,
                [
                    "approvals",
                    "show",
                    report.job_id,
                    "approval2",
                    "--db-url",
                    str(session.bind.url),
                    "--work-dir",
                    str(tmp_path),
                ],
            )
            assert shown.exit_code == 0, shown.output
            assert "Portrait Proxy Video Path:" in shown.output
        decide(
            session,
            approval_id=approval.id,
            decision="approved",
            decided_by="offline-test",
            approver_role="developer_test",
            notes="Synthetic fixture only",
            bundle_hash=approval.required_config_hash,
        )
        if kind == "approval1" and lost_reply:
            from vp.failures import FailureType, PipelineFailure

            with pytest.raises(PipelineFailure) as failure:
                pipe.resume(report.job_id, auto_approve=False)
            assert failure.value.failure_type == FailureType.UNKNOWN_OUTCOME
            assert lost_ack["raised"]
        report = pipe.resume(report.job_id, auto_approve=False)
    assert report.status == "completed", report.to_json()
    if photo_mode:
        assert digest(photo) == photo_hash
        prepared = list((tmp_path / "scene-work" / "static-photo").glob("*/source.json"))
        assert len(prepared) == 1
        photo_record = json.loads(prepared[0].read_text())
        assert photo_record["photo_sha256"] == photo_hash
        assert digest(prepared[0].with_name("source.mp4")) == photo_record["sha256"]
        assert photo_record["frames"] == duration * 25
    if long_batch:
        work = tmp_path / "scene-work"
        bridge_paths = [work / sid / report.job_id / "bridge.json" for sid in ("S1", "S2")]
        assert not request_path.exists()
        assert all(path.is_file() for path in bridge_paths)
    elif request_mode.startswith("automatic"):
        work = tmp_path / "scene-work" / report.job_id
        assert (work / "request.json").is_file()
        assert not request_path.exists()
        assert digest(work / "narration.wav") == digest(audio)
        bridge_paths = [work / "bridge.json"]
    else:
        bridge_paths = [tmp_path / "bridge.json"]
    bridges = [json.loads(path.read_text()) for path in bridge_paths]
    for bridge in bridges:
        assert bridge["status"]["simulated_backend"] is True
        assert bridge["status"]["state"] == "SUCCESS"
    jobs = list((tmp_path / "fake-provider").glob("*/job.json"))
    assert len(jobs) == (2 if long_batch else 1)
    assert all(json.loads(path.read_text())["submit_count"] == 1 for path in jobs)
    avatar_runs = (
        session.query(StageRun).filter_by(job_id=report.job_id, adapter_id="lipsync_avatar").all()
    )
    if lost_reply:
        assert sorted(run.status for run in avatar_runs) == ["failed", "succeeded"]
    else:
        assert len(avatar_runs) == 1
    for key, dimensions in (("master", (1920, 1080)), ("vertical", (1080, 1920))):
        probe = ffprobe(report.outputs[key])
        assert (probe.width, probe.height) == dimensions
        assert probe.has_audio and probe.has_video
        assert abs(probe.duration_s - duration) < 0.1
    store = ArtifactStore(session, objects)
    from vp.db.models import ArtifactRow

    avatars = (
        session.query(ArtifactRow)
        .filter_by(job_id=report.job_id, adapter_id="lipsync_avatar", media_type="video/mp4")
        .all()
    )
    masters = [
        row for row in avatars if row.params_json.get("processing", "").startswith("ordered batch")
    ]
    presenter = masters[0] if long_batch else avatars[0]
    presenter_sha = presenter.sha256
    if long_batch:
        assert len(masters) == 1
        master_path = tmp_path / "silent-presenter.mp4"
        master_path.write_bytes(store.get_bytes(presenter.artifact_id))
        master_probe = ffprobe(master_path)
        assert not master_probe.has_audio
        assert abs(master_probe.duration_s - duration) < 0.041
    timeline = json.loads(store.get_bytes(report.artifacts["timeline"]))
    if split_layout:
        portrait_row = (
            session.query(ArtifactRow)
            .filter_by(job_id=report.job_id, adapter_id="fake_reframing")
            .one()
        )
        timeline = json.loads(store.get_bytes(portrait_row.artifact_id))
        assert sum(c["panel"] == "top" for c in timeline["video_clips"]) == 1
        assert any(c["panel"] == "bottom" for c in timeline["video_clips"])
        assert all(c["font_size_px"] >= 96 for c in timeline["caption_clips"])
    assert sum(clip["artifact"]["sha256"] == digest(audio) for clip in timeline["audio_clips"]) == 1
    assert all(clip["artifact"]["sha256"] != presenter_sha for clip in timeline["audio_clips"])
    assert any(clip["artifact"]["sha256"] == presenter_sha for clip in timeline["video_clips"])
    appearances = [
        clip for clip in timeline["video_clips"] if clip["artifact"]["sha256"] == presenter_sha
    ]
    assert len(appearances) == 1 if split_layout else len(appearances) >= 2
    assert all(abs(clip["source_in_s"] - clip["timeline_start_s"]) < 1e-6 for clip in appearances)
    from vp.db.models import ArtifactRow

    reframed = (
        session.query(ArtifactRow)
        .filter_by(job_id=report.job_id, adapter_id="fake_reframing")
        .one()
    )
    portrait_timeline = json.loads(store.get_bytes(reframed.artifact_id))
    assert all(
        c["crop_fit"]["mode"] == ("contain" if split_layout else "blur_fill")
        for c in portrait_timeline["video_clips"]
        if c["visual_intent"].get("narration_aligned")
    )
    assert timeline["caption_clips"]
    assert any("پہلے" in str(clip) for clip in timeline["caption_clips"])
    (tmp_path / "offline-integration-result.json").write_text(report.to_json())
