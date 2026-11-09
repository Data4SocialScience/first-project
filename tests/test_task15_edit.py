import itertools

from vp.adapters.builtins.edit_adapters import pause_aligned_cut_times


def test_pause_aligned_cuts_are_varied_and_within_pacing(session, tmp_path) -> None:
    words = [
        {"word": "a", "start_s": 0.1, "end_s": 0.5},
        {"word": "b", "start_s": 3.3, "end_s": 3.5},
        {"word": "c", "start_s": 7.0, "end_s": 7.2},
        {"word": "d", "start_s": 10.4, "end_s": 10.6},
    ]
    cuts = pause_aligned_cut_times(
        words, total_s=14.0, shot_count=4, min_shot_s=3.0, max_shot_s=3.7
    )
    spans = [round(right - left, 2) for left, right in itertools.pairwise(cuts)]
    assert cuts[0] == 0.0 and cuts[-1] == 14.0
    assert all(3.0 <= span <= 3.7 for span in spans)
    assert len(set(spans)) > 1
    assert any(abs(cut - 3.65) < 0.25 for cut in cuts)
    from vp.db.models import Job, TimelineVersionRow
    from vp.pipeline import _next_timeline_revision

    session.add(Job(id="job_edit_retry", tenant_id="tenant_default", format="long_form"))
    session.flush()
    session.add(
        TimelineVersionRow(
            id="tlv_edit_1",
            tenant_id="tenant_default",
            job_id="job_edit_retry",
            version=1,
            timeline_hash="0" * 64,
            content_json={},
        )
    )
    session.flush()
    assert _next_timeline_revision(session, "job_edit_retry") == (2, 1)
    from vp.contracts.base import ArtifactRef
    from vp.domain.timeline import Timeline, Track, TrackKind, VideoClip
    from vp.media.ffmpeg import run_ffmpeg
    from vp.media.renderer import build_render_plan, execute_plan

    media = tmp_path / "moving.mp4"
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "testsrc2=duration=4:size=320x180:rate=30000/1001",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            str(media),
        ]
    )
    ref = ArtifactRef(
        artifact_id="art_cuts",
        tenant_id="tenant_default",
        object_key="moving.mp4",
        sha256="0" * 64,
        media_type="video/mp4",
    )
    timeline = Timeline(
        timeline_id="tl_cuts",
        job_id="job_edit_retry",
        tenant_id="tenant_default",
        width=320,
        height=180,
        duration_s=9,
        tracks=(Track(track_id="V1", kind=TrackKind.VIDEO),),
        video_clips=tuple(
            VideoClip(
                clip_id=f"c{i}",
                track_id="V1",
                artifact=ref,
                source_in_s=0,
                source_out_s=3,
                timeline_start_s=i * 3,
            )
            for i in range(3)
        ),
    )
    output = tmp_path / "cuts.mp4"
    execute_plan(build_render_plan(timeline, {"art_cuts": media}, output, preset="proxy"))
    scan = run_ffmpeg(
        [
            "-loglevel",
            "info",
            "-i",
            str(output),
            "-vf",
            "freezedetect=n=-60dB:d=1",
            "-an",
            "-f",
            "null",
            "-",
        ],
        full_stderr=True,
    )
    assert "freeze_start:" not in scan
