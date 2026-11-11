"""Rendered AAC must meet the true-peak limit after encoding."""

from __future__ import annotations

import math
import re
import struct
import wave
from pathlib import Path

from vp.contracts.base import ArtifactRef
from vp.domain.timeline import AudioClip, Timeline, Track, TrackKind, VideoClip
from vp.media.ffmpeg import run_ffmpeg
from vp.media.renderer import build_render_plan, execute_plan


def _write_transient_wav(path: Path, *, duration_s: float = 4.0, sample_rate: int = 48_000) -> None:
    frames = int(duration_s * sample_rate)
    burst_period = sample_rate // 4
    burst_frames = int(0.008 * sample_rate)
    pcm = bytearray()
    for i in range(frames):
        t = i / sample_rate
        sample = 0.025 * math.sin(2 * math.pi * 440 * t)
        if i % burst_period < burst_frames:
            sample += 0.94 * math.sin(2 * math.pi * 12_000 * t)
        value = max(-1.0, min(1.0, sample))
        pcm.extend(struct.pack("<hh", int(value * 32767), int(value * 32767)))

    with wave.open(str(path), "wb") as output:
        output.setnchannels(2)
        output.setsampwidth(2)
        output.setframerate(sample_rate)
        output.writeframes(pcm)


def test_encoded_render_true_peak_stays_under_qc_limit(tmp_path: Path) -> None:
    duration_s = 4.0
    video = tmp_path / "video.mp4"
    audio = tmp_path / "transients.wav"
    output = tmp_path / "limited.mp4"
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            f"color=c=black:s=320x180:r=25:d={duration_s}",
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
    _write_transient_wav(audio, duration_s=duration_s)

    video_ref = ArtifactRef(
        artifact_id="art_video",
        tenant_id="tenant_test",
        object_key="tenant_test/video.mp4",
        sha256="a" * 64,
        media_type="video/mp4",
    )
    audio_ref = ArtifactRef(
        artifact_id="art_audio",
        tenant_id="tenant_test",
        object_key="tenant_test/transients.wav",
        sha256="b" * 64,
        media_type="audio/wav",
    )
    timeline = Timeline(
        timeline_id="tl_peak_test",
        job_id="job_peak_test",
        tenant_id="tenant_test",
        fps=25.0,
        width=320,
        height=180,
        tracks=(
            Track(track_id="V1", kind=TrackKind.VIDEO),
            Track(track_id="A1", kind=TrackKind.AUDIO),
        ),
        video_clips=(
            VideoClip(
                clip_id="video_clip",
                track_id="V1",
                artifact=video_ref,
                source_in_s=0.0,
                source_out_s=duration_s,
                timeline_start_s=0.0,
            ),
        ),
        audio_clips=(
            AudioClip(
                clip_id="audio_clip",
                track_id="A1",
                artifact=audio_ref,
                source_in_s=0.0,
                source_out_s=duration_s,
                timeline_start_s=0.0,
            ),
        ),
        duration_s=duration_s,
    )

    plan = build_render_plan(
        timeline,
        {"art_video": video, "art_audio": audio},
        output,
        preset="proxy",
    )
    filter_graph = plan.args[plan.args.index("-filter_complex") + 1]
    assert "alimiter=" in filter_graph
    execute_plan(plan, timeout_s=120)

    report = run_ffmpeg(
        ["-loglevel", "info", "-i", str(output), "-af", "ebur128=peak=true", "-f", "null", "-"],
        timeout_s=120,
        full_stderr=True,
    )
    match = re.search(r"True peak:\s*Peak:\s*(-?[\d.]+)\s*dBFS", report)
    if match is None:
        peaks = re.findall(r"Peak:\s*(-?[\d.]+)\s*dBFS", report)
        assert peaks, f"ebur128 true-peak measurement missing from FFmpeg output:\n{report}"
        measured_peak = float(peaks[-1])
    else:
        measured_peak = float(match.group(1))

    assert measured_peak <= -0.5, f"encoded output peak {measured_peak:.2f} dBFS exceeds QC limit"
