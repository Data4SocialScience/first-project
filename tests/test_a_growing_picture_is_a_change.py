"""The picture beside the speaking person grows to the whole screen: a new picture without a cut.

A free rehearsal of 2 January 2027 was stopped by the pace check because of it, after the step in
which a real film pays for the lips.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from vp.domain.timeline import Moment
from vp.media import paint
from vp.media.ffmpeg import run_ffmpeg
from vp.media.rhythm import _GROWS_S, MAX_UNCHANGED_S, growing_pictures, measure_rhythm

RATE, LENGTH = 25, 14.0
FIRST, BESIDE, GROWN = 2.0, 6.0, 8.5  # the person comes, moves to the side, is gone


def _film(path: Path, *, grows: bool) -> Path:
    """The person and the next picture have nearly the same colours: nothing else shows the change."""
    high, wide = 180, 320
    other = np.full((high, wide, 3), (20, 20, 90), np.uint8)
    person = np.full((high, wide, 3), 188, np.uint8)
    person[40:170, 130:190] = 172
    after = np.full((high, wide, 3), 131, np.uint8)
    after[60:120, 40:280] = 142
    moment = Moment(kind="beside", look="right", pictures_at_s=(GROWN + 0.04,))
    scene = paint._Scene(moment, (0.5, 0.0, 0.5, 1.0), False, wide / 1920, "en", GROWN - BESIDE)
    scene.film, scene.pictures = person, [after]
    half = paint._beside(scene, GROWN - BESIDE - _GROWS_S)
    frames = []
    for n in range(round(LENGTH * RATE)):
        t = n / RATE
        if t < FIRST:
            frames.append(other)
        elif t < BESIDE:
            frames.append(person)
        elif t < GROWN and (grows or t < GROWN - _GROWS_S):
            frames.append(paint._beside(scene, t - BESIDE))
        else:
            frames.append(after if grows else half)
    raw = path.with_suffix(".bgr")
    raw.write_bytes(np.stack(frames).tobytes())
    run_ffmpeg(
        ["-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{wide}x{high}", "-r", str(RATE),
         "-i", str(raw), "-pix_fmt", "yuv420p", str(path)],
        timeout_s=60,
    )  # fmt: skip
    return path


def test_a_picture_that_grows_to_the_whole_screen_is_seen(tmp_path: Path) -> None:
    film = _film(tmp_path / "film.mp4", grows=True)
    assert measure_rhythm(film, LENGTH).longest_unchanged_s > MAX_UNCHANGED_S  # what stopped it
    seen = measure_rhythm(film, LENGTH, grown_s=[GROWN])
    assert seen.changes_s == pytest.approx((FIRST, GROWN), abs=0.06)


def test_it_counts_only_if_the_film_really_shows_it(tmp_path: Path) -> None:
    film = _film(tmp_path / "film.mp4", grows=False)
    seen = measure_rhythm(film, LENGTH, grown_s=[GROWN])
    assert seen == measure_rhythm(film, LENGTH)
    assert all(abs(change - GROWN) > 1.0 for change in seen.changes_s)


def test_the_moments_come_from_the_edit() -> None:
    def scene(kind: str, **more: object) -> dict[str, object]:
        return {"timeline_end_s": 8.5, "spec": {"moment": {"kind": kind, **more}}}

    shown = [scene("beside", pictures_at_s=[8.54])]
    others = [scene("beside", lines=["x"]), scene("swing", pictures_at_s=[1, 2]), {"spec": None}]
    assert growing_pictures({"graphics_clips": [*shown, *others]}) == [8.5]
    assert growing_pictures({}) == []
    assert _GROWS_S == paint.LEAVE_S
