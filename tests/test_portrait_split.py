"""Portrait panel geometry, narration clock and real rendered pixel proof."""

import subprocess
from pathlib import Path

import pytest

from vp.contracts.base import ArtifactRef
from vp.domain.timeline import AudioClip, CaptionClip, Timeline, Track, TrackKind, VideoClip
from vp.media.ffmpeg import ffmpeg_bin, ffprobe, run_ffmpeg
from vp.media.portrait import presenter_top
from vp.media.renderer import build_render_plan, execute_plan

ROOT = Path(__file__).resolve().parents[1]


def ref(name, media="video/mp4"):
    return ArtifactRef(
        artifact_id=name, tenant_id="t", object_key=name, sha256=(name[0] * 64), media_type=media
    )


def stock_timeline():
    return Timeline(
        timeline_id="split",
        job_id="j",
        tenant_id="t",
        fps=25,
        duration_s=2,
        tracks=(
            Track(track_id="V1", kind=TrackKind.VIDEO),
            Track(track_id="A1", kind=TrackKind.AUDIO),
            Track(track_id="C1", kind=TrackKind.CAPTION),
        ),
        video_clips=(
            VideoClip(
                clip_id="blue",
                track_id="V1",
                artifact=ref("b"),
                source_in_s=0,
                source_out_s=1,
                timeline_start_s=0,
            ),
            VideoClip(
                clip_id="green",
                track_id="V1",
                artifact=ref("c"),
                source_in_s=0,
                source_out_s=1,
                timeline_start_s=1,
            ),
        ),
        audio_clips=(
            AudioClip(
                clip_id="speech",
                track_id="A1",
                artifact=ref("d", "audio/wav"),
                source_in_s=0,
                source_out_s=2,
                timeline_start_s=0,
            ),
        ),
        caption_clips=(
            CaptionClip(
                clip_id="caption",
                track_id="C1",
                language="en",
                text="Presenter and footage",
                timeline_start_s=0,
                timeline_end_s=2,
            ),
        ),
    )


def test_split_retains_narration_clock_and_rejects_missing_stock():
    original = stock_timeline()
    derived = presenter_top(original, ref("a"))
    assert (derived.width, derived.height) == (1080, 1920)
    assert derived.audio_clips == original.audio_clips
    assert original.width == 1920
    top = next(c for c in derived.video_clips if c.panel == "top")
    assert top.source_in_s == top.timeline_start_s == 0
    assert top.source_out_s == original.duration_s
    assert top.crop_fit.mode == "contain"
    assert derived.caption_clips[0].font_size_px >= 96
    gap = original.model_copy(update={"video_clips": original.video_clips[1:]})
    with pytest.raises(ValueError, match="without gaps"):
        presenter_top(gap, ref("a"))
    with pytest.raises(ValueError, match="stock-only"):
        presenter_top(original, ref("b"))


def test_split_render_panels_stock_change_audio_and_captions(tmp_path):
    paths = {}
    for name, color in (("a", "red"), ("b", "blue"), ("c", "lime")):
        path = tmp_path / f"{name}.mp4"
        run_ffmpeg(
            [
                "-f",
                "lavfi",
                "-i",
                f"color={color}:s=640x360:r=25:d=2",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                str(path),
            ]
        )
        paths[name] = path
    paths["d"] = tmp_path / "audio.wav"
    run_ffmpeg(["-f", "lavfi", "-i", "sine=frequency=440:duration=2", str(paths["d"])])
    timeline = presenter_top(stock_timeline(), ref("a"))
    output = tmp_path / "portrait-split.mp4"
    plan = build_render_plan(
        timeline, paths, output, preset="master", font_dir=ROOT / "config/fonts"
    )
    execute_plan(plan)
    probe = ffprobe(output)
    assert (probe.width, probe.height) == (1080, 1920)
    assert probe.has_audio and abs(probe.duration_s - 2) < 0.1
    assert "Presenter and footage" in output.with_suffix(".ass").read_text()

    def pixel(t, y):
        return subprocess.run(
            [
                ffmpeg_bin(),
                "-v",
                "error",
                "-ss",
                str(t),
                "-i",
                str(output),
                "-vf",
                f"crop=2:2:538:{y},scale=1:1",
                "-frames:v",
                "1",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "rgb24",
                "pipe:1",
            ],
            check=True,
            capture_output=True,
        ).stdout

    for t in (0.5, 1.5):
        r, g, b = pixel(t, 480)
        assert r > 180 and g < 50 and b < 50
    r, g, b = pixel(0.5, 1200)
    assert b > 180 and r < 50 and g < 50
    r, g, b = pixel(1.5, 1200)
    assert g > 180 and r < 50 and b < 50
    # White/yellow subtitle glyphs must actually be visible in the bottom panel.
    pixels = subprocess.run(
        [
            ffmpeg_bin(),
            "-v",
            "error",
            "-ss",
            "0.5",
            "-i",
            str(output),
            "-vf",
            "crop=1080:400:0:1520",
            "-frames:v",
            "1",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "pipe:1",
        ],
        check=True,
        capture_output=True,
    ).stdout
    assert (
        sum(
            r > 160 and g > 160
            for r, g, b in zip(pixels[::3], pixels[1::3], pixels[2::3], strict=True)
        )
        > 50
    )


def test_source_in_trims_after_decode_instead_of_earlier_keyframe(tmp_path):
    source = tmp_path / "long-gop.mp4"
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "color=red:s=64x64:r=25:d=1",
            "-f",
            "lavfi",
            "-i",
            "color=blue:s=64x64:r=25:d=1",
            "-filter_complex",
            "[0:v][1:v]concat=n=2:v=1:a=0[v]",
            "-map",
            "[v]",
            "-c:v",
            "libx264",
            "-g",
            "250",
            "-sc_threshold",
            "0",
            str(source),
        ]
    )
    timeline = Timeline(
        timeline_id="source-range",
        job_id="j",
        tenant_id="t",
        fps=25,
        width=128,
        height=128,
        aspect_ratio="1:1",
        duration_s=0.4,
        tracks=(Track(track_id="V1", kind=TrackKind.VIDEO),),
        video_clips=(
            VideoClip(
                clip_id="later-blue-part",
                track_id="V1",
                artifact=ref("a"),
                source_in_s=1.2,
                source_out_s=1.6,
                timeline_start_s=0,
            ),
        ),
    )
    output = tmp_path / "later-part.mp4"
    execute_plan(build_render_plan(timeline, {"a": source}, output, preset="master"))
    rgb = subprocess.run(
        [
            ffmpeg_bin(),
            "-v",
            "error",
            "-i",
            str(output),
            "-vf",
            "scale=1:1",
            "-frames:v",
            "1",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "pipe:1",
        ],
        check=True,
        capture_output=True,
    ).stdout
    assert rgb[2] > 180 and rgb[0] < 50  # requested blue section, not earlier red GOP
