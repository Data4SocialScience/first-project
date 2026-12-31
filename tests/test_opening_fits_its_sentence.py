"""A short first or last sentence gets only as many pictures as its speech can hold."""

from __future__ import annotations

from typing import Any

import pytest

from vp.recipes import (
    beat_starts,
    longest_at_the_start,
    opening_still_s,
    person_seconds,
    plan_passes,
    planned_share,
)
from vp.visual_story import _cut_plan, fit_ends_to_speech, story_plan

NEWS = {"min_shot_s": 2.0, "max_shot_s": 6.0, "punch_in_max_zoom": 1.42}
MIDDLE = (5.4, 4.6, 4.2, 5.8, 4.4, 5.0, 6.0, 4.4, 5.6, 4.2, 5.2, 4.8)


def _film(
    first_s: float, last_s: float = 7.0, **more: Any
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """One opening sentence, four thoughts of three sentences, one last sentence."""
    lengths = (first_s, *MIDDLE, last_s)
    words, sentences, at = [], [], 0.0
    for n, length in enumerate(lengths):
        count = max(3, round(length / 0.4))
        step = length / count
        spoken = [f"w{n}x{k}" + ("." if k == count - 1 else "") for k in range(count)]
        for k, word in enumerate(spoken):
            start = at + k * step
            words.append({"word": word, "start_s": start, "end_s": start + step * 0.8})
        sentences.append(" ".join(spoken))
        at += length
    middle = [sentences[1 + 3 * b : 4 + 3 * b] for b in range(4)]
    beats = [[sentences[0]] * 3, *middle, [sentences[-1]] * 3]
    scenes = [
        {
            "scene_id": f"scene_{3 * b + k + 1}", "beat_id": f"beat_{b}", "section_id": f"s{b}",
            "shot_size": size, "sentence": beat[k], "visual_source": "stock",
        }
        for b, beat in enumerate(beats)
        for k, size in enumerate(("wide", "medium", "close"))
    ]  # fmt: skip
    return scenes, {"total_duration_s": at, "pacing": NEWS, "word_timings": words, **more}


def _left(scenes: list[dict[str, Any]], params: dict[str, Any], beat: str) -> list[str]:
    return [s["shot_size"] for s in fit_ends_to_speech(scenes, params) if s["beat_id"] == beat]


@pytest.mark.parametrize(
    ("spoken_s", "sizes"),
    [
        (3.2, ["wide"]),
        (3.8, ["wide"]),
        (4.2, ["wide", "close"]),
        (5.8, ["wide", "close"]),
        (6.2, ["wide", "medium", "close"]),
        (9.0, ["wide", "medium", "close"]),
    ],
)
def test_as_many_pictures_as_the_speech_can_hold(spoken_s: float, sizes: list[str]) -> None:
    assert _left(*_film(spoken_s), "beat_0") == sizes
    assert _left(*_film(7.0, spoken_s), "beat_5") == sizes


def test_only_the_first_and_the_last_beat_change() -> None:
    scenes, params = _film(3.2, 3.2)
    fewer = fit_ends_to_speech(scenes, params)
    assert fewer == [scenes[0], *scenes[3:-3], scenes[-3]]


@pytest.mark.parametrize("first_s", [2.6, 3.2, 3.8, 4.4, 5.0])
def test_the_second_sentence_starts_with_its_own_picture(first_s: float) -> None:
    scenes, params = _film(first_s, 4.6)
    plan = story_plan(scenes, params)
    starts = beat_starts(plan, params["word_timings"])
    second = next(i for i, s in enumerate(plan) if s["beat_id"] == "beat_1")
    assert abs(plan[second]["timeline_start_s"] - starts[second]) <= 0.5
    assert plan_passes(plan, params)  # also: something changes within the first 3.5 s


def test_a_film_with_the_person_costs_no_more_lips() -> None:
    scenes, params = _film(3.2, 4.6)
    for index in (0, 5, 8, 10, 12, 17):
        scenes[index]["visual_source"] = "avatar"
    plan = story_plan(scenes, params)
    full = _cut_plan(scenes, params)
    assert len(plan) < len(full) and plan_passes(plan, params)
    assert person_seconds(plan, params) <= person_seconds(full, params) + 0.1
    assert planned_share(plan, params) >= planned_share(full, params)
    assert sum(s["visual_source"] == "avatar" for s in plan) == 6
    starts = beat_starts(plan, params["word_timings"])
    assert abs(plan[1]["timeline_start_s"] - starts[1]) <= 0.5


def test_every_sentence_keeps_a_picture() -> None:
    scenes, params = _film(1.9)
    first, second = scenes[0]["sentence"].rsplit(" ", 1)
    for scene, sentence in zip(scenes[:3], (first, second, second), strict=True):
        scene["sentence"] = sentence
    assert [s["scene_id"] for s in fit_ends_to_speech(scenes, params)][:3] == [
        "scene_1", "scene_3", "scene_4",
    ]  # fmt: skip


def test_the_person_never_goes_and_two_never_meet() -> None:
    scenes, params = _film(3.2, 3.2)
    scenes[0]["visual_source"] = scenes[-1]["visual_source"] = "avatar"
    assert _left(scenes, params, "beat_0") == ["wide"]
    assert _left(scenes, params, "beat_5") == ["close"]
    scenes[3]["visual_source"] = scenes[-4]["visual_source"] = "avatar"
    fewer = fit_ends_to_speech(scenes, params)
    assert [s["visual_source"] for s in fewer[:3]] == ["avatar", "stock", "avatar"]
    assert [s["visual_source"] for s in fewer[-3:]] == ["avatar", "stock", "avatar"]


def test_a_picture_that_carries_a_clients_clip_stays() -> None:
    clip = {"insert_id": "i", "anchor": {"kind": "scene", "scene_id": "scene_2"}}
    scenes, params = _film(3.2, owner_inserts=[clip])
    assert "scene_2" in [s["scene_id"] for s in fit_ends_to_speech(scenes, params)]


def test_pictures_the_director_wants_side_by_side_stay_together() -> None:
    scenes, params = _film(3.2, 3.2)
    for scene in (*scenes[:3], *scenes[-3:]):
        scene["wanted_treatment"] = "windows_3"
    assert _left(scenes, params, "beat_0") == ["wide"]  # never side by side in the opening
    assert _left(scenes, params, "beat_5") == ["wide", "medium", "close"]


def test_a_long_picture_at_the_start_moves_closer() -> None:
    scenes, params = _film(3.2, 4.6)
    wished = opening_still_s(6.0)
    plan = story_plan(scenes, params)
    second = plan[1]
    assert second["beat_id"] == "beat_1" and second["target_duration_s"] > 1.4 * wished
    assert second["recipe"] == "jump_closer"
    assert longest_at_the_start(plan, params) <= 1.1 * wished


@pytest.mark.parametrize("first_s", [2.6, 3.2, 3.8, 4.4])
def test_a_style_without_jumps_does_not_get_a_calmer_start(first_s: float) -> None:
    scenes, params = _film(first_s, 4.6, pacing={**NEWS, "punch_in_max_zoom": 1.0})
    allowed = max(
        1.1 * opening_still_s(6.0), longest_at_the_start(_cut_plan(scenes, params), params) + 0.1
    )
    assert longest_at_the_start(story_plan(scenes, params), params) <= allowed


def test_nothing_changes_when_a_beat_is_not_heard() -> None:
    scenes, params = _film(3.2, 3.2)
    params["word_timings"] = []
    assert fit_ends_to_speech(scenes, params) == scenes


def test_the_full_number_stays_when_only_that_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    scenes, params = _film(3.2)
    whole = len(scenes)
    monkeypatch.setattr("vp.recipes.plan_passes", lambda plan, params: len(plan) == whole)
    assert len(story_plan(scenes, params)) == whole
