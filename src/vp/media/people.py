"""Where faces are in the seconds of a clip that are shown. Free, on this computer.

BlazeFace from Google's MediaPipe (Apache-2.0, `config/models`) run by OpenCV. It was made for
a face close to a phone, so each picture is looked at through several overlapping windows; then
small faces, side views and many heads from behind are found too. Tried on 54 pictures of test
video 1 (30 December 2026). OpenCV's own older finder saw faces in hands and walls.
"""

from __future__ import annotations

import math
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from vp.media.ffmpeg import FFmpegError, ffmpeg_bin

MODEL = (
    Path(__file__).resolve().parents[3] / "config" / "models" / "face_detection_short_range.tflite"
)
SURE = 0.6  # below this the model sees faces in patterns
LONG_SIDE = 960
_NET = 128


@dataclass(frozen=True)
class Face:
    """One face at one moment. Place and size are shares of the whole source picture."""

    at_s: float  # after the first shown second
    x: float
    y: float
    w: float
    h: float
    sure: float

    @property
    def middle(self) -> tuple[float, float]:
        return self.x + self.w / 2, self.y + self.h / 2


@lru_cache(maxsize=1)
def _model() -> tuple[Any, Any]:
    if not MODEL.is_file():
        raise FileNotFoundError(f"The face model is missing: {MODEL}")
    # A guess for each of 896 fixed places: two on a grid of 16, six on a grid of 8.
    places = [
        ((x + 0.5) / n, (y + 0.5) / n)
        for n, guesses in ((16, 2), (8, 6))
        for y in range(n)
        for x in range(n)
        for _ in range(guesses)
    ]
    return cv2.dnn.readNetFromTFLite(str(MODEL)), np.array(places)


def _windows(width: int, height: int) -> list[tuple[int, int, int]]:
    """x, y and side of the squares to look through: the full short side, then half of it."""
    found = []
    for side in (min(width, height), min(width, height) // 2):
        step = side // 2
        across = sorted({*range(0, width - side, step), width - side})
        down = sorted({*range(0, height - side, step), height - side})
        found += [(x, y, side) for y in down for x in across]
    return found


def faces_in(picture: Any, at_s: float = 0.0) -> list[Face]:
    """The faces of one picture (rows, columns, BGR), the surest first."""
    net, places = _model()
    height, width = picture.shape[:2]
    seen: list[tuple[float, float, float, float, float]] = []
    for x, y, side in _windows(width, height):
        window = cv2.resize(
            picture[y : y + side, x : x + side], (_NET, _NET), interpolation=cv2.INTER_AREA
        )
        net.setInput(cv2.dnn.blobFromImage(window, 1 / 127.5, (_NET, _NET), (127.5,) * 3, swapRB=True))
        scores, boxes = net.forward(("classificators", "regressors"))
        sure = 1 / (1 + np.exp(-np.clip(scores[0, :, 0], -50, 50)))
        for n in np.flatnonzero(sure >= SURE):
            w, h = boxes[0, n, 2:4] / _NET * side
            middle_x, middle_y = (places[n] + boxes[0, n, :2] / _NET) * side
            seen.append((float(sure[n]), x + middle_x - w / 2, y + middle_y - h / 2, w, h))
    kept: list[tuple[float, float, float, float, float]] = []
    for one in sorted(seen, reverse=True):
        if not any(_same(one, other) for other in kept):
            kept.append(one)
    return [
        Face(at_s, float(x / width), float(y / height), float(w / width), float(h / height), sure_)
        for sure_, x, y, w, h in kept
    ]


def _same(a: Sequence[float], b: Sequence[float]) -> bool:
    across = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    down = min(a[2] + a[4], b[2] + b[4]) - max(a[2], b[2])
    return bool(across > 0 and down > 0 and across * down > 0.3 * min(a[3] * a[4], b[3] * b[4]))


def faces_shown(media: Path, start_s: float, length_s: float) -> tuple[float, list[Face]]:
    """(width / height of the source, its faces near the start, middle and end of the shot)."""
    still = media.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")
    # Something that enters late is seen by the last one. A long shot is looked at more often.
    count = 1 if still else max(3, math.ceil(length_s / 2.5) + 1)
    found: list[Face] = []
    shape = 0.0
    for n in range(count):
        at = 0.0 if still else length_s * (0.06 + 0.88 * n / (count - 1))
        picture = _picture(media, None if still else start_s + at)
        if picture is not None:  # nothing comes after the end of a file
            shape = picture.shape[1] / picture.shape[0]
            found += faces_in(picture, at)
    if not shape:
        raise FFmpegError(f"no picture in {media}")
    return shape, found


def _picture(media: Path, at_s: float | None) -> Any:
    """One picture as it is seen, so a film from a phone held upright is upright here too."""
    shot = subprocess.run(
        [
            ffmpeg_bin(), "-v", "error", "-nostdin",
            *([] if at_s is None else ["-ss", f"{at_s:.3f}"]), "-i", str(media),
            "-frames:v", "1", "-vf",
            f"scale={LONG_SIDE}:{LONG_SIDE}:force_original_aspect_ratio=decrease",
            "-c:v", "bmp", "-f", "image2pipe", "-",
        ],
        capture_output=True, timeout=60, check=False,
    )  # fmt: skip
    return cv2.imdecode(np.frombuffer(shot.stdout, np.uint8), 1) if shot.stdout else None
