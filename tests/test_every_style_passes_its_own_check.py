"""Every style we ship can finish a normal narration, and a style that cannot is refused early."""

from __future__ import annotations

import random
import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from vp.media.rhythm import Rhythm, rhythm_checks
from vp.profiles import load_style_profile
from vp.profiles.style_profile import Pacing
from vp.visual_story import _contiguous_groups, fitted_beat_count, story_plan

STYLES = sorted((Path(__file__).parents[1] / "config" / "style_profiles").glob("*.yaml"))


def _narration(total_s: float, rng: random.Random) -> list[dict[str, Any]]:
    """Words of 0.18-0.55 s, a sentence end and a pause after every 9 to 16 words."""
    words: list[dict[str, Any]] = []
    at, left = 0.0, rng.randint(9, 16)
    while at < total_s - 0.6:
        length, left = rng.uniform(0.18, 0.55), left - 1
        words.append(
            {
                "word": f"w{len(words)}" + ("" if left else "."),
                "start_s": round(at, 3),
                "end_s": round(min(at + length, total_s - 0.3), 3),
            }
        )
        at += length + (rng.uniform(0, 0.06) if left else rng.uniform(0.25, 0.6))
        left = left or rng.randint(9, 16)
    return words


def _scenes(beats: int, words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Three pictures per beat; each beat carries the sentences the voice really speaks."""
    spoken = " ".join(w["word"] for w in words)
    groups = _contiguous_groups([s for s in re.split(r"(?<=[.])\s+", spoken) if s], beats)
    return [
        {
            "scene_id": f"s{i}",
            "beat_id": f"b{i // 3}",
            "section_id": f"part{i // 12}",
            "shot_size": ("wide", "medium", "close")[i % 3],
            "sentence": " ".join(groups[i // 3]),
            "visual_source": "stock",
        }
        for i in range(beats * 3)
    ]


def _seen(plan: list[dict[str, Any]], total_s: float) -> Rhythm:
    """The changes a viewer sees, joined the way the finished file is measured."""
    changes: list[float] = []
    for at in sorted(
        s["timeline_start_s"] + point
        for s in plan
        for point in (0.0, *s.get("emphasis_points", ()))
    ):
        if at >= 0.5 and (not changes or at - changes[-1] >= 0.9):
            changes.append(at)
    return Rhythm(total_s, tuple(changes))


@pytest.mark.parametrize("target_s", [30, 45, 60, 90, 120, 180])
@pytest.mark.parametrize("path", STYLES, ids=lambda p: p.stem)
def test_a_normal_narration_passes_the_check_in_every_style(path: Path, target_s: int) -> None:
    # Read without the loader, so a style the loader refuses is still measured here.
    style = Pacing(**yaml.safe_load(path.read_text(encoding="utf-8"))["pacing"]).model_dump()
    limits = {key: style[key] for key in ("min_shot_s", "max_shot_s")}
    # Also without the zoom limit, as in edits planned before the pipeline passed it.
    for pacing in (style, limits):
        for seed in range(4 if target_s <= 60 else 2):
            rng = random.Random(f"{path.stem}{target_s}{seed}")
            # Pictures are chosen for the planned length; the voice may differ by 15%.
            total = round(target_s * rng.uniform(0.86, 1.14), 3)
            words = _narration(total, rng)
            sentences = max(1, sum(w["word"].endswith(".") for w in words))
            beats = fitted_beat_count(target_s, pacing, sentences)
            assert beats, f"no number of pictures fits {target_s}s"
            plan = story_plan(
                _scenes(beats, words),
                {"total_duration_s": total, "pacing": pacing, "word_timings": words},
            )
            failed = [(name, why) for name, ok, why in rhythm_checks(_seen(plan, total)) if not ok]
            assert not failed, f"{total}s of voice, seed {seed}, {pacing}: {failed}"


@pytest.mark.parametrize("path", STYLES, ids=lambda p: p.stem)
def test_every_shipped_style_loads(path: Path) -> None:
    assert load_style_profile(path).name == path.stem


@pytest.mark.parametrize(
    ("shortest", "longest", "why"),
    [(3.0, 4.0, "too long"), (2.0, 4.0, "too much alike"), (3.2, 10.0, "too long")],
)
def test_a_style_that_can_never_pass_is_refused_when_it_is_loaded(
    tmp_path: Path, shortest: float, longest: float, why: str
) -> None:
    path = tmp_path / "narrow.yaml"
    pacing = {"min_shot_s": shortest, "max_shot_s": longest}
    path.write_text(yaml.safe_dump({"name": "narrow", "pacing": pacing}), encoding="utf-8")
    with pytest.raises(ValueError, match=why):
        load_style_profile(path)


def test_no_picture_is_planned_longer_than_the_check_allows() -> None:
    words = _narration(60.0, random.Random(3))
    plan = story_plan(
        _scenes(3, words),
        {
            "total_duration_s": 60.0,
            "pacing": {"min_shot_s": 2.5, "max_shot_s": 10.0},
            "word_timings": words,
        },
    )
    assert _seen(plan, 60.0).longest_unchanged_s <= 8.0
