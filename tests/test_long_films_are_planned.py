"""A 20-minute film is planned as well as a short one, without searching all of it for each picture."""

from __future__ import annotations

import random
from typing import Any

from vp import recipes
from vp.media.rhythm import MAX_UNCHANGED_S
from vp.recipes import NEAR_SENTENCE_S, beat_starts, plan_edit, plan_passes


def _film(sentences: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Sentences of 4 to 12 s, each with one picture per 4 s, a new section every five."""
    rng = random.Random(7)
    words: list[dict[str, Any]] = []
    scenes: list[dict[str, Any]] = []
    now = 0.0
    for number in range(sentences):
        spoken = [f"s{number}w{n}" for n in range(rng.randint(12, 38))]
        begin = now
        for word in spoken:
            length = rng.uniform(0.2, 0.38)
            words.append({"word": word, "start_s": round(now, 3), "end_s": round(now + length, 3)})
            now += length
        words[-1]["word"] += "."
        now += 0.35
        for size in ("wide", "medium", "close")[: max(1, round((now - begin) / 4.2))]:
            scenes.append(
                {
                    "scene_id": f"scene_{len(scenes)}", "visual_source": "stock",
                    "shot_size": size, "beat_id": f"beat_{number}",
                    "section_id": f"section_{number // 5}", "sentence": " ".join(spoken) + ".",
                }
            )  # fmt: skip
    pacing = {"min_shot_s": 2.0, "max_shot_s": 6.0, "punch_in_max_zoom": 1.42}
    return scenes, {"word_timings": words, "total_duration_s": round(now, 3), "pacing": pacing}


def test_looking_near_the_sentence_finds_the_same_cuts(monkeypatch: Any) -> None:
    scenes, params = _film(24)
    near = plan_edit(scenes, params)
    monkeypatch.setattr(recipes, "NEAR_SENTENCE_S", float("inf"))
    assert near == plan_edit(scenes, params)


def test_a_20_minute_film_passes_its_check_and_keeps_pictures_with_their_words() -> None:
    scenes, params = _film(150)
    assert params["total_duration_s"] > 1100
    plan = plan_edit(scenes, params)
    assert plan_passes(plan, params)
    for index, spoken_at in beat_starts(scenes, params["word_timings"]).items():
        assert abs(plan[index]["timeline_start_s"] - spoken_at) <= NEAR_SENTENCE_S


def test_a_voice_that_leaves_no_cut_near_its_sentence_is_searched_everywhere(
    monkeypatch: Any,
) -> None:
    scenes, params = _film(12)
    monkeypatch.setattr(recipes, "NEAR_SENTENCE_S", -1.0)  # nothing is near enough
    assert plan_passes(plan_edit(scenes, params), params)


def test_a_soft_fade_nobody_notices_still_leaves_a_change_in_time() -> None:
    scenes, params = _film(150)
    plan = plan_edit(scenes, params)
    starts = [s["timeline_start_s"] for s in plan] + [params["total_duration_s"]]
    fades = [n for n, scene in enumerate(plan) if scene.get("section_start")]
    assert len(fades) == 29
    assert max(starts[n + 1] - starts[n - 1] for n in fades) <= MAX_UNCHANGED_S - 0.4
