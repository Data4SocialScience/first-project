"""A JPEG stock photo must render, not hang.

Run job_88c9690d4577: `movie=<file>.jpg:loop=0` spun forever on FFmpeg 9.1, so a
preview with nine Pixabay/Openverse photos hit the 600s render timeout.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from vp.contracts.base import ArtifactRef
from vp.domain.timeline import AudioClip, StillClip, Timeline, Track, TrackKind
from vp.media.ffmpeg import FFmpegError, ffmpeg_bin, run_ffmpeg
from vp.media.renderer import build_render_plan, execute_plan, probe_or_raise


def _ffmpeg_missing() -> bool:
    # Same lookup as the renderer (VP_FFMPEG, the stack folder, then PATH), so the
    # test runs wherever the product can render.
    try:
        ffmpeg_bin()
    except FFmpegError:
        return True
    return False


pytestmark = pytest.mark.skipif(_ffmpeg_missing(), reason="ffmpeg not installed")


def _ref(artifact_id: str, media_type: str) -> ArtifactRef:
    return ArtifactRef(
        artifact_id=artifact_id,
        tenant_id="t",
        object_key=f"t/{artifact_id}",
        sha256="0" * 64,
        media_type=media_type,
    )


def test_jpeg_photo_still_renders_within_timeout(tmp_path: Path) -> None:
    photo = tmp_path / "photo.jpg"
    audio = tmp_path / "voice.wav"
    run_ffmpeg(["-f", "lavfi", "-i", "testsrc2=size=640x426", "-frames:v", "1", str(photo)])
    run_ffmpeg(["-f", "lavfi", "-i", "sine=frequency=440:duration=3:sample_rate=48000", str(audio)])

    timeline = Timeline(
        timeline_id="tl_jpeg",
        job_id="job_jpeg",
        tenant_id="t",
        fps=30.0,
        width=320,
        height=180,
        duration_s=3.0,
        tracks=(
            Track(track_id="V1", kind=TrackKind.VIDEO),
            Track(track_id="A1", kind=TrackKind.AUDIO),
        ),
        video_clips=(
            StillClip(
                clip_id="still_1",
                track_id="V1",
                artifact=_ref("art_photo", "image/jpeg"),
                source_in_s=0.0,
                source_out_s=1.5,
                timeline_start_s=0.0,
                visual_intent={"media_kind": "photo"},
            ),
            StillClip(
                clip_id="still_2",
                track_id="V1",
                artifact=_ref("art_photo", "image/jpeg"),
                source_in_s=0.0,
                source_out_s=1.5,
                timeline_start_s=1.5,
                pan_zoom=False,
            ),
        ),
        audio_clips=(
            AudioClip(
                clip_id="a1",
                track_id="A1",
                artifact=_ref("art_voice", "audio/wav"),
                source_in_s=0.0,
                source_out_s=3.0,
                timeline_start_s=0.0,
            ),
        ),
    )
    out = tmp_path / "out.mp4"
    plan = build_render_plan(
        timeline, {"art_photo": photo, "art_voice": audio}, out, preset="proxy"
    )

    execute_plan(plan, timeout_s=60)

    probe = probe_or_raise(out)
    assert probe.has_video
    assert probe.video_duration_s == pytest.approx(3.0, abs=0.2)


def test_mix_compresses_voice_before_loudnorm() -> None:
    """Run job_f47a2531e066: a peaky ElevenLabs narration (-17.9 LUFS in, -0.1 dBFS
    peaks) ended at -16.2 LUFS, outside -14 +/- 2, until it was compressed first."""
    import inspect

    from vp.media import renderer

    source = inspect.getsource(renderer.build_render_plan)
    assert source.index("acompressor=threshold=-18dB:ratio=3") < source.index("loudnorm=I=")
