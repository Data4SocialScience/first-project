from pathlib import Path

from vp.adapters.builtins.render_adapters import FFMpegTechnicalQC
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import Capability, QCRequest
from vp.domain.timeline import (
    AudioClip,
    Timeline,
    Track,
    TrackKind,
    VideoClip,
)
from vp.media.ffmpeg import ffprobe, run_ffmpeg
from vp.media.renderer import build_render_plan, execute_plan

ROOT = Path(__file__).resolve().parents[1]
TENANT = "tenant_test"


def _ref(name: str, media_type: str = "video/mp4") -> ArtifactRef:
    return ArtifactRef(
        artifact_id=f"art_{name}",
        tenant_id=TENANT,
        object_key=f"{TENANT}/{name}",
        sha256="0" * 64,
        media_type=media_type,
    )


def test_video_stream_duration_matches_audio_stream(tmp_path: Path):
    media_dir = tmp_path / "media"
    media_dir.mkdir()
    stock = media_dir / "stock.mp4"
    narr = media_dir / "narr.wav"
    music = media_dir / "music.wav"

    # 4s video
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "testsrc2=duration=4:size=320x180:rate=25",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            str(stock),
        ],
        timeout_s=30,
    )

    # 10s audio
    total_s = 10.0
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:duration={total_s}:sample_rate=48000",
            str(narr),
        ],
        timeout_s=30,
    )

    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=220:duration={total_s}:sample_rate=48000",
            str(music),
        ],
        timeout_s=30,
    )

    # Base video only has two clips covering 0..7.5s, while timeline/audio is 10.0s
    tl = Timeline(
        timeline_id="tl_gap_tail",
        job_id="job_r3_02",
        tenant_id=TENANT,
        fps=25.0,
        width=320,
        height=180,
        aspect_ratio="16:9",
        tracks=(
            Track(track_id="V1", kind=TrackKind.VIDEO),
            Track(track_id="A1", kind=TrackKind.AUDIO),
            Track(track_id="A2", kind=TrackKind.MUSIC),
        ),
        video_clips=(
            VideoClip(
                clip_id="c1",
                track_id="V1",
                artifact=_ref("stock", "video/mp4"),
                source_in_s=0.0,
                source_out_s=4.0,
                timeline_start_s=0.0,
            ),
            VideoClip(
                clip_id="c2",
                track_id="V1",
                artifact=_ref("stock", "video/mp4"),
                source_in_s=0.0,
                source_out_s=3.5,
                timeline_start_s=4.0,
            ),
        ),
        audio_clips=(
            AudioClip(
                clip_id="aud_narr",
                track_id="A1",
                artifact=_ref("narr", "audio/wav"),
                source_in_s=0.0,
                source_out_s=total_s,
                timeline_start_s=0.0,
                kind="audio",
            ),
            AudioClip(
                clip_id="aud_music",
                track_id="A2",
                artifact=_ref("music", "audio/wav"),
                source_in_s=0.0,
                source_out_s=total_s,
                timeline_start_s=0.0,
                kind="music",
            ),
        ),
        transitions=(),
        pinned_inserts=(),
        duration_s=total_s,
    )

    media_paths = {
        "art_stock": stock,
        "art_narr": narr,
        "art_music": music,
    }

    out_file = tmp_path / "rendered_gap_tail.mp4"
    plan = build_render_plan(tl, media_paths, out_file, preset="proxy")
    execute_plan(plan)

    probe = ffprobe(out_file)
    assert probe.has_video and probe.has_audio
    assert probe.video_duration_s is not None and probe.audio_duration_s is not None
    # Video and audio stream durations must match within 0.5s tolerance
    diff = abs(probe.video_duration_s - probe.audio_duration_s)
    assert diff <= 0.5, (
        f"Video stream ends early: video={probe.video_duration_s:.2f}s, "
        f"audio={probe.audio_duration_s:.2f}s (diff {diff:.2f}s > 0.5s)"
    )

    # Technical QC check must exist and pass
    from unittest.mock import Mock

    ctx = Mock()
    ctx.read_bytes.return_value = out_file.read_bytes()
    qc = FFMpegTechnicalQC(ctx)
    res = qc.execute(
        QCRequest(
            capability=Capability.TECHNICAL_QC,
            tenant_id=TENANT,
            job_id="job_r3_02",
            subject_ref=_ref("master", "video/mp4"),
            checks=("stream_duration_match",),
        )
    )
    stream_check = next((c for c in res["checks"] if c["check"] == "stream_duration_match"), None)
    assert stream_check is not None, "stream_duration_match QC check was not executed"
    assert stream_check["passed"] is True, f"stream_duration_match QC failed: {stream_check}"
