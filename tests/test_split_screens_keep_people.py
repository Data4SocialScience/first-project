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
from vp.domain.timeline import (
    StillClip,
    Timeline,
    Track,
    TrackKind,
    Transform,
    Transition,
    VideoClip,
    WindowSlot,
)
from vp.framing import Seen, _keeps_the_person, _without_bad_splits, with_people_in_view
from vp.media.ffmpeg import run_ffmpeg
from vp.media.people import Face, FaceFinderError
from vp.media.renderer import build_render_plan, execute_plan, window_rects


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
    # The part in a window follows its person, also in the first clip, which is alone before.
    assert _stays(_split(), (_face(0.5),), (_face(0.9),))
    assert _stays(_split(), (_face(0.9),), (_face(0.5),))
    # A face larger than its window stays in no window whole.
    assert not _stays(_split(), (_face(0.5, 0.5, 0.52),), (_face(0.5),))


def test_the_main_thing_is_a_proof_too_and_must_fit_its_window() -> None:
    def stays(keep: tuple[float, float] | None) -> bool:
        timeline = _split()
        seen = {"a": Seen(WIDE, (_face(0.5),)), "b": Seen(WIDE, (), keep)}
        return all(c.window for c in _without_bad_splits(timeline, seen).video_clips)

    assert stays((0.5, 0.9))
    assert stays(None)  # nothing is known about it: it stands whole in its window, see below
    assert not stays((0.05, 0.95))  # too wide for half a screen


def test_three_pictures_that_may_not_stand_together_each_get_their_time() -> None:
    timeline = _split(count=3)
    together = tuple(
        c if not n else c.model_copy(update={"timeline_start_s": 1.0, "source_out_s": 2.0})
        for n, c in enumerate(timeline.video_clips)
    )
    timeline = timeline.model_copy(update={"video_clips": together})
    clips = _without_bad_splits(timeline, {}).video_clips
    assert [(c.window, c.timeline_start_s) for c in clips] == [
        (None, 0.0),
        (None, 1.0),
        (None, 2.0),
    ]
    assert [c.timeline_start_s + c.timeline_duration_s for c in clips] == [1.0, 2.0, 3.0]


def test_the_pictures_of_a_dropped_split_screen_are_ordinary_ones() -> None:
    timeline = _split(count=3)
    after = timeline.video_clips[0].model_copy(
        update={"clip_id": "z", "window": None, "timeline_start_s": 3.0, "source_out_s": 2.0}
    )
    links = (
        Transition(transition_id="tr_0", kind="cut", at_s=0.0),
        Transition(transition_id="tr_3", kind="cut", at_s=3.0, from_clip_id="a", to_clip_id="z"),
    )
    timeline = timeline.model_copy(
        update={
            "video_clips": (*timeline.video_clips, after), "transitions": links, "duration_s": 5.0,
        }
    )  # fmt: skip
    alone = _without_bad_splits(timeline, {})
    assert {c.track_id for c in alone.video_clips} == {"V1"}  # where the edit check looks
    joined = [(t.from_clip_id, t.to_clip_id) for t in alone.transitions]
    assert joined == [(None, None), ("a", "b"), ("b", "c"), ("c", "z")]
    assert all(t.kind == "cut" for t in alone.transitions)


def test_a_still_picture_that_loses_its_split_screen_moves_calmly_in_its_shorter_time() -> None:
    timeline = _split()
    first, second = timeline.video_clips
    photo = StillClip(
        clip_id="a", track_id="V1", artifact=_ref("a", "image/png"), source_in_s=0.0,
        source_out_s=3.0, timeline_start_s=0.0, window=first.window,
        transforms=(Transform(t_s=0, scale=1.3, x=-0.15), Transform(t_s=3.0, scale=1.3, x=0.15)),
    )  # fmt: skip
    second = second.model_copy(update={"timeline_start_s": 2.0, "source_out_s": 1.0})
    timeline = timeline.model_copy(update={"video_clips": (photo, second)})
    begin, end = _without_bad_splits(timeline, {}).video_clips[0].transforms
    assert end.t_s == 2.0 and end.x - begin.x == pytest.approx(0.18)
    assert abs(end.x) <= (end.scale - 1) / 2 + 1e-9  # no edge on the screen


