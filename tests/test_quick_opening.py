"""The first 15 seconds change in time, without extra pictures and without unrest."""

from __future__ import annotations

import math
import random
import re
from pathlib import Path
from typing import Any

import pytest
import yaml
from tests.test_every_style_passes_its_own_check import STYLES, _narration, _seen

from vp.media.rhythm import Rhythm, rhythm_checks
from vp.recipes import (
    OPENING_S,
    OPENING_STILL_S,
    SAFE_PACE_RANGE,
    beat_starts,
    opening_still_s,
)
from vp.visual_story import _contiguous_groups, _sentence_groups, fitted_beat_count, story_plan

NEWS = {"min_shot_s": 2.0, "max_shot_s": 6.0, "punch_in_max_zoom": 1.42}


def _planned(
    pacing: dict[str, Any], words: list[dict[str, Any]], total: float, **wish: str
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    spoken = " ".join(w["word"] for w in words)
    sentences = [s for s in re.split(r"(?<=[.])\s+", spoken) if s]
    beats = fitted_beat_count(total, pacing, len(sentences))
    assert beats
    groups = _sentence_groups(sentences, beats)
    scenes = [
        {
            "scene_id": f"s{i}", "beat_id": f"b{i // 3}", "section_id": f"part{i // 12}",
            "shot_size": ("wide", "medium", "close")[i % 3],
            "sentence": " ".join(groups[i // 3]), "visual_source": "stock", **wish,
        }
        for i in range(beats * 3)
    ]  # fmt: skip
    params = {"total_duration_s": total, "pacing": pacing, "word_timings": words}
    return scenes, story_plan(scenes, params)


def _opening(plan: list[dict[str, Any]], total: float) -> list[float]:
    """How long each picture that starts in the first seconds stands still."""
    rhythm = _seen(plan, total)
    starts = (0.0, *rhythm.changes_s)
    return [s for at, s in zip(starts, rhythm.shots_s, strict=True) if at < OPENING_S]


# --- which sentences share three pictures -----------------------------------------


def test_the_first_pictures_do_not_carry_the_extra_sentences() -> None:
    # Word counts of test video 1: the first beat had 35 of 155 words and lasted 13.7 s.
    sentences = [" ".join(["w"] * n) + "." for n in (12, 23, 14, 20, 19, 20, 26, 21)]
    groups = _sentence_groups(sentences, 6)
    assert [s for g in groups for s in g] == sentences and all(groups)
    assert len(groups) == 6 and groups[0] == sentences[:1]
    assert len(_contiguous_groups(sentences, 6)[0]) == 2


@pytest.mark.parametrize("count", [1, 3, 5])
def test_every_sentence_stays_once_and_in_order(count: int) -> None:
    sentences = ["one two.", "three.", "four five six."]
    assert _sentence_groups(sentences, 3) == [[s] for s in sentences]
    groups = _sentence_groups(sentences, count)
    assert len(groups) == count
    assert [s for g in groups for s in g][:3] == sentences


def test_a_beat_does_not_mix_two_parts_of_the_script() -> None:
    """The pictures show the subject of one part; torn parts showed coffee beans six times."""
    sentences = [" ".join(["w"] * n) + "." for n in (15, 10, 9, 12, 14, 10, 10, 13, 14)]
    parts = [0, 1, 2, 2, 3, 3, 4, 4, 5]
    assert [len(g) for g in _sentence_groups(sentences, 6, parts)] == [1, 1, 2, 2, 2, 1]
    assert [len(g) for g in _sentence_groups(sentences, 5, parts)] == [1, 3, 2, 2, 1]
    # One endless part is still shared out.
    assert len(_sentence_groups(sentences, 5, [0] * 9)) == 5


# --- the plan ------------------------------------------------------------------------


@pytest.mark.parametrize("path", STYLES, ids=lambda p: p.stem)
def test_no_picture_stands_still_for_long_at_the_start(path: Path) -> None:
    pacing = yaml.safe_load(path.read_text(encoding="utf-8"))["pacing"]
    wished = opening_still_s(pacing["max_shot_s"])
    late, stood = 0, []
    for seed in range(6):
        words = _narration(60.0, random.Random(seed))
        stood = _opening(_planned(pacing, words, 60.0)[1], 60.0)
        late += max(stood) > 1.1 * wished
        assert max(stood) <= 1.45 * wished
        # Not restless either: on average at least as long as the style's shortest shot.
        assert sum(stood) / len(stood) >= pacing["min_shot_s"]
    assert late <= 2


@pytest.mark.parametrize("fps", [25, 30])
@pytest.mark.parametrize("path", STYLES, ids=lambda p: p.stem)
def test_a_plan_still_passes_when_its_cuts_move_to_whole_pictures(path: Path, fps: int) -> None:
    """A plan at the lowest pace of 1.75 was measured as 1.74 in the film, and stopped."""
    pacing = yaml.safe_load(path.read_text(encoding="utf-8"))["pacing"]
    for total in (20.7, 31.0, 60.7):
        for seed in range(4):
            _, plan = _planned(pacing, _narration(total, random.Random(seed)), total)
            planned = _seen(plan, total)
            for shift in (0.0, 0.5, 0.99):
                shown = tuple(math.floor(t * fps + shift) / fps for t in planned.changes_s)
                checks = rhythm_checks(Rhythm(total, shown))
                assert all(passed for _, passed, _ in checks), checks


@pytest.mark.parametrize("text", [53, 54, 55])
def test_in_a_very_short_film_the_check_comes_before_the_quick_opening(text: int) -> None:
    """20 s of even speech: with a quick opening, text 54 had no plan with enough pace."""
    words = [
        {"word": f"w{text}{i}" + ("." if i in (6, 13, 20, 27, 34, 41, 51) else ""),
         "start_s": round(i * 20 / 52, 3), "end_s": round((i + 1) * 20 / 52, 3)}
        for i in range(52)
    ]  # fmt: skip
    scenes = [
        {"scene_id": f"s{i}", "beat_id": f"b{i // 3}", "section_id": "all",
         "shot_size": ("wide", "medium", "close")[i % 3], "main_subject": "thing"}
        for i in range(9)
    ]  # fmt: skip
    pacing = {"min_shot_s": 1.0, "max_shot_s": 4.0, "punch_in_max_zoom": 1.2}
    params = {"total_duration_s": 20.7, "pacing": pacing, "word_timings": words}
    assert _seen(story_plan(scenes, params), 20.7).pace_range >= SAFE_PACE_RANGE


def test_a_calm_style_gets_more_time_and_the_news_do_not() -> None:
    assert opening_still_s(10.0) > OPENING_STILL_S + 0.5
    assert opening_still_s(6.0) == pytest.approx(OPENING_STILL_S, abs=0.2)
    assert opening_still_s(4.0) == OPENING_STILL_S


def test_the_director_may_keep_an_opening_calm() -> None:
    words = _narration(60.0, random.Random(1))
    _, plan = _planned(NEWS, words, 60.0, wanted_pace="calm", wanted_treatment="full")
    first = [s for s in plan if s["timeline_start_s"] < OPENING_S]
    assert all(s["recipe"] == "full" for s in first)


def test_pictures_stay_near_their_sentences() -> None:
    for seed in range(6):
        words = _narration(60.0, random.Random(seed))
        scenes, plan = _planned(NEWS, words, 60.0)
        # By name: a short first or last sentence has fewer pictures in the plan.
        starts = {s["scene_id"]: s["timeline_start_s"] for s in plan}
        away = [
            abs(starts[scenes[i]["scene_id"]] - at) for i, at in beat_starts(scenes, words).items()
        ]
        assert sum(away) / len(away) < 3.0
