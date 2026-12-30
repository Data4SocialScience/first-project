"""A picture is on screen while its own sentence is spoken, and the edit check measures it."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import yaml
from tests.test_editing_repairs import _ref
from tests.test_every_style_passes_its_own_check import STYLES

from vp.adapters.builtins.render_adapters import EditQCChecker
from vp.contracts.base import Capability
from vp.contracts.capabilities import QCRequest
from vp.director import direct
from vp.domain.timeline import CaptionClip, CaptionWord, Timeline, Track, VideoClip
from vp.recipes import AROUND_A_FADE_S, plan_passes, planned_share, with_own_words
from vp.visual_story import story_plan

# Two real films, as (seconds, words, pictures) of each sentence or group of sentences.
# Test video 1: the quick opening pushed all later pictures 7 to 11 s before their words.
VIDEO_1 = ((13.8, 35, 3), (12.9, 34, 3), (7.2, 19, 3), (8.3, 20, 3), (9.8, 26, 3), (6.0, 21, 3))
# A film of the free rehearsal: long sentences with one picture, short ones with two.
REHEARSAL = (
    (7.0, 20, 1), (3.5, 10, 2), (6.6, 18, 1), (3.7, 10, 2), (3.0, 9, 1), (7.3, 19, 2),
    (4.6, 12, 1), (5.4, 16, 2), (2.3, 7, 1), (7.5, 21, 2), (4.5, 13, 1), (5.2, 15, 2),
)  # fmt: skip

# Made-up films whose first plan with enough change of pace had 62 and 71 % with its own words.
HARD = (
    ((3.4, 9, 1), (3.2, 8, 1), (6.5, 17, 1), (4.6, 12, 1), (5.0, 13, 1), (5.8, 15, 2),
     (5.9, 15, 1), (5.8, 15, 1), (5.1, 13, 1), (7.1, 19, 1), (7.0, 18, 2)),
    ((7.3, 19, 2), (6.0, 16, 1), (3.6, 9, 1), (5.6, 15, 2), (4.7, 12, 2), (7.0, 18, 1),
     (4.8, 12, 1), (5.0, 13, 2), (6.1, 16, 2), (7.5, 20, 1)),
)  # fmt: skip


def _film(
    sentences: tuple[tuple[float, int, int], ...],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], float]:
    words: list[dict[str, Any]] = []
    scenes: list[dict[str, Any]] = []
    at = 0.0
    for number, (seconds, count, pictures) in enumerate(sentences):
        spoken = [f"s{number}w{n}" + ("." if n == count - 1 else "") for n in range(count)]
        step = (seconds - 0.2) / count
        for n, word in enumerate(spoken):
            start = at + n * step
            words.append(
                {"word": word, "start_s": round(start, 3), "end_s": round(start + step, 3)}
            )
        at += seconds
        for _ in range(pictures):
            n = len(scenes)
            scenes.append(
                {
                    "scene_id": f"scene_{n + 1}", "beat_id": f"beat_{n // 3 + 1}",
                    "section_id": f"part_{n // 9}", "shot_size": ("wide", "medium", "close")[n % 3],
                    "main_subject": f"thing {n}", "sentence": " ".join(spoken),
                    "visual_source": "stock",
                }
            )  # fmt: skip
    return scenes, words, round(at + 0.7, 3)


def _timeline(
    scenes: list[dict[str, Any]], starts: list[float], words: list[dict[str, Any]], total: float
) -> Timeline:
    # Clips side by side start together and stay until the next picture.
    ends = [min((t for t in starts if t > start), default=total) for start in starts]
    return Timeline(
        timeline_id="tl", job_id="j", tenant_id="tn_test", width=1920, height=1080,
        aspect_ratio="16:9", duration_s=total,
        tracks=(
            *(Track(track_id=t, kind="video") for t in ("V1", "W1", "W2", "W3", "W4")),
            Track(track_id="C1", kind="caption"),
        ),
        video_clips=tuple(
            VideoClip(
                clip_id=scene["scene_id"], artifact=_ref(f"a{n}", "video/mp4"),
                track_id=f"W{n - starts.index(start)}" if starts.index(start) < n else "V1",
                source_in_s=0, source_out_s=round(end - start, 3), timeline_start_s=start,
                visual_intent={**scene, "actual_shot_size": scene["shot_size"]},
            )
            for n, (scene, start, end) in enumerate(zip(scenes, starts, ends, strict=True))
        ),
        caption_clips=(
            CaptionClip(
                clip_id="c", track_id="C1", language="en", text="all words",
                words=tuple(CaptionWord(**w) for w in words),
                timeline_start_s=0, timeline_end_s=words[-1]["end_s"],
            ),
        ) if words else (),
    )  # fmt: skip


def _own(timeline: Timeline) -> tuple[float, list[str], int]:
    own = with_own_words(timeline.model_dump(mode="json"))
    assert own is not None
    return own


@pytest.mark.parametrize("path", STYLES, ids=lambda p: p.stem)
@pytest.mark.parametrize("film", [VIDEO_1, REHEARSAL], ids=["test video 1", "rehearsal"])
def test_pictures_stay_with_the_sentence_they_were_chosen_for(film: Any, path: Path) -> None:
    pacing = yaml.safe_load(path.read_text(encoding="utf-8"))["pacing"]
    scenes, words, total = _film(film)
    params = {"total_duration_s": total, "pacing": pacing, "word_timings": words}
    plan = story_plan(scenes, params)
    assert plan_passes(plan, params)
    share, elsewhere, shots = _own(
        _timeline(plan, [s["timeline_start_s"] for s in plan], words, total)
    )
    assert shots == len(plan)
    # With shots of at most 4 s, three pictures cannot fill 13 s of the same sentence.
    assert share >= 0.85 and len(elsewhere) <= (2 if pacing["max_shot_s"] < 5 else 1)


@pytest.mark.parametrize("style", ["task15_news", "task16_news", "calm_documentary"])
@pytest.mark.parametrize("film", HARD, ids=["first", "second"])
def test_the_search_goes_on_when_many_pictures_are_away(film: Any, style: str) -> None:
    [path] = [p for p in STYLES if p.stem == style]
    pacing = yaml.safe_load(path.read_text(encoding="utf-8"))["pacing"]
    scenes, words, total = _film(film)
    params = {"total_duration_s": total, "pacing": pacing, "word_timings": words}
    plan = story_plan(scenes, params)
    assert plan_passes(plan, params)
    share, _, _ = _own(_timeline(plan, [s["timeline_start_s"] for s in plan], words, total))
    assert share >= 0.85


@pytest.mark.parametrize("first", ["quick", "normal", "calm"])
@pytest.mark.parametrize("film", [VIDEO_1, REHEARSAL], ids=["test video 1", "rehearsal"])
def test_the_wishes_of_the_director_do_not_pull_pictures_away(film: Any, first: str) -> None:
    scenes, words, total = _film(film)
    paces = ["quick", "normal", "calm"]
    turn = paces.index(first)
    wished = [
        {**s, "wanted_pace": paces[(turn + n // 3) % 3], "wanted_treatment": "full"}
        for n, s in enumerate(scenes)
    ]
    pacing = {"min_shot_s": 2.0, "max_shot_s": 6.0, "punch_in_max_zoom": 1.42}
    params = {"total_duration_s": total, "pacing": pacing, "word_timings": words}
    plan = story_plan(wished, params)
    assert plan_passes(plan, params)
    share, _, _ = _own(_timeline(plan, [s["timeline_start_s"] for s in plan], words, total))
    assert share >= 0.8


def _news_pacing() -> dict[str, Any]:
    [path] = [p for p in STYLES if p.stem == "task15_news"]
    pacing: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))["pacing"]
    return pacing


@pytest.mark.parametrize("paces", ["cnqcnq", "cnncnn", "nnnnnn", "cccccc", "qqqqqq", "      "])
@pytest.mark.parametrize("sentences", [VIDEO_1, REHEARSAL], ids=["test video 1", "rehearsal"])
def test_a_soft_fade_after_every_three_pictures_leaves_them_with_their_words(
    sentences: Any, paces: str
) -> None:
    """As in a real film: there every beat is a section of its own, and no picture jumps closer.

    The timing may not be bought with two pictures that stand too long beside a fade. A section
    begins with a cut only where the words of these two pictures alone last longer than that.
    """
    scenes, words, total = _film(sentences)
    names = {"c": "calm", "n": "normal", "q": "quick"}
    for n, scene in enumerate(scenes):
        scene["section_id"] = f"part_{n // 3}"
        if pace := names.get(paces[n // 3]):
            scene |= {"wanted_pace": pace, "wanted_treatment": "full"}
    pacing = {"min_shot_s": 2.0, "max_shot_s": 6.0, "punch_in_max_zoom": 1.0}
    params = {"total_duration_s": total, "pacing": pacing, "word_timings": words}
    plan = story_plan(scenes, params)
    assert plan_passes(plan, params)
    starts = [s["timeline_start_s"] for s in plan]
    share, _, _ = _own(_timeline(plan, starts, words, total))
    assert share >= 0.8
    ends = [*starts[1:], total]
    begins = [n for n in range(1, len(plan)) if n % 3 == 0]
    fades = [n for n in begins if plan[n]["section_start"]]
    assert max(ends[n] - starts[n - 1] for n in fades) <= AROUND_A_FADE_S + 0.1
    assert fades
    own = [length / count for length, _, count in sentences for _ in range(count)]
    for n in set(begins) - set(fades):
        assert own[n - 1] + own[n] > AROUND_A_FADE_S - 0.2
        # No overlap is left either.
        assert plan[n - 1]["target_duration_s"] == pytest.approx(ends[n - 1] - starts[n - 1])


def test_a_section_begins_with_a_cut_only_where_its_pictures_are_too_long_for_a_fade() -> None:
    scenes, words, total = _film(HARD[0])  # one new section, between sentences of 5.9 and 5.8 s
    params = {"total_duration_s": total, "pacing": _news_pacing(), "word_timings": words}
    plan = story_plan(scenes, params)
    assert not any(s["section_start"] for s in plan)
    short = ((3.0, 9, 1), (3.4, 9, 1)) * 9
    scenes, words, total = _film(short)
    params |= {"total_duration_s": total, "word_timings": words}
    assert [n for n, s in enumerate(story_plan(scenes, params)) if s["section_start"]] == [9]


@pytest.mark.parametrize(
    ("shares", "left_out"),
    [
        ((0.95, 0.99, 0.99), []),
        ((0.84, 0.86, 0.86), []),
        ((0.7, 0.92, 0.99), ["pace"]),
        ((0.7, 0.8, 0.95), ["pace", "treatments"]),
    ],
)
def test_a_wish_gives_way_when_it_takes_pictures_away_from_their_words(
    monkeypatch: pytest.MonkeyPatch, shares: tuple[float, float, float], left_out: list[str]
) -> None:
    """The planner nearly always finds room for the wishes, so here the shares are given."""

    def share(plan: list[dict[str, Any]], _: Any) -> float:
        if "wanted_pace" in plan[0]:
            return shares[0]
        return shares[1] if "wanted_treatment" in plan[0] else shares[2]

    monkeypatch.setattr("vp.director.planned_share", share)
    scenes, words, total = _film(REHEARSAL)
    pacing = {"min_shot_s": 2.0, "max_shot_s": 6.0, "punch_in_max_zoom": 1.0}
    params = {"total_duration_s": total, "pacing": pacing, "word_timings": words}
    answer = {"phrases": [{"n": n, "pace": "normal", "treatment": "full"} for n in range(1, 7)]}
    plan, record = direct(scenes, params, lambda *_: json.dumps(answer))
    assert record["used"] and plan_passes(plan, params)
    names = ["its pace", "its pace and treatments"][: len(left_out)]
    assert record["notes"] == [
        f"{name} took pictures away from their words and was left out" for name in names
    ]
    assert ("wanted_pace" in plan[0]) == (not left_out)
    assert ("wanted_treatment" in plan[0]) == ("treatments" not in left_out)


@pytest.mark.parametrize("film", [VIDEO_1, REHEARSAL], ids=["test video 1", "rehearsal"])
def test_the_planner_measures_as_the_edit_check_does(film: Any) -> None:
    scenes, words, total = _film(film)
    pacing = {"min_shot_s": 2.0, "max_shot_s": 6.0, "punch_in_max_zoom": 1.42}
    params = {"total_duration_s": total, "pacing": pacing, "word_timings": words}
    plan = story_plan(scenes, params)
    share, _, _ = _own(_timeline(plan, [s["timeline_start_s"] for s in plan], words, total))
    assert planned_share(plan, params) == pytest.approx(share, abs=0.02)


# --- the edit check ------------------------------------------------------------------


def _check(timeline: Timeline) -> dict[str, Any]:
    ctx: Any = SimpleNamespace(read_bytes=lambda _: timeline.model_dump_json().encode())
    request: Any = QCRequest(
        capability=Capability.EDIT_QC, tenant_id="t", job_id="j",
        subject_ref=_ref("tl", "application/json"),
    )  # fmt: skip
    result = EditQCChecker(ctx).execute(request)
    [said] = [c for c in result["checks"] if c["check"] == "pictures_with_their_words"]
    assert said["passed"] or result["overall"] == "fail"
    return said


# The cuts of the film of 29 December and of the film the owner found worse (30 December).
OLD = [0, 2.88, 8.28, 13.68, 15.76, 17.84, 19.92, 23.92, 29.7, 33.78, 36.34, 39.5, 42.1, 45.22,
       48.42, 51.5, 53.82, 55.86]  # fmt: skip
WORSE = [0, 2.32, 4.6, 6.72, 10.2, 13.68, 17.04, 19.2, 21.2, 23.04, 26.48, 30.82, 35.58, 37.62,
         39.86, 42.1, 46.66, 52.66]  # fmt: skip


def test_the_check_tells_the_good_film_from_the_worse_one() -> None:
    scenes, words, total = _film(VIDEO_1)
    good, worse = (_check(_timeline(scenes, cuts, words, total)) for cuts in (OLD, WORSE))
    assert good["passed"] and "warning" not in good
    assert "17 of 18 shots" in good["message"] and "scene_7" in good["message"]
    assert not worse["passed"] and "5 of 18 shots" in worse["message"]


def test_a_film_in_between_goes_to_the_owner_with_a_warning() -> None:
    scenes, words, total = _film(VIDEO_1)
    half = [round((a + b) / 2, 3) for a, b in zip(OLD, WORSE, strict=True)]
    said = _check(_timeline(scenes, half, words, total))
    assert said["passed"] and said["warning"] and "%" in said["message"]


def test_without_the_spoken_words_the_check_says_that_it_did_not_measure() -> None:
    scenes, _, total = _film(VIDEO_1)
    said = _check(_timeline(scenes, OLD, [], total))
    assert said["passed"] and said["warning"] and "not measured" in said["message"]


def test_a_sentence_that_was_not_heard_is_left_out_not_guessed() -> None:
    scenes, words, total = _film(VIDEO_1)
    heard = [{**w, "word": "other"} if w["word"].startswith("s2w") else w for w in words]
    share, _, shots = _own(_timeline(scenes, OLD, heard, total))
    said = _check(_timeline(scenes, OLD, heard, total))
    assert said["passed"] and said["warning"] and "3 shots not measured" in said["message"]
    assert shots == 15 and share > 0.9
