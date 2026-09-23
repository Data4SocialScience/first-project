"""Contract, continuity group, and benchmark tests for avatar integration (brief §5.6, §9 M5)."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from vp.adapters.avatar_template import MockExternalAvatarAdapter
from vp.adapters.builtins.media_adapters import PlaceholderAvatar
from vp.adapters.context import AdapterRunContext, StageContext
from vp.adapters.registry import AdapterRegistry
from vp.benchmark.avatar import run_avatar_benchmark
from vp.contracts.base import ArtifactRef, Capability
from vp.contracts.capabilities import AvatarRequest, Lang
from vp.failures import FailureType, PipelineFailure
from vp.media.ffmpeg import ffprobe
from vp.storage import ArtifactStore, FilesystemObjectStore


def _make_ctx(
    session: Session, store: ArtifactStore, job_id: str = "job_1", stage: str = "avatar"
) -> AdapterRunContext:
    sctx = StageContext(
        tenant_id="tenant_test",
        job_id=job_id,
        stage=stage,
        store=store,
        profile_hashes={},
    )
    return AdapterRunContext(stage_ctx=sctx, stage_run_id=f"run_{job_id}")


def test_placeholder_avatar_permanent_test_fixture(session: Session, tmp_path: Path) -> None:
    """The placeholder avatar remains a permanent deterministic test fixture (§5.6, §9 M5)."""
    manifest = PlaceholderAvatar.manifest()
    assert manifest.adapter_id == "placeholder_avatar"
    assert manifest.capability == Capability.AVATAR
    assert manifest.deterministic is True

    store = FilesystemObjectStore(tmp_path / "obj")
    art_store = ArtifactStore(session, store)

    ctx = _make_ctx(session, art_store, "job_placeholder_1")
    adapter = PlaceholderAvatar(ctx=ctx)
    req = AvatarRequest(
        tenant_id="tenant_test",
        job_id="job_placeholder_1",
        narration_ref=ArtifactRef(
            artifact_id="art_mock_audio",
            tenant_id="tenant_test",
            object_key="mock_audio.wav",
            sha256="0" * 64,
            media_type="audio/wav",
        ),
        timing_map_ref=ArtifactRef(
            artifact_id="art_mock_timing",
            tenant_id="tenant_test",
            object_key="mock_timing.json",
            sha256="0" * 64,
            media_type="application/json",
        ),
        language=Lang.URDU,
        duration_s=3.0,
        aspect_ratio="16:9",
        continuity_group="cg_intro",
    )
    result = adapter.execute(req)
    assert result["adapter_id"] == "placeholder_avatar"
    video_art = result.get("video") or result["artifacts"][0]
    assert video_art["media_type"] == "video/mp4"

    # Verify probe
    video_bytes = art_store.get_bytes(video_art["artifact_id"])
    out_file = tmp_path / "placeholder_out.mp4"
    out_file.write_bytes(video_bytes)
    info = ffprobe(out_file)
    assert info.has_video is True
    assert abs(info.duration_s - 3.0) < 0.2


def test_mock_external_avatar_adapter_pluggable_by_config(session: Session, tmp_path: Path) -> None:
    """MockExternalAvatarAdapter plugs in by configuration alone without touching timeline code."""
    registry = AdapterRegistry()
    registry.discover_entry_points()

    reg = registry.get("mock_external_avatar")
    assert reg is not None
    assert reg.capability == Capability.AVATAR

    store = FilesystemObjectStore(tmp_path / "obj")
    art_store = ArtifactStore(session, store)

    ctx = _make_ctx(session, art_store, "job_mock_avatar_1")
    adapter = reg.factory(ctx=ctx)

    # Write real dummy audio fixture to store
    audio_row = art_store.put(
        tenant_id="tenant_test",
        job_id="job_mock_avatar_1",
        data=b"\x00" * 128,
        media_type="audio/wav",
        adapter_id="fake_voice",
        adapter_version="1.0.0",
    )
    timing_row = art_store.put(
        tenant_id="tenant_test",
        job_id="job_mock_avatar_1",
        data=b"{}",
        media_type="application/json",
        adapter_id="fake_voice",
        adapter_version="1.0.0",
    )

    req_16x9 = AvatarRequest(
        tenant_id="tenant_test",
        job_id="job_mock_avatar_1",
        narration_ref=ArtifactRef(
            artifact_id=audio_row.artifact_id,
            tenant_id=audio_row.tenant_id,
            object_key=audio_row.object_key,
            sha256=audio_row.sha256,
            media_type=audio_row.media_type,
        ),
        timing_map_ref=ArtifactRef(
            artifact_id=timing_row.artifact_id,
            tenant_id=timing_row.tenant_id,
            object_key=timing_row.object_key,
            sha256=timing_row.sha256,
            media_type=timing_row.media_type,
        ),
        language=Lang.URDU,
        duration_s=2.5,
        aspect_ratio="16:9",
        continuity_group="cg_scene_1",
    )
    res_16x9 = adapter.execute(req_16x9)
    assert res_16x9["native_width"] == 960
    assert res_16x9["native_height"] == 540

    # Also test 9:16 vertical
    req_9x16 = req_16x9.model_copy(update={"aspect_ratio": "9:16"})
    res_9x16 = adapter.execute(req_9x16)
    assert res_9x16["native_width"] == 540
    assert res_9x16["native_height"] == 960


def test_avatar_continuity_group_enforcement(session: Session, tmp_path: Path) -> None:
    """Continuity groups prevent mixing character styles and require group-level fallbacks (§5.6)."""
    store = FilesystemObjectStore(tmp_path / "obj")
    art_store = ArtifactStore(session, store)
    ctx = _make_ctx(session, art_store, "job_cg_test")
    adapter = MockExternalAvatarAdapter(ctx=ctx)

    audio_row = art_store.put(
        tenant_id="tenant_test",
        job_id="job_cg_test",
        data=b"\x00" * 64,
        media_type="audio/wav",
        adapter_id="fake_voice",
        adapter_version="1.0.0",
    )
    timing_row = art_store.put(
        tenant_id="tenant_test",
        job_id="job_cg_test",
        data=b"{}",
        media_type="application/json",
        adapter_id="fake_voice",
        adapter_version="1.0.0",
    )

    audio_art = ArtifactRef(
        artifact_id=audio_row.artifact_id,
        tenant_id=audio_row.tenant_id,
        object_key=audio_row.object_key,
        sha256=audio_row.sha256,
        media_type=audio_row.media_type,
    )
    timing_art = ArtifactRef(
        artifact_id=timing_row.artifact_id,
        tenant_id=timing_row.tenant_id,
        object_key=timing_row.object_key,
        sha256=timing_row.sha256,
        media_type=timing_row.media_type,
    )

    # Missing continuity group must fail closed
    with pytest.raises(PipelineFailure) as exc:
        adapter.execute(
            AvatarRequest(
                tenant_id="tenant_test",
                job_id="job_cg_test",
                narration_ref=audio_art,
                timing_map_ref=timing_art,
                language=Lang.URDU,
                duration_s=2.0,
                aspect_ratio="16:9",
                continuity_group="",  # Empty!
            )
        )
    assert exc.value.failure_type == FailureType.INTEGRITY_FAILED
    assert "continuity_group" in exc.value.message


def test_avatar_isolation_benchmark(tmp_path: Path) -> None:
    """Benchmark runs avatar comparison against frozen inputs across 20s, 40s takes."""
    out_dir = tmp_path / "avatar_bench"
    report = run_avatar_benchmark(
        adapter_ids=("placeholder_avatar", "mock_external_avatar"),
        take_durations=(20, 40),
        aspect_ratios=("16:9",),
        output_dir=out_dir,
    )
    assert report["benchmark"] == "avatar_isolation_comparison"
    results = report["results"]
    assert len(results) == 4  # 2 adapters * 2 durations
    for r in results:
        assert r["status"] == "PASS"
        assert r["wall_time_s"] > 0.0
        assert r["artifact_id"].startswith("art_")

    json_file = out_dir / "avatar_comparison.json"
    assert json_file.exists()


def test_mock_avatar_renders_in_full_video(session: Session, tmp_path: Path) -> None:
    """Mock external avatar output renders inside a complete video using FFmpegRenderer (§9 M5)."""
    from vp.adapters.builtins.render_adapters import FFmpegRenderer
    from vp.contracts.capabilities import RenderRequest
    from vp.domain.timeline import Timeline, Track, TrackKind, VideoClip

    store = FilesystemObjectStore(tmp_path / "obj")
    art_store = ArtifactStore(session, store)

    ctx = _make_ctx(session, art_store, "job_avatar_render_1")

    # 1. Generate avatar clip via MockExternalAvatarAdapter
    avatar_adapter = MockExternalAvatarAdapter(ctx=ctx)
    audio_row = art_store.put(
        tenant_id="tenant_test",
        job_id="job_avatar_render_1",
        data=b"\x00" * 256,
        media_type="audio/wav",
        adapter_id="fake_voice",
        adapter_version="1.0.0",
    )
    timing_row = art_store.put(
        tenant_id="tenant_test",
        job_id="job_avatar_render_1",
        data=b"{}",
        media_type="application/json",
        adapter_id="fake_voice",
        adapter_version="1.0.0",
    )

    avatar_res = avatar_adapter.execute(
        AvatarRequest(
            tenant_id="tenant_test",
            job_id="job_avatar_render_1",
            narration_ref=ArtifactRef(
                artifact_id=audio_row.artifact_id,
                tenant_id=audio_row.tenant_id,
                object_key=audio_row.object_key,
                sha256=audio_row.sha256,
                media_type=audio_row.media_type,
            ),
            timing_map_ref=ArtifactRef(
                artifact_id=timing_row.artifact_id,
                tenant_id=timing_row.tenant_id,
                object_key=timing_row.object_key,
                sha256=timing_row.sha256,
                media_type=timing_row.media_type,
            ),
            language=Lang.ENGLISH,
            duration_s=2.0,
            aspect_ratio="16:9",
            continuity_group="cg_test",
        )
    )
    video_art_dict = avatar_res["video"]
    avatar_vid_ref = ArtifactRef.model_validate(video_art_dict)

    # 2. Build a Timeline with the avatar clip
    timeline = Timeline(
        timeline_id="tl_avatar_render_1",
        tenant_id="tenant_test",
        job_id="job_avatar_render_1",
        duration_s=2.0,
        version=1,
        aspect_ratio="16:9",
        fps=30.0,
        width=960,
        height=540,
        tracks=(Track(track_id="V1", kind=TrackKind.VIDEO),),
        video_clips=(
            VideoClip(
                clip_id="c_avatar_1",
                track_id="V1",
                artifact=avatar_vid_ref,
                source_in_s=0.0,
                source_out_s=2.0,
                timeline_start_s=0.0,
            ),
        ),
        audio_clips=(),
    )

    tl_art = art_store.put(
        tenant_id="tenant_test",
        job_id="job_avatar_render_1",
        data=timeline.model_dump_json().encode("utf-8"),
        media_type="application/json",
        adapter_id="compiler",
        adapter_version="1.0.0",
    )

    tl_ref = ArtifactRef(
        artifact_id=tl_art.artifact_id,
        tenant_id=tl_art.tenant_id,
        object_key=tl_art.object_key,
        sha256=tl_art.sha256,
        media_type=tl_art.media_type,
    )

    # 3. Render via FFmpegRenderer
    render_ctx = _make_ctx(session, art_store, "job_avatar_render_1", stage="render")
    renderer = FFmpegRenderer(ctx=render_ctx)
    render_req = RenderRequest(
        tenant_id="tenant_test",
        job_id="job_avatar_render_1",
        timeline_ref=tl_ref,
        preset="proxy",
    )
    render_res = renderer.execute(render_req)
    assert render_res["adapter_id"] == "ffmpeg_renderer"
    out_art_id = render_res["artifacts"][0]["artifact_id"]

    # 4. Probe rendered media
    rendered_bytes = art_store.get_bytes(out_art_id)
    out_mp4 = tmp_path / "final_video_with_avatar.mp4"
    out_mp4.write_bytes(rendered_bytes)
    info = ffprobe(out_mp4)
    assert info.has_video is True
    assert abs(info.duration_s - 2.0) < 0.2
