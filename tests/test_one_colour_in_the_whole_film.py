"""The same colour looks the same in every picture, whatever kind of file it came from.

The label of a film (which colours its numbers mean) came from its first picture. A film with many
clips is made in parts, and each part took the label of its own first picture.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
import pytest

from test_render_jpeg_still import _ref, pytestmark  # noqa: F401
from vp.domain.timeline import AudioClip, StillClip, Timeline, Track, TrackKind, VideoClip
from vp.media import renderer
from vp.media.ffmpeg import ffmpeg_bin, ffprobe_bin, run_ffmpeg
from vp.media.renderer import build_render_plan, execute_plan

RED = (200, 50, 40)
KINDS = {"png": "image/png", "jpg": "image/jpeg", "mp4": "video/mp4"}


def _film(folder: Path, order: list[str]) -> Path:
    red = f"color=c=0x{bytes(RED).hex()}:s=320x180:r=30:d=2"
    media = {k: folder / f"red.{k}" for k in KINDS} | {"wav": folder / "voice.wav"}
    for kind in ("png", "jpg"):
        run_ffmpeg(["-f", "lavfi", "-i", red, "-frames:v", "1", "-q:v", "1", str(media[kind])])
    run_ffmpeg(["-f", "lavfi", "-i", red, "-vf", "scale=out_color_matrix=bt709:out_range=tv",
                "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_range", "tv", "-crf", "8",
                str(media["mp4"])])  # fmt: skip
    run_ffmpeg(["-f", "lavfi", "-i", f"sine=f=300:d={len(order)}", str(media["wav"])])
    clips = tuple(
        (VideoClip if kind == "mp4" else StillClip)(
            clip_id=f"c{n}", track_id="V1", artifact=_ref(kind, KINDS[kind]),
            source_in_s=0, source_out_s=1, timeline_start_s=n,
        )
        for n, kind in enumerate(order)
    )  # fmt: skip
    timeline = Timeline(
        timeline_id="tl", job_id="job", tenant_id="t", fps=30, width=320, height=180,
        duration_s=len(order), video_clips=clips,
        tracks=(Track(track_id="V1", kind=TrackKind.VIDEO),
                Track(track_id="A1", kind=TrackKind.AUDIO)),
        audio_clips=(AudioClip(clip_id="a", track_id="A1", artifact=_ref("wav", "audio/wav"),
                               source_in_s=0, source_out_s=len(order), timeline_start_s=0),),
    )  # fmt: skip
    out = folder / "film.mp4"
    execute_plan(build_render_plan(timeline, media, out, preset="master"), timeout_s=120)
    return out


def _seen(film: Path, seconds: int) -> list[tuple[int, ...]]:
    """The colour a player shows in the middle of each second, by the label of the film."""
    raw = subprocess.run(
        [ffmpeg_bin(), "-v", "error", "-i", str(film), "-vf",
         "select='eq(mod(n,30),15)',scale=8:8:in_color_matrix=bt709,format=rgb24",
         "-fps_mode", "passthrough", "-f", "rawvideo", "-"],
        capture_output=True, check=True,
    ).stdout  # fmt: skip
    pictures = np.frombuffer(raw, np.uint8).reshape(seconds, -1, 3)
    return [tuple(int(v) for v in p.mean(axis=0).round()) for p in pictures]


@pytest.mark.parametrize("per_part", [99, 2])
@pytest.mark.parametrize("first", ["png", "jpg", "mp4"])
def test_every_picture_has_its_own_colours(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, first: str, per_part: int
) -> None:
    monkeypatch.setattr(renderer, "MOST_CLIPS_AT_ONCE", per_part)
    monkeypatch.setattr(renderer, "CLIPS_PER_PART", per_part)
    order = [first, "mp4", "mp4", "png", "jpg", "mp4", "png", "jpg"]
    film = _film(tmp_path, order)
    stream = json.loads(
        subprocess.run(
            [ffprobe_bin(), "-v", "error", "-select_streams", "v:0", "-show_streams", "-of",
             "json", str(film)], capture_output=True, check=True,
        ).stdout
    )["streams"][0]  # fmt: skip
    colours = _seen(film, len(order))
    print(first, per_part, stream["pix_fmt"], stream.get("color_space"), colours)
    assert (stream["pix_fmt"], stream["color_range"]) == ("yuv420p", "tv")
    assert stream["color_space"] == stream["color_primaries"] == "bt709"
    assert stream["color_transfer"] == "bt709"
    assert all(abs(a - b) <= 8 for colour in colours for a, b in zip(colour, RED, strict=True))
