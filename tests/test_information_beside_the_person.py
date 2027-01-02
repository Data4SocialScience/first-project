"""The speaking person is full on the screen, then at one side with information, then gone."""

from __future__ import annotations

from itertools import pairwise
from typing import Any

import numpy as np
import pytest
from tests.test_drawn_scenes import heard, scene, spec
from tests.test_people_stay_in_view import _timeline

from vp.beside import (
    BOUGHT_SHARE,
    LEAST_S,
    MOVING_S,
    beside_scenes,
    bought_s,
    is_person,
    with_time_beside,
)
from vp.domain.timeline import GraphicsClip, Moment
from vp.framing import TEXT_CARD, Seen, _scene_placed
from vp.media import paint
from vp.media.people import Face
from vp.moments import add_scenes
from vp.recipes import plan_passes

TEXT = " ".join(f"word{n}" + ("." if n % 8 == 7 else "") for n in range(150))  # 60 s


def film(
    persons: tuple[int, ...] = (0, 4, 8, 12, 17), person: float = 2.8
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Eighteen shots that follow each other, quick and slow; the person is in some of them."""
    words = heard(TEXT)
    total = 60.0
    weight = [0.6] * 6 + [1.5] * 6 + [0.9, 1.5] + [0.8] * 4
    share = sum(weight[n] for n in range(18) if n not in persons)
    plan, at = [], 0.0
    for n in range(18):
        lasts = person if n in persons else (total - person * len(persons)) * weight[n] / share
        plan.append(
            {
                "scene_id": f"s{n}", "timeline_start_s": round(at, 3),
                "target_duration_s": round(lasts, 3), "recipe": "full", "emphasis_points": [],
                "visual_source": "avatar" if n in persons else "stock",
            }
        )  # fmt: skip
        at += lasts
    return plan, {"word_timings": words, "total_duration_s": total}


def moments(plan: list[dict[str, Any]], kind: str) -> list[tuple[float, float, dict[str, Any]]]:
    return [
        (r["timeline_start_s"] + g["at_s"], g["hold_s"], g["moment"])
        for r in plan
        for g in r.get("graphics") or []
        if g.get("moment", {}).get("kind") == kind
    ]


# --- the plan -------------------------------------------------------------------------


def test_the_person_gets_time_at_the_side_and_is_never_bought_for_longer() -> None:
    plan, params = film()
    longer = with_time_beside(plan, params)
    assert bought_s(longer) <= bought_s(plan) + 0.01 <= BOUGHT_SHARE * 60.0
    assert sum(is_person(r) and r["target_duration_s"] >= LEAST_S for r in longer) >= 2
    assert plan_passes(longer, params)
    there = [n for n, r in enumerate(longer) if is_person(r)]
    assert len(there) == 4, "one in the middle gave its seconds to the others"
    assert {0, 17} < set(there) < {0, 4, 8, 12, 17}
    for a, b in pairwise(longer):  # no gap, and nothing at the same time
        assert a["timeline_start_s"] + a["target_duration_s"] == pytest.approx(
            b["timeline_start_s"], abs=0.002
        )
    last = longer[-1]
    assert last["timeline_start_s"] + last["target_duration_s"] == pytest.approx(60.0, abs=0.01)


def test_too_much_of_the_person_gives_way_to_the_found_pictures() -> None:
    plan, params = film((0, 3, 6, 9, 12, 15, 17), 3.4)
    assert bought_s(plan) > BOUGHT_SHARE * 60.0
    shorter = with_time_beside(plan, params)
    assert bought_s(shorter) <= BOUGHT_SHARE * 60.0
    assert is_person(shorter[0])
    assert is_person(shorter[-1])


def test_a_longer_film_has_no_more_of_the_person_than_the_moving_picture_lasts() -> None:
    plan, params = film((0, 3, 6, 9, 12, 15, 17), 3.4)
    slower = [
        r | {k: round(r[k] * 1.5, 3) for k in ("timeline_start_s", "target_duration_s")}
        for r in plan
    ]
    params |= {"total_duration_s": 90.0, "word_timings": heard(TEXT, 0.6)}
    assert BOUGHT_SHARE * 90.0 > MOVING_S
    shorter = with_time_beside(slower, params)
    assert bought_s(shorter) <= MOVING_S + 0.01
    assert is_person(shorter[0])
    assert is_person(shorter[-1])


def test_a_film_without_a_person_or_with_the_client_s_clips_stays_as_it_is() -> None:
    plan, params = film(())
    assert with_time_beside(plan, params) == plan
    assert beside_scenes(plan, params) == []
    plan, params = film()
    params["owner_inserts"] = [{"start_s": 1.0}]
    assert with_time_beside(plan, params) == plan
    assert beside_scenes(plan, params) == []


def test_the_next_picture_stands_beside_the_person_and_takes_over_at_the_cut() -> None:
    plan, params = film()
    plan = with_time_beside(plan, params)
    beside_scenes(plan, params)
    shown = moments(plan, "beside")
    assert shown
    assert [m["look"] for *_, m in shown] == [("left", "right")[n % 2] for n in range(len(shown))]
    for at, hold, moment in shown:
        [row] = [r for r in plan if r["timeline_start_s"] <= at < r["timeline_start_s"]
                 + r["target_duration_s"]]  # fmt: skip
        ends = row["timeline_start_s"] + row["target_duration_s"]
        assert is_person(row)
        assert at - row["timeline_start_s"] >= 1.2, "first alone on the whole screen"
        assert at + hold == pytest.approx(ends, abs=0.01)
        assert 0 < moment["pictures_at_s"][0] - ends < 0.1


def test_a_swing_brings_the_person_back_but_never_over_another_scene() -> None:
    plan, params = film()
    plan[3]["graphics"] = [{"template": "stat", "text": "x", "at_s": 0.5, "hold_s": 9.0}]
    beside_scenes(plan, params)
    cuts = [r["timeline_start_s"] for r in plan if is_person(r)]
    swings = [at + hold / 2 for at, hold, _ in moments(plan, "swing")]
    assert swings == pytest.approx(cuts[2:], abs=0.01)


def test_a_list_gets_a_half_of_its_own() -> None:
    plan, params = film()
    plan[4] |= {"target_duration_s": 4.8}
    plan[4]["graphics"] = [
        {"template": "list", "items": ["one", "two"], "item_times_s": [0.0, 1.0], "at_s": 2.0}
    ]
    beside_scenes(plan, params)
    [(at, hold, moment)] = [m for m in moments(plan, "beside") if m[2].get("lines")]
    assert moment["lines"] == ["one", "two"]
    assert at + hold == pytest.approx(plan[4]["timeline_start_s"] + 4.8, abs=0.01)
    assert at + moment["times_s"][1] == pytest.approx(plan[4]["timeline_start_s"] + 3.0, abs=0.01)


def test_the_plan_passes_whichever_glides_the_check_of_the_film_sees(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan, params = film()
    judged = []

    def one_glide_alone_fails(rows: list[dict[str, Any]], _: dict[str, Any]) -> bool:
        seen = sum(is_person(r) and bool(r["emphasis_points"]) for r in rows)
        judged.append(seen)
        return seen != 1

    monkeypatch.setattr("vp.beside.plan_passes", one_glide_alone_fails)
    longer = with_time_beside(plan, params)
    assert 1 in judged
    assert not [r for r in longer if is_person(r) and r["target_duration_s"] >= LEAST_S]


# --- words that the AI editor wishes while the person speaks ----------------------------


def wished(row: dict[str, Any], begins: float, lasts: float) -> tuple[Any, list[str]]:
    text = "We stay at home today and we have a lot of time. First you can edit films for people now. Then we all go home."
    plan = [
        {"scene_id": "a", "timeline_start_s": 0.0, "target_duration_s": begins},
        {"scene_id": "b", "timeline_start_s": begins, "target_duration_s": lasts},
        {"scene_id": "c", "timeline_start_s": begins + lasts, "target_duration_s": 9.0},
    ]
    params = {"word_timings": heard(text), "total_duration_s": begins + lasts + 9.0}
    _, notes = add_scenes(plan, [row], params, lambda r: r["scene_id"] == "b")
    return plan[1].get("graphics"), notes


def test_strong_words_stand_beside_the_person_as_long_as_they_are_there() -> None:
    graphics, _ = wished(scene(2, "big_words", "edit films", moods=["good"]), 4.4, 6.0)
    [graphic] = graphics
    assert graphic["moment"]["kind"] == "beside"
    assert graphic["moment"]["lines"] == ["edit films"]
    assert graphic["at_s"] + graphic["hold_s"] == pytest.approx(6.0, abs=0.01)


def test_words_that_could_not_be_read_there_are_left_out() -> None:
    graphics, notes = wished(scene(2, "big_words", "edit films", moods=["good"]), 4.4, 2.6)
    assert not graphics
    assert "speaking person" in notes[0]


# --- on the screen --------------------------------------------------------------------


def placed(
    moment: Moment, middle: float = 0.5, tall: bool = False, keep: Any = None,
    width: float = 0.1, **intent: Any
) -> GraphicsClip | None:  # fmt: skip
    size = (1080, 1920) if tall else (1920, 1080)
    timeline = _timeline(*size, source_out_s=4.0)
    person = timeline.video_clips[0].model_copy(
        update={"clip_id": "p", "visual_intent": {"narration_aligned": True}}
    )
    after = person.model_copy(
        update={"clip_id": "n", "timeline_start_s": 4.0, "visual_intent": intent}
    )
    shown = GraphicsClip(
        clip_id="m", track_id="G1", graphic_kind="moment", spec=spec(moment),
        timeline_start_s=1.5, timeline_end_s=4.0,
    )  # fmt: skip
    seen = {
        "p": Seen(16 / 9, (Face(0.5, middle - width / 2, 0.1, width, 0.3, 0.9),)),
        "n": Seen(16 / 9, (), keep),
    }
    return _scene_placed(shown, [person, after], seen, timeline, lambda *_: None)


PICTURE = Moment(kind="beside", look="right", pictures_at_s=(4.04,))


@pytest.mark.parametrize("tall", [False, True])
def test_the_face_comes_to_the_middle_of_its_half(tall: bool) -> None:
    there = placed(PICTURE, tall=tall)
    assert there is not None
    assert there.spec is not None
    assert there.spec.moment is not None
    assert there.spec.moment.middles[0] == pytest.approx(0.5)
    assert placed(PICTURE, 0.9, tall) is None, "nobody would stand in that half"


def test_a_wide_thing_stands_there_whole_and_a_written_card_does_not() -> None:
    wide = placed(PICTURE, keep=(0.1, 0.9))
    small = placed(PICTURE, keep=(0.6, 0.8))
    assert wide is not None
    assert small is not None
    assert wide.spec.moment.framed  # type: ignore[union-attr]
    assert not small.spec.moment.framed  # type: ignore[union-attr]
    assert small.spec.moment.middles[1] > 0.6  # type: ignore[union-attr]
    assert placed(PICTURE, provider=TEXT_CARD) is None


FACE = 0.5


@pytest.mark.parametrize("words", [False, True])
@pytest.mark.parametrize("framed", [False, True])
@pytest.mark.parametrize("look", ["left", "right"])
@pytest.mark.parametrize("tall", [False, True])
def test_nothing_ever_lies_over_the_face(tall: bool, look: str, framed: bool, words: bool) -> None:
    """The face is one red field in the person's picture. It stays whole until the person leaves,
    and the last picture of the scene is the one that the film goes on with."""
    moment = Moment(
        kind="beside", look=look, pictures_at_s=(3.0,), framed=framed,
        middles=(FACE, 0.5), lines=("x",) if words else (),
    )  # fmt: skip
    scale, lasts = 0.25, 3.0
    s = paint._Scene(
        moment, (0.5 if look == "right" else 0.0, 0.0, 0.5, 1.0), tall, scale, "en", lasts
    )
    whole = np.full((270, 480, 3), 60, np.uint8)
    whole[40:160, 210:270] = (0, 0, 250)
    after = np.full((270, 480, 3), (200, 90, 20), np.uint8)
    view = ((1 - 81 / 256) / 2, 0.0, 81 / 256, 1.0)
    if tall:
        s.views = (view, view)
        s.clip = whole
        s.film = paint._shown(s, whole, paint._slot(view, 0, 0, s.w, s.h), (0, 0, 1, 1), 0)
        s.pictures = [np.full((s.px(s.h), s.px(s.w), 3), (200, 90, 20), np.uint8), after]
    else:
        s.film, s.pictures = whole, [after]
    s.drawn = {
        name: np.full((round(d.h * scale), round(d.w * scale), 4), 255, np.uint8)
        for name, d in paint._beside_needs(s).items()
    }

    def red(picture: Any) -> int:
        b, g, r = (picture[..., k].astype(int) for k in range(3))
        return int(((r > 200) & (g < 60) & (b < 60)).sum())

    smallest = red(whole)  # at the side of an upright film the person is smaller than this
    for t in np.arange(0.0, lasts - paint.LEAVE_S, 0.1):
        picture = paint._beside(s, float(t))
        assert red(picture) >= 0.95 * smallest * (0.54 if tall else 1.0), t
    last = paint._beside(s, lasts)
    assert red(last) == 0
    assert np.abs(last.astype(int) - (200, 90, 20)).mean() < 3


HEADS = [(0.53, 0.17), (0.5, 0.36), (0.34, 0.25), (0.68, 0.3)]  # middle and width of other faces


@pytest.mark.parametrize("stays", [False, True])
@pytest.mark.parametrize(("middle", "wide"), HEADS)
@pytest.mark.parametrize("kind", ["message", "stamped", "writing"])
def test_telephone_and_page_cover_no_head_whoever_speaks(
    kind: str, middle: float, wide: float, stays: bool
) -> None:
    """In every single picture of the scene, also while the person moves and the stamp falls."""
    wish = Moment(
        kind="writing" if kind == "writing" else "message", lines=("one", "two"),
        look="two" if kind == "stamped" else "", times_s=(0.35, 1.5),
    )  # fmt: skip
    there = placed(wish, middle, width=wide)
    assert there is not None
    assert there.spec is not None
    moment = there.spec.moment
    assert moment is not None
    assert moment.kind == wish.kind
    s = paint._Scene(moment, there.spec.place, False, 0.25, "ur", 3.0)
    s.person, s.returns = True, not stays
    film = np.full((270, 480, 3), 60, np.uint8)
    left, right = (round(480 * (middle + side * 0.65 * wide)) for side in (-1, 1))  # with the hair
    film[40:250, left : left + 5], film[40:250, right - 5 : right] = (250, 0, 0), (0, 0, 250)
    s.film = film
    needs, draw = paint._SCENES[wish.kind]
    s.drawn = {
        name: np.full((round(d.h * 0.25), round(d.w * 0.25), 4), 255, np.uint8)
        for name, d in needs(s).items()
    }
    for t in np.arange(0.0, 3.0, 0.04):
        picture = draw(s, float(t)).astype(int)
        for ear in (0, 2):  # the left edge of the head is blue, the right one is red
            others = picture[..., [c for c in range(3) if c != ear]].max(axis=2)
            rows = ((picture[..., ear] > 190) & (others < 60)).any(axis=1).sum()
            assert rows >= 205, (ear, t)


def test_a_head_wider_than_its_half_gets_nothing_beside_it() -> None:
    message = Moment(kind="message", lines=("hello",))
    assert placed(message, 0.5, width=0.45) is None
    assert placed(PICTURE, 0.5, width=0.45) is None


def test_upright_the_person_stays_to_be_seen_beside_a_message() -> None:
    """The telephone would cover the whole upright screen, so its words stand below the person."""
    message = Moment(
        kind="message",
        lines=("hello", "pay first", "now"),
        marked=("pay",),
        times_s=(0.1, 0.2, 1.0),
    )
    wide, upright = placed(message), placed(message, tall=True)
    assert wide is not None
    assert upright is not None
    assert wide.spec.moment.kind == "message"  # type: ignore[union-attr]
    moment = upright.spec.moment  # type: ignore[union-attr]
    assert (moment.kind, moment.lines, moment.marked) == ("beside", ("pay first", "now"), ("pay",))
    assert moment.times_s == (0.2, 1.0)


def test_no_second_change_right_after_the_first() -> None:
    plan, params = film()
    plan[4] |= {"target_duration_s": 4.8}
    plan[5] |= {"timeline_start_s": plan[4]["timeline_start_s"] + 4.8}
    sheet = {"template": "stat", "text": "x", "at_s": 0.2, "hold_s": 2.0}
    plan[5]["graphics"] = [sheet]
    beside_scenes(plan, params)
    here = plan[4]["timeline_start_s"]
    assert not [m for m in moments(plan, "beside") if m[0] < here + 4.8]
    plan, params = film()
    plan[4] |= {"target_duration_s": 4.8}
    plan[5] |= {"timeline_start_s": plan[4]["timeline_start_s"] + 4.8}
    beside_scenes(plan, params)
    assert [m for m in moments(plan, "beside") if m[0] < here + 4.8]


def test_the_person_has_the_whole_screen_again_when_the_words_are_gone() -> None:
    moment = Moment(kind="beside", look="right", lines=("x",))
    s = paint._Scene(moment, (0.5, 0.0, 0.5, 1.0), False, 0.25, "en", 3.0)
    s.film = np.full((270, 480, 3), 60, np.uint8)
    s.film[40:160, 210:270] = (0, 0, 250)
    s.drawn = {"line0": np.zeros((48, 210, 4), np.uint8)}
    s.returns = True
    assert (paint._beside(s, 1.5) != s.film).any()
    assert np.abs(paint._beside(s, 3.0).astype(int) - s.film).mean() < 1
