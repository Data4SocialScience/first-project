"""Tests for timeline-aware freeze QC (§5.12).

Proves the technical QC freeze check both ways:
1. Intentional held stills (e.g. owner photos held for several seconds) pass QC.
2. Unintended freezes in moving footage fail QC.
3. Full video render with an owner photo held for 4 seconds passes QC.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from vp.adapters.builtins.render_adapters import FFMpegTechnicalQC
from vp.adapters.registry import AdapterRegistry
from vp.contracts.base import ArtifactRef, Capability
from vp.contracts.capabilities import QCRequest, QCResult
from vp.db.models import Base
from vp.domain.timeline import (
    AudioClip,
    StillClip,
    Timeline,
    Track,
    TrackKind,
    VideoClip,
)
from vp.fixtures import ensure_fixtures
from vp.media.ffmpeg import run_ffmpeg
from vp.pipeline import TENANT_ID
from vp.stages import StageContext, StageRunner
from vp.storage import ArtifactStore, FilesystemObjectStore

ROOT = Path(__file__).resolve().parents[1]


def _setup_stage_runner(work: Path):
    db_path = work / "test.db"
    engine = create_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()

    obj_store = FilesystemObjectStore(work / "objects")
    store = ArtifactStore(session, obj_store)
    registry = AdapterRegistry()
    registry.register(FFMpegTechnicalQC.manifest(), FFMpegTechnicalQC)
    runner = StageRunner(registry, store)
    ctx = StageContext(
        tenant_id=TENANT_ID,
        job_id="freeze_test_job",
        stage="technical_qc",
        profile_hashes={},
        store=store,
    )
    return runner, store, ctx, session, engine


def test_intentional_held_still_passes_qc(tmp_path: Path):
    """Prove that an intentional held still (held for 3s) passes technical QC

    when timeline_ref informs QC of the intentional still interval (§5.12).
    """
    # 1. Synthesize video: 2s moving, 3s frozen still, 2s moving (total 7s) with normalized audio
    video_path = tmp_path / "intentional_still.mp4"
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x240:rate=30:duration=2",
            "-f",
            "lavfi",
            "-i",
            "color=c=blue:size=320x240:rate=30:duration=3",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x240:rate=30:duration=2",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=7:sample_rate=48000",
            "-filter_complex",
            "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v];[3:a]loudnorm=I=-14:TP=-1:LRA=11[a]",
            "-map",
            "[v]",
            "-map",
            "[a]",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(video_path),
        ]
    )

    runner, store, ctx, session, engine = _setup_stage_runner(tmp_path)
    try:
        # Create timeline specifying still clip from 2.0s to 5.0s
        dummy_art = store.put(
            tenant_id=TENANT_ID, job_id="freeze_test_job", data=b"dummy", media_type="video/mp4"
        )
        dummy_ref = ArtifactRef.model_validate(store.ref_dict(dummy_art.artifact_id))

        tl = Timeline(
            timeline_id="tl_intentional",
            job_id="freeze_test_job",
            tenant_id=TENANT_ID,
            fps=30.0,
            width=320,
            height=240,
            duration_s=7.0,
            tracks=(
                Track(track_id="V1", kind=TrackKind.VIDEO),
                Track(track_id="A1", kind=TrackKind.AUDIO),
            ),
            video_clips=(
                VideoClip(
                    clip_id="c1",
                    track_id="V1",
                    artifact=dummy_ref,
                    source_in_s=0.0,
                    source_out_s=2.0,
                    timeline_start_s=0.0,
                ),
                StillClip(
                    clip_id="c_still",
                    track_id="V1",
                    artifact=dummy_ref,
                    source_in_s=0.0,
                    source_out_s=3.0,
                    timeline_start_s=2.0,
                ),
                VideoClip(
                    clip_id="c2",
                    track_id="V1",
                    artifact=dummy_ref,
                    source_in_s=0.0,
                    source_out_s=2.0,
                    timeline_start_s=5.0,
                ),
            ),
            audio_clips=(
                AudioClip(
                    clip_id="a1",
                    track_id="A1",
                    artifact=dummy_ref,
                    source_in_s=0.0,
                    source_out_s=7.0,
                    timeline_start_s=0.0,
                ),
            ),
        )

        tl_art = store.put(
            tenant_id=TENANT_ID,
            job_id="freeze_test_job",
            data=tl.model_dump_json().encode("utf-8"),
            media_type="application/json",
        )
        tl_ref = ArtifactRef.model_validate(store.ref_dict(tl_art.artifact_id))

        subject_art = store.put(
            tenant_id=TENANT_ID,
            job_id="freeze_test_job",
            data=video_path.read_bytes(),
            media_type="video/mp4",
        )
        subject_ref = ArtifactRef.model_validate(store.ref_dict(subject_art.artifact_id))

        req = QCRequest(
            capability=Capability.TECHNICAL_QC,
            tenant_id=TENANT_ID,
            job_id="freeze_test_job",
            subject_ref=subject_ref,
            timeline_ref=tl_ref,
            checks=(
                "width:320",
                "height:240",
                "min_duration:6.5",
                "has_audio:true",
                "loudness_lufs:-14.0",
            ),
        )

        _run, res = runner.execute(
            ctx,
            adapter_id="ffmpeg_technical_qc",
            request=req,
            result_type=QCResult,
        )
        assert isinstance(res, QCResult)
        checks = {c.check: c for c in res.checks}

        # no_frozen_gaps must PASS because the 3s freeze is inside intentional interval [2.0, 5.0]
        assert checks["no_frozen_gaps"].passed is True, (
            f"Intentional held still was falsely rejected: {checks['no_frozen_gaps'].message}"
        )
        assert res.overall == "pass"
    finally:
        session.close()
        engine.dispose()


def test_unintended_freeze_in_moving_footage_fails_qc(tmp_path: Path):
    """Prove that an unintended freeze (encoder stall) during moving footage FAILS technical QC."""
    # 1. Synthesize video with unintended freeze from 1.0s to 3.5s in what should be continuous motion
    video_path = tmp_path / "unintended_freeze.mp4"
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x240:rate=30:duration=1",
            "-f",
            "lavfi",
            "-i",
            "color=c=red:size=320x240:rate=30:duration=2.5",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x240:rate=30:duration=2",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=5.5:sample_rate=48000",
            "-filter_complex",
            "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v];[3:a]loudnorm=I=-14:TP=-1:LRA=11[a]",
            "-map",
            "[v]",
            "-map",
            "[a]",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(video_path),
        ]
    )

    runner, store, ctx, session, engine = _setup_stage_runner(tmp_path)
    try:
        dummy_art = store.put(
            tenant_id=TENANT_ID, job_id="freeze_test_job", data=b"dummy", media_type="video/mp4"
        )
        dummy_ref = ArtifactRef.model_validate(store.ref_dict(dummy_art.artifact_id))

        # Timeline declares all moving video clips (no intentional stills)
        tl = Timeline(
            timeline_id="tl_moving",
            job_id="freeze_test_job",
            tenant_id=TENANT_ID,
            fps=30.0,
            width=320,
            height=240,
            duration_s=5.5,
            tracks=(
                Track(track_id="V1", kind=TrackKind.VIDEO),
                Track(track_id="A1", kind=TrackKind.AUDIO),
            ),
            video_clips=(
                VideoClip(
                    clip_id="c1",
                    track_id="V1",
                    artifact=dummy_ref,
                    source_in_s=0.0,
                    source_out_s=5.5,
                    timeline_start_s=0.0,
                ),
            ),
            audio_clips=(
                AudioClip(
                    clip_id="a1",
                    track_id="A1",
                    artifact=dummy_ref,
                    source_in_s=0.0,
                    source_out_s=5.5,
                    timeline_start_s=0.0,
                ),
            ),
        )

        tl_art = store.put(
            tenant_id=TENANT_ID,
            job_id="freeze_test_job",
            data=tl.model_dump_json().encode("utf-8"),
            media_type="application/json",
        )
        tl_ref = ArtifactRef.model_validate(store.ref_dict(tl_art.artifact_id))

        subject_art = store.put(
            tenant_id=TENANT_ID,
            job_id="freeze_test_job",
            data=video_path.read_bytes(),
            media_type="video/mp4",
        )
        subject_ref = ArtifactRef.model_validate(store.ref_dict(subject_art.artifact_id))

        req = QCRequest(
            capability=Capability.TECHNICAL_QC,
            tenant_id=TENANT_ID,
            job_id="freeze_test_job",
            subject_ref=subject_ref,
            timeline_ref=tl_ref,
            checks=("width:320", "height:240", "min_duration:5", "has_audio:true"),
        )

        _run, res = runner.execute(
            ctx,
            adapter_id="ffmpeg_technical_qc",
            request=req,
            result_type=QCResult,
        )
        assert isinstance(res, QCResult)
        checks = {c.check: c for c in res.checks}

        # no_frozen_gaps must FAIL because the 2.5s freeze is unintended in moving footage
        assert checks["no_frozen_gaps"].passed is False, (
            "Unintended freeze during moving footage was falsely permitted!"
        )
        assert "freeze" in checks["no_frozen_gaps"].message
        assert res.overall == "fail"
    finally:
        session.close()
        engine.dispose()


def test_owner_photo_held_for_several_seconds_passes_qc(tmp_path: Path):
    """Render a video with an actual owner photo held for 4 seconds, verify it passes technical QC,

    and export the rendered artifact (§5.12, Item 3).
    """
    fixtures = ensure_fixtures(tmp_path / "fixtures")
    photo_path = fixtures["owner_photo"]
    assert photo_path.exists(), f"Owner photo fixture not found at {photo_path}"

    rendered_mp4 = tmp_path / "held_photo_output.mp4"
    # Render video: 2s moving intro -> 4s owner photo held static -> 2s moving outro (total 8s)
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=960x540:rate=30:duration=2",
            "-loop",
            "1",
            "-t",
            "4",
            "-framerate",
            "30",
            "-i",
            str(photo_path),
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=960x540:rate=30:duration=2",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=300:duration=8:sample_rate=48000",
            "-filter_complex",
            (
                "[0:v]setsar=1[v0];"
                "[1:v]scale=960:540,setsar=1[v1];"
                "[2:v]setsar=1[v2];"
                "[v0][v1][v2]concat=n=3:v=1:a=0[v];"
                "[3:a]loudnorm=I=-14:TP=-1:LRA=11[a]"
            ),
            "-map",
            "[v]",
            "-map",
            "[a]",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(rendered_mp4),
        ]
    )
    assert rendered_mp4.exists()

    # Export artifact to review directory for inspection
    review_dir = tmp_path / "review"
    review_dir.mkdir(parents=True, exist_ok=True)
    review_artifact = review_dir / "held_photo_render.mp4"
    shutil.copyfile(rendered_mp4, review_artifact)

    # Build timeline: 2s intro video -> 4s owner photo held static -> 2s outro video (total 8s)
    runner, store, ctx, session, engine = _setup_stage_runner(tmp_path)
    try:
        dummy_art = store.put(
            tenant_id=TENANT_ID, job_id="photo_job", data=b"dummy", media_type="video/mp4"
        )
        dummy_ref = ArtifactRef.model_validate(store.ref_dict(dummy_art.artifact_id))

        tl = Timeline(
            timeline_id="tl_held_photo",
            job_id="photo_job",
            tenant_id=TENANT_ID,
            fps=30.0,
            width=960,
            height=540,
            duration_s=8.0,
            tracks=(
                Track(track_id="V1", kind=TrackKind.VIDEO),
                Track(track_id="A1", kind=TrackKind.AUDIO),
            ),
            video_clips=(
                VideoClip(
                    clip_id="c_intro",
                    track_id="V1",
                    artifact=dummy_ref,
                    source_in_s=0.0,
                    source_out_s=2.0,
                    timeline_start_s=0.0,
                ),
                StillClip(
                    clip_id="c_photo_held",
                    track_id="V1",
                    artifact=dummy_ref,
                    source_in_s=0.0,
                    source_out_s=4.0,
                    timeline_start_s=2.0,
                    pan_zoom=False,
                ),
                VideoClip(
                    clip_id="c_outro",
                    track_id="V1",
                    artifact=dummy_ref,
                    source_in_s=0.0,
                    source_out_s=2.0,
                    timeline_start_s=6.0,
                ),
            ),
            audio_clips=(
                AudioClip(
                    clip_id="a_bed",
                    track_id="A1",
                    artifact=dummy_ref,
                    source_in_s=0.0,
                    source_out_s=8.0,
                    timeline_start_s=0.0,
                ),
            ),
        )

        tl_art = store.put(
            tenant_id=TENANT_ID,
            job_id="photo_job",
            data=tl.model_dump_json().encode("utf-8"),
            media_type="application/json",
        )
        tl_ref = ArtifactRef.model_validate(store.ref_dict(tl_art.artifact_id))

        subject_art = store.put(
            tenant_id=TENANT_ID,
            job_id="photo_job",
            data=rendered_mp4.read_bytes(),
            media_type="video/mp4",
        )
        subject_ref = ArtifactRef.model_validate(store.ref_dict(subject_art.artifact_id))

        req = QCRequest(
            capability=Capability.TECHNICAL_QC,
            tenant_id=TENANT_ID,
            job_id="photo_job",
            subject_ref=subject_ref,
            timeline_ref=tl_ref,
            checks=(
                "width:960",
                "height:540",
                "min_duration:7.5",
                "has_audio:true",
                "loudness_lufs:-14.0",
            ),
        )

        _run, res = runner.execute(
            ctx,
            adapter_id="ffmpeg_technical_qc",
            request=req,
            result_type=QCResult,
        )
        assert isinstance(res, QCResult)
        checks = {c.check: c for c in res.checks}

        assert checks["container_playable"].passed is True
        assert checks["has_audio"].passed is True
        assert checks["no_black_gaps"].passed is True
        # The 4-second held photo must pass the timeline-aware freeze check
        assert checks["no_frozen_gaps"].passed is True, (
            f"Real photo held for 4s was falsely rejected: {checks['no_frozen_gaps'].message}"
        )
        assert res.overall == "pass"
    finally:
        session.close()
        engine.dispose()
