"""Still frames from exactly the seconds of a clip that will be shown."""

from __future__ import annotations

import re
from pathlib import Path

from vp.media.ffmpeg import run_ffmpeg

# Start, middle and end of the shot. Something that enters late is seen by the last frame.
POSITIONS = (0.08, 0.5, 0.92)
FRAME_WIDTH = 768

Box = tuple[int, int, int, int]  # x, y, width, height in the source picture


def screen_crop(aspect_ratio: str) -> str:
    """The part of a picture that is left when it fills the screen, as an ffmpeg filter."""
    match = re.fullmatch(r"(\d+):(\d+)", aspect_ratio.strip())
    if not match:
        return ""
    w, h = match.groups()
    return f"crop='min(iw,ih*{w}/{h})':'min(ih,iw*{h}/{w})',"


def shot_frames(
    video: Path,
    start_s: float,
    end_s: float,
    work_dir: Path,
    *,
    hide: Box | None = None,
    aspect_ratio: str = "",
) -> tuple[bytes, ...]:
    """Three JPEG frames. `hide` blurs one box, for videos with burned-in captions.
    `aspect_ratio` cuts them to what the viewer will see of a clip in another shape.

    The box is blurred and not cut off: cutting would also remove what is behind the captions.
    """
    if end_s <= start_s:
        raise ValueError(f"empty shot: {start_s} to {end_s}")
    work_dir.mkdir(parents=True, exist_ok=True)
    scale = f"{screen_crop(aspect_ratio)}scale={FRAME_WIDTH}:-2"
    if hide:
        x, y, w, h = hide
        graph = (
            f"[0:v]split[a][b];[b]crop={w}:{h}:{x}:{y},gblur=sigma=22[c];"
            f"[a][c]overlay={x}:{y},{scale}"
        )
    else:
        graph = f"[0:v]{scale}"
    frames = []
    for number, position in enumerate(POSITIONS):
        at = start_s + (end_s - start_s) * position
        out = work_dir / f"frame_{number}.jpg"
        run_ffmpeg(
            [
                "-ss",
                f"{at:.3f}",
                "-i",
                str(video),
                "-filter_complex",
                graph,
                "-frames:v",
                "1",
                "-q:v",
                "4",
                str(out),
            ]
        )
        frames.append(out.read_bytes())
    return tuple(frames)
