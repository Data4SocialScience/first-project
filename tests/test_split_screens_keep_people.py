"""A split screen never cuts away the person; when in doubt the clips follow each other."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest
from tests.test_editing_repairs import _ref
from tests.test_people_stay_in_view import WIDE, _face, _film

from vp import framing
from vp.domain.timeline import Timeline, Track, TrackKind, VideoClip, WindowSlot
from vp.framing import Seen, _keeps_the_person, _without_bad_splits, with_people_in_view
from vp.media.ffmpeg import run_ffmpeg
from vp.media.people import Face, FaceFinderError
from vp.media.renderer import build_render_plan, execute_plan


def _split(*, tall: bool = False, count: int = 2, names: tuple[str, ...] = ("a", "b")) -> Timeline:
    """`count` clips side by side; each later one joins a second after the one before."""
    names = names if count == 2 else tuple("abcde"[:count])
    width, height = (1080, 1920) if tall else (1920, 1080)
    return Timeline(
        timeline_id="tl", job_id="j", tenant_id="t", width=width, height=height,
        aspect_ratio="9:16" if tall else "16:9", duration_s=3.0,
        tracks=tuple(
            Track(track_id=f"W{n}" if n else "V1", kind=TrackKind.VIDEO) for n in range(count)
        ),
        video_clips=tuple(
            VideoClip(
                clip_id=name, track_id=f"W{n}" if n else "V1", artifact=_ref(name, "video/mp4"),
                source_in_s=0.0, source_out_s=3.0 - 0.5 * n, timeline_start_s=0.5 * n,
                window=WindowSlot(group="g", index=n, count=count),
                visual_intent={"recipe": f"windows_{count}", "window": {"index": n}},
            )
            for n, name in enumerate(names)
        ),
    )  # fmt: skip


def _stays(timeline: Timeline, *faces: tuple[Face, ...]) -> bool:
    clips = timeline.video_clips
    seen = {c.clip_id: Seen(WIDE, f) for c, f in zip(clips, faces, strict=True)}
    return all(c.window is not None for c in _without_bad_splits(timeline, seen).video_clips)


def test_two_people_who_stay_whole_may_stand_side_by_side() -> None:
    assert _stays(_split(), (_face(0.5),), (_face(0.55),))
    # The part of a later clip follows its person; the first clip is a full picture before.
    assert _stays(_split(), (_face(0.5),), (_face(0.9),))
    assert not _stays(_split(), (_face(0.9),), (_face(0.5),))


@pytest.mark.parametrize("tall", [False, True])
def test_without_a_sure_person_there_is_no_split_screen(tall: bool) -> None:
    # Test video 1, 0:39: a person in a field, seen from the side. No sure face was found, and the
    # split screen showed an arm and grass.
    person, from_behind = (_face(0.5),), (_face(0.05, sure=0.65),)
    assert _stays(_split(tall=tall), person, person)
    assert not _stays(_split(tall=tall), person, ())
    assert not _stays(_split(tall=tall), (), person)
    assert not _stays(_split(tall=tall), person, from_behind)


def test_the_most_important_face_counts_at_every_moment() -> None:
    speaker, far_away = _face(0.5, size=0.12), _face(0.03, size=0.03, sure=0.75)
    assert _stays(_split(), (speaker, far_away), (speaker,))
    walks_out = Face(2.5, 0.0, 0.3, 0.1, 0.18, 0.95)
    assert not _stays(_split(), (speaker, walks_out), (speaker,))


def test_windows_with_the_shape_of_the_clip_lose_nothing() -> None:
    assert _stays(_split(count=4), (), (), (), ())
    assert not _stays(_split(count=3), (), (), ())


def test_a_clip_that_was_not_looked_at_ends_the_split_screen() -> None:
    assert all(c.window is None for c in _without_bad_splits(_split(), {}).video_clips)


@pytest.mark.parametrize("tall", [False, True])
def test_in_an_upright_film_the_first_clip_is_also_checked_alone(tall: bool) -> None:
    # Two people far apart: the window holds both, the upright full picture before it does not.
    timeline = _split(tall=True)
    first = timeline.video_clips[0]
    left = Seen(WIDE, (_face(0.34, size=0.1),))
    view = first.model_copy(
        update={"crop_fit": first.crop_fit.model_copy(update={"rect": (0.25, 0.0, 0.63, 1.0)})}
    )
    assert not _keeps_the_person(view, left, timeline)
    assert _keeps_the_person(
        framing._in_view(first, left, timeline, (0, 0, 1, 0.5)), left, timeline
    )


# --- the finished film ------------------------------------------------------------------


@pytest.fixture(scope="module")
def media(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """Drawn people: two about in the middle, `side` at the edge of the picture."""
    folder = tmp_path_factory.mktemp("split")
    films = {name: folder / f"{name}.mp4" for name in ("middle", "other", "side")}
    _film(films["middle"], 480)
    _film(films["other"], 520)
    _film(films["side"], 90)
    return films


def _picture(film: Path, at_s: float) -> np.ndarray:
    still = film.with_name(f"{film.stem}_{at_s}.png")
    run_ffmpeg(["-ss", str(at_s), "-i", str(film), "-frames:v", "1", "-s", "160x90", str(still)])
    return cv2.imdecode(np.frombuffer(still.read_bytes(), np.uint8), cv2.IMREAD_COLOR).astype(float)


def _made(media: dict[str, Path], names: tuple[str, ...]) -> Timeline:
    def read(aid: str) -> bytes:
        return media[aid].read_bytes()

    return with_people_in_view(_split(names=names), read, lambda _: ".mp4")


def test_a_wide_split_screen_shows_the_person_at_the_side(media: dict[str, Path]) -> None:
    first, second = _made(media, ("middle", "side")).video_clips
    assert first.window and second.window and first.crop_fit.rect is None
    assert second.crop_fit.rect is not None and second.crop_fit.rect[0] < 0.05


def test_the_same_pictures_follow_each_other_at_the_same_moments(
    media: dict[str, Path], tmp_path: Path
) -> None:
    before = _split(names=("side", "middle"))
    after = _made(media, ("side", "middle"))
    assert [c.window for c in after.video_clips] == [None, None]
    assert [c.visual_intent for c in after.video_clips] == [{"recipe": "full"}] * 2
    for old, new in zip(before.video_clips, after.video_clips, strict=True):
        assert (old.timeline_start_s, old.source_out_s) == (new.timeline_start_s, new.source_out_s)
    out = tmp_path / "out.mp4"
    execute_plan(build_render_plan(after, media, out, preset="proxy"))
    shown = _picture(out, 2.0)
    right, wrong = (np.abs(shown - _picture(media[n], 1.0)).mean() for n in ("middle", "side"))
    assert right < 2 < 6 < wrong


def test_without_the_face_finder_there_is_no_split_screen(
    media: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken() -> None:
        raise FaceFinderError("not installed")

    monkeypatch.setattr(framing, "check_ready", broken)
    after = _made(media, ("middle", "other"))
    assert all(c.window is None for c in after.video_clips) and "not installed" in after.notes


def test_the_face_finder_can_be_started_by_several_threads_at_once() -> None:
    code = (
        "from concurrent.futures import ThreadPoolExecutor as P\n"
        "from vp.media.people import _tools\n"
        "assert len(list(P(4).map(lambda _: _tools(), range(4)))) == 4"
    )
    runs = [subprocess.Popen([sys.executable, "-c", code]) for _ in range(3)]
    assert [run.wait(timeout=120) for run in runs] == [0, 0, 0]
