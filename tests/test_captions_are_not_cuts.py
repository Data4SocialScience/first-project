"""A caption that comes or goes over a still photo is not a new picture (test video 2, 31 Dec 2026)."""

from __future__ import annotations

from collections.abc import Sequence
from itertools import pairwise
from pathlib import Path

import pytest

from vp.media.ffmpeg import run_ffmpeg
from vp.media.rhythm import MIN_PACE_RANGE, Rhythm, measure_rhythm, rhythm_checks, rhythm_of

# Test video 2, job_74ace8079920: the pictures of its edit, and the captions that were counted.
LENGTH = 66.85
CUTS = (3.24, 7.2, 11.2, 13.44, 16.08, 18.88, 23.31, 26.11, 28.83, 33.43, 37.39, 40.99, 43.83,
        46.67, 49.67, 55.43, 61.11)  # fmt: skip
CAPTIONS = ((49.7, 51.19), (61.91, 63.91), (63.99, 66.39))
COLOURS = ("0x204060", "0x8a8a80", "0x305030", "0xa07050")


def _film(
    path: Path, cuts: Sequence[float], length: float, texts: Sequence[tuple[float, float]],
    box: str = "x=iw/10:w=iw*4/5:y=ih*0.77:h=ih*0.14",
) -> Path:  # fmt: skip
    """Still pictures with a light plate, as wide and high as a caption, at these times."""
    shots = [round(b * 30) - round(a * 30) for a, b in pairwise((0.0, *cuts, length))]
    inputs = [
        part
        for i, n in enumerate(shots)
        for part in (
            "-f",
            "lavfi",
            "-i",
            f"color={COLOURS[i % 4]}:s=320x180:r=30:d={n / 30 - 0.01:.4f}",
        )
    ]
    plates = "".join(
        f",drawbox={box}:c=0xf0f0f0:t=fill:enable='between(t,{a},{b})'" for a, b in texts
    )
    run_ffmpeg(
        [*inputs, "-filter_complex", f"concat=n={len(shots)}{plates}", "-pix_fmt", "yuv420p",
         str(path)],
        timeout_s=60,
    )  # fmt: skip
    return path


def _pace(rhythm: Rhythm) -> bool:
    return {name: ok for name, ok, _ in rhythm_checks(rhythm)}["pace_changes"]


def test_test_video_2_passes_on_its_own_pictures(tmp_path: Path) -> None:
    counted = rhythm_of((*CUTS, *(end for _, end in CAPTIONS)), LENGTH)
    assert not _pace(counted)  # what stopped it: 1.73 here, 1.72 in the film itself

    seen = measure_rhythm(_film(tmp_path / "film.mp4", CUTS, LENGTH, CAPTIONS), LENGTH)
    assert seen.changes_s == pytest.approx(CUTS, abs=0.06)
    assert seen.pace_range >= MIN_PACE_RANGE and _pace(seen)


def test_captions_do_not_help_a_film_that_is_too_even(tmp_path: Path) -> None:
    cuts = tuple(4.0 * n for n in range(1, 12))
    texts = [(4 * n + 1.0, 4 * n + 2.5) for n in range(6, 9)]
    counted = rhythm_of((*cuts, *(t for text in texts for t in text)), 48.0)
    assert _pace(counted)  # counting captions would let it through

    seen = measure_rhythm(_film(tmp_path / "film.mp4", cuts, 48.0, texts), 48.0)
    assert seen.changes_s == pytest.approx(cuts, abs=0.06)
    assert seen.pace_range < MIN_PACE_RANGE and not _pace(seen)


def test_a_caption_does_not_hide_a_picture_that_stands_too_long(tmp_path: Path) -> None:
    film = _film(tmp_path / "film.mp4", (3.0,), 13.0, [(5.0, 8.0)])
    passed = {name: ok for name, ok, _ in rhythm_checks(measure_rhythm(film, 13.0))}
    assert not passed["longest_unchanged"]


def test_a_large_opening_text_that_leaves_is_not_the_first_new_picture(tmp_path: Path) -> None:
    box = "x=iw*0.51:w=iw*0.46:y=ih*0.12:h=ih*0.49"
    film = _film(tmp_path / "film.mp4", (5.0,), 9.0, [(0.0, 2.6)], box)
    seen = measure_rhythm(film, 9.0)
    assert seen.first_change_s == pytest.approx(5.0, abs=0.06)
    assert not {name: ok for name, ok, _ in rhythm_checks(seen)}["opening_change"]


def test_a_window_in_a_narrow_band_still_counts(tmp_path: Path) -> None:
    upper = "x=0:w=iw:y=0:h=ih*0.28"
    film = _film(tmp_path / "film.mp4", (3.0,), 9.0, [(6.0, 9.0)], upper)
    assert measure_rhythm(film, 9.0, cuts_s=(0.0, 3.0, 6.0)).changes_s == pytest.approx((3.0, 6.0))
    # The edit alone adds nothing: at 4.5 s it names a change that is not in the film.
    assert measure_rhythm(film, 9.0, cuts_s=(3.0, 4.5)).changes_s == pytest.approx((3.0,))
