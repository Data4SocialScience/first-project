"""Texts stand out from every picture, still pictures move, and the upright film keeps its subject."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
from tests.test_editing_repairs import _ref
from tests.test_people_stay_in_view import UPRIGHT, WIDE, _colour, _face, _film, _timeline
from tests.test_split_screens_keep_people import _split

import vp.media.graphics as graphics
from test_director import _answer, _job
from vp.adapters.builtins.edit_adapters import _apart_when_too_short, _photo_movement
from vp.adapters.builtins.render_adapters import EditQCChecker
from vp.contracts.base import Capability
from vp.contracts.capabilities import QCRequest
from vp.director import direct
from vp.domain.timeline import CropFit, GraphicSpec, StillClip, Timeline, Transform
from vp.framing import (
    LOW_BAND,
    WHOLE,
    Seen,
    _follows,
    _in_view,
    _kept,
    _makes_room,
    _tone,
    best_view,
    on_screen,
    with_people_in_view,
)
from vp.media.ffmpeg import run_ffmpeg
from vp.media.people import faces_shown
from vp.media.renderer import build_render_plan, execute_plan
from vp.recipes import plan_passes, planned_share, possible_treatments

PHOTO_S = 4.0


def _photo(width: int, height: int, number: int = 0, **clip: Any) -> Timeline:
    """A timeline with one still picture that makes the movement with this number."""
    still = StillClip(
        **{
            "clip_id": "a", "track_id": "V1", "artifact": _ref("film", "image/png"),
            "source_in_s": 0.0, "source_out_s": PHOTO_S, "timeline_start_s": 0.0,
            "transforms": _photo_movement(number, PHOTO_S), **clip,
        }
    )  # fmt: skip
    return _timeline(width, height).model_copy(update={"video_clips": (still,)})


# --- the card behind a text ---------------------------------------------------------


def _light(*columns: float) -> tuple[tuple[float, ...], ...]:
    """The brightness of a picture: each number is an equal upright stripe."""
    row = tuple(v for v in columns for _ in range(32 // len(columns)))
    return (row,) * 18


@pytest.mark.parametrize(
    ("columns", "tone"),
    [((0.03,), "light"), ((0.95,), "dark"), ((0.18,), "light"), ((0.6,), "dark")],
)
def test_the_card_stands_out_from_a_dark_and_a_light_picture(
    columns: tuple[float, ...], tone: str
) -> None:
    timeline = _timeline(1920, 1080)
    seen = Seen(WIDE, (), light=(_light(*columns),))
    assert _tone((0.1, 0.1, 0.5, 0.3), [(timeline.video_clips[0], seen)], timeline) == tone


def test_only_the_picture_around_the_card_counts() -> None:
    timeline = _timeline(1920, 1080)
    under = [(timeline.video_clips[0], Seen(WIDE, (), light=(_light(0.02, 0.95),)))]
    assert _tone((0.05, 0.1, 0.35, 0.3), under, timeline) == "light"
    assert _tone((0.6, 0.1, 0.35, 0.3), under, timeline) == "dark"
    assert _tone((0.6, 0.1, 0.35, 0.3), [], timeline) is None


def test_how_bright_a_picture_is_comes_with_the_faces(tmp_path: Path) -> None:
    media = tmp_path / "half.mp4"
    run_ffmpeg(
        ["-f", "lavfi", "-i", "color=black:s=640x360:d=3", "-vf",
         "drawbox=x=320:w=320:color=white:t=fill", "-pix_fmt", "yuv420p", str(media)]
    )  # fmt: skip
    _, _, light = faces_shown(media, 0.0, 3.0)
    grid = np.array(light[0])
    assert grid[:, :15].max() < 0.05 and grid[:, 17:].min() > 0.9


def test_the_name_ai_is_never_torn_apart_in_urdu() -> None:
    drawn = graphics._words("اے آئی: مدد یا تبدیلی؟", ())
    assert drawn.startswith("<nobr>") and drawn.count("<nobr>") == 1
    assert drawn.index("آئی") < drawn.index("</nobr>") < drawn.index("مدد")
    assert "<nobr>" not in graphics._words("آئی اے ایم", ())


# --- the main thing stays in an upright film ----------------------------------------


def test_the_main_thing_and_not_only_the_face_is_shown() -> None:
    # A cook at the left, the pan she holds further right.
    cook = _face(0.3, size=0.07)
    alone = best_view(Seen(WIDE, (cook,)), UPRIGHT)
    kept = best_view(Seen(WIDE, (cook,), (0.24, 0.54)), UPRIGHT)
    assert alone and alone[0] + alone[2] < 0.5
    assert kept and kept[0] <= 0.241 and kept[0] + kept[2] >= 0.539


def test_a_main_thing_too_wide_for_the_phone_stands_on_a_ground() -> None:
    timeline = _timeline(1080, 1920)
    seen = Seen(WIDE, (_face(0.3),), (0.2, 0.75))
    clip = _in_view(timeline.video_clips[0], seen, timeline, WHOLE)
    assert clip.crop_fit.mode == "blur_fill" and clip.crop_fit.rect
    left, _, width, height = clip.crop_fit.rect
    assert left <= 0.2 and left + width >= 0.75 and height == 1
    # Nearly the whole picture: too small on a phone, so its best part is shown as before.
    whole = _in_view(timeline.video_clips[0], Seen(WIDE, (), (0.0, 1.0)), timeline, WHOLE)
    assert whole.crop_fit.mode == "cover" and whole.crop_fit.rect is None


@pytest.mark.parametrize(
    "said", [None, "left", [0.2], [0.7, 0.3], [-0.1, 0.5], [0.4, 0.42], [1, 2]]
)
def test_an_unusable_answer_about_the_main_thing_is_not_used(said: Any) -> None:
    assert _kept(said, WIDE, []) is None


def test_the_main_thing_is_not_believed_when_every_sure_face_is_outside() -> None:
    assert _kept([0.5, 0.9], WIDE, [_face(0.2)]) is None
    assert _kept([0.5, 0.9], WIDE, [_face(0.2), _face(0.7)]) == (0.5, 0.9)
    assert _kept([0.5, 0.9], WIDE, [_face(0.2, sure=0.6)]) == (0.5, 0.9)
    # It was said about the middle 16:9 part of a wider source.
    assert _kept([0.0, 1.0], 2 * WIDE, []) == pytest.approx((0.25, 0.75))


def test_a_picture_makes_room_above_it_for_a_text() -> None:
    timeline = _timeline(1080, 1920)
    face = _face(0.5, y=0.5, size=0.3)
    clip = _makes_room(timeline.video_clips[0], Seen(WIDE, (face,)), timeline)
    assert clip is not None
    heads = [head for _, head in on_screen(clip, Seen(WIDE, (face,)), timeline)]
    assert heads and all(LOW_BAND[0] - 0.01 <= h[1] and h[1] + h[3] <= LOW_BAND[1] for h in heads)


def test_the_opening_text_stays_in_an_upright_film_with_a_face_in_the_middle(
    tmp_path: Path,
) -> None:
    film = _film(tmp_path / "a.mp4", x=480, y=250, r=150)
    spec = GraphicSpec(template="hook_rise", language="ur", text="اے آئی: مدد یا تبدیلی؟")
    done = with_people_in_view(_timeline(1080, 1920, spec=spec), lambda _: film, lambda _: ".mp4")
    assert len(done.graphics_clips) == 1 and "left out" not in done.notes
    assert done.graphics_clips[0].spec and done.graphics_clips[0].spec.tone in ("light", "dark")


def test_a_large_text_is_not_squeezed_into_half_of_an_upright_screen(tmp_path: Path) -> None:
    # A boy at the left; beside him there would be room for a narrow column.
    film = _film(tmp_path / "a.mp4", x=200, y=200, r=120)
    spec = GraphicSpec(template="hook_slam", language="ur", text="اے آئی: مدد یا تبدیلی؟")
    timeline = _timeline(1080, 1920, spec=spec, visual_intent={"keep": [0.0, 0.6]})
    done = with_people_in_view(timeline, lambda _: film, lambda _: ".mp4")
    placed = done.graphics_clips[0].spec
    assert placed and placed.place and placed.place[2] > 0.9
    assert done.video_clips[0].crop_fit.mode == "blur_fill"


def test_the_renderer_puts_the_part_on_its_blurred_ground(tmp_path: Path) -> None:
    media, out = tmp_path / "in.mp4", tmp_path / "out.mp4"
    run_ffmpeg(
        ["-f", "lavfi", "-i", "color=red:s=640x360:d=3", "-vf",
         "drawbox=x=320:y=0:w=320:h=360:color=blue:t=fill", "-pix_fmt", "yuv420p", str(media)]
    )  # fmt: skip
    # The right half only, 360 wide and 405 high; its middle at 0.4 of 640: rows 53 to 458.
    fit = CropFit(mode="blur_fill", rect=(0.5, 0.0, 0.5, 1.0), middle=0.4)
    timeline = _timeline(360, 640, crop_fit=fit).model_copy(update={"graphics_clips": ()})
    execute_plan(build_render_plan(timeline, {"film": media}, out, preset="proxy"))
    for x, y in ((6, 70), (180, 250), (350, 440)):
        red, _, blue = _colour(out, x, y)
        assert blue > 180 > 60 > red


# --- still pictures move ------------------------------------------------------------


@pytest.mark.parametrize("seconds", [1.5, 3.0, 4.5, 7.0])
def test_a_still_picture_moves_enough_to_be_seen_and_never_fast(seconds: float) -> None:
    for number in range(4):
        begin, end = _photo_movement(number, seconds)
        way = max(abs(end.scale - begin.scale), abs(end.x - begin.x))
        assert way >= min(0.18, 0.09 * seconds) - 1e-6 and way / seconds <= 0.0901


@pytest.mark.parametrize("number", range(4))
@pytest.mark.parametrize("x", [0.1, 0.35, 0.8])
def test_the_movement_never_loses_the_person(number: int, x: float) -> None:
    timeline = _photo(1920, 1080, number)
    seen = Seen(WIDE, (_face(x, y=0.3, size=0.1),))
    clip = _follows(timeline.video_clips[0], seen, timeline, WHOLE)
    begin, end = clip.transforms
    assert max(abs(end.scale - begin.scale), abs(end.x - begin.x)) >= 0.08
    for key in clip.transforms:
        assert abs(key.x) <= (key.scale - 1) / 2 + 1e-3 and abs(key.y) <= (key.scale - 1) / 2 + 1e-3
    heads = [head for _, head in on_screen(clip, seen, timeline)]
    assert len(heads) == 9  # looked at all along the movement
    assert all(h[2] >= 0.99 * 1.3 * 0.1 for h in heads)  # whole, at any size


def test_the_upright_film_aims_the_movement_of_the_wide_one_anew() -> None:
    seen = Seen(WIDE, (_face(0.5, y=0.3, size=0.06),))
    # A zoom that the wide film has turned to the right is still a zoom, not a slide.
    turned = (Transform(t_s=0), Transform(t_s=PHOTO_S, scale=1.25, x=-0.12, y=0.1))
    timeline = _photo(1080, 1920, transforms=turned)
    begin, end = _follows(timeline.video_clips[0], seen, timeline, WHOLE).transforms
    assert (begin.scale, begin.x) == (1.0, 0.0) and end.scale == 1.25 and abs(end.x) < 0.02
    wide_thing = Seen(WIDE, (), (0.2, 0.75))
    ground = _in_view(timeline.video_clips[0], wide_thing, timeline, WHOLE)
    assert ground.crop_fit.mode == "blur_fill" and not any(k.x or k.y for k in ground.transforms)


def test_the_main_thing_stays_whole_while_a_picture_moves() -> None:
    timeline = _photo(1920, 1080, 1)  # along the picture, from side to side
    clip = _follows(timeline.video_clips[0], Seen(WIDE, (), (0.1, 0.85)), timeline, WHOLE)
    for key in clip.transforms:
        left = 0.5 - (key.x + 0.5) / key.scale
        assert left <= 0.1 + 0.02 and left + 1 / key.scale >= 0.85 - 0.02


def test_a_person_who_speaks_and_a_moving_clip_are_left_alone() -> None:
    timeline = _timeline(1920, 1080, transforms=(Transform(t_s=0), Transform(t_s=2, scale=1.1)))
    clip = timeline.video_clips[0]
    assert _follows(clip, Seen(WIDE, (_face(0.8),)), timeline, WHOLE) == clip


# --- what the AI editor may wish ----------------------------------------------------


def test_only_what_can_happen_is_offered_and_a_wrong_choice_is_told() -> None:
    scenes, params = _job()
    calm = {**params, "pacing": {**params["pacing"], "punch_in_max_zoom": 1.0}}
    assert "jump_closer" not in possible_treatments(scenes, [3, 4, 5], calm)
    lively = {**params, "pacing": {**params["pacing"], "punch_in_max_zoom": 1.4}}
    assert "jump_closer" in possible_treatments(scenes, [3, 4, 5], lively)
    assert possible_treatments(scenes, [0, 1, 2], calm) == ["full"]  # the opening
    asked: list[str] = []
    count = len({s["beat_id"] for s in scenes})
    answer = _answer(count, p2={"treatment": "jump_closer"})
    plan, record = direct(scenes, calm, lambda _s, question, _n: asked.append(question) or answer)  # type: ignore[func-returns-value]
    assert "1. " in asked[0] and "[can be: full]" in asked[0].splitlines()[1]
    assert "phrase 2: there was no room for jump_closer" in record["notes"]
    assert plan_passes(plan, calm)


def test_a_wished_split_screen_does_not_lose_by_a_hair() -> None:
    scenes, params = _job()
    count = len({s["beat_id"] for s in scenes})
    came = asked = 0
    for number in range(count):
        if "windows_2" in possible_treatments(scenes, range(3 * number, 3 * number + 3), params):
            asked += 1
            answer = _answer(count, **{f"p{number + 1}": {"treatment": "windows_2"}})
            plan, _ = direct(scenes, params, lambda *_, a=answer: a)
            ids = {scenes[i]["scene_id"] for i in range(3 * number, 3 * number + 3)}
            came += any(s["recipe"] == "windows_2" and s["scene_id"] in ids for s in plan)
            assert plan_passes(plan, params)
            assert planned_share(plan, params) >= 0.9  # and never at the price of the timing
    assert asked >= 3 and came >= asked - 1


def test_where_three_windows_have_no_room_two_are_shown() -> None:
    scenes, params = _job()
    count = len({s["beat_id"] for s in scenes})
    number = next(
        n
        for n in range(count)
        if possible_treatments(scenes, range(3 * n, 3 * n + 3), params) == ["full", "windows_2"]
        or n == count - 1
    )
    scenes = scenes[: 3 * number + 2] + scenes[3 * number + 3 :]  # only two pictures: never three
    answer = _answer(count, **{f"p{number + 1}": {"treatment": "windows_3"}})
    plan, record = direct(scenes, params, lambda *_: answer)
    assert record["choices"][number]["treatment"] == "windows_2"
    assert record["notes"] == [f"phrase {number + 1}: two pictures side by side instead of three"]
    assert [s["recipe"] for s in plan].count("windows_2") == 2


def test_windows_are_offered_only_where_the_main_things_fit_them() -> None:
    scenes, params = _job()
    count = len({s["beat_id"] for s in scenes})
    rows = next(
        list(range(3 * n, 3 * n + 3))
        for n in range(count)
        if "windows_3" in possible_treatments(scenes, range(3 * n, 3 * n + 3), params)
    )

    def offered(*edges: tuple[float, float]) -> list[str]:
        known = [dict(s) for s in scenes]
        for i, keep in zip(rows, edges, strict=False):
            known[i]["keep"] = keep
        return possible_treatments(known, rows, params)[1:]

    assert offered((0.3, 0.6), (0.4, 0.7), (0.1, 0.4))[-2:] == ["windows_2", "windows_3"]
    assert offered((0.3, 0.8), (0.4, 0.7), (0.1, 0.4))[-1] == "windows_2"
    assert not any("windows" in w for w in offered((0.1, 0.9), (0.1, 0.9), (0.1, 0.4)))


def test_every_split_screen_that_is_offered_can_come_true() -> None:
    scenes, params = _job()
    count = len({s["beat_id"] for s in scenes})
    offered = 0
    for number in range(count):
        for wish in possible_treatments(scenes, range(3 * number, 3 * number + 3), params):
            if wish.startswith("windows_"):
                offered += 1
                answer = _answer(count, **{f"p{number + 1}": {"treatment": wish}})
                plan, record = direct(scenes, params, lambda *_, a=answer: a)
                assert record["used"] and plan_passes(plan, params), (number, wish)
                assert any(s["recipe"].startswith("windows_") for s in plan), (number, wish)
    assert offered >= 3


# --- split screens in the checks and with short clips -------------------------------


def _pace_check(timeline: Timeline, limit_s: float) -> dict[str, Any]:
    data = timeline.model_dump_json().encode()
    ctx: Any = SimpleNamespace(read_bytes=lambda _: data)
    request: Any = QCRequest(
        capability=Capability.EDIT_QC, tenant_id="t", job_id="j",
        subject_ref=_ref("tl", "application/json"), params={"max_shot_s": limit_s},
    )  # fmt: skip
    checks = EditQCChecker(ctx).execute(request)["checks"]
    return next(c for c in checks if c["check"] == "pacing_max_shot")


def test_a_split_screen_is_a_new_picture_when_the_others_join() -> None:
    timeline = _split()  # 0.5 s alone, then 2.5 s side by side
    assert _pace_check(timeline, 2.6)["passed"]
    assert not _pace_check(timeline, 2.4)["passed"]
    alone = timeline.model_copy(
        update={"video_clips": (timeline.video_clips[0].model_copy(update={"window": None}),)}
    )
    assert not _pace_check(alone, 2.6)["passed"]


def test_a_clip_too_short_for_its_split_screen_is_shown_alone_in_its_time() -> None:
    def scene(n: int, start: float, length: float) -> dict[str, Any]:
        return {
            "scene_id": f"s{n}", "timeline_start_s": start, "target_duration_s": length,
            "recipe": "windows_3", "window": {"group": "g", "index": n, "count": 3},
        }  # fmt: skip

    scenes = [scene(0, 10.0, 9.0), scene(1, 14.0, 5.0), scene(2, 14.0, 5.0)]
    clips = [{"scene_id": f"s{n}", "artifact_id": f"a{n}"} for n in range(3)]
    long, short = {"a0": {"duration_s": 12.0}}, {"a0": {"duration_s": 5.0}}
    assert _apart_when_too_short(scenes, clips, long) == scenes
    assert _apart_when_too_short(scenes, clips, {}) == scenes
    apart = _apart_when_too_short(scenes, clips, short)
    assert [s["recipe"] for s in apart] == ["full"] * 3 and not any("window" in s for s in apart)
    assert [(s["timeline_start_s"], s["target_duration_s"]) for s in apart] == [
        (10.0, 4.0), (14.0, 2.5), (16.5, 2.5),
    ]  # fmt: skip
