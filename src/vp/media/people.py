"""Where faces are in the seconds of a clip that are shown. Free, on this computer.

BlazeFace from Google's MediaPipe (Apache-2.0, `config/models`) run by OpenCV. It was made for
a face close to a phone, so each picture is looked at through several overlapping windows; then
small faces, side views and many heads from behind are found too. Tried on 54 pictures of test
video 1 (30 December 2026). OpenCV's own older finder saw faces in hands and walls.

For every caller:
* It says where a face may be. It recognises nobody, and nothing about a face is stored.
* `Face.maybe` marks the unsure ones: often a head from behind, sometimes only a pattern. A drawn
  figure can look like a sure face. "No face" is no proof that nobody is there.
* `FaceFinderError` means it could not look. Go on without it and say so; never stop a video.
"""

from __future__ import annotations

import math
import subprocess
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import Any

from vp.media.ffmpeg import ffmpeg_bin

MODEL = (
    Path(__file__).resolve().parents[3] / "config" / "models" / "face_detection_short_range.tflite"
)
SURE = 0.6  # below this the model sees faces in patterns
CERTAIN = 0.7
LONG_SIDE = 960
PICTURES_AT_ONCE = 3
_NET = 128
STILLS = (".jpg", ".jpeg", ".png", ".webp")
PLAIN = 12  # of 255: a smaller difference from the ground is not seen as something


class FaceFinderError(Exception):
    """The finder is not installed or broken, or this picture cannot be read."""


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

    @property
    def maybe(self) -> bool:
        return self.sure < CERTAIN


_LOADING = Lock()  # OpenCV fails now and then when several threads load a model at once


@lru_cache(maxsize=1)
def _tools() -> tuple[Any, Any, Any, Any]:
    """OpenCV, numpy, the model and its places. Loaded late, so a broken package stops no video."""
    try:
        import cv2
        import numpy as np

        with _LOADING:
            net = cv2.dnn.readNetFromTFLite(str(MODEL))
    except Exception as exc:  # a missing package or file, or a damaged one
        raise FaceFinderError(f"The face finder does not start: {exc}") from exc
    # A guess for each of 896 fixed places: two on a grid of 16, six on a grid of 8.
    places = [
        ((x + 0.5) / n, (y + 0.5) / n)
        for n, guesses in ((16, 2), (8, 6))
        for y in range(n)
        for x in range(n)
        for _ in range(guesses)
    ]
    return cv2, np, net, np.array(places)


def check_ready() -> None:
    """Raise `FaceFinderError` when no picture can be looked at on this computer."""
    _tools()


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
    cv2, np, net, places = _tools()
    height, width = picture.shape[:2]
    seen: list[tuple[float, float, float, float, float]] = []
    for x, y, side in _windows(width, height):
        window = cv2.resize(
            picture[y : y + side, x : x + side], (_NET, _NET), interpolation=cv2.INTER_AREA
        )
        try:
            net.setInput(
                cv2.dnn.blobFromImage(window, 1 / 127.5, (_NET, _NET), (127.5,) * 3, swapRB=True)
            )
            scores, boxes = net.forward(("classificators", "regressors"))
        except cv2.error as exc:
            raise FaceFinderError(f"The face model failed: {exc}") from exc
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


Light = tuple[tuple[float, ...], ...]  # rows of a small picture: how bright, 0 black to 1 white


def faces_shown(
    media: Path, start_s: float, length_s: float
) -> tuple[float, list[Face], tuple[Light, ...]]:
    """Width / height of the source; its faces near the start, middle and end of the shot; and how
    bright it is there."""
    still = media.suffix.lower() in STILLS
    # Something that enters late is seen by the last one. A long shot is looked at more often.
    count = 1 if still else max(3, math.ceil(length_s / 2.5) + 1)
    times = [0.0 if still else length_s * (0.06 + 0.88 * n / (count - 1)) for n in range(count)]
    found: list[Face] = []
    light: list[Light] = []
    shape = 0.0
    with ThreadPoolExecutor(PICTURES_AT_ONCE) as pool:  # reading them takes most of the time
        pictures = pool.map(lambda at: _picture(media, None if still else start_s + at), times)
        for at, picture in zip(times, pictures, strict=True):
            if picture is not None:  # nothing comes after the end of a file
                shape = picture.shape[1] / picture.shape[0]
                found += faces_in(picture, at)
                light.append(_light(picture))
    if not shape:
        raise FaceFinderError(f"no picture in {media.name}")
    return shape, found, tuple(light)


def share_in_use(media: Path, start_s: float, length_s: float) -> float:
    """How much of the picture is something else than one plain colour, 0 to 1.

    A card with one small word has next to nothing. A film counts by its fuller moment."""
    still = media.suffix.lower() in STILLS
    shares = []
    for at in (None,) if still else (start_s + 0.25 * length_s, start_s + 0.75 * length_s):
        picture = _picture(media, at)
        if picture is not None:
            shares.append(_in_use(picture))
    if not shares:
        raise FaceFinderError(f"no picture in {media.name}")
    return max(shares)


def _in_use(picture: Any) -> float:
    cv2, np, *_ = _tools()
    small = cv2.resize(picture, (160, 90), interpolation=cv2.INTER_AREA).astype(np.int16)
    ground = np.median(small.reshape(-1, 3), axis=0)
    return float((np.abs(small - ground).max(axis=2) > PLAIN).mean())


def busiest_part(
    media: Path, at_s: float | None, keep: tuple[float, float] | None
) -> tuple[float, float, float, float] | None:
    """The one place with the most detail, as shares (x, y, width, height). None if the detail is
    spread over the picture: then nobody would know why a circle is drawn there."""
    cv2, np, *_ = _tools()
    picture = _picture(media, None if media.suffix.lower() in STILLS else at_s)
    if picture is None:
        return None
    grey = cv2.cvtColor(cv2.resize(picture, (320, 180)), cv2.COLOR_BGR2GRAY)
    detail = cv2.GaussianBlur(np.abs(cv2.Laplacian(grey, cv2.CV_32F)), (0, 0), 9)
    if keep is not None:
        detail[:, : int(keep[0] * 320)] = 0
        detail[:, int(keep[1] * 320) :] = 0
    dense = (detail > 0.55 * detail.max()).astype(np.uint8)
    count, _, boxes, _ = cv2.connectedComponentsWithStats(dense)
    if count < 2:
        return None
    x, y, w, h, area = max(boxes[1:].tolist(), key=lambda b: b[4])
    if area < 0.6 * int(dense.sum()) or w * h > 0.25 * 320 * 180 or w < 16 or h < 9:
        return None
    return x / 320, y / 180, w / 320, h / 180


def _light(picture: Any) -> Light:
    cv2, np, *_ = _tools()
    small = cv2.resize(picture, (32, 18), interpolation=cv2.INTER_AREA)
    rows = (small / 255.0) ** 2.2 @ np.array([0.0722, 0.7152, 0.2126])
    return tuple(tuple(round(float(value), 4) for value in row) for row in rows)


def _picture(media: Path, at_s: float | None) -> Any:
    """One picture as it is seen, so a film from a phone held upright is upright here too."""
    cv2, np, *_ = _tools()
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