@pytest.mark.parametrize("tall", [False, True])
def test_without_a_sure_person_nothing_is_cut_off_in_a_split_screen(tall: bool) -> None:
    # Test video 1, 0:39: a person in a field, seen from the side. No sure face was found, and the
    # split screen showed an arm and grass. Test video 3, 0:45: a drawing of web pages without any
    # face, and there was no split screen at all. So such a picture is shown whole, or not there.
    person, from_behind = (_face(0.5),), (_face(0.05, sure=0.65),)
    assert _stays(_split(tall=tall), person, person)
    assert not _stays(_split(tall=tall), person, from_behind)
    timeline = _split(tall=tall)
    for faces in ((person, ()), ((), person)):
        seen = {c.clip_id: Seen(WIDE, f) for c, f in zip(timeline.video_clips, faces, strict=True)}
        clips = _without_bad_splits(timeline, seen).video_clips
        for clip in clips:
            assert clip.window is not None
            whole = clip.crop_fit.mode == "blur_fill" and clip.crop_fit.rect is None
            assert whole == (not seen[clip.clip_id].faces)
            assert _keeps_the_person(clip, seen[clip.clip_id], timeline) or not whole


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
    """Drawn people: two about in the middle, `side` at the edge of the picture, and `large` with
    a face that is wider than half a screen."""
    folder = tmp_path_factory.mktemp("split")
    films = {name: folder / f"{name}.mp4" for name in ("middle", "other", "side")}
    _film(films["middle"], 480)
    _film(films["other"], 520)
    _film(films["side"], 90)
    films["large"] = folder / "large.mp4"
    _film(films["large"], 480, y=290, r=290)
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


def test_the_first_picture_is_whole_alone_and_shows_its_person_beside_the_other(
    media: dict[str, Path], tmp_path: Path
) -> None:
    made = _made(media, ("side", "middle"))
    first = made.video_clips[0]
    assert first.window and first.crop_fit.rect is None  # alone: the whole wide picture
    assert first.window.rect is not None and first.window.rect[0] < 0.05
    out = tmp_path / "out.mp4"
    execute_plan(build_render_plan(made, media, out, preset="proxy"))
    side = _picture(media["side"], 1.0)
    assert np.abs(_picture(out, 0.2) - side).mean() < 2
    # Beside the other one: the left part of the picture, with the whole face, in its window.
    x, y, w, h = (v // 12 for v in window_rects(2, 1920, 1080)[0])
    left, _, share, _ = first.window.rect
    part = side[:, round(left * 160) : round((left + share) * 160)]
    part = cv2.resize(part, (w, h), interpolation=cv2.INTER_AREA)
    assert np.abs(_picture(out, 2.5)[y : y + h, x : x + w] - part).mean() < 12


def test_the_same_pictures_follow_each_other_at_the_same_moments(
    media: dict[str, Path], tmp_path: Path
) -> None:
    before = _split(names=("large", "middle"))
    after = _made(media, ("large", "middle"))
    assert "1 split screen(s) became single pictures" in after.notes
    assert [c.window for c in after.video_clips] == [None, None]
    assert [c.visual_intent for c in after.video_clips] == [{"recipe": "full"}] * 2
    # The first one ends where the second begins; nothing else moves.
    assert [(c.timeline_start_s, c.source_out_s) for c in after.video_clips] == [
        (0.0, 0.5),
        (0.5, 2.5),
    ]
    assert before.video_clips[1].timeline_start_s == 0.5
    out = tmp_path / "out.mp4"
    execute_plan(build_render_plan(after, media, out, preset="proxy"))
    shown = _picture(out, 2.0)
    right, wrong = (np.abs(shown - _picture(media[n], 1.0)).mean() for n in ("middle", "large"))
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
