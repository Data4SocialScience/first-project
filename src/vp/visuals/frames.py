"""Still frames from exactly the seconds of a clip that will be shown."""

from __future__ import annotations

from pathlib import Path

from vp.media.ffmpeg import run_ffmpeg

# Start, middle and end of the shot. Something that enters late is seen by the last frame.
POSITIONS = (0.08, 0.5, 0.92)
FRAME_WIDTH = 768

Box = tuple[int, int, int, int]  # x, y, width, height in the source picture


def shot_frames(
    video: Path, start_s: float, end_s: float, work_dir: Path, *, hide: Box | None = None
) -> tuple[bytes, ...]:
    """Three JPEG frames. `hide` blurs one box, for videos with burned-in captions.

    The box is blurred and not cut off: cutting would also remove what is behind the captions.
    """
    if end_s <= start_s:
        raise ValueError(f"empty shot: {start_s} to {end_s}")
    work_dir.mkdir(parents=True, exist_ok=True)
    scale = f"scale={FRAME_WIDTH}:-2"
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
