"""Still frames from exactly the seconds of a clip that will be shown."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from vp.media.ffmpeg import run_ffmpeg
from vp.observability import get_logger

_logger = get_logger("vp.visuals.frames")

# Start, middle and end of the shot. Something that enters late is seen by the last frame.
POSITIONS = (0.08, 0.5, 0.92)
FRAME_WIDTH = 768

# Measured on 466 real previews on 30 December 2026. Eleven were nearly black: server rooms with a
# few lamps, thin lines on black, empty pictures. A drone at night, a lit bridge and a man in a
# spotlight are clearly brighter.
_LIGHT = 50  # of 255: darker than this looks black on a phone
_LEAST_LIGHT = 0.04  # share of the picture that is lighter
_LEAST_DETAIL = 10.0  # the strongest edges of the picture; a plain wall of colour has about 1

# Libraries hold one film under several numbers, also from different makers. Measured on 456 real
# previews on 1 January 2027 (103,740 pairs): the same film 1.0, other seconds of the same filming
# from 0.84, and two different things on white up to 0.83.
_ONE_FILMING = 0.88
_COARSE = (16, 9)
_PLAIN = 8.0  # of 255: a picture with less contrast is like every other plain one

Box = tuple[int, int, int, int]  # x, y, width, height in the source picture


def screen_crop(aspect_ratio: str) -> str:
    """The part of a picture that is left when it fills the screen, as an ffmpeg filter."""
    match = re.fullmatch(r"(\d+):(\d+)", aspect_ratio.strip())
    if not match:
        return ""
    w, h = match.groups()
    return f"crop='min(iw,ih*{w}/{h})':'min(ih,iw*{h}/{w})',"


def nearly_black(picture: bytes) -> bool:
    """Hardly anything to see on a phone. No fault: a night sky measures like a dark room."""
    grey = _grey(picture)
    return grey is not None and float((grey > _LIGHT).mean()) < _LEAST_LIGHT


def shows_nothing(picture: bytes) -> bool:
    """One plain colour, black as well. What cannot be read or measured is not judged."""
    grey = _grey(picture)
    if grey is None:
        return False
    import cv2
    import numpy as np

    across, down = (cv2.Sobel(grey, cv2.CV_32F, x, 1 - x) / 4 for x in (1, 0))
    return float(np.percentile(np.hypot(across, down), 99)) < _LEAST_DETAIL


def same_picture(one: bytes, other: bytes) -> bool:
    """The same film, or another moment of it. What cannot be measured counts as different."""
    first, second = _coarse(one), _coarse(other)
    if first is None or second is None:
        return False
    return float((first * second).mean()) >= _ONE_FILMING


def close_look(picture: bytes) -> tuple[bytes, ...]:
    """A picture whole and large, then its left and its right part enlarged, for a look at hands.

    The parts overlap, so that a hand in the middle is whole in one of them. The sizes are those of
    the trial of 2 January 2027. Nothing for what cannot be read.
    """
    import cv2
    import numpy as np

    whole = cv2.imdecode(np.frombuffer(picture, np.uint8), cv2.IMREAD_COLOR) if picture else None
    if whole is None:
        return ()
    width = whole.shape[1]
    left, right = whole[:, : round(width * 0.6)], whole[:, round(width * 0.4) :]
    views = []
    for part, wide in ((whole, 1024), (left, 768), (right, 768)):
        size = (wide, round(wide * part.shape[0] / part.shape[1]))
        small = cv2.resize(part, size, interpolation=cv2.INTER_AREA)
        done, jpeg = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 92])
        if not done:
            return ()
        views.append(jpeg.tobytes())
    return tuple(views)


@lru_cache(maxsize=512)
def _coarse(picture: bytes) -> Any:
    """Only the light and dark parts, without brightness and contrast. None for a plain picture."""
    grey = _grey(picture)
    if grey is None:
        return None
    import cv2

    small = cv2.resize(grey, _COARSE, interpolation=cv2.INTER_AREA).astype("float32")
    spread = float(small.std())
    return (small - small.mean()) / spread if spread >= _PLAIN else None


def _grey(picture: bytes) -> Any:
    """The picture in grey, always equally wide. None if it cannot be read."""
    try:  # loaded late, so a broken package stops no video
        import cv2
        import numpy as np

        grey: Any = cv2.imdecode(np.frombuffer(picture, np.uint8), cv2.IMREAD_GRAYSCALE)
        if grey is None:
            return None
        height, width = grey.shape
        size = (320, max(2, round(320 * height / width)))
        return cv2.resize(grey, size, interpolation=cv2.INTER_AREA)
    except Exception as exc:
        _logger.warning("frames.not_measured", error=str(exc))
        return None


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
